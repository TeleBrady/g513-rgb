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
import time
from pathlib import Path

from . import config
from .effects import render
from .protocol import G513, DeviceError, parse_color

FRAME_S = 1 / 25   # animation frame interval; also how quickly config changes are picked up
REFRESH_S = 5      # periodic full re-send of static colors (recovers from keyboard resets)
RETRY_S = 2        # reconnect interval while the keyboard is missing

_RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
LOCK = _RUNTIME / "g513-rgb.lock"
STATUS = _RUNTIME / "g513-rgb.status"


def _write_status(ok: bool, msg: str) -> None:
    try:
        STATUS.write_text(json.dumps({"ok": ok, "msg": msg, "pid": os.getpid()}))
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

    def _reload(self) -> None:
        try:
            mtime = self.config_path.stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime != self.mtime:
            self.mtime, self.dirty = mtime, True
            self.cfg = config.load(self.config_path if mtime is not None else None)

    def step(self, now: float) -> float:
        """Do one frame of work; returns seconds to wait before the next call."""
        self._reload()
        if self.kb is None:
            if now < self.retry_at:
                return FRAME_S
            try:
                self.kb = self.open_device()
            except DeviceError as e:
                self._disconnect(str(e), now)
                return FRAME_S
            self._status(True, "Running")

        try:
            hw = self.cfg["hardware"]
            if hw:
                # The keyboard animates by itself; only send when the setting changes.
                if self.dirty:
                    self.kb.effect(hw["effect"], parse_color(hw["color"]), hw["period"])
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
        return FRAME_S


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
            time.sleep(engine.step(time.monotonic()))
    except KeyboardInterrupt:
        pass


def apply_once() -> None:
    """Apply the saved config once. Raises DeviceError if the keyboard can't be used."""
    with G513() as kb:
        engine = Engine(open_device=lambda: kb, report=lambda ok, msg: None)
        engine.step(time.monotonic())
        if engine.state and not engine.state[0]:
            raise DeviceError(engine.state[1])
