"""The lighting engine: the single process that writes to the keyboard.

It renders the saved config (colors + animated effects), picks up config changes within one
frame, and reconnects when the keyboard is replugged. A lock file guarantees one writer: the
GUI starts an engine while it is open, and the optional systemd user service runs one in the
background (it waits on the lock while the GUI's engine is active, then takes over).
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path

from . import config
from .effects import is_animated, render
from .protocol import G513, DeviceError, parse_color

FRAME_S = 1 / 25   # animation frame interval; also how quickly config changes are picked up
IDLE_S = 0.1       # relaxed poll interval after static/hardware lighting has settled
IDLE_AFTER_S = 2.0
REFRESH_S = 5      # periodic full re-send of static colors (recovers from keyboard resets)
RETRY_S = 2        # reconnect interval while the keyboard is missing

_RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
LOCK = _RUNTIME / "g513-rgb.lock"
STATUS = _RUNTIME / "g513-rgb.status"


def _write_status(ok: bool, msg: str) -> None:
    try:
        STATUS.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"ok": ok, "msg": msg, "pid": os.getpid()})
        fd, tmp_name = tempfile.mkstemp(dir=STATUS.parent, prefix=".g513-rgb-status.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp_name, STATUS)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError:
        pass


def read_status() -> dict | None:
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return None


def engine_running() -> bool:
    """True if an engine (GUI-started or service) currently owns the keyboard."""
    try:
        with open(LOCK, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except OSError:
        return False


class Engine:
    def __init__(self, open_device=G513, config_path: Path | None = None, report=_write_status):
        self.open_device = open_device
        self.config_path = config_path or config.CONFIG
        self.report = report
        self.kb = None
        self.cfg = None
        self.mtime: int | None = -1
        self.last: dict = {}
        self.last_full = 0.0
        self.last_change = 0.0
        self.retry_at = 0.0
        self.dirty = True
        self.state: tuple[bool, str] | None = None

    def _status(self, ok: bool, msg: str) -> None:
        if (ok, msg) != self.state:
            self.state = (ok, msg)
            self.report(ok, msg)

    def _disconnect(self, msg: str, now: float) -> None:
        if self.kb:
            self.kb.close()
        self.kb, self.last, self.dirty = None, {}, True
        self.retry_at = now + RETRY_S
        self._status(False, msg)

    def _reload(self, now: float) -> None:
        try:
            mtime = self.config_path.stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime != self.mtime:
            self.mtime, self.dirty = mtime, True
            self.last_change = now
            self.cfg = config.load(self.config_path if mtime is not None else None)

    def step(self, now: float) -> float:
        """Do one frame of work; returns seconds to wait before the next call."""
        self._reload(now)
        if self.kb is None:
            if now < self.retry_at:
                return IDLE_S
            try:
                self.kb = self.open_device()
            except DeviceError as e:
                self._disconnect(str(e), now)
                return IDLE_S
            self._status(True, "Running")

        try:
            hw = self.cfg["hardware"]
            if hw:
                # The keyboard animates by itself; only send when the setting changes.
                if self.dirty:
                    rgb = parse_color(hw["color"])
                    brightness = self.cfg.get("brightness", 100)
                    if hw["effect"] == "breathing" and brightness < 100:
                        factor = max(0, min(100, int(brightness))) / 100.0
                        rgb = tuple(round(c * factor) for c in rgb)
                    self.kb.effect(hw["effect"], rgb, hw["period"])
                    self.last = {}
            else:
                frame = render(self.cfg, now)
                if self.dirty or now - self.last_full > REFRESH_S:
                    send, self.last_full = frame, now
                else:
                    send = {k: v for k, v in frame.items() if self.last.get(k) != v}
                if send:
                    self.kb.set_keys(send)
                self.last = frame
            self.dirty = False
        except OSError as e:
            self._disconnect(f"Keyboard disconnected ({e.strerror or e}); retrying", now)
            return IDLE_S

        if is_animated(self.cfg) or (now - self.last_change) < IDLE_AFTER_S:
            return FRAME_S
        return IDLE_S


def run() -> None:
    """Run until terminated. Blocks first if another engine holds the keyboard."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock = open(LOCK, "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    def report(ok, msg):
        _write_status(ok, msg)
        print(msg, flush=True)  # ends up in the journal when run as a service

    engine = Engine(report=report)
    try:
        while True:
            t0 = time.monotonic()
            wait = engine.step(t0)
            remaining = wait - (time.monotonic() - t0)
            if remaining > 0:
                time.sleep(remaining)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        if engine.kb:
            engine.kb.close()
        lock.close()


def apply_once() -> None:
    """Apply the saved config once. Raises DeviceError if the keyboard can't be used."""
    with G513() as kb:
        engine = Engine(open_device=lambda: kb, report=lambda ok, msg: None)
        engine.step(time.monotonic())
        if engine.state and not engine.state[0]:
            raise DeviceError(engine.state[1])
