"""The G513 RGB app.

The window only edits the saved config. The engine (started here while the window is open, or
the background service) is what writes to the keyboard, so the two never fight over it.
"""
from __future__ import annotations

import subprocess
import sys
import time

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ModuleNotFoundError:  # pragma: no cover
    sys.exit("tkinter is missing. Install it with your package manager, e.g.\n"
             "  Fedora: sudo dnf install python3-tkinter\n"
             "  Debian/Ubuntu: sudo apt install python3-tk\n"
             "  Arch: sudo pacman -S tk")

from . import __version__, config, system, theme
from .effects import FX_DEFAULTS, FX_TYPES, HW_EFFECTS, is_animated, render, render_hardware
from .engine import engine_running, read_status
from .layout import KEY_LABELS, SECTIONS
from .presets import PRESETS, build_preset
from .protocol import ALL_KEYS, parse_color, to_hex
from .widgets import ColorWheel, GradientBar, KeyboardMap, Slider, Swatch, hex_hsv, hsv_hex

SAVE_DELAY_MS = 40    # coalesce config writes while dragging
POLL_MS = 1000        # engine status / external config reload check
PREVIEW_MS = 45       # smooth map animation preview (~22 fps)
HW_DEFAULT = {"color": config.DEFAULT_COLOR, "period": 5000}

# 16 curated hardware-friendly colors (2 rows of 8)
COLOR_PRESETS = [
    "#ffffff", "#ffd9b3", "#ff0000", "#ff2a6d", "#ff6a00", "#ffb800", "#ffe600", "#76ff03",
    "#00ff55", "#00ffaa", "#00e1ff", "#0088ff", "#0040ff", "#6366f1", "#a000ff", "#ff00cc",
]


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class Card(tk.Frame):
    """Elevated surface card with a crisp 1px dark hairline border."""

    def __init__(self, master, title: str | None = None, pad: int = 14, **kw):
        super().__init__(
            master,
            bg=theme.CARD,
            highlightbackground=theme.CARD_BORDER,
            highlightthickness=1,
            bd=0,
            **kw,
        )
        self.body = ttk.Frame(self, style="Card.TFrame", padding=pad)
        self.body.pack(fill="both", expand=True)
        if title:
            ttk.Label(self.body, text=title, style="CardHeading.TLabel").pack(anchor="w", pady=(0, 8))


