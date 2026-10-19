"""Saved lighting state: per-key colors, effect layers, and the optional built-in effect.

{
  "version": 1,
  "keys": {"a": "#ff0000", ...},
  "effects": [{"type": "blink", "keys": ["w", "a"], "period": 1000, "color": "#000000"}, ...],
  "hardware": null | {"effect": "breathing", "color": "#00ffff", "period": 5000}
}
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .effects import FX_TYPES, HW_EFFECTS
from .layout import SECTIONS
from .protocol import ALIASES, ALL_KEYS, parse_color, resolve_key

_XDG_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
CONFIG = _XDG_CONFIG / "g513-rgb" / "config.json"
LEGACY_CONFIG = _XDG_CONFIG / "g513led" / "colors.json"  # pre-release location
VERSION = 1
DEFAULT_COLOR = "#ff0000"


def _color(value, fallback: str) -> str:
    try:
        return "#%02x%02x%02x" % parse_color(value)
    except (ValueError, AttributeError):
        return fallback


def _keys(names) -> list[str]:
    out = []
    for n in names:
        try:
            out.append(resolve_key(n))
        except (ValueError, AttributeError):
            pass
    return out


def normalize(raw: dict) -> dict:
    """Validate and fill in a config dict, accepting older formats."""
    if "keys" in raw:
        keys = {ALIASES.get(k, k): v for k, v in raw["keys"].items()}
    else:  # oldest format: {"<section label>": "#rrggbb"}
        legacy_labels = {"Esc / Tab / Enter / Space": "controls"}
        by_label = {label: sid for sid, label, _ in SECTIONS} | legacy_labels
        sid_keys = {sid: ks for sid, _, ks in SECTIONS}
        keys = {k: color for label, color in raw.items() if label in by_label
                for k in sid_keys[by_label[label]]}

    effects = []
    for e in raw.get("effects", []):
        if not isinstance(e, dict) or e.get("type") not in FX_TYPES:
            continue
        layer = {"type": e["type"], "keys": _keys(e.get("keys", [])),
                 "period": max(50, int(e.get("period", 1000)))}
        if e["type"] == "rainbow":
            layer["spread"] = float(e.get("spread", 1.0))
        else:
            layer["color"] = _color(e.get("color"), "#000000")
        effects.append(layer)

    hw = raw.get("hardware")
    if isinstance(hw, dict) and hw.get("effect") in HW_EFFECTS:
        hw = {"effect": hw["effect"], "color": _color(hw.get("color"), DEFAULT_COLOR),
              "period": max(100, int(hw.get("period", 5000)))}
    else:
        hw = None

    return {
        "version": VERSION,
        "keys": {k: _color(keys.get(k), DEFAULT_COLOR) for k in ALL_KEYS},
        "effects": effects,
        "hardware": hw,
    }


def load(path: Path | None = None) -> dict:
    for p in ([path] if path else [CONFIG, LEGACY_CONFIG]):
        try:
            return normalize(json.loads(p.read_text()))
        except (OSError, ValueError, TypeError):
            continue
    return normalize({"keys": {}})


def save(cfg: dict, path: Path | None = None) -> None:
    """Atomic write, so the engine never reads a half-written file."""
    path = path or CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2))
    os.replace(tmp, path)
