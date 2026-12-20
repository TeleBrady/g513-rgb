"""Dark industrial carbon theme for G513 RGB (ttk 'clam' base)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG = "#111318"
CARD = "#191c23"
CARD_BORDER = "#272c37"
RAISED = "#232833"
HOVER = "#2e3544"
ACTIVE_CHIP = "#1e3354"
ACTIVE_CHIP_BORDER = "#3b75d4"
BORDER = "#313847"
FG = "#eef1f6"
MUTED = "#8a93a6"
DIM = "#5c6475"
ACCENT = "#4f8ff7"
ACCENT_HOVER = "#6aa3ff"
OK = "#4ade80"
ERROR = "#f87171"
WARN = "#fbbf24"
DANGER_BG = "#3a1f26"
DANGER_FG = "#fca5a5"

DECK_OUTER = "#1c2029"
DECK_BEVEL = "#313847"
DECK_INNER = "#0b0d11"
MAP_BG = DECK_INNER
KEY_OFF_SKIRT = "#171a21"
KEY_OFF_FACE = "#222631"
KEY_OFF_TEXT = "#565e70"
KEY_EDGE = "#2f3542"
SEL_OUTER = "#ffffff"
SEL_INNER = "#00e1ff"
HOVER_RING = "#7d90b3"
THUMB = "#eef1f6"

FONTS: dict[str, tkfont.Font] = {}


def apply(root: tk.Tk) -> None:
    base = tkfont.nametofont("TkDefaultFont")
    base.configure(size=10)
    family = base.actual("family")
    FONTS.update(
        base=base,
        small=tkfont.Font(root, family=family, size=9),
        tiny=tkfont.Font(root, family=family, size=8),
        heading=tkfont.Font(root, family=family, size=10, weight="bold"),
        title=tkfont.Font(root, family=family, size=14, weight="bold"),
        brand=tkfont.Font(root, family=family, size=8, weight="bold"),
        key=tkfont.Font(root, family=family, size=9, weight="bold"),
        key_small=tkfont.Font(root, family=family, size=8),
        mono=tkfont.nametofont("TkFixedFont"),
    )
    root.configure(bg=BG)

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(
        ".",
        background=BG,
        foreground=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        troughcolor=RAISED,
        focuscolor=ACCENT,
        selectbackground=ACCENT,
        selectforeground="#ffffff",
        fieldbackground=RAISED,
        insertcolor=FG,
        font=base,
    )

    s.configure("Card.TFrame", background=CARD)
    s.configure("TLabel", background=BG)
    s.configure("Title.TLabel", background=BG, font=FONTS["title"])
    s.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONTS["small"])
    s.configure("Card.TLabel", background=CARD)
    s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=FONTS["small"])
    s.configure("CardHeading.TLabel", background=CARD, font=FONTS["heading"])
    s.configure("Accent.TLabel", background=CARD, foreground=ACCENT_HOVER, font=FONTS["small"])
    s.configure("Warn.TLabel", background=CARD, foreground=WARN, font=FONTS["small"])

    s.configure(
        "TButton",
        background=RAISED,
        foreground=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        padding=(10, 4),
        relief="flat",
    )
    s.map(
        "TButton",
        background=[("disabled", CARD), ("pressed", ACCENT), ("active", HOVER)],
        lightcolor=[("pressed", ACCENT), ("active", HOVER)],
        darkcolor=[("pressed", ACCENT), ("active", HOVER)],
        bordercolor=[("active", "#454e63"), ("disabled", CARD_BORDER)],
        foreground=[("disabled", DIM)],
    )

    s.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#ffffff",
        bordercolor=ACCENT,
        lightcolor=ACCENT,
        darkcolor=ACCENT,
        padding=(10, 4),
        relief="flat",
    )
    s.map(
        "Accent.TButton",
        background=[("disabled", RAISED), ("pressed", "#3b75d4"), ("active", ACCENT_HOVER)],
        bordercolor=[("active", ACCENT_HOVER), ("disabled", BORDER)],
        foreground=[("disabled", DIM)],
    )

    s.configure(
        "Compact.TButton",
        background=RAISED,
        foreground=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        padding=(7, 3),
        font=FONTS["small"],
        relief="flat",
    )
    s.map(
        "Compact.TButton",
        background=[("disabled", CARD), ("pressed", ACCENT), ("active", HOVER)],
        bordercolor=[("active", "#454e63"), ("disabled", CARD_BORDER)],
        foreground=[("disabled", DIM)],
    )

    s.configure(
        "Danger.TButton",
        background=RAISED,
        foreground=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        padding=(8, 3),
        font=FONTS["small"],
        relief="flat",
    )
    s.map(
        "Danger.TButton",
        background=[("disabled", CARD), ("pressed", "#7f1d1d"), ("active", DANGER_BG)],
        foreground=[("disabled", DIM), ("active", DANGER_FG)],
        bordercolor=[("active", "#7f1d1d"), ("disabled", CARD_BORDER)],
    )

    s.configure("Chip.TButton", padding=(8, 4), anchor="w", font=FONTS["small"])
    s.configure(
        "ActiveChip.TButton",
        background=ACTIVE_CHIP,
        foreground="#ffffff",
        bordercolor=ACTIVE_CHIP_BORDER,
        lightcolor=ACTIVE_CHIP,
        darkcolor=ACTIVE_CHIP,
        padding=(8, 4),
        anchor="w",
        font=FONTS["small"],
    )
    s.map(
        "ActiveChip.TButton",
        background=[("pressed", ACCENT), ("active", "#274470")],
        bordercolor=[("active", ACCENT)],
    )

    s.configure(
        "TCheckbutton",
        background=CARD,
        indicatorbackground=RAISED,
        indicatorforeground=FG,
        upperbordercolor=BORDER,
        lowerbordercolor=BORDER,
    )
    s.map(
        "TCheckbutton",
        background=[("active", CARD)],
        indicatorbackground=[("selected", ACCENT), ("active", HOVER)],
    )

    s.configure(
        "TCombobox",
        fieldbackground=RAISED,
        background=RAISED,
        foreground=FG,
        arrowcolor=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        padding=(7, 3),
    )
    s.map(
        "TCombobox",
        fieldbackground=[("readonly", RAISED)],
        foreground=[("readonly", FG)],
        selectbackground=[("readonly", RAISED)],
        selectforeground=[("readonly", FG)],
        background=[("active", HOVER)],
        bordercolor=[("focus", ACCENT), ("active", "#454e63")],
    )
    root.option_add("*TCombobox*Listbox.background", RAISED)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", base)

    s.configure(
        "TEntry",
        fieldbackground=RAISED,
        foreground=FG,
        bordercolor=BORDER,
        lightcolor=RAISED,
        darkcolor=RAISED,
        padding=(7, 4),
    )
    s.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])

    s.configure("TSeparator", background=CARD_BORDER)


def listbox_options() -> dict:
    return dict(
        bg=DECK_INNER,
        fg=FG,
        selectbackground=ACTIVE_CHIP,
        selectforeground="#ffffff",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ACCENT,
        borderwidth=0,
        relief="flat",
        font=FONTS["small"],
        activestyle="none",
    )


def make_app_icon(root: tk.Tk) -> tk.PhotoImage:
    """Create a crisp procedural 32x32 RGB keyboard window icon (pure tkinter)."""
    size = 32
    img = tk.PhotoImage(master=root, width=size, height=size)
    rows = []
    key_colors = [
        (4, 9, 8, 12, "#ff2a6d"),
        (11, 15, 8, 12, "#ffd000"),
        (17, 21, 8, 12, "#00ff88"),
        (23, 27, 8, 12, "#00e1ff"),
        (4, 10, 14, 18, "#00e1ff"),
        (12, 16, 14, 18, "#4f8ff7"),
        (18, 22, 14, 18, "#a855f7"),
        (24, 27, 14, 18, "#ff0088"),
        (4, 8, 20, 24, "#7c3aed"),
        (10, 21, 20, 24, "#00d9ff"),
        (23, 27, 20, 24, "#ff2a6d"),
    ]
    for y in range(size):
        row = []
        for x in range(size):
            c = BG
            if 1 <= x <= 30 and 4 <= y <= 27:
                if x in (1, 30) or y in (4, 27):
                    c = "#3b4459"
                elif y == 25 and 4 <= x <= 27:
                    c = "#00e1ff" if x < 12 else ("#7c3aed" if x < 20 else "#ff0088")
                else:
                    c = "#141720"
                    for x1, x2, y1, y2, kc in key_colors:
                        if x1 <= x <= x2 and y1 <= y <= y2:
                            c = kc
                            break
            row.append(c)
        rows.append("{" + " ".join(row) + "}")
    img.put(" ".join(rows))
    return img