class NameDialog(tk.Toplevel):
    """Compact dark-themed modal prompt for naming a lighting profile."""

    def __init__(self, master: tk.Tk, title: str, prompt: str, initial: str = ""):
        super().__init__(master)
        self.result: str | None = None
        self.title(title)
        self.configure(bg=theme.BG)
        self.resizable(False, False)
        self.transient(master)

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=prompt).pack(anchor="w")
        self.var = tk.StringVar(value=initial)
        entry = ttk.Entry(frame, textvariable=self.var, width=28)
        entry.pack(fill="x", pady=(8, 12))
        entry.select_range(0, "end")
        entry.focus_set()

        btns = ttk.Frame(frame)
        btns.pack(fill="x")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btns, text="Save", style="Accent.TButton", command=self._ok).pack(side="right")

        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self.wait_window(self)

    def _ok(self) -> None:
        val = self.var.get().strip()
        if val:
            self.result = val
            self.destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__(className="g513-rgb")
        self.title("G513 RGB")
        self.resizable(False, False)
        theme.apply(self)
        try:
            self._icon_img = theme.make_app_icon(self)
            self.iconphoto(True, self._icon_img)
        except tk.TclError:
            pass

        self.cfg = config.load()
        self.colors = self.cfg["keys"]
        self.history = config.History(config.snapshot(self.cfg))
        self.hsv = [0.0, 1.0, 1.0]
        self.target: tuple = ("keys",)  # ("keys",) | ("fx", i) | ("hw",)
        self.save_pending = False
        self.child: subprocess.Popen | None = None
        self.offered_rule = False
        self._last_saved_mtime: int | None = None
        self._static_frame_dirty = True
        self._hovered_key: str | None = None
        self._section_buttons: list[tuple[ttk.Button, set[str]]] = []

        outer = ttk.Frame(self, padding=(16, 14, 16, 16))
        outer.pack(fill="both", expand=True)
        self._build_header(outer)
        self._build_map(outer)
        row = ttk.Frame(outer)
        row.pack(fill="both", expand=True, pady=(12, 0))
        self._build_select(row).pack(side="left", fill="y")
        self._build_color(row).pack(side="left", fill="y", padx=12)
        self._build_effects(row).pack(side="left", fill="both", expand=True)

        self.bind("<Control-a>", self._select_all)
        self.bind("<Control-A>", self._select_all)
        self.bind("<Control-z>", self._on_undo)
        self.bind("<Control-Z>", self._on_undo_or_redo)
        self.bind("<Control-y>", self._on_redo)
        self.bind("<Control-Y>", self._on_redo)
        self.bind("<Escape>", self._on_escape)
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.kb.select([k for _, label, keys in SECTIONS if label == "Letters" for k in keys])
        self._sync_all_ui()
        self.save()  # writes migrated/normalized config before the engine reads it
        self.poll()
        self.preview()

    # --- layout ------------------------------------------------------------------
    def _build_header(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 12))

        # Brand mark
        left = ttk.Frame(bar)
        left.pack(side="left")
        badge = tk.Canvas(left, width=10, height=22, bg=theme.BG, highlightthickness=0)
        badge.pack(side="left", padx=(0, 8))
        badge.create_rectangle(2, 2, 7, 9, fill="#00e1ff", outline="")
        badge.create_rectangle(2, 9, 7, 15, fill="#7c3aed", outline="")
        badge.create_rectangle(2, 15, 7, 21, fill="#ff0088", outline="")
        ttk.Label(left, text="G513 RGB", style="Title.TLabel").pack(side="left")
        ttk.Label(left, text=f"v{__version__}", style="Muted.TLabel").pack(side="left", padx=(6, 0), pady=(5, 0))

        # Presets + Profiles + Undo/Redo toolbar
        tools = ttk.Frame(bar)
        tools.pack(side="left", padx=(22, 0))

        self.preset_btn = ttk.Button(tools, text="Presets ▾", style="Compact.TButton", command=self._open_presets_menu)
        self.preset_btn.pack(side="left", padx=(0, 8))
        self.preset_menu = tk.Menu(
            self, tearoff=False, bg=theme.RAISED, fg=theme.FG,
            activebackground=theme.ACCENT, activeforeground="#ffffff",
            bd=1, relief="solid", font=theme.FONTS["small"],
        )
        for pid, label, desc, _, _ in PRESETS:
            self.preset_menu.add_command(
                label=f"{label}  —  {desc}",
                command=lambda p=pid, n=label: self.apply_preset(p, n),
            )

        ttk.Label(tools, text="Profile", style="Muted.TLabel").pack(side="left", padx=(4, 5))
        self.profile_combo = ttk.Combobox(tools, state="readonly", width=15)
        self.profile_combo.pack(side="left")
        self.profile_combo.bind("<<ComboboxSelected>>", lambda e: self.on_profile_select())
        ttk.Button(tools, text="Save", style="Compact.TButton", command=self.save_profile_prompt).pack(
            side="left", padx=(5, 2))
        self.profile_del_btn = ttk.Button(tools, text="×", style="Danger.TButton", width=2,
                                          command=self.delete_current_profile)
        self.profile_del_btn.pack(side="left", padx=(0, 10))

        self.undo_btn = ttk.Button(tools, text="↶", style="Compact.TButton", width=3, command=self.undo)
        self.undo_btn.pack(side="left", padx=(0, 3))
        self.redo_btn = ttk.Button(tools, text="↷", style="Compact.TButton", width=3, command=self.redo)
        self.redo_btn.pack(side="left")

        # Right: connection pill + global brightness
        pill = tk.Frame(bar, bg=theme.CARD, highlightbackground=theme.CARD_BORDER, highlightthickness=1)
        pill.pack(side="right")
        pill_in = ttk.Frame(pill, style="Card.TFrame", padding=(9, 4))
        pill_in.pack()
        self.status_dot = tk.Canvas(pill_in, width=10, height=10, bg=theme.CARD, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 6))
        self.dot = self.status_dot.create_oval(1, 1, 9, 9, fill=theme.MUTED, outline="")
        self.status_lbl = ttk.Label(pill_in, text="Starting…", style="CardMuted.TLabel")
        self.status_lbl.pack(side="left")

        bright_box = ttk.Frame(bar)
        bright_box.pack(side="right", padx=(0, 14))
        ttk.Label(bright_box, text="☀", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        self.master_bright = Slider(
            bright_box, 0, 100, self.on_master_brightness,
            on_release=self._commit_drag_change, width=88, height=22, bg=theme.BG,
        )
        self.master_bright.pack(side="left")
        self.master_bright_lbl = ttk.Label(bright_box, text="100%", style="Muted.TLabel", width=5, anchor="e")
        self.master_bright_lbl.pack(side="left", padx=(3, 0))

    def _build_map(self, parent):
        card = Card(parent, pad=12)
        card.pack(fill="x")
        self.kb = KeyboardMap(
            card.body, self.colors, self.on_select,
            on_hover=self.on_key_hover, on_pick_color=self.pick_color_from_key,
        )
        self.kb.pack()

        footer = ttk.Frame(card.body, style="Card.TFrame")
        footer.pack(fill="x", pady=(8, 0))
        self.map_hint_lbl = ttk.Label(footer, style="CardMuted.TLabel", text=self._default_hint())
        self.map_hint_lbl.pack(side="left")
        self.sel_badge_lbl = ttk.Label(footer, style="Accent.TLabel", text="")
        self.sel_badge_lbl.pack(side="right")

    def _build_select(self, parent):
        card = Card(parent, "Select")
        grid = ttk.Frame(card.body, style="Card.TFrame")
        grid.pack(anchor="w")
        entries = [("All keys", ALL_KEYS), *[(label, keys) for _, label, keys in SECTIONS]]
        for i, (label, keys) in enumerate(entries):
            b = ttk.Button(grid, text=label, style="Chip.TButton", width=21,
                           command=lambda k=keys: self._on_section_click(k))
            b.bind("<Shift-Button-1>", lambda e, k=keys: self._on_section_mod(k, add=True))
            b.bind("<Control-Button-1>", lambda e, k=keys: self._on_section_mod(k, toggle=True))
            b.grid(row=i // 2, column=i % 2, sticky="we", padx=(0, 6) if i % 2 == 0 else 0, pady=3)
            self._section_buttons.append((b, set(keys)))

        util = ttk.Frame(card.body, style="Card.TFrame")
        util.pack(fill="x", pady=(10, 0))
        ttk.Button(util, text="WASD", style="Compact.TButton",
                   command=lambda: self.kb.select(["w", "a", "s", "d"])).pack(side="left", padx=(0, 5))
        ttk.Button(util, text="Invert", style="Compact.TButton", command=self.invert_selection).pack(
            side="left", padx=(0, 5))
        ttk.Button(util, text="Clear", style="Compact.TButton",
                   command=lambda: self.kb.select([])).pack(side="left")

        ttk.Label(card.body, text="Shift-click adds · Ctrl-click toggles", style="CardMuted.TLabel").pack(
            anchor="w", pady=(8, 0))
        return card

    def _build_color(self, parent):
        card = Card(parent)
        top = ttk.Frame(card.body, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 8))
        self.target_lbl = ttk.Label(top, style="CardHeading.TLabel")
        self.target_lbl.pack(side="left")
        self.back_keys_btn = ttk.Button(top, text="← Keys", style="Compact.TButton",
                                        command=lambda: self.edit_target(("keys",)))

        pick = ttk.Frame(card.body, style="Card.TFrame")
        pick.pack()
        self.wheel = ColorWheel(pick, 190, self.on_wheel, on_release=self._commit_drag_change)
        self.wheel.pack(side="left")
        side = ttk.Frame(pick, style="Card.TFrame")
        side.pack(side="left", fill="y", padx=(12, 0))
        self.bright_bar = GradientBar(side, 170, self.on_brightness, on_release=self._commit_drag_change)
        self.bright_bar.pack()
        self.bright_lbl = ttk.Label(side, style="CardMuted.TLabel", width=5, anchor="center")
        self.bright_lbl.pack(pady=(2, 0))

        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x", pady=(10, 0))
        self.preview_swatch = Swatch(row, width=40, height=28)
        self.preview_swatch.pack(side="left")
        self.hex_var = tk.StringVar()
        self.hex_entry = ttk.Entry(row, textvariable=self.hex_var, width=9, font=theme.FONTS["mono"])
        self.hex_entry.pack(side="left", padx=8)
        self.hex_entry.bind("<Return>", lambda e: self.apply_hex())
        self.hex_entry.bind("<FocusOut>", lambda e: self.apply_hex())
        ttk.Button(row, text="Off", style="Compact.TButton", command=lambda: self.set_color("#000000"),
                   width=4).pack(side="right")

        swatches_box = ttk.Frame(card.body, style="Card.TFrame")
        swatches_box.pack(fill="x", pady=(10, 0))
        for i, c in enumerate(COLOR_PRESETS):
            s = Swatch(swatches_box, command=lambda c=c: self.set_color(c), width=25, height=23)
            s.set(c)
            s.grid(row=i // 8, column=i % 8, padx=(0, 3) if i % 8 < 7 else 0, pady=(0, 3) if i < 8 else 0)
        return card

    def _build_effects(self, parent):
        card = Card(parent, "Per-key effects")
        adds = ttk.Frame(card.body, style="Card.TFrame")
        adds.pack(fill="x", pady=(0, 6))
        for t, label in FX_TYPES.items():
            ttk.Button(adds, text=f"+ {label}", style="Compact.TButton",
                       command=lambda t=t: self.add_effect(t)).pack(side="left", padx=(0, 4))

        self.fx_list = tk.Listbox(card.body, height=4, exportselection=False, **theme.listbox_options())
        self.fx_list.pack(fill="x")
        self.fx_list.bind("<<ListboxSelect>>", lambda e: self.on_fx_select())
        self.fx_list.bind("<Double-Button-1>", lambda e: self.toggle_effect_enabled())
        self.fx_list.bind("<Delete>", lambda e: self.remove_effect())

        ctrl = ttk.Frame(card.body, style="Card.TFrame")
        ctrl.pack(fill="x", pady=(6, 4))
        self.fx_toggle_btn = ttk.Button(ctrl, text="Mute", style="Compact.TButton",
                                        command=self.toggle_effect_enabled)
        self.fx_toggle_btn.pack(side="left", padx=(0, 4))
        self.fx_up_btn = ttk.Button(ctrl, text="▲", style="Compact.TButton", width=2,
                                    command=lambda: self.move_effect(-1))
        self.fx_up_btn.pack(side="left", padx=(0, 2))
        self.fx_down_btn = ttk.Button(ctrl, text="▼", style="Compact.TButton", width=2,
                                      command=lambda: self.move_effect(1))
        self.fx_down_btn.pack(side="left", padx=(0, 6))
        self.fx_assign_btn = ttk.Button(ctrl, text="Set keys", style="Compact.TButton",
                                        command=self.assign_effect_keys)
        self.fx_assign_btn.pack(side="left")
        self.fx_remove = ttk.Button(ctrl, text="Remove", style="Danger.TButton", command=self.remove_effect)
        self.fx_remove.pack(side="right")

        grid = ttk.Frame(card.body, style="Card.TFrame")
        grid.pack(fill="x", pady=(2, 0))
        grid.columnconfigure(1, weight=1)
        self.fx_speed, self.fx_speed_lbl = self._slider(
            grid, 0, "Speed", 5000, 100,
            lambda v: self.set_fx_param("period", round(float(v) / 50) * 50),
            on_release=self._commit_drag_change,
        )
        self.fx_spread, self.fx_spread_lbl = self._slider(
            grid, 1, "Spread", 0, 4,
            lambda v: self.set_fx_param("spread", round(float(v) * 4) / 4),
            on_release=self._commit_drag_change,
        )
        ttk.Label(grid, text="2nd color", style="Card.TLabel", width=9).grid(row=2, column=0, sticky="w", pady=3)
        r = ttk.Frame(grid, style="Card.TFrame")
        r.grid(row=2, column=1, columnspan=2, sticky="we", pady=2)
        self.fx_color = Swatch(r, command=lambda: self.edit_target(("fx", self.fx_index())), width=28, height=24)
        self.fx_color.pack(side="left")
        self.fx_color_hint = ttk.Label(r, text="Click swatch to edit", style="CardMuted.TLabel")
        self.fx_color_hint.pack(side="left", padx=(8, 0))

        ttk.Separator(card.body).pack(fill="x", pady=10)
        ttk.Label(card.body, text="Built-in keyboard effect", style="CardHeading.TLabel").pack(anchor="w")
        hw = ttk.Frame(card.body, style="Card.TFrame")
        hw.pack(fill="x", pady=(6, 0))
        self.hw_names = ["none", *HW_EFFECTS]
        self.hw_combo = ttk.Combobox(hw, state="readonly", width=21,
                                     values=["None (per-key colors)", *HW_EFFECTS.values()])
        self.hw_combo.pack(side="left")
        self.hw_combo.bind("<<ComboboxSelected>>", lambda e: self.set_hw_effect())
        self.hw_color = Swatch(hw, command=lambda: self.edit_target(("hw",)), width=28, height=24)
        self.hw_color.pack(side="left", padx=8)
        grid2 = ttk.Frame(card.body, style="Card.TFrame")
        grid2.pack(fill="x", pady=(4, 0))
        grid2.columnconfigure(1, weight=1)
        self.hw_speed, self.hw_speed_lbl = self._slider(
            grid2, 0, "Speed", 20000, 1000,
            lambda v: self.set_hw_param("period", round(float(v) / 250) * 250),
            on_release=self._commit_drag_change,
        )
        self.hw_note = ttk.Label(card.body, style="Warn.TLabel", wraplength=330)
        self.hw_note.pack(anchor="w")

        ttk.Separator(card.body).pack(fill="x", pady=10)
        self.bg_var = tk.BooleanVar(value=system.service_enabled())
        ttk.Checkbutton(card.body, text="Keep running in background (starts at login)",
                        variable=self.bg_var, command=self.toggle_service).pack(anchor="w")
        return card

    def _slider(self, grid, row, label, frm, to, command, on_release=None):
        ttk.Label(grid, text=label, style="Card.TLabel", width=9).grid(row=row, column=0, sticky="w", pady=3)
        scale = Slider(grid, from_=frm, to=to, command=command, on_release=on_release, bg=theme.CARD)
        scale.grid(row=row, column=1, sticky="we", padx=(0, 8), pady=2)
        value = ttk.Label(grid, style="CardMuted.TLabel", width=6, anchor="e")
        value.grid(row=row, column=2, sticky="e")
        return scale, value

    def _focused(self):
        try:
            return self.focus_get()
        except KeyError:
            return None

    @staticmethod
    def _enable(widget, on: bool) -> None:
        if isinstance(widget, Slider):
            widget.set_enabled(on)
        else:
            widget.state(["!disabled"] if on else ["disabled"])

    @staticmethod
    def _default_hint() -> str:
        return "Click key · Shift/Ctrl toggle · Drag box-select · Right-click pick color · Ctrl+Z undo"

    # --- undo / redo & full UI sync ----------------------------------------------
    def _record_history(self) -> None:
        self.history.push(config.snapshot(self.cfg))
        self._refresh_history_buttons()

    def _commit_drag_change(self) -> None:
        self._record_history()
        self.save()

    def _refresh_history_buttons(self) -> None:
        self._enable(self.undo_btn, self.history.can_undo)
        self._enable(self.redo_btn, self.history.can_redo)

    def _apply_history_snapshot(self, snap: dict) -> None:
        config.apply_snapshot(self.cfg, snap)
        self.target = ("keys",)
        self._static_frame_dirty = True
        self._sync_all_ui()
        self.save()

    def undo(self) -> None:
        snap = self.history.undo()
        if snap is not None:
            self._apply_history_snapshot(snap)

    def redo(self) -> None:
        snap = self.history.redo()
        if snap is not None:
            self._apply_history_snapshot(snap)

    def _on_undo(self, _event):
        if isinstance(self._focused(), (ttk.Entry, tk.Entry)):
            return None
        self.undo()
        return "break"

    def _on_undo_or_redo(self, event):
        if isinstance(self._focused(), (ttk.Entry, tk.Entry)):
            return None
        if event.state & 0x1:  # Shift+Ctrl+Z
            self.redo()
        else:
            self.undo()
        return "break"

    def _on_redo(self, _event):
        if isinstance(self._focused(), (ttk.Entry, tk.Entry)):
            return None
        self.redo()
        return "break"

    def _on_escape(self, _event):
        if self._focused() is self.hex_entry:
            self.hex_var.set(self.target_color() or "")
            self.focus_set()
            return "break"
        self.kb.select([])
        return "break"

    def _sync_all_ui(self) -> None:
        self._refresh_profiles()
        self._refresh_master_brightness()
        self._refresh_fx_badges()
        self.kb.refresh(force=True)
        self.refresh_effects()
        self.load_picker()
        self._refresh_section_chips()
        self._refresh_history_buttons()

    # --- presets & profiles ------------------------------------------------------
    def _open_presets_menu(self) -> None:
        x = self.preset_btn.winfo_rootx()
        y = self.preset_btn.winfo_rooty() + self.preset_btn.winfo_height() + 2
        self.preset_menu.tk_popup(x, y)

    def apply_preset(self, preset_id: str, label: str) -> None:
        config.apply_snapshot(self.cfg, build_preset(preset_id))
        self.cfg["active_profile"] = None
        self.target = ("keys",)
        self._static_frame_dirty = True
        self._record_history()
        self._sync_all_ui()
        self.save()
        self.flash_status(f"Applied preset: {label}", theme.OK)

    def _refresh_profiles(self) -> None:
        names = sorted((self.cfg.get("profiles") or {}).keys())
        values = ["(Custom)", *names]
        self.profile_combo.configure(values=values)
        active = self.cfg.get("active_profile")
        if active and active in names:
            self.profile_combo.current(values.index(active))
            self._enable(self.profile_del_btn, True)
        else:
            self.profile_combo.current(0)
            self._enable(self.profile_del_btn, False)

    def on_profile_select(self) -> None:
        idx = self.profile_combo.current()
        if idx <= 0:
            self.cfg["active_profile"] = None
            self._refresh_profiles()
            self.save()
            return
        name = self.profile_combo.get()
        if config.load_profile(self.cfg, name):
            self.target = ("keys",)
            self._static_frame_dirty = True
            self._record_history()
            self._sync_all_ui()
            self.save()
            self.flash_status(f"Loaded profile: {name}", theme.OK)

    def save_profile_prompt(self) -> None:
        initial = self.cfg.get("active_profile") or ""
        dlg = NameDialog(self, "Save profile", "Profile name:", initial=initial)
        if not dlg.result:
            return
        name = config.save_profile(self.cfg, dlg.result)
        self._refresh_profiles()
        self.save()
        self.flash_status(f"Saved profile: {name}", theme.OK)

    def delete_current_profile(self) -> None:
        name = self.cfg.get("active_profile")
        if not name:
            return
        if not messagebox.askyesno("Delete profile", f"Delete saved profile '{name}'?", parent=self):
            return
        config.delete_profile(self.cfg, name)
        self._refresh_profiles()
        self.save()
        self.flash_status(f"Deleted profile: {name}", theme.WARN)

    # --- global brightness -------------------------------------------------------
    def _refresh_master_brightness(self) -> None:
        b = self.cfg.get("brightness", 100)
        self.master_bright.set(b)
        self.master_bright_lbl.configure(text=f"{b}%")

    def on_master_brightness(self, value: float) -> None:
        pct = round(value)
        if pct == self.cfg.get("brightness", 100):
            return
        self.cfg["brightness"] = pct
        self.master_bright_lbl.configure(text=f"{pct}%")
        self._static_frame_dirty = True
        self.schedule_save()

    # --- key hover & eyedropper --------------------------------------------------
    def on_key_hover(self, key: str | None) -> None:
        self._hovered_key = key
        if not key:
            self.map_hint_lbl.configure(text=self._default_hint())
            return
        label = KEY_LABELS.get(key, key)
        col = self.colors.get(key, "#000000")
        fx_names = [FX_TYPES[e["type"]] for e in self.cfg["effects"]
                    if e.get("enabled", True) and key in e["keys"]]
        parts = [label, col.upper()]
        if fx_names:
            parts.append(", ".join(fx_names))
        self.map_hint_lbl.configure(text="  ·  ".join(parts))

    def pick_color_from_key(self, key: str) -> None:
        color = self.colors.get(key)
        if not color:
            return
        if self.target == ("keys",) and not self.kb.selected:
            self.kb.select([key])
            return
        self.set_color(color)
        self.flash_status(f"Picked {color.upper()} from {KEY_LABELS.get(key, key)}", theme.OK)

    # --- color picker ------------------------------------------------------------
    def target_color(self) -> str | None:
        kind = self.target[0]
        if kind == "fx":
            i = self.target[1]
            if i is not None and 0 <= i < len(self.cfg["effects"]) and "color" in self.cfg["effects"][i]:
                return self.cfg["effects"][i]["color"]
            return None
        if kind == "hw":
            hw = self.cfg["hardware"]
            return hw["color"] if hw else None
        counts: dict[str, int] = {}
        for k in self.kb.selected:
            counts[self.colors[k]] = counts.get(self.colors[k], 0) + 1
        return max(counts, key=counts.get) if counts else None

    def edit_target(self, target) -> None:
        if target[0] == "fx" and (target[1] is None or "color" not in self.cfg["effects"][target[1]]):
            return
        if target[0] == "hw" and (self.cfg["hardware"] or {}).get("effect") != "breathing":
            return
        self.target = target
        self.load_picker()

    def load_picker(self) -> None:
        kind = self.target[0]
        if kind == "fx":
            e = self.cfg["effects"][self.target[1]]
            title = f"{FX_TYPES[e['type']]} #{self.target[1] + 1} · 2nd color"
            self.back_keys_btn.pack(side="right")
        elif kind == "hw":
            title = "Breathing color"
            self.back_keys_btn.pack(side="right")
        else:
            n = len(self.kb.selected)
            title = plural(n, "key") + " selected" if n else "No keys selected"
            self.back_keys_btn.pack_forget()
        self.target_lbl.configure(text=title)
        self.fx_color.set_active(kind == "fx")
        self.hw_color.set_active(kind == "hw")

        color = self.target_color()
        if color is None:
            self.preview_swatch.set(None)
            self.hex_var.set("")
            return
        h, s, v = hex_hsv(color)
        if v == 0:
            h, s = self.hsv[0], self.hsv[1]
        self.hsv = [h, s, v]
        self.wheel.set(h, s, dot_color=color)
        self.bright_bar.set_hue_color(hsv_hex(h, s, 1.0))
        self.bright_bar.set(round(v * 100))
        self.bright_lbl.configure(text=f"{round(v * 100)}%")
        self.show(color)

    def show(self, color: str) -> None:
        self.preview_swatch.set(color)
        if self._focused() is not self.hex_entry:
            self.hex_var.set(color)

    def on_wheel(self, h: float, s: float) -> None:
        self.hsv[0], self.hsv[1] = h, s
        color = hsv_hex(*self.hsv)
        self.wheel.set(h, s, dot_color=color)
        self.bright_bar.set_hue_color(hsv_hex(h, s, 1.0))
        self.update_color(color)

    def on_brightness(self, pct: int) -> None:
        if pct == round(self.hsv[2] * 100):
            return
        self.hsv[2] = pct / 100.0
        self.bright_lbl.configure(text=f"{pct}%")
        color = hsv_hex(*self.hsv)
        self.wheel.set(self.hsv[0], self.hsv[1], dot_color=color)
        self.update_color(color)

    def set_color(self, color: str) -> None:
        """Set an exact color (presets, hex entry, Off, eyedropper)."""
        if self.target == ("keys",) and not self.kb.selected:
            self.flash_status("Select some keys first", theme.WARN)
            return
        h, s, v = hex_hsv(color)
        if v == 0:
            h, s = self.hsv[0], self.hsv[1]
        self.hsv = [h, s, v]
        self.wheel.set(h, s, dot_color=color)
        self.bright_bar.set_hue_color(hsv_hex(h, s, 1.0))
        self.bright_bar.set(round(v * 100))
        self.bright_lbl.configure(text=f"{round(v * 100)}%")
        self.update_color(color)
        self._record_history()
        self.save()

    def apply_hex(self) -> None:
        try:
            color = to_hex(parse_color(self.hex_var.get()))
        except ValueError:
            current = self.target_color()
            self.hex_var.set(current or "")
            return
        if color != self.target_color():
            self.set_color(color)

    def update_color(self, color: str) -> None:
        kind = self.target[0]
        if kind == "fx":
            self.cfg["effects"][self.target[1]]["color"] = color
            self.refresh_effects()
        elif kind == "hw":
            self.cfg["hardware"]["color"] = color
            self.refresh_hw()
        else:
            changed = [k for k in self.kb.selected if self.colors[k] != color]
            if not changed:
                return
            for k in changed:
                self.colors[k] = color
            self._static_frame_dirty = True
            self.kb.refresh(changed)
        self.show(color)
        self.schedule_save()

    # --- selection ---------------------------------------------------------------
    def _on_section_click(self, keys: list[str]) -> None:
        self.kb.select(keys)

    def _on_section_mod(self, keys: list[str], add: bool = False, toggle: bool = False):
        if toggle:
            ks = set(keys)
            if ks <= self.kb.selected:
                self.kb.select(self.kb.selected - ks)
            else:
                self.kb.select(self.kb.selected | ks)
        else:
            self.kb.select(keys, add=add)
        return "break"

    def invert_selection(self) -> None:
        self.kb.select(set(ALL_KEYS) - self.kb.selected)

    def _refresh_section_chips(self) -> None:
        sel = self.kb.selected
        for btn, keys in self._section_buttons:
            btn.configure(style="ActiveChip.TButton" if keys and keys <= sel else "Chip.TButton")
        n = len(sel)
        self.sel_badge_lbl.configure(text=plural(n, "key") + " selected" if n else "No selection")

    def on_select(self, keys) -> None:
        self.target = ("keys",)
        self._refresh_section_chips()
        self.load_picker()

    def _select_all(self, _event):
        if isinstance(self._focused(), (ttk.Entry, tk.Entry)):
            return None
        self.kb.select(ALL_KEYS)
        return "break"

    # --- per-key effects -----------------------------------------------------------
    def fx_index(self) -> int | None:
        sel = self.fx_list.curselection()
        return sel[0] if sel else None

    def _refresh_fx_badges(self) -> None:
        active = {k for e in self.cfg["effects"] if e.get("enabled", True) for k in e["keys"]}
        self.kb.set_fx_keys(active)

    def add_effect(self, kind: str) -> None:
        keys = sorted(self.kb.selected)
        if not keys:
            self.flash_status("Select some keys first", theme.WARN)
            return
        self.cfg["effects"].append({"type": kind, "keys": keys, "enabled": True, **FX_DEFAULTS[kind]})
        self._refresh_fx_badges()
        self.refresh_effects(select=len(self.cfg["effects"]) - 1)
        self._record_history()
        self.save()

    def remove_effect(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        del self.cfg["effects"][i]
        if self.target[0] == "fx":
            self.target = ("keys",)
            self.load_picker()
        self._refresh_fx_badges()
        self._static_frame_dirty = True
        self.refresh_effects(select=min(i, len(self.cfg["effects"]) - 1) if self.cfg["effects"] else None)
        self._record_history()
        self.save()

    def toggle_effect_enabled(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        fx = self.cfg["effects"][i]
        fx["enabled"] = not fx.get("enabled", True)
        self._refresh_fx_badges()
        self._static_frame_dirty = True
        self.refresh_effects(select=i)
        self._record_history()
        self.save()

    def move_effect(self, delta: int) -> None:
        i = self.fx_index()
        if i is None:
            return
        j = i + delta
        effects = self.cfg["effects"]
        if not (0 <= j < len(effects)):
            return
        effects[i], effects[j] = effects[j], effects[i]
        if self.target == ("fx", i):
            self.target = ("fx", j)
            self.load_picker()
        elif self.target == ("fx", j):
            self.target = ("fx", i)
            self.load_picker()
        self.refresh_effects(select=j)
        self._record_history()
        self.save()

    def assign_effect_keys(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        keys = sorted(self.kb.selected)
        if not keys:
            self.flash_status("Select some keys first", theme.WARN)
            return
        self.cfg["effects"][i]["keys"] = keys
        self._refresh_fx_badges()
        self.refresh_effects(select=i)
        self._record_history()
        self.save()
        self.flash_status(f"Assigned {plural(len(keys), 'key')} to layer #{i + 1}", theme.OK)

    def on_fx_select(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        self.kb.select(self.cfg["effects"][i]["keys"])
        self.refresh_effects(select=i)

    def set_fx_param(self, name: str, value) -> None:
        i = self.fx_index()
        if i is None or name not in self.cfg["effects"][i] or self.cfg["effects"][i][name] == value:
            return
        self.cfg["effects"][i][name] = value
        self.refresh_effects()
        self.schedule_save()

    def refresh_effects(self, select: int | None = -1) -> None:
        if select == -1:
            select = self.fx_index()
        self.fx_list.delete(0, "end")
        for idx, e in enumerate(self.cfg["effects"]):
            on = e.get("enabled", True)
            dot = "●" if on else "○"
            suffix = "" if on else "  [muted]"
            self.fx_list.insert(
                "end",
                f" {dot}  {FX_TYPES[e['type']]}  ·  {plural(len(e['keys']), 'key')}"
                f"  ·  {e['period'] / 1000:.1f} s{suffix}",
            )
            if not on:
                self.fx_list.itemconfigure(idx, fg=theme.DIM)

        e = None
        total = len(self.cfg["effects"])
        if select is not None and 0 <= select < total:
            self.fx_list.selection_set(select)
            self.fx_list.see(select)
            e = self.cfg["effects"][select]

        has_sel = e is not None
        for w in (self.fx_speed, self.fx_remove, self.fx_toggle_btn, self.fx_assign_btn):
            self._enable(w, has_sel)
        self._enable(self.fx_up_btn, has_sel and select > 0)
        self._enable(self.fx_down_btn, has_sel and select < total - 1)
        self._enable(self.fx_spread, bool(e and "spread" in e))
        self.fx_toggle_btn.configure(text=("Mute" if e.get("enabled", True) else "Unmute") if e else "Mute")
        self.fx_speed_lbl.configure(text=f"{e['period'] / 1000:.1f} s" if e else "")
        self.fx_spread_lbl.configure(text=f"{e['spread']:.2f}×" if e and "spread" in e else "")
        if e:
            self.fx_speed.set(e["period"])
            if "spread" in e:
                self.fx_spread.set(e["spread"])
        has_col = bool(e and "color" in e)
        self.fx_color.set(e["color"] if has_col else None)
        self.fx_color.set_active(self.target[0] == "fx" and has_col)
        self.fx_color_hint.configure(text="Click swatch to edit" if has_col else "")
        self.refresh_hw()

    # --- built-in effect -----------------------------------------------------------
    def set_hw_effect(self) -> None:
        name = self.hw_names[self.hw_combo.current()]
        old = self.cfg["hardware"] or HW_DEFAULT
        self.cfg["hardware"] = None if name == "none" else {**old, "effect": name}
        if self.target[0] == "hw" and name != "breathing":
            self.target = ("keys",)
            self.load_picker()
        self._static_frame_dirty = True
        self.refresh_hw()
        self._record_history()
        self.save()

    def set_hw_param(self, name: str, value) -> None:
        hw = self.cfg["hardware"]
        if not hw or hw.get(name) == value:
            return
        hw[name] = value
        self.hw_speed_lbl.configure(text=f"{value / 1000:.1f} s")
        self.schedule_save()

    def refresh_hw(self) -> None:
        hw = self.cfg["hardware"]
        self.hw_combo.current(self.hw_names.index(hw["effect"]) if hw else 0)
        self._enable(self.hw_speed, bool(hw))
        if hw:
            self.hw_speed.set(hw["period"])
        self.hw_speed_lbl.configure(text=f"{hw['period'] / 1000:.1f} s" if hw else "")
        has_col = bool(hw and hw["effect"] == "breathing")
        self.hw_color.set(hw["color"] if has_col else None)
        self.hw_color.set_active(self.target[0] == "hw" and has_col)
        self.hw_note.configure(
            text="Live preview shown above · Set to None to edit per-key colors." if hw else ""
        )
        self.kb.set_banner(
            f"Live preview  ·  {HW_EFFECTS[hw['effect']]} running on keyboard" if hw else None
        )

    # --- persistence / engine --------------------------------------------------------
    def schedule_save(self) -> None:
        if not self.save_pending:
            self.save_pending = True
            self.after(SAVE_DELAY_MS, self.save)

    def save(self) -> None:
        self.save_pending = False
        config.save(self.cfg)
        try:
            self._last_saved_mtime = config.CONFIG.stat().st_mtime_ns
        except OSError:
            pass

    def _check_external_config(self) -> None:
        if self.save_pending:
            return
        try:
            mtime = config.CONFIG.stat().st_mtime_ns
        except OSError:
            return
        if self._last_saved_mtime is not None and mtime != self._last_saved_mtime:
            self._last_saved_mtime = mtime
            loaded = config.load()
            config.apply_snapshot(self.cfg, config.snapshot(loaded))
            self.cfg["profiles"] = loaded.get("profiles", {})
            self.cfg["active_profile"] = loaded.get("active_profile")
            self._static_frame_dirty = True
            self._record_history()
            self._sync_all_ui()

    def preview(self) -> None:
        """Animate per-key effects, built-in hardware effects, and global brightness on the map."""
        now = time.monotonic()
        hw = self.cfg["hardware"]
        if hw:
            frame = render_hardware(hw, now, self.cfg.get("brightness", 100))
            self.kb.show_frame({k: to_hex(c) for k, c in frame.items()})
        elif is_animated(self.cfg):
            frame = render(self.cfg, now)
            self.kb.show_frame({k: to_hex(c) for k, c in frame.items()})
        elif self.cfg.get("brightness", 100) < 100:
            if self._static_frame_dirty or self.kb.display is None:
                frame = render(self.cfg, now)
                self.kb.show_frame({k: to_hex(c) for k, c in frame.items()})
                self._static_frame_dirty = False
        else:
            if self.kb.display is not None:
                self.kb.show_frame(None)
            self._static_frame_dirty = False
        self.after(PREVIEW_MS, self.preview)

    def toggle_service(self) -> None:
        try:
            system.set_service(self.bg_var.get())
        except RuntimeError as e:
            self.bg_var.set(not self.bg_var.get())
            messagebox.showerror("Background service", str(e), parent=self)
        self.poll(reschedule=False)

    def set_status(self, text: str, color: str) -> None:
        self.status_lbl.configure(text=text)
        self.status_dot.itemconfigure(self.dot, fill=color)

    def flash_status(self, text: str, color: str = theme.WARN) -> None:
        self.set_status(text, color)
        self.after(2500, lambda: self.poll(reschedule=False))

    def poll(self, reschedule: bool = True) -> None:
        """Keep an engine running, show its status, and sync external CLI changes."""
        self._check_external_config()
        if self.child and self.child.poll() is not None:
            self.child = None
        if not self.child and not engine_running():
            self.child = subprocess.Popen(
                [sys.executable, "-m", "g513rgb", "engine"],
                env=system.engine_env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        st = read_status()
        if st and st["ok"]:
            mine = self.child is not None and st.get("pid") == self.child.pid
            if mine and is_animated(self.cfg) and not self.bg_var.get():
                self.set_status("Connected · stops on close", theme.OK)
            else:
                self.set_status("Connected" + ("" if mine else " · service"), theme.OK)
        elif st:
            self.set_status(st["msg"], theme.ERROR)
            if "No write access" in st["msg"] and not self.offered_rule:
                self.offered_rule = True
                self.after_idle(self.offer_udev_rule)
        if reschedule:
            self.after(POLL_MS, self.poll)

    def offer_udev_rule(self) -> None:
        if not messagebox.askyesno(
                "Keyboard access",
                "Your user doesn't have permission to control the keyboard.\n\n"
                "Install a udev rule that grants it to whoever is logged in at the computer? "
                "You'll be asked for your password once.", parent=self):
            return
        if not system.install_udev_rule():
            messagebox.showinfo("Keyboard access", "Couldn't install automatically. Run this in a terminal:\n\n"
                                + system.udev_manual_command(), parent=self)

    def close(self) -> None:
        if self.save_pending:
            self.save()
        if self.child:
            self.child.terminate()
            try:
                self.child.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.child.kill()
        self.destroy()


def main() -> None:
    App().mainloop()
