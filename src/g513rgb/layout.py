"""Physical layout (US 104-key) and named key sections."""
from __future__ import annotations

from .protocol import ALL_KEYS, INDICATORS, KEYS

# (id, label, keys). Every key belongs to exactly one section.
SECTIONS: list[tuple[str, str, list[str]]] = [
    ("fkeys", "F keys", [f"f{i}" for i in range(1, 13)]),
    ("letters", "Letters", list("abcdefghijklmnopqrstuvwxyz")),
    ("numbers", "Number row", list("1234567890")),
    ("punctuation", "Punctuation", ["grave", "minus", "equal", "lbracket", "rbracket", "backslash",
                                    "semicolon", "quote", "comma", "period", "slash", "nonus_hash",
                                    "nonus_backslash", "abnt_slash"]),
    ("controls", "Esc · Tab · Enter · Space", ["esc", "tab", "caps_lock", "backspace", "enter", "space"]),
    ("modifiers", "Modifiers", ["ctrl_left", "shift_left", "alt_left", "win_left",
                                "ctrl_right", "shift_right", "alt_right", "win_right", "menu"]),
    ("navigation", "Navigation", ["print_screen", "scroll_lock", "pause", "insert", "home",
                                  "page_up", "delete", "end", "page_down"]),
    ("arrows", "Arrows", ["up", "left", "down", "right"]),
    ("numpad", "Numpad", [k for k in KEYS if k.startswith("num_")]),
    ("indicators", "Indicator lights", list(INDICATORS)),
]
SECTION_KEYS = {sid: keys for sid, _, keys in SECTIONS}


def _row(y: float, x: float, keys: list[tuple[str, str, float]]):
    out = []
    for name, label, w in keys:
        out.append((name, label, x, y, w, 1))
        x += w
    return out


