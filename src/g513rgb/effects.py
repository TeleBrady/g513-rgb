"""Software effect layers and frame rendering."""
from __future__ import annotations

import colorsys
import math

from .layout import POS_X, WIDTH_U
from .protocol import parse_color

# Per-key effects, animated by the engine.
FX_TYPES = {"blink": "Blink", "pulse": "Pulse", "rainbow": "Rainbow"}
FX_DEFAULTS = {
    "blink": {"period": 1000, "color": "#000000"},
    "pulse": {"period": 2000, "color": "#000000"},
    "rainbow": {"period": 4000, "spread": 1.0},
}

# Whole-keyboard effects run by the keyboard itself (protocol effect name -> label).
HW_EFFECTS = {"breathing": "Breathing", "cycle": "Color cycle", "hwave": "Wave (horizontal)",
              "vwave": "Wave (vertical)", "cwave": "Wave (center out)"}


def _mix(a, b, m):
    return tuple(round(x + (y - x) * m) for x, y in zip(a, b))


def render(cfg: dict, t: float) -> dict[str, tuple[int, int, int]]:
    """Per-key RGB at time t (seconds, any monotonic clock). Layers apply in order, later on top."""
    out = {k: parse_color(c) for k, c in cfg["keys"].items()}
    for fx in cfg["effects"]:
        period = max(fx.get("period", 1000), 50) / 1000
        phase = (t / period) % 1
        second = parse_color(fx.get("color", "#000000"))
        for k in fx["keys"]:
            if k not in out:
                continue
            base = out[k]
            if fx["type"] == "blink":
                out[k] = base if phase < 0.5 else second
            elif fx["type"] == "pulse":
                out[k] = _mix(base, second, (1 - math.cos(2 * math.pi * phase)) / 2)
            elif fx["type"] == "rainbow":
                v = max(base) / 255 or 1.0  # follows the key's brightness; keys set to off still show
                hue = (phase - POS_X.get(k, 0.0) / WIDTH_U * fx.get("spread", 1.0)) % 1
                out[k] = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, 1, v))
    return out


def is_animated(cfg: dict) -> bool:
    return not cfg["hardware"] and any(fx["keys"] for fx in cfg["effects"])
