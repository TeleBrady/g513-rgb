"""Saved lighting state: per-key colors, effect layers, global brightness, profiles, and built-in effect.

{
  "version": 1,
  "keys": {"a": "#ff0000", ...},
  "effects": [{"type": "blink", "keys": ["w", "a"], "period": 1000, "color": "#000000", "enabled": true}, ...],
  "hardware": null | {"effect": "breathing", "color": "#00ffff", "period": 5000},
  "brightness": 100,
  "active_profile": null | "Gaming",
  "profiles": {"Gaming": {"keys": ..., "effects": ..., "hardware": ..., "brightness": 100}}
}
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

from .effects import FX_DEFAULTS, FX_TYPES, HW_EFFECTS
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
    except (ValueError, AttributeError, TypeError):
        return fallback


def _keys(names) -> list[str]:
    if not isinstance(names, (list, tuple, set)):
        return []
    out = []
    seen = set()
    for n in names:
        try:
            k = resolve_key(n)
            if k not in seen:
                seen.add(k)
                out.append(k)
        except (ValueError, AttributeError):
            pass
    return out


def _brightness(value) -> int:
    try:
        return max(0, min(100, int(round(float(value)))))
    except (ValueError, TypeError):
        return 100


def _normalize_state(raw: dict) -> dict:
    """Validate and fill in a lighting state (keys, effects, hardware, brightness)."""
    if not isinstance(raw, dict):
        raw = {}
    if "keys" in raw and isinstance(raw["keys"], dict):
        keys = {ALIASES.get(k, k): v for k, v in raw["keys"].items()}
    else:  # oldest format: {"<section label>": "#rrggbb"}
        legacy_labels = {"Esc / Tab / Enter / Space": "controls"}
        by_label = {label: sid for sid, label, _ in SECTIONS} | legacy_labels
        sid_keys = {sid: ks for sid, _, ks in SECTIONS}
        keys = {k: color for label, color in raw.items() if label in by_label
                for k in sid_keys[by_label[label]]}

    effects = []
    for e in raw.get("effects", []) if isinstance(raw.get("effects"), list) else []:
        if not isinstance(e, dict) or e.get("type") not in FX_TYPES:
            continue
        kind = e["type"]
        defaults = FX_DEFAULTS[kind]
        try:
            period = max(50, int(e.get("period", defaults["period"])))
        except (ValueError, TypeError):
            period = defaults["period"]
        layer: dict = {
            "type": kind,
            "keys": _keys(e.get("keys", [])),
            "period": period,
            "enabled": bool(e.get("enabled", True)),
        }
        if "spread" in defaults:
            try:
                layer["spread"] = max(0.0, min(4.0, float(e.get("spread", defaults["spread"]))))
            except (ValueError, TypeError):
                layer["spread"] = defaults["spread"]
        if "color" in defaults:
            layer["color"] = _color(e.get("color"), defaults["color"])
        effects.append(layer)

    hw = raw.get("hardware")
    if isinstance(hw, dict) and hw.get("effect") in HW_EFFECTS:
        try:
            period = max(100, int(hw.get("period", 5000)))
        except (ValueError, TypeError):
            period = 5000
        hw = {
            "effect": hw["effect"],
            "color": _color(hw.get("color"), DEFAULT_COLOR),
            "period": period,
        }
    else:
        hw = None

    return {
        "keys": {k: _color(keys.get(k), DEFAULT_COLOR) for k in ALL_KEYS},
        "effects": effects,
        "hardware": hw,
        "brightness": _brightness(raw.get("brightness", 100)),
    }


def normalize(raw: dict) -> dict:
    """Validate and fill in a full config dict, accepting older formats."""
    if not isinstance(raw, dict):
        raw = {}
    state = _normalize_state(raw)
    profiles: dict[str, dict] = {}
    raw_profiles = raw.get("profiles")
    if isinstance(raw_profiles, dict):
        for name, pdata in raw_profiles.items():
            clean = str(name).strip()
            if clean and isinstance(pdata, dict):
                profiles[clean] = _normalize_state(pdata)

    active = raw.get("active_profile")
    if not isinstance(active, str) or active not in profiles:
        active = None

    return {
        "version": VERSION,
        **state,
        "active_profile": active,
        "profiles": profiles,
    }


def snapshot(cfg: dict) -> dict:
    """Return a deep copy of the active lighting state (for profiles and undo/redo)."""
    return {
        "keys": dict(cfg["keys"]),
        "effects": copy.deepcopy(cfg["effects"]),
        "hardware": dict(cfg["hardware"]) if cfg["hardware"] else None,
        "brightness": cfg.get("brightness", 100),
    }


def apply_snapshot(cfg: dict, snap: dict) -> None:
    """Replace the active lighting state in cfg with a normalized copy of snap."""
    norm = _normalize_state(snap)
    cfg["keys"].clear()
    cfg["keys"].update(norm["keys"])
    cfg["effects"] = norm["effects"]
    cfg["hardware"] = norm["hardware"]
    cfg["brightness"] = norm["brightness"]


def save_profile(cfg: dict, name: str) -> str:
    """Save the current lighting state into a named profile and mark it active."""
    clean = name.strip()
    if not clean:
        raise ValueError("profile name cannot be empty")
    cfg.setdefault("profiles", {})[clean] = snapshot(cfg)
    cfg["active_profile"] = clean
    return clean


def load_profile(cfg: dict, name: str) -> bool:
    """Load a named profile into the active lighting state. Returns False if missing."""
    profiles = cfg.get("profiles") or {}
    if name not in profiles:
        return False
    apply_snapshot(cfg, profiles[name])
    cfg["active_profile"] = name
    return True


def delete_profile(cfg: dict, name: str) -> bool:
    """Delete a named profile. Returns False if it did not exist."""
    profiles = cfg.get("profiles") or {}
    if name not in profiles:
        return False
    del profiles[name]
    if cfg.get("active_profile") == name:
        cfg["active_profile"] = None
    return True


class History:
    """Bounded undo/redo stack for lighting state snapshots."""

    def __init__(self, initial: dict, limit: int = 50):
        self.limit = max(2, limit)
        self._stack: list[dict] = [copy.deepcopy(initial)]
        self._index = 0

    @property
    def can_undo(self) -> bool:
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        return self._index < len(self._stack) - 1

    def push(self, state: dict) -> bool:
        """Record a new state if it differs from the current one. Returns True if recorded."""
        if state == self._stack[self._index]:
            return False
        del self._stack[self._index + 1:]
        self._stack.append(copy.deepcopy(state))
        if len(self._stack) > self.limit:
            self._stack.pop(0)
        self._index = len(self._stack) - 1
        return True

    def undo(self) -> dict | None:
        if not self.can_undo:
            return None
        self._index -= 1
        return copy.deepcopy(self._stack[self._index])

    def redo(self) -> dict | None:
        if not self.can_redo:
            return None
        self._index += 1
        return copy.deepcopy(self._stack[self._index])


def load(path: Path | None = None) -> dict:
    for p in ([path] if path else [CONFIG, LEGACY_CONFIG]):
        try:
            return normalize(json.loads(p.read_text()))
        except (OSError, ValueError, TypeError):
            continue
    return normalize({"keys": {}})


def save(cfg: dict, path: Path | None = None) -> None:
    """Race-free atomic write, so the engine never reads a half-written file."""
    path = path or CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(cfg, indent=2)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