# (key, label, x, y, w, h) in key units.
LAYOUT: list[tuple[str, str, float, float, float, float]] = [
    ("esc", "Esc", 0, 0, 1, 1),
    *[(f"f{i}", f"F{i}", 2 + (i - 1) + 0.5 * ((i - 1) // 4), 0, 1, 1) for i in range(1, 13)],
    *_row(0, 15.25, [("print_screen", "PrtSc", 1), ("scroll_lock", "ScrLk", 1), ("pause", "Pause", 1)]),
    *_row(1.5, 0, [("grave", "`", 1), *[(c, c, 1) for c in "1234567890"], ("minus", "-", 1),
                   ("equal", "=", 1), ("backspace", "Backspace", 2)]),
    *_row(2.5, 0, [("tab", "Tab", 1.5), *[(c, c.upper(), 1) for c in "qwertyuiop"],
                   ("lbracket", "[", 1), ("rbracket", "]", 1), ("backslash", "\\", 1.5)]),
    *_row(3.5, 0, [("caps_lock", "Caps", 1.75), *[(c, c.upper(), 1) for c in "asdfghjkl"],
                   ("semicolon", ";", 1), ("quote", "'", 1), ("enter", "Enter", 2.25)]),
    *_row(4.5, 0, [("shift_left", "Shift", 2.25), *[(c, c.upper(), 1) for c in "zxcvbnm"],
                   ("comma", ",", 1), ("period", ".", 1), ("slash", "/", 1), ("shift_right", "Shift", 2.75)]),
    *_row(5.5, 0, [("ctrl_left", "Ctrl", 1.25), ("win_left", "Win", 1.25), ("alt_left", "Alt", 1.25),
                   ("space", "", 6.25), ("alt_right", "Alt", 1.25), ("win_right", "Fn", 1.25),
                   ("menu", "Menu", 1.25), ("ctrl_right", "Ctrl", 1.25)]),
    *_row(1.5, 15.25, [("insert", "Ins", 1), ("home", "Home", 1), ("page_up", "PgUp", 1)]),
    *_row(2.5, 15.25, [("delete", "Del", 1), ("end", "End", 1), ("page_down", "PgDn", 1)]),
    ("up", "↑", 16.25, 4.5, 1, 1),
    *_row(5.5, 15.25, [("left", "←", 1), ("down", "↓", 1), ("right", "→", 1)]),
    *_row(1.5, 18.5, [("num_lock", "Num", 1), ("num_slash", "/", 1), ("num_asterisk", "*", 1),
                      ("num_minus", "-", 1)]),
    *_row(2.5, 18.5, [("num_7", "7", 1), ("num_8", "8", 1), ("num_9", "9", 1)]),
    ("num_plus", "+", 21.5, 2.5, 1, 2),
    *_row(3.5, 18.5, [("num_4", "4", 1), ("num_5", "5", 1), ("num_6", "6", 1)]),
    *_row(4.5, 18.5, [("num_1", "1", 1), ("num_2", "2", 1), ("num_3", "3", 1)]),
    ("num_enter", "Ent", 21.5, 4.5, 1, 2),
    *_row(5.5, 18.5, [("num_0", "0", 2), ("num_period", ".", 1)]),
]

# Indicator LEDs, drawn as dots above the numpad: (key, label, x, y)
INDICATOR_DOTS = [(k, label, 18.6 + i * 0.8, 0.3) for i, (k, label) in enumerate(
    [("backlight", "Light"), ("game", "Game"), ("caps", "Caps"), ("scroll", "Scroll"), ("num", "Num")])]

WIDTH_U = 22.5
HEIGHT_U = 6.5

# Physical centers of each key in key units (keys not on the US map sit at 0), for spatial effects.
POS_X = {k: 0.0 for k in ALL_KEYS}
POS_X.update({k: x + w / 2 for k, _, x, _, w, _ in LAYOUT})
POS_X.update({k: x for k, _, x, _ in INDICATOR_DOTS})

POS_Y = {k: 0.0 for k in ALL_KEYS}
POS_Y.update({k: y + h / 2 for k, _, _, y, _, h in LAYOUT})
POS_Y.update({k: y for k, _, _, y in INDICATOR_DOTS})

# Friendly names for tooltips / status bar readouts.
_SPECIAL_NAMES = {
    "space": "Space",
    "grave": "` / ~",
    "minus": "- / _",
    "equal": "= / +",
    "lbracket": "[ / {",
    "rbracket": "] / }",
    "backslash": "\\ / |",
    "semicolon": "; / :",
    "quote": "' / \"",
    "comma": ", / <",
    "period": ". / >",
    "slash": "/ / ?",
    "caps_lock": "Caps Lock",
    "ctrl_left": "Left Ctrl",
    "shift_left": "Left Shift",
    "alt_left": "Left Alt",
    "win_left": "Left Win",
    "ctrl_right": "Right Ctrl",
    "shift_right": "Right Shift",
    "alt_right": "Right Alt",
    "win_right": "Fn / Right Win",
    "print_screen": "Print Screen",
    "scroll_lock": "Scroll Lock",
    "page_up": "Page Up",
    "page_down": "Page Down",
    "up": "Up Arrow",
    "down": "Down Arrow",
    "left": "Left Arrow",
    "right": "Right Arrow",
    "num_lock": "Num Lock",
    "num_slash": "Numpad /",
    "num_asterisk": "Numpad *",
    "num_minus": "Numpad -",
    "num_plus": "Numpad +",
    "num_enter": "Numpad Enter",
    "num_period": "Numpad .",
    "backlight": "Backlight LED",
    "game": "Game Mode LED",
    "caps": "Caps Lock LED",
    "scroll": "Scroll Lock LED",
    "num": "Num Lock LED",
}

KEY_LABELS: dict[str, str] = {k: k.replace("_", " ").title() for k in ALL_KEYS}
for _k, _lbl, *_ in LAYOUT:
    if _lbl:
        KEY_LABELS[_k] = _lbl
for _k in [f"num_{d}" for d in "0123456789"]:
    KEY_LABELS[_k] = f"Numpad {_k[-1]}"
KEY_LABELS.update(_SPECIAL_NAMES)
