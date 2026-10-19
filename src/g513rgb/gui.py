"""The G513 RGB app.

The window only edits the saved config. The engine (started here while the window is open, or
the background service) is what writes to the keyboard, so the two never fight over it.
"""
from __future__ import annotations

import os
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
from .effects import FX_DEFAULTS, FX_TYPES, HW_EFFECTS, is_animated, render
from .engine import engine_running, read_status
from .layout import SECTIONS
from .protocol import ALL_KEYS, parse_color, to_hex
from .widgets import ColorWheel, KeyboardMap, Swatch, hex_hsv, hsv_hex

SAVE_DELAY_MS = 40    # coalesce config writes while dragging
POLL_MS = 1000        # engine status / takeover check
PREVIEW_MS = 50       # map animation preview
PRESETS = ["#ffffff", "#ff0000", "#ff6a00", "#ffd000", "#00ff3c", "#00e1ff", "#0040ff", "#a000ff"]
HW_DEFAULT = {"color": config.DEFAULT_COLOR, "period": 5000}


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class Card(ttk.Frame):
    def __init__(self, master, title: str | None = None, **kw):
        super().__init__(master, style="Card.TFrame", padding=14, **kw)
        if title:
            ttk.Label(self, text=title, style="CardHeading.TLabel").pack(anchor="w", pady=(0, 8))


