"""Software effect layers, built-in hardware preview simulation, and frame rendering."""
from __future__ import annotations

import colorsys
import math

from .layout import HEIGHT_U, POS_X, POS_Y, WIDTH_U
from .protocol import ALL_KEYS, parse_color

# Per-key effects, animated by the engine.
FX_TYPES = {
    "blink": "Blink",
    "pulse": "Pulse",
    "wave": "Wave",
    "rainbow": "Rainbow",
    "sparkle": "Sparkle",
}
FX_DEFAULTS = {
    "blink": {"period": 1000, "color": "#000000"},
    "pulse": {"period": 2000, "color": "#000000"},
    "wave": {"period": 3000, "color": "#00e1ff", "spread": 1.0},
    "rainbow": {"period": 4000, "spread": 1.0},
    "sparkle": {"period": 1600, "color": "#ffffff"},
}

# Whole-keyboard effects run by the keyboard itself (protocol effect name -> label).
HW_EFFECTS = {
    "breathing": "Breathing",
    "cycle": "Color cycle",
    "hwave": "Wave (horizontal)",
    "vwave": "Wave (vertical)",
    "cwave": "Wave (center out)",
}


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], m: float) -> tuple[int, int, int]:
    return (
        round(a[0] + (b[0] - a[0]) * m),
        round(a[1] + (b[1] - a[1]) * m),
        round(a[2] + (b[2] - a[2]) * m),
    )


def _scale(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (round(rgb[0] * factor), round(rgb[1] * factor), round(rgb[2] * factor))


def _key_seed(name: str) -> float:
    """Deterministic value in [0, 1) for a key name (independent of PYTHONHASHSEED)."""
    h = 2166136261
    for ch in name.encode("ascii", errors="ignore"):
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return (h % 10007) / 10007.0


_KEY_SEEDS = {k: _key_seed(k) for k in ALL_KEYS}


def render(cfg: dict, t: float) -> dict[str, tuple[int, int, int]]:
    """Per-key RGB at time t (seconds, any monotonic clock). Layers apply in order, later on top."""
    out = {k: parse_color(c) for k, c in cfg["keys"].items()}
    for fx in cfg["effects"]:
        if not fx.get("enabled", True):
            continue
        period = max(fx.get("period", 1000), 50) / 1000
        phase = (t / period) % 1
        kind = fx["type"]
        second = parse_color(fx.get("color", "#000000"))
        spread = fx.get("spread", 1.0)
        for k in fx["keys"]:
            if k not in out:
                continue
            base = out[k]
            if kind == "blink":
                out[k] = base if phase < 0.5 else second
            elif kind == "pulse":
                out[k] = _mix(base, second, (1 - math.cos(2 * math.pi * phase)) / 2)
            elif kind == "wave":
                p = (phase - POS_X.get(k, 0.0) / WIDTH_U * spread) % 1
                out[k] = _mix(base, second, (1 - math.cos(2 * math.pi * p)) / 2)
            elif kind == "rainbow":
                v = max(base) / 255 or 1.0  # follows the key's brightness; keys set to off still show
                hue = (phase - POS_X.get(k, 0.0) / WIDTH_U * spread) % 1
                out[k] = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, 1, v))
            elif kind == "sparkle":
                seed = _KEY_SEEDS.get(k, _key_seed(k))
                rate = 0.75 + 0.5 * ((seed * 13.37) % 1)
                local = ((t / period) * rate + seed) % 1
                # Sharp raised twinkle peak over a short window of each key's cycle
                if local < 0.35:
                    m = math.sin(local / 0.35 * math.pi) ** 2
                    out[k] = _mix(base, second, m)

    brightness = cfg.get("brightness", 100)
    if brightness < 100:
        factor = max(0, min(100, int(brightness))) / 100.0
        out = {k: _scale(rgb, factor) for k, rgb in out.items()}
    return out


def render_hardware(hw: dict, t: float, brightness: int = 100) -> dict[str, tuple[int, int, int]]:
    """Simulate a built-in keyboard effect for live preview on the on-screen keyboard map."""
    effect = hw["effect"]
    period = max(hw.get("period", 5000), 100) / 1000
    phase = (t / period) % 1
    factor = max(0, min(100, int(brightness))) / 100.0

    if effect == "breathing":
        base = _scale(parse_color(hw.get("color", "#ff0000")), factor)
        m = (1 - math.cos(2 * math.pi * phase)) / 2
        rgb = _scale(base, m)
        return {k: rgb for k in ALL_KEYS}

    if effect == "cycle":
        rgb = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(phase, 1, 1))
        return {k: rgb for k in ALL_KEYS}

    cx, cy = WIDTH_U / 2, HEIGHT_U / 2
    max_r = math.hypot(cx, cy)
    out: dict[str, tuple[int, int, int]] = {}
    for k in ALL_KEYS:
        if effect == "hwave":
            hue = (phase - POS_X.get(k, 0.0) / WIDTH_U) % 1
        elif effect == "vwave":
            hue = (phase - POS_Y.get(k, 0.0) / HEIGHT_U) % 1
        else:  # cwave
            d = math.hypot(POS_X.get(k, cx) - cx, POS_Y.get(k, cy) - cy) / max_r
            hue = (phase - d) % 1
        out[k] = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, 1, 1))
    return out


def is_animated(cfg: dict) -> bool:
    return not cfg["hardware"] and any(fx.get("enabled", True) and fx["keys"] for fx in cfg["effects"])
