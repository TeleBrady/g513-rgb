"""Bespoke canvas widgets: color wheel, gradient bar, sleek slider, swatch, sculpted 3D keyboard map."""
from __future__ import annotations

import colorsys
import math
import tkinter as tk

from . import theme
from .layout import HEIGHT_U, INDICATOR_DOTS, LAYOUT, WIDTH_U
from .protocol import parse_color, to_hex


def hsv_hex(h: float, s: float, v: float) -> str:
    return to_hex(tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v)))


def hex_hsv(color: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hsv(*(c / 255 for c in parse_color(color)))


def readable_on(color: str) -> str:
    r, g, b = parse_color(color)
    return "#101218" if 0.299 * r + 0.587 * g + 0.114 * b > 142 else "#f1f4f9"


def shade(color: str, factor: float) -> str:
    r, g, b = parse_color(color)
    return to_hex((
        max(0, min(255, round(r * factor))),
        max(0, min(255, round(g * factor))),
        max(0, min(255, round(b * factor))),
    ))


def blend(c1: str, c2: str, t: float) -> str:
    a, b = parse_color(c1), parse_color(c2)
    return to_hex((
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    ))


def is_off(color: str) -> bool:
    r, g, b = parse_color(color)
    return r < 10 and g < 10 and b < 10


def round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw) -> int:
    """Crisp pixel-aligned rounded rectangle using true circular corner arcs (no B-spline wobble)."""
    r = max(0.0, min(float(r), abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    if r <= 0.5:
        return canvas.create_rectangle(x1, y1, x2, y2, **kw)
    steps = max(3, min(8, round(r)))
    pts: list[float] = []
    corners = [
        (x2 - r, y1 + r, -math.pi / 2, 0.0),          # top-right
        (x2 - r, y2 - r, 0.0, math.pi / 2),            # bottom-right
        (x1 + r, y2 - r, math.pi / 2, math.pi),        # bottom-left
        (x1 + r, y1 + r, math.pi, 3 * math.pi / 2),    # top-left
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    kw.setdefault("joinstyle", "round")
    return canvas.create_polygon(pts, smooth=False, **kw)


class ColorWheel(tk.Canvas):
    """Hue around the circle, saturation from the center out. Calls on_change(h, s) while dragging
    and on_release() when the mouse button is released."""

    def __init__(self, master, size: int, on_change, on_release=None, bg=theme.CARD):
        super().__init__(master, width=size, height=size, highlightthickness=0, bg=bg, cursor="crosshair")
        self.size, self.on_change, self.on_release = size, on_change, on_release
        self.r = size / 2 - 4
        self.img = tk.PhotoImage(width=size, height=size)
        self._render(bg)
        self.create_image(0, 0, image=self.img, anchor="nw")
        c = size / 2
        self.create_oval(c - self.r - 1, c - self.r - 1, c + self.r + 1, c + self.r + 1,
                         outline=theme.BORDER, width=1)
        self.ring_outer = self.create_oval(0, 0, 0, 0, outline="#0a0c10", width=4)
        self.ring_inner = self.create_oval(0, 0, 0, 0, outline="#ffffff", width=2)
        self.ring_dot = self.create_oval(0, 0, 0, 0, fill="#ff0000", outline="")
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: self.on_release and self.on_release())

    def _render(self, bg: str) -> None:
        bg_rgb = parse_color(bg)
        c, rows = self.size / 2, []
        for y in range(self.size):
            row = []
            for x in range(self.size):
                dx, dy = x + 0.5 - c, c - y - 0.5
                d = math.hypot(dx, dy)
                cover = min(1.0, max(0.0, self.r - d + 0.6))
                if cover == 0:
                    row.append(bg)
                    continue
                h = (math.atan2(dy, dx) / (2 * math.pi)) % 1
                rgb = colorsys.hsv_to_rgb(h, min(d / self.r, 1), 1)
                row.append(to_hex(tuple(round(b + (v * 255 - b) * cover) for v, b in zip(rgb, bg_rgb))))
            rows.append("{" + " ".join(row) + "}")
        self.img.put(" ".join(rows))

    def set(self, h: float, s: float, dot_color: str | None = None) -> None:
        c = self.size / 2
        x = round(c + math.cos(h * 2 * math.pi) * s * (self.r - 2))
        y = round(c - math.sin(h * 2 * math.pi) * s * (self.r - 2))
        self.coords(self.ring_outer, x - 7, y - 7, x + 7, y + 7)
        self.coords(self.ring_inner, x - 7, y - 7, x + 7, y + 7)
        self.coords(self.ring_dot, x - 4, y - 4, x + 4, y + 4)
        self.itemconfigure(self.ring_dot, fill=dot_color or hsv_hex(h, s, 1.0))

    def _drag(self, e) -> None:
        c = self.size / 2
        dx, dy = e.x - c, c - e.y
        h = (math.atan2(dy, dx) / (2 * math.pi)) % 1
        s = min(math.hypot(dx, dy) / self.r, 1.0)
        self.set(h, s)
        self.on_change(h, s)


class GradientBar(tk.Canvas):
    """Vertical brightness bar with live hue-matched gradient and sleek circular thumb."""

    BANDS = 44

    def __init__(self, master, height: int, on_change, on_release=None, width: int = 26, bg=theme.CARD):
        super().__init__(master, width=width, height=height, highlightthickness=0, bg=bg, cursor="hand2")
        self.on_change, self.on_release = on_change, on_release
        self.bar_w, self.bar_h = width, height
        self.pad_y = 9
        self.top_color = "#ff0000"
        self.value = 100.0  # 0..100

        x1, x2 = 7, width - 7
        y_top, y_bot = self.pad_y, height - self.pad_y
        span = y_bot - y_top
        self.bands: list[int] = []
        for i in range(self.BANDS):
            by1 = y_top + span * i / self.BANDS
            by2 = y_top + span * (i + 1) / self.BANDS + 0.8
            self.bands.append(self.create_rectangle(x1, by1, x2, by2, outline="", fill="#000000"))
        self.border = round_rect(
            self, x1 - 1, y_top - 1, x2 + 1, y_bot + 1, 5, fill="", outline=theme.BORDER, width=1
        )
        self.thumb_shadow = self.create_oval(0, 0, 0, 0, fill="#090b0f", outline="")
        self.thumb = self.create_oval(0, 0, 0, 0, fill=self.top_color, outline="#ffffff", width=2)

        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: self.on_release and self.on_release())
        self.set_hue_color(self.top_color)
        self.set(100)

    def set_hue_color(self, color: str) -> None:
        self.top_color = color
        for i, bid in enumerate(self.bands):
            t = 1.0 - i / (self.BANDS - 1)
            self.itemconfigure(bid, fill=shade(color, t))
        self._update_thumb()

    def set(self, pct: float) -> None:
        self.value = max(0.0, min(100.0, float(pct)))
        self._update_thumb()

    def _update_thumb(self) -> None:
        y_top, y_bot = self.pad_y, self.bar_h - self.pad_y
        y = y_top + (1.0 - self.value / 100.0) * (y_bot - y_top)
        cx = self.bar_w / 2
        self.coords(self.thumb_shadow, cx - 9, y - 9, cx + 9, y + 9)
        self.coords(self.thumb, cx - 7, y - 7, cx + 7, y + 7)
        self.itemconfigure(self.thumb, fill=shade(self.top_color, self.value / 100.0))

    def _drag(self, e) -> None:
        y_top, y_bot = self.pad_y, self.bar_h - self.pad_y
        frac = 1.0 - (e.y - y_top) / max(1, y_bot - y_top)
        pct = round(max(0.0, min(1.0, frac)) * 100)
        if pct != round(self.value):
            self.set(pct)
            self.on_change(pct)


class Slider(tk.Canvas):
    """Sleek rounded horizontal slider supporting normal or inverted ranges and disabled state."""

    def __init__(self, master, from_: float, to: float, command, on_release=None,
                 width: int = 120, height: int = 22, bg=theme.CARD):
        super().__init__(master, width=width, height=height, highlightthickness=0, bg=bg, cursor="hand2")
        self.from_, self.to = float(from_), float(to)
        self.command, self.on_release = command, on_release
        self.value = self.from_
        self.enabled = True
        self.hovered = False
        self.pad = 9

        self.track = round_rect(self, 0, 0, 10, 4, 2, fill=theme.RAISED, outline=theme.BORDER, width=1)
        self.fill_bar = round_rect(self, 0, 0, 10, 4, 2, fill=theme.ACCENT, outline="")
        self.thumb = self.create_oval(0, 0, 0, 0, fill=theme.THUMB, outline=theme.BG, width=1)

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self._redraw()

    def _frac(self) -> float:
        span = self.to - self.from_
        if span == 0:
            return 0.0
        return max(0.0, min(1.0, (self.value - self.from_) / span))

    def set(self, value: float) -> None:
        lo, hi = min(self.from_, self.to), max(self.from_, self.to)
        self.value = max(lo, min(hi, float(value)))
        self._redraw()

    def set_enabled(self, on: bool) -> None:
        self.enabled = on
        self.configure(cursor="hand2" if on else "")
        self._redraw()

    def _dims(self) -> tuple[int, int]:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = int(float(self["width"]))
        if h <= 1:
            h = int(float(self["height"]))
        return w, h

    def _redraw(self) -> None:
        w, h = self._dims()
        cy = h / 2
        x1, x2 = self.pad, max(self.pad + 4, w - self.pad)
        f = self._frac()
        tx = x1 + f * (x2 - x1)

        self.delete(self.track)
        self.delete(self.fill_bar)
        self.track = round_rect(
            self, x1, cy - 2.5, x2, cy + 2.5, 2.5,
            fill=theme.DECK_INNER if not self.enabled else theme.RAISED,
            outline=theme.CARD_BORDER if not self.enabled else theme.BORDER,
            width=1,
        )
        fill_col = theme.DIM if not self.enabled else (theme.ACCENT_HOVER if self.hovered else theme.ACCENT)
        if tx > x1 + 2:
            self.fill_bar = round_rect(self, x1, cy - 2.5, tx, cy + 2.5, 2.5, fill=fill_col, outline="")
        else:
            self.fill_bar = self.create_rectangle(0, 0, 0, 0, outline="")

        r = 6 if (self.hovered and self.enabled) else 5
        self.coords(self.thumb, round(tx) - r, round(cy) - r, round(tx) + r, round(cy) + r)
        self.itemconfigure(
            self.thumb,
            fill=theme.BORDER if not self.enabled else theme.THUMB,
            outline=theme.ACCENT if (self.hovered and self.enabled) else theme.BG,
            width=2 if (self.hovered and self.enabled) else 1,
        )
        self.tag_raise(self.thumb)

    def _enter(self, _e) -> None:
        self.hovered = True
        self._redraw()

    def _leave(self, _e) -> None:
        self.hovered = False
        self._redraw()

    def _drag(self, e) -> None:
        if not self.enabled:
            return
        w, _ = self._dims()
        x1, x2 = self.pad, max(self.pad + 4, w - self.pad)
        f = max(0.0, min(1.0, (e.x - x1) / max(1, x2 - x1)))
        val = self.from_ + f * (self.to - self.from_)
        self.value = val
        self._redraw()
        self.command(val)

    def _release(self, _e) -> None:
        if self.enabled and self.on_release:
            self.on_release()


class Swatch(tk.Canvas):
    """Rounded color chip with hover ring and optional active-editing highlight."""

    def __init__(self, master, command=None, width=26, height=26, bg=theme.CARD):
        super().__init__(master, width=width, height=height, highlightthickness=0, bg=bg)
        self.command, self.color = command, None
        self.active = False
        self.hovered = False
        self.ring = round_rect(self, 1, 1, width - 1, height - 1, 7, fill="", outline="", width=2)
        self.shape = round_rect(self, 3, 3, width - 3, height - 3, 5, fill=bg, outline=theme.BORDER, width=1)
        self.bind("<Button-1>", lambda e: self.command and self.color and self.command())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.set(None)

    def _enter(self, _e) -> None:
        self.hovered = True
        self._sync()

    def _leave(self, _e) -> None:
        self.hovered = False
        self._sync()

    def set_active(self, active: bool) -> None:
        self.active = active
        self._sync()

    def set(self, color: str | None) -> None:
        self.color = color
        self.configure(cursor="hand2" if color and self.command else "")
        self._sync()

    def _sync(self) -> None:
        c = self.color
        if c:
            fill = theme.KEY_OFF_FACE if is_off(c) else c
            outline = theme.SEL_OUTER if self.hovered and self.command else theme.KEY_EDGE
            self.itemconfigure(self.shape, fill=fill, outline=outline, dash="")
        else:
            self.itemconfigure(self.shape, fill=self["bg"], outline=theme.BORDER, dash=(2, 2))
        if self.active and c:
            self.itemconfigure(self.ring, outline=theme.ACCENT)
        elif self.hovered and c and self.command:
            self.itemconfigure(self.ring, outline=theme.HOVER_RING)
        else:
            self.itemconfigure(self.ring, outline="")


class KeyboardMap(tk.Canvas):
    """Sculpted 3D backlit clickable keyboard map.

    Click selects a key, Shift/Ctrl-click toggles, drag box-selects with live highlight,
    right-click samples a key's color (eyedropper), and hover reports live key details.
    """

    U = 43
    PAD = 16

    def __init__(self, master, colors: dict[str, str], on_select, on_hover=None, on_pick_color=None):
        U, P = self.U, self.PAD
        w, h = round(P * 2 + WIDTH_U * U), round(P * 2 + HEIGHT_U * U)
        super().__init__(master, width=w, height=h, bg=theme.CARD, highlightthickness=0)
        self.map_w, self.map_h = w, h
        self.colors = colors
        self.on_select = on_select
        self.on_hover = on_hover
        self.on_pick_color = on_pick_color

        self.display: dict[str, str] | None = None  # live preview colors (effects / hw sim)
        self.selected: set[str] = set()
        self.drag_preview: set[str] = set()
        self.fx_keys: set[str] = set()
        self.hovered: str | None = None

        # key -> (skirt_or_halo, face, text_or_none, sel_ring, fx_pip_or_none, is_indicator)
        self.items: dict[str, tuple[int, int, int | None, int, int | None, bool]] = {}
        self.hit: dict[int, str] = {}
        self.box: dict[str, tuple[float, float, float, float]] = {}
        self._rendered: dict[str, tuple[str, bool, bool, bool]] = {}

        # Brushed carbon keyboard chassis bezel + recessed switch deck
        round_rect(self, 1, 1, w - 2, h - 2, 12, fill=theme.DECK_OUTER, outline=theme.DECK_BEVEL, width=1)
        round_rect(self, 7, 7, w - 8, h - 8, 8, fill=theme.DECK_INNER, outline="#161922", width=1)

        # Subtle laser-etched G513 Carbon badge in the open deck above the arrow cluster
        bx = P + 16.75 * U
        by = P + 4.0 * U
        self.create_text(bx, by - 5, text="G513 CARBON", fill="#343b4c", font=theme.FONTS["brand"])
        self.create_line(bx - 36, by + 5, bx + 36, by + 5, fill="#222733", width=1)

        # Sculpted 3D keycaps
        for k, label, x, y, kw, kh in LAYOUT:
            x1, y1 = round(P + x * U + 2), round(P + y * U + 2)
            x2, y2 = round(P + (x + kw) * U - 2), round(P + (y + kh) * U - 2)
            skirt = round_rect(self, x1, y1 + 1, x2, y2, 5, width=1)
            face = round_rect(self, x1 + 2, y1 + 1, x2 - 2, y2 - 4, 4, width=1)
            font = theme.FONTS["key_small"] if len(label) > 2 else theme.FONTS["key"]
            text = self.create_text((x1 + x2) / 2, (y1 + y2 - 3) / 2, text=label, font=font)
            fx_pip = self.create_oval(x2 - 8, y1 + 4, x2 - 4, y1 + 8, fill="#ffffff",
                                      outline="#0b0d11", width=1, state="hidden")
            sel = round_rect(self, x1, y1, x2, y2, 5, fill="", outline="", width=2,
                             state="hidden", tags=("sel",))
            self._add(k, (skirt, face, text, sel, fx_pip, False), (x1, y1, x2, y2))

        # Glowing indicator LEDs above the numpad
        for k, label, x, y in INDICATOR_DOTS:
            cx, cy = round(P + x * U), round(P + y * U + 4)
            halo = self.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill="", outline="", width=0)
            face = self.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, width=1)
            sel = self.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, fill="", outline="",
                                   width=2, state="hidden", tags=("sel",))
            lbl = self.create_text(cx, cy + 17, text=label, fill=theme.MUTED, font=theme.FONTS["tiny"])
            self._add(k, (halo, face, None, sel, None, True), (cx - 14, cy - 12, cx + 14, cy + 23), label_id=lbl)
        self.tag_raise("sel")

        # Sleek floating hardware-effect preview pill (non-obstructive, leaves live preview visible!)
        bw, bh = 470, 30
        bx1, by1 = (w - bw) / 2, h - bh - 12
        self.banner_bg = round_rect(
            self, bx1, by1, bx1 + bw, by1 + bh, 15,
            fill="#141821", outline=theme.ACCENT, width=1, state="hidden",
        )
        self.banner_text = self.create_text(
            w / 2, by1 + bh / 2, fill=theme.FG, font=theme.FONTS["small"],
            state="hidden", justify="center",
        )

        self.band = None
        self.start = (0, 0)
        self.add = False
        self.bind("<Button-1>", self._press)
        self.bind("<Shift-Button-1>", lambda e: self._press(e, add=True))
        self.bind("<Control-Button-1>", lambda e: self._press(e, add=True))
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Button-3>", self._right_click)
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", self._leave)
        self.refresh()

    def _add(self, k: str, parts, box, label_id=None):
        self.items[k] = parts
        skirt, face, text, sel, fx_pip, _ = parts
        for item_id in (skirt, face, text, sel, fx_pip, label_id):
            if item_id is not None:
                self.hit[item_id] = k
        self.box[k] = box

    # --- drawing ---
    def color_of(self, k: str) -> str:
        return (self.display or self.colors).get(k) or self.colors[k]

    def set_fx_keys(self, keys: set[str]) -> None:
        if keys != self.fx_keys:
            changed = self.fx_keys ^ keys
            self.fx_keys = set(keys)
            self.refresh(changed)

    def refresh(self, keys=None, force: bool = False) -> None:
        target = self.items if keys is None else keys
        for k in target:
            if k not in self.items:
                continue
            color = self.color_of(k)
            selected = k in self.selected or k in self.drag_preview
            hovered = k == self.hovered
            has_fx = k in self.fx_keys
            state = (color, selected, hovered, has_fx)
            if not force and self._rendered.get(k) == state:
                continue
            self._rendered[k] = state

            skirt, face, text, sel, fx_pip, is_ind = self.items[k]
            off = is_off(color)

            if is_ind:
                halo_col = theme.DECK_INNER if off else shade(color, 0.32)
                face_col = theme.KEY_OFF_FACE if off else color
                edge_col = theme.KEY_EDGE if off else blend(color, "#ffffff", 0.35)
                self.itemconfigure(skirt, fill=halo_col)
                self.itemconfigure(face, fill=face_col, outline=edge_col)
            else:
                if off:
                    skirt_fill, skirt_edge = theme.KEY_OFF_SKIRT, theme.KEY_EDGE
                    face_fill = theme.KEY_OFF_FACE
                    face_edge = theme.DECK_INNER if selected else "#2c313f"
                    txt_col = theme.KEY_OFF_TEXT
                else:
                    skirt_fill = shade(color, 0.48)
                    skirt_edge = theme.DECK_INNER if selected else shade(color, 0.32)
                    face_fill = color
                    face_edge = theme.DECK_INNER if selected else blend(color, "#ffffff", 0.25)
                    txt_col = readable_on(color)
                self.itemconfigure(skirt, fill=skirt_fill, outline=skirt_edge)
                self.itemconfigure(face, fill=face_fill, outline=face_edge)
                if text is not None:
                    self.itemconfigure(text, fill=txt_col)
                if fx_pip is not None:
                    self.itemconfigure(
                        fx_pip,
                        state="normal" if has_fx else "hidden",
                        fill="#ffffff" if not off else theme.ACCENT,
                    )

            if selected:
                self.itemconfigure(sel, state="normal", outline=theme.SEL_OUTER, width=2)
            elif hovered:
                self.itemconfigure(sel, state="normal", outline=theme.HOVER_RING, width=1)
            else:
                self.itemconfigure(sel, state="hidden")

    def show_frame(self, frame: dict[str, str] | None) -> None:
        """Paint animated colors (None = back to the saved colors)."""
        self.display = frame
        self.refresh()

    def set_banner(self, message: str | None) -> None:
        state = "normal" if message else "hidden"
        self.itemconfigure(self.banner_bg, state=state)
        self.itemconfigure(self.banner_text, state=state, text=message or "")
        if message:
            self.tag_raise(self.banner_bg)
            self.tag_raise(self.banner_text)

    # backwards-compatible alias
    set_veil = set_banner

    # --- selection & interaction ---
    def select(self, keys, add: bool = False) -> None:
        old = set(self.selected)
        self.selected = (self.selected | set(keys)) if add else set(keys)
        self.refresh(old | self.selected)
        self.on_select(self.selected)

    def _key_at(self, x, y):
        for i in reversed(self.find_overlapping(x, y, x, y)):
            if i in self.hit:
                return self.hit[i]
        return None

    def _hover(self, e) -> None:
        k = self._key_at(e.x, e.y)
        if k != self.hovered:
            old = self.hovered
            self.hovered = k
            self.configure(cursor="hand2" if k else "")
            self.refresh([x for x in (old, k) if x is not None])
            if self.on_hover:
                self.on_hover(k)

    def _leave(self, _e) -> None:
        if self.hovered is not None:
            old = self.hovered
            self.hovered = None
            self.configure(cursor="")
            self.refresh([old])
            if self.on_hover:
                self.on_hover(None)

    def _right_click(self, e) -> None:
        k = self._key_at(e.x, e.y)
        if k and self.on_pick_color:
            self.on_pick_color(k)

    def _press(self, e, add=False):
        self.start, self.add, self.band = (e.x, e.y), add, None
        return "break"

    def _keys_in_rect(self, x0, y0, x1, y1) -> set[str]:
        bx1, bx2 = sorted((x0, x1))
        by1, by2 = sorted((y0, y1))
        return {k for k, (kx1, ky1, kx2, ky2) in self.box.items()
                if kx1 < bx2 and kx2 > bx1 and ky1 < by2 and ky2 > by1}

    def _motion(self, e):
        x0, y0 = self.start
        if self.band is None and abs(e.x - x0) + abs(e.y - y0) < 5:
            return
        if self.band is None:
            self.band = self.create_rectangle(
                x0, y0, e.x, e.y,
                outline=theme.SEL_INNER, fill=theme.ACCENT, stipple="gray12", width=1,
            )
        self.coords(self.band, x0, y0, e.x, e.y)
        new_preview = self._keys_in_rect(x0, y0, e.x, e.y)
        if new_preview != self.drag_preview:
            changed = self.drag_preview ^ new_preview
            self.drag_preview = new_preview
            self.refresh(changed)

    def _release(self, e):
        if self.band is not None:
            bx1, by1, bx2, by2 = self.coords(self.band)
            self.delete(self.band)
            self.band = None
            keys = self._keys_in_rect(bx1, by1, bx2, by2)
            old_preview = self.drag_preview
            self.drag_preview = set()
            self.refresh(old_preview)
            self.select(keys, add=self.add)
            return
        k = self._key_at(e.x, e.y)
        if k is None:
            if not self.add:
                self.select([])
        elif self.add:
            self.select(self.selected ^ {k})
        else:
            self.select([k])