class App(tk.Tk):
    def __init__(self):
        super().__init__(className="g513-rgb")
        self.title("G513 RGB")
        self.resizable(False, False)
        theme.apply(self)

        self.cfg = config.load()
        self.colors = self.cfg["keys"]
        self.hsv = [0.0, 1.0, 1.0]
        self.target: tuple = ("keys",)  # what the color picker edits: ("keys",) | ("fx", i) | ("hw",)
        self.save_pending = False
        self.child: subprocess.Popen | None = None  # engine started by this window
        self.offered_rule = False

        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)
        self._build_header(outer)
        self._build_map(outer)
        row = ttk.Frame(outer)
        row.pack(fill="both", expand=True, pady=(12, 0))
        self._build_select(row).pack(side="left", fill="y")
        self._build_color(row).pack(side="left", fill="y", padx=12)
        self._build_effects(row).pack(side="left", fill="both", expand=True)

        self.bind("<Control-a>", self._select_all)
        self.bind("<Escape>", lambda e: self.kb.select([]))
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.kb.select([k for _, label, keys in SECTIONS if label == "Letters" for k in keys])
        self.refresh_effects()
        self.save()  # writes migrated/normalized config before the engine reads it
        self.poll()
        self.preview()

    # --- layout ------------------------------------------------------------------
    def _build_header(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 12))
        ttk.Label(bar, text="G513 RGB", style="Title.TLabel").pack(side="left")
        ttk.Label(bar, text=f"v{__version__}", style="Muted.TLabel").pack(side="left", padx=(8, 0), pady=(6, 0))
        self.status_lbl = ttk.Label(bar, text="Starting…", style="Muted.TLabel")
        self.status_lbl.pack(side="right")
        self.status_dot = tk.Canvas(bar, width=10, height=10, bg=theme.BG, highlightthickness=0)
        self.status_dot.pack(side="right", padx=(0, 6))
        self.dot = self.status_dot.create_oval(1, 1, 9, 9, fill=theme.MUTED, outline="")

    def _build_map(self, parent):
        card = Card(parent)
        card.pack(fill="x")
        self.kb = KeyboardMap(card, self.colors, self.on_select)
        self.kb.pack()
        ttk.Label(card, style="CardMuted.TLabel",
                  text="Click a key  ·  Shift/Ctrl-click to add or remove  ·  Drag to box-select  ·  "
                       "Ctrl+A all  ·  Esc clear").pack(anchor="w", pady=(8, 0))

    def _build_select(self, parent):
        card = Card(parent, "Select")
        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(anchor="w")
        entries = [("All keys", ALL_KEYS), *[(label, keys) for _, label, keys in SECTIONS]]
        for i, (label, keys) in enumerate(entries):
            b = ttk.Button(grid, text=label, style="Chip.TButton", width=19)
            b.bind("<Button-1>", lambda e, k=keys: self.kb.select(k))
            b.bind("<Shift-Button-1>", lambda e, k=keys: self.kb.select(k, add=True))
            b.grid(row=i // 2, column=i % 2, sticky="we", padx=(0, 6) if i % 2 == 0 else 0, pady=3)
        ttk.Label(card, text="Shift-click a section to add it", style="CardMuted.TLabel").pack(
            anchor="w", pady=(8, 0))
        return card

    def _build_color(self, parent):
        card = Card(parent)
        self.target_lbl = ttk.Label(card, style="CardHeading.TLabel")
        self.target_lbl.pack(anchor="w", pady=(0, 8))

        pick = ttk.Frame(card, style="Card.TFrame")
        pick.pack()
        self.wheel = ColorWheel(pick, 196, self.on_wheel, on_release=self.save)
        self.wheel.pack(side="left")
        side = ttk.Frame(pick, style="Card.TFrame")
        side.pack(side="left", fill="y", padx=(14, 0))
        ttk.Label(side, text="☀", style="Card.TLabel").pack()
        self.bright = ttk.Scale(side, from_=100, to=0, orient="vertical", length=150, command=self.on_brightness)
        self.bright.pack(pady=4)
        self.bright.bind("<ButtonRelease-1>", lambda e: self.save())
        self.bright_lbl = ttk.Label(side, style="CardMuted.TLabel", width=5, anchor="center")
        self.bright_lbl.pack()

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(12, 0))
        self.preview_swatch = Swatch(row, width=40, height=28)
        self.preview_swatch.pack(side="left")
        self.hex_var = tk.StringVar()
        self.hex_entry = ttk.Entry(row, textvariable=self.hex_var, width=9, font=theme.FONTS["mono"])
        self.hex_entry.pack(side="left", padx=8)
        self.hex_entry.bind("<Return>", lambda e: self.apply_hex())
        self.hex_entry.bind("<FocusOut>", lambda e: self.apply_hex())
        ttk.Button(row, text="Off", command=lambda: self.set_color("#000000"), width=4).pack(side="right")

        presets = ttk.Frame(card, style="Card.TFrame")
        presets.pack(fill="x", pady=(10, 0))
        for c in PRESETS:
            s = Swatch(presets, command=lambda c=c: self.set_color(c), width=22, height=22)
            s.set(c)
            s.pack(side="left", padx=(0, 5))
        return card

    def _build_effects(self, parent):
        card = Card(parent, "Effects")
        ttk.Label(card, text="Add to selected keys", style="CardMuted.TLabel").pack(anchor="w")
        adds = ttk.Frame(card, style="Card.TFrame")
        adds.pack(anchor="w", pady=(4, 6))
        for t, label in FX_TYPES.items():
            ttk.Button(adds, text=f"+ {label}", command=lambda t=t: self.add_effect(t)).pack(side="left", padx=(0, 6))

        self.fx_list = tk.Listbox(card, height=4, exportselection=False, **theme.listbox_options())
        self.fx_list.pack(fill="x")
        self.fx_list.bind("<<ListboxSelect>>", lambda e: self.on_fx_select())
        self.fx_list.bind("<Delete>", lambda e: self.remove_effect())

        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        self.fx_speed, self.fx_speed_lbl = self._slider(
            grid, 0, "Speed", 5000, 100, lambda v: self.set_fx_param("period", round(float(v) / 50) * 50))
        self.fx_spread, self.fx_spread_lbl = self._slider(
            grid, 1, "Spread", 0, 4, lambda v: self.set_fx_param("spread", round(float(v) * 4) / 4))
        ttk.Label(grid, text="2nd color", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        r = ttk.Frame(grid, style="Card.TFrame")
        r.grid(row=2, column=1, columnspan=2, sticky="we")
        self.fx_color = Swatch(r, command=lambda: self.edit_target(("fx", self.fx_index())))
        self.fx_color.pack(side="left")
        self.fx_remove = ttk.Button(r, text="Remove", command=self.remove_effect)
        self.fx_remove.pack(side="right")

        ttk.Separator(card).pack(fill="x", pady=12)
        ttk.Label(card, text="Built-in keyboard effect", style="CardHeading.TLabel").pack(anchor="w")
        hw = ttk.Frame(card, style="Card.TFrame")
        hw.pack(fill="x", pady=(6, 0))
        self.hw_names = ["none", *HW_EFFECTS]
        self.hw_combo = ttk.Combobox(hw, state="readonly", width=20,
                                     values=["None (per-key colors)", *HW_EFFECTS.values()])
        self.hw_combo.pack(side="left")
        self.hw_combo.bind("<<ComboboxSelected>>", lambda e: self.set_hw_effect())
        self.hw_color = Swatch(hw, command=lambda: self.edit_target(("hw",)))
        self.hw_color.pack(side="left", padx=8)
        grid2 = ttk.Frame(card, style="Card.TFrame")
        grid2.pack(fill="x", pady=(6, 0))
        grid2.columnconfigure(1, weight=1)
        self.hw_speed, self.hw_speed_lbl = self._slider(
            grid2, 0, "Speed", 20000, 1000, lambda v: self.set_hw_param("period", round(float(v) / 250) * 250))
        self.hw_note = ttk.Label(card, style="Warn.TLabel", wraplength=300)
        self.hw_note.pack(anchor="w")

        ttk.Separator(card).pack(fill="x", pady=12)
        self.bg_var = tk.BooleanVar(value=system.service_enabled())
        ttk.Checkbutton(card, text="Keep running in background (starts at login)", variable=self.bg_var,
                        command=self.toggle_service).pack(anchor="w")
        return card

    def _slider(self, grid, row, label, frm, to, command):
        ttk.Label(grid, text=label, style="Card.TLabel", width=9).grid(row=row, column=0, sticky="w", pady=4)
        scale = ttk.Scale(grid, from_=frm, to=to, orient="horizontal", command=command)
        scale.grid(row=row, column=1, sticky="we", padx=(0, 8))
        value = ttk.Label(grid, style="CardMuted.TLabel", width=7)
        value.grid(row=row, column=2, sticky="e")
        return scale, value

    def _focused(self):
        try:
            return self.focus_get()
        except KeyError:  # focus is in a combobox popdown
            return None

    @staticmethod
    def _enable(widget, on: bool) -> None:
        widget.state(["!disabled"] if on else ["disabled"])

    # --- color picker ------------------------------------------------------------
    def target_color(self) -> str | None:
        kind = self.target[0]
        if kind == "fx":
            return self.cfg["effects"][self.target[1]]["color"]
        if kind == "hw":
            return self.cfg["hardware"]["color"]
        counts: dict[str, int] = {}
        for k in self.kb.selected:
            counts[self.colors[k]] = counts.get(self.colors[k], 0) + 1
        return max(counts, key=counts.get) if counts else None

    def edit_target(self, target) -> None:
        if target[0] == "fx" and (target[1] is None or "color" not in self.cfg["effects"][target[1]]):
            return  # no layer selected, or a rainbow (no 2nd color)
        if target[0] == "hw" and (self.cfg["hardware"] or {}).get("effect") != "breathing":
            return  # only breathing uses a color
        self.target = target
        self.load_picker()

    def load_picker(self) -> None:
        kind = self.target[0]
        if kind == "fx":
            e = self.cfg["effects"][self.target[1]]
            title = f"{FX_TYPES[e['type']]} #{self.target[1] + 1} · 2nd color"
        elif kind == "hw":
            title = "Breathing color"
        else:
            n = len(self.kb.selected)
            title = plural(n, "key") + " selected" if n else "No keys selected"
        self.target_lbl.configure(text=title)
        color = self.target_color()
        if color is None:
            self.preview_swatch.set(None)
            self.hex_var.set("")
            return
        h, s, v = hex_hsv(color)
        if v == 0:  # black has no hue: keep the previous one so raising brightness restores it
            h, s = self.hsv[0], self.hsv[1]
        self.hsv = [h, s, v]
        self.wheel.set(h, s)
        self.bright.set(round(v * 100))
        self.bright_lbl.configure(text=f"{round(v * 100)}%")
        self.show(color)

    def show(self, color: str) -> None:
        self.preview_swatch.set(color)
        if self._focused() is not self.hex_entry:
            self.hex_var.set(color)

    def on_wheel(self, h: float, s: float) -> None:
        self.hsv[0], self.hsv[1] = h, s
        self.update_color(hsv_hex(*self.hsv))

    def on_brightness(self, value) -> None:
        pct = round(float(value))
        if pct == round(self.hsv[2] * 100):
            return  # slider synced programmatically, or no visible change
        self.hsv[2] = pct / 100
        self.bright_lbl.configure(text=f"{pct}%")
        self.update_color(hsv_hex(*self.hsv))

    def set_color(self, color: str) -> None:
        """Set an exact color (presets, hex entry, Off)."""
        h, s, v = hex_hsv(color)
        if v == 0:
            h, s = self.hsv[0], self.hsv[1]
        self.hsv = [h, s, v]
        self.wheel.set(h, s)
        self.bright.set(round(v * 100))
        self.bright_lbl.configure(text=f"{round(v * 100)}%")
        self.update_color(color)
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
            self.kb.refresh(changed)
        self.show(color)
        self.schedule_save()

    # --- selection ---------------------------------------------------------------
    def on_select(self, keys) -> None:
        self.target = ("keys",)
        self.load_picker()

    def _select_all(self, event):
        if isinstance(self._focused(), (ttk.Entry, tk.Entry)):
            return None
        self.kb.select(ALL_KEYS)
        return "break"

    # --- per-key effects -----------------------------------------------------------
    def fx_index(self) -> int | None:
        sel = self.fx_list.curselection()
        return sel[0] if sel else None

    def add_effect(self, kind: str) -> None:
        keys = sorted(self.kb.selected)
        if not keys:
            self.flash_status("Select some keys first")
            return
        self.cfg["effects"].append({"type": kind, "keys": keys, **FX_DEFAULTS[kind]})
        self.refresh_effects(select=len(self.cfg["effects"]) - 1)
        self.schedule_save()

    def remove_effect(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        del self.cfg["effects"][i]
        if self.target[0] == "fx":
            self.target = ("keys",)
            self.load_picker()
        self.refresh_effects(select=min(i, len(self.cfg["effects"]) - 1) if self.cfg["effects"] else None)
        self.schedule_save()

    def on_fx_select(self) -> None:
        i = self.fx_index()
        if i is None:
            return
        self.kb.select(self.cfg["effects"][i]["keys"])  # highlight the keys it covers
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
        for e in self.cfg["effects"]:
            self.fx_list.insert("end", f"  {FX_TYPES[e['type']]}  ·  {plural(len(e['keys']), 'key')}"
                                       f"  ·  {e['period'] / 1000:.1f} s")
        e = None
        if select is not None and 0 <= select < len(self.cfg["effects"]):
            self.fx_list.selection_set(select)
            self.fx_list.see(select)
            e = self.cfg["effects"][select]
        for w in (self.fx_speed, self.fx_remove):
            self._enable(w, bool(e))
        self._enable(self.fx_spread, bool(e and "spread" in e))
        self.fx_speed_lbl.configure(text=f"{e['period'] / 1000:.1f} s" if e else "")
        self.fx_spread_lbl.configure(text=f"{e['spread']:.2f}×" if e and "spread" in e else "")
        if e:
            self.fx_speed.set(e["period"])
            if "spread" in e:
                self.fx_spread.set(e["spread"])
        self.fx_color.set(e["color"] if e and "color" in e else None)
        self.refresh_hw()

    # --- built-in effect -----------------------------------------------------------
    def set_hw_effect(self) -> None:
        name = self.hw_names[self.hw_combo.current()]
        old = self.cfg["hardware"] or HW_DEFAULT
        self.cfg["hardware"] = None if name == "none" else {**old, "effect": name}
        if self.target[0] == "hw" and name != "breathing":
            self.target = ("keys",)
            self.load_picker()
        self.refresh_hw()
        self.schedule_save()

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
        self.hw_color.set(hw["color"] if hw and hw["effect"] == "breathing" else None)
        self.hw_note.configure(text="Per-key colors and effects are paused while this is on." if hw else "")
        self.kb.set_veil(f"{HW_EFFECTS[hw['effect']]} is running on the keyboard\n"
                         "Set the built-in effect to None to edit per-key colors" if hw else None)

    # --- persistence / engine --------------------------------------------------------
    def schedule_save(self) -> None:
        if not self.save_pending:
            self.save_pending = True
            self.after(SAVE_DELAY_MS, self.save)

    def save(self) -> None:
        self.save_pending = False
        config.save(self.cfg)

    def preview(self) -> None:
        """Animate effects on the on-screen map, in step with the keyboard (same monotonic clock)."""
        if is_animated(self.cfg):
            self.kb.show_frame({k: to_hex(c) for k, c in render(self.cfg, time.monotonic()).items()})
        elif self.kb.display is not None:
            self.kb.show_frame(None)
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

    def flash_status(self, text: str) -> None:
        self.set_status(text, theme.WARN)
        self.after(2500, lambda: self.poll(reschedule=False))

    def poll(self, reschedule: bool = True) -> None:
        """Keep an engine running and show its status."""
        if self.child and self.child.poll() is not None:
            self.child = None
        if not self.child and not engine_running():
            env = dict(os.environ)
            env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(system.PACKAGE_DIR.parent),
                                                              env.get("PYTHONPATH")]))
            self.child = subprocess.Popen([sys.executable, "-m", "g513rgb", "engine"], env=env,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        st = read_status()
        if st and st["ok"]:
            mine = self.child is not None and st.get("pid") == self.child.pid
            if mine and is_animated(self.cfg) and not self.bg_var.get():
                self.set_status("Connected · effects stop when this window closes", theme.OK)
            else:
                self.set_status("Connected" + ("" if mine else " · background service"), theme.OK)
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
        self.destroy()


def main() -> None:
    App().mainloop()
