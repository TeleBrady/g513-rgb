"""Curated built-in lighting presets for one-click themes."""
from __future__ import annotations

from .layout import HEIGHT_U, POS_X, POS_Y, SECTION_KEYS, WIDTH_U
from .protocol import ALL_KEYS, parse_color, to_hex


def _lerp(c1: str, c2: str, t: float) -> str:
    a, b = parse_color(c1), parse_color(c2)
    return to_hex((
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    ))


def _cyberpunk() -> dict:
    keys = {k: "#00d9ff" for k in ALL_KEYS}
    for k in SECTION_KEYS["modifiers"] + SECTION_KEYS["controls"]:
        keys[k] = "#ff0088"
    for k in SECTION_KEYS["fkeys"]:
        keys[k] = "#9d00ff"
    for k in SECTION_KEYS["numpad"]:
        keys[k] = "#0066ff"
    for k in ("w", "a", "s", "d"):
        keys[k] = "#ffe600"
    keys["esc"] = "#ff2050"
    for k in SECTION_KEYS["indicators"]:
        keys[k] = "#ff0088"
    return {
        "keys": keys,
        "effects": [
            {"type": "wave", "keys": list(SECTION_KEYS["fkeys"]), "period": 3600,
             "color": "#00e5ff", "spread": 1.25, "enabled": True},
        ],
        "hardware": None,
        "brightness": 100,
    }


def _gaming() -> dict:
    keys = {k: "#1a2840" for k in ALL_KEYS}
    for k in ("w", "a", "s", "d", "up", "down", "left", "right"):
        keys[k] = "#00ff55"
    for k in ("q", "e", "r", "f", "c", "v"):
        keys[k] = "#00d4ff"
    for k in ("1", "2", "3", "4", "5", "f1", "f2", "f3", "f4"):
        keys[k] = "#ffaa00"
    for k in ("shift_left", "ctrl_left", "space", "tab"):
        keys[k] = "#3b82f6"
    keys["esc"] = "#ff2233"
    for k in SECTION_KEYS["indicators"]:
        keys[k] = "#00ff55"
    return {
        "keys": keys,
        "effects": [
            {"type": "pulse", "keys": ["esc"], "period": 2400, "color": "#440008", "enabled": True},
        ],
        "hardware": None,
        "brightness": 100,
    }


def _aurora() -> dict:
    keys = {k: _lerp("#00ffaa", "#3b42ff", min(1.0, max(0.0, POS_X.get(k, 0.0) / WIDTH_U))) for k in ALL_KEYS}
    return {
        "keys": keys,
        "effects": [
            {"type": "wave", "keys": list(ALL_KEYS), "period": 5000,
             "color": "#a855f7", "spread": 1.0, "enabled": True},
        ],
        "hardware": None,
        "brightness": 100,
    }


def _sunset() -> dict:
    keys = {}
    for k in ALL_KEYS:
        t = min(1.0, max(0.0, POS_Y.get(k, 0.0) / HEIGHT_U))
        if t < 0.5:
            keys[k] = _lerp("#ffd000", "#ff3b5c", t * 2)
        else:
            keys[k] = _lerp("#ff3b5c", "#5b21b6", (t - 0.5) * 2)
    return {
        "keys": keys,
        "effects": [],
        "hardware": None,
        "brightness": 100,
    }


def _starlight() -> dict:
    keys = {k: "#0e1d4a" for k in ALL_KEYS}
    for k in SECTION_KEYS["indicators"]:
        keys[k] = "#60a5fa"
    return {
        "keys": keys,
        "effects": [
            {"type": "sparkle", "keys": list(ALL_KEYS), "period": 2200,
             "color": "#e0f2fe", "enabled": True},
        ],
        "hardware": None,
        "brightness": 100,
    }


def _spectrum() -> dict:
    keys = {k: "#ffffff" for k in ALL_KEYS}
    return {
        "keys": keys,
        "effects": [
            {"type": "rainbow", "keys": list(ALL_KEYS), "period": 4500,
             "spread": 1.0, "enabled": True},
        ],
        "hardware": None,
        "brightness": 100,
    }


def _studio_white() -> dict:
    keys = {k: "#e8f0ff" for k in ALL_KEYS}
    keys["esc"] = "#3b82f6"
    for k in SECTION_KEYS["indicators"]:
        keys[k] = "#3b82f6"
    return {
        "keys": keys,
        "effects": [],
        "hardware": None,
        "brightness": 85,
    }


# Ordered list of (id, display_name, description, preview_swatches, builder)
PRESETS: list[tuple[str, str, str, list[str], callable]] = [
    ("cyberpunk", "Cyberpunk", "Electric cyan, neon magenta & animated F-row wave",
     ["#00d9ff", "#ff0088", "#ffe600", "#9d00ff"], _cyberpunk),
    ("gaming", "Gaming FPS", "High-contrast WASD, tactical accents & pulsing Esc",
     ["#00ff55", "#00d4ff", "#ffaa00", "#ff2233"], _gaming),
    ("aurora", "Aurora", "Northern lights teal-to-violet flowing wave",
     ["#00ffaa", "#3b82f6", "#a855f7", "#1e1b4b"], _aurora),
    ("sunset", "Sunset Glow", "Warm gold, coral crimson & dusk purple gradient",
     ["#ffd000", "#ff6b35", "#ff3b5c", "#5b21b6"], _sunset),
    ("starlight", "Starlight", "Deep midnight blue with shimmering starlight twinkle",
     ["#0e1d4a", "#38bdf8", "#e0f2fe", "#60a5fa"], _starlight),
    ("spectrum", "Spectrum Wave", "Full-keyboard smooth rainbow sweep",
     ["#ff0040", "#ffd000", "#00ff66", "#00bfff"], _spectrum),
    ("studio", "Studio White", "Crisp cool white workstation lighting",
     ["#e8f0ff", "#cbd5e1", "#3b82f6", "#1e293b"], _studio_white),
]

PRESET_MAP = {pid: (label, desc, swatches, fn) for pid, label, desc, swatches, fn in PRESETS}


def build_preset(preset_id: str) -> dict:
    """Return a fresh lighting state dict for the given built-in preset ID."""
    key = preset_id.strip().lower()
    if key not in PRESET_MAP:
        raise ValueError(f"unknown preset: {preset_id!r}")
    return PRESET_MAP[key][3]()
