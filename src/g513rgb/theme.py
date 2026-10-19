"""Dark theme for the app (ttk 'clam' base)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG = "#17191c"
CARD = "#212328"
RAISED = "#2c2f35"
HOVER = "#383b42"
BORDER = "#34373d"
FG = "#e8e8e8"
MUTED = "#9a9fa6"
ACCENT = "#3b82f6"
OK = "#4ade80"
ERROR = "#f87171"
WARN = "#fbbf24"
MAP_BG = "#101113"
KEY_EDGE = "#3a3d44"
THUMB = "#d4d7dc"

FONTS: dict[str, tkfont.Font] = {}


def apply(root: tk.Tk) -> None:
    base = tkfont.nametofont("TkDefaultFont")
    base.configure(size=10)
    family = base.actual("family")
    FONTS.update(
        base=base,
        small=tkfont.Font(root, family=family, size=9),
        heading=tkfont.Font(root, family=family, size=10, weight="bold"),
        title=tkfont.Font(root, family=family, size=14, weight="bold"),
        key=tkfont.Font(root, family=family, size=10),
        key_small=tkfont.Font(root, family=family, size=8),
        mono=tkfont.nametofont("TkFixedFont"),
    )
    root.configure(bg=BG)

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=FG, bordercolor=BORDER, lightcolor=RAISED, darkcolor=RAISED,
                troughcolor=RAISED, focuscolor=ACCENT, selectbackground=ACCENT, selectforeground="#ffffff",
                fieldbackground=RAISED, insertcolor=FG, font=base)

    s.configure("Card.TFrame", background=CARD)
    s.configure("TLabel", background=BG)
    s.configure("Title.TLabel", background=BG, font=FONTS["title"])
    s.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONTS["small"])
    s.configure("Card.TLabel", background=CARD)
    s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=FONTS["small"])
    s.configure("CardHeading.TLabel", background=CARD, font=FONTS["heading"])
    s.configure("Warn.TLabel", background=CARD, foreground=WARN, font=FONTS["small"])

    s.configure("TButton", background=RAISED, bordercolor=BORDER, lightcolor=RAISED, darkcolor=RAISED,
                padding=(10, 4), relief="flat")
    s.map("TButton",
          background=[("disabled", CARD), ("pressed", ACCENT), ("active", HOVER)],
          lightcolor=[("pressed", ACCENT), ("active", HOVER)],
          darkcolor=[("pressed", ACCENT), ("active", HOVER)],
          foreground=[("disabled", MUTED)])
    s.configure("Chip.TButton", padding=(8, 3), anchor="w")

    s.configure("TCheckbutton", background=CARD, indicatorbackground=RAISED, indicatorforeground=FG,
                upperbordercolor=BORDER, lowerbordercolor=BORDER)
    s.map("TCheckbutton", background=[("active", CARD)],
          indicatorbackground=[("selected", ACCENT), ("active", HOVER)])

    s.configure("TCombobox", fieldbackground=RAISED, background=RAISED, foreground=FG, arrowcolor=FG,
                bordercolor=BORDER, lightcolor=RAISED, darkcolor=RAISED, padding=(6, 3))
    s.map("TCombobox", fieldbackground=[("readonly", RAISED)], foreground=[("readonly", FG)],
          selectbackground=[("readonly", RAISED)], selectforeground=[("readonly", FG)],
          background=[("active", HOVER)])
    root.option_add("*TCombobox*Listbox.background", RAISED)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", base)

    s.configure("TEntry", fieldbackground=RAISED, foreground=FG, bordercolor=BORDER,
                lightcolor=RAISED, darkcolor=RAISED, padding=(6, 3))
    s.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])

    s.configure("TScale", background=THUMB, troughcolor=RAISED, bordercolor=BORDER,
                lightcolor=THUMB, darkcolor=THUMB, sliderlength=16)
    s.map("TScale", background=[("disabled", RAISED)], lightcolor=[("disabled", RAISED)],
          darkcolor=[("disabled", RAISED)])

    s.configure("TSeparator", background=BORDER)


def listbox_options() -> dict:
    return dict(bg=RAISED, fg=FG, selectbackground=ACCENT, selectforeground="#ffffff",
                highlightthickness=0, borderwidth=0, relief="flat", font=FONTS["base"],
                activestyle="none")
