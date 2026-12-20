"""Logitech G513 (USB 046d:c33c) lighting protocol over Linux hidraw.

Report layouts were worked out from the open-source g810-led project
(https://github.com/MatMoul/g810-led). This is an independent implementation.

Two vendor reports on USB interface 1 are used:
  0x12 (64 bytes)  per-key colors, up to 14 keys per report: 8-byte header + [code, r, g, b] * 14
  0x11 (20 bytes)  commit, and the keyboard's built-in effects
"""
from __future__ import annotations

import glob
import os
import time

VENDOR_ID = 0x046D
PRODUCT_ID = 0xC33C
PACKET_GAP_S = 0.002  # the keyboard drops reports sent back-to-back too quickly


class DeviceError(Exception):
    """Base class for keyboard access problems."""


class DeviceNotFound(DeviceError):
    pass


class DeviceAccessDenied(DeviceError):
    pass


# --- key codes ----------------------------------------------------------------
# Main keys use USB HID keyboard usage IDs.
KEYS: dict[str, int] = {}
for _i, _ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    KEYS[_ch] = 0x04 + _i
for _i, _ch in enumerate("1234567890"):
    KEYS[_ch] = 0x1E + _i
for _i, _name in enumerate([
        "enter", "esc", "backspace", "tab", "space", "minus", "equal", "lbracket", "rbracket",
        "backslash", "nonus_hash", "semicolon", "quote", "grave", "comma", "period", "slash",
        "caps_lock", *[f"f{n}" for n in range(1, 13)], "print_screen", "scroll_lock", "pause",
        "insert", "home", "page_up", "delete", "end", "page_down", "right", "left", "down", "up",
        "num_lock", "num_slash", "num_asterisk", "num_minus", "num_plus", "num_enter",
        *[f"num_{n}" for n in "1234567890"], "num_period", "nonus_backslash", "menu"]):
    KEYS[_name] = 0x28 + _i
KEYS["abnt_slash"] = 0x87
for _i, _name in enumerate(["ctrl_left", "shift_left", "alt_left", "win_left",
                            "ctrl_right", "shift_right", "alt_right", "win_right"]):
    KEYS[_name] = 0xE0 + _i

# Status LEDs live in a separate address group.
INDICATORS: dict[str, int] = {"backlight": 0x01, "game": 0x02, "caps": 0x03, "scroll": 0x04, "num": 0x05}

ALL_KEYS = [*KEYS, *INDICATORS]

# Older names (g513-rgb pre-release / g810-led style) still accepted everywhere.
ALIASES = {
    "tilde": "grave", "open_bracket": "lbracket", "close_bracket": "rbracket", "dollar": "nonus_hash",
    "pause_break": "pause", "del": "delete", "arrow_right": "right", "arrow_left": "left",
    "arrow_bottom": "down", "arrow_top": "up", "num_dot": "num_period", "intl_backslash": "nonus_backslash",
}


def resolve_key(name: str) -> str:
    """Normalize a key name (case, legacy aliases). Raises ValueError if unknown."""
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    if key not in KEYS and key not in INDICATORS:
        raise ValueError(f"unknown key: {name!r}")
    return key


def parse_color(value: str) -> tuple[int, int, int]:
    """'#rrggbb' or 'rrggbb' -> (r, g, b)."""
    s = value.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"color must be RRGGBB, got {value!r}")
    try:
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        raise ValueError(f"color must be RRGGBB, got {value!r}") from None


def to_hex(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % rgb


# --- packets ------------------------------------------------------------------
_HDR_KEYS = bytes([0x12, 0xFF, 0x0C, 0x3A, 0x00, 0x01, 0x00, 0x0E])
_HDR_INDICATORS = bytes([0x12, 0xFF, 0x0C, 0x3A, 0x00, 0x40, 0x00, 0x05])
_COMMIT = bytes([0x11, 0xFF, 0x0C, 0x5A])
_KEYS_PER_REPORT = 14

# Built-in effects: name -> (effect group, wave variant)
EFFECTS = {"off": (0, 0), "color": (1, 0), "breathing": (2, 0), "cycle": (3, 0),
           "wave": (4, 0), "hwave": (4, 1), "vwave": (4, 2), "cwave": (4, 3)}


def _pad(data: bytes, size: int) -> bytes:
    return data + bytes(size - len(data))


def key_packets(colors: dict[str, tuple[int, int, int]]) -> list[bytes]:
    """Reports that set the given keys (others keep their current color), ending with a commit."""
    if not colors:
        return []
    groups: dict[bytes, list[tuple[int, tuple[int, int, int]]]] = {_HDR_KEYS: [], _HDR_INDICATORS: []}
    for name, rgb in colors.items():
        key = resolve_key(name)
        if key in KEYS:
            groups[_HDR_KEYS].append((KEYS[key], rgb))
        else:
            groups[_HDR_INDICATORS].append((INDICATORS[key], rgb))
    packets = []
    for header, items in groups.items():
        for i in range(0, len(items), _KEYS_PER_REPORT):
            body = b"".join(bytes([code, *rgb]) for code, rgb in items[i:i + _KEYS_PER_REPORT])
            packets.append(_pad(header + body, 64))
    packets.append(_pad(_COMMIT, 20))
    return packets


def effect_packet(effect: str, rgb: tuple[int, int, int] = (0, 0, 0), period_ms: int = 0,
                  store: bool = False) -> bytes:
    """Report that starts a built-in effect. store=True saves it as the keyboard's on-board lighting."""
    group, variant = EFFECTS[effect]
    p = max(0, min(int(period_ms), 0xFFFF))
    return _pad(bytes([0x11, 0xFF, 0x0D, 0x3C, 0x00, group, *rgb,
                       p >> 8, p & 0xFF, p >> 8, p & 0xFF, variant, 0x64, p >> 8, int(store)]), 20)


# --- device -------------------------------------------------------------------
def find_hidraw() -> str:
    """Path of the hidraw node exposing the lighting reports (interface 1)."""
    hid_id = f"HID_ID=0003:{VENDOR_ID:08X}:{PRODUCT_ID:08X}"
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(f"{node}/device/uevent") as f:
                uevent = f.read()
            with open(f"{node}/device/report_descriptor", "rb") as f:
                descriptor = f.read()
        except OSError:
            continue
        if hid_id in uevent and b"\x85\x11" in descriptor:  # Report ID 0x11
            return "/dev/" + os.path.basename(node)
    raise DeviceNotFound("G513 keyboard not found (is it plugged in?)")


class G513:
    """An open keyboard. Use as a context manager, or call close()."""

    def __init__(self, path: str | None = None):
        path = path or find_hidraw()
        try:
            self.fd = os.open(path, os.O_RDWR)
        except PermissionError:
            raise DeviceAccessDenied(
                f"No write access to {path}. Install the udev rule (g513-rgb install-udev) or use sudo."
            ) from None
        except FileNotFoundError:
            raise DeviceNotFound(f"{path} does not exist") from None

    def _send(self, packets: list[bytes]) -> None:
        for p in packets:
            os.write(self.fd, p)
            time.sleep(PACKET_GAP_S)

    def set_keys(self, colors: dict[str, tuple[int, int, int]]) -> None:
        self._send(key_packets(colors))

    def set_all(self, rgb: tuple[int, int, int]) -> None:
        self.set_keys({k: rgb for k in ALL_KEYS})

    def effect(self, effect: str, rgb: tuple[int, int, int] = (0, 0, 0), period_ms: int = 0,
               store: bool = False) -> None:
        self._send([effect_packet(effect, rgb, period_ms, store)])

    def close(self) -> None:
        try:
            os.close(self.fd)
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
