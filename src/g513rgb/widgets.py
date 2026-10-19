"""Canvas widgets: color wheel, color swatch, clickable keyboard map."""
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
    return "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "#e8e8e8"


def round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw) -> int:
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class ColorWheel(tk.Canvas):
    """Hue around the circle, saturation from the center out. Calls on_change(h, s) while dragging
    and on_release() when the mouse button is released."""

    def __init__(self, master, size: int, on_change, on_release=None, bg=theme.CARD):
        super().__init__(master, width=size, height=size, highlightthickness=0, bg=bg, cursor="crosshair")
        self.size, self.on_change, self.on_release = size, on_change, on_release
        self.r = size / 2 - 1
        self.img = tk.PhotoImage(width=size, height=size)
        self._render(bg)
        self.create_image(0, 0, image=self.img, anchor="nw")
        self.ring_outer = self.create_oval(0, 0, 0, 0, outline="#000000", width=3)
        self.ring_inner = self.create_oval(0, 0, 0, 0, outline="#ffffff", width=2)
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
                cover = min(1.0, max(0.0, self.r - d + 0.5))  # anti-aliased edge
                if cover == 0:
                    row.append(bg)
                    continue
                h = (math.atan2(dy, dx) / (2 * math.pi)) % 1
                rgb = colorsys.hsv_to_rgb(h, min(d / self.r, 1), 1)
                row.append(to_hex(tuple(round(b + (v * 255 - b) * cover) for v, b in zip(rgb, bg_rgb))))
            rows.append("{" + " ".join(row) + "}")
        self.img.put(" ".join(rows))

    def set(self, h: float, s: float) -> None:
        c = self.size / 2
        x = c + math.cos(h * 2 * math.pi) * s * (self.r - 1)
        y = c - math.sin(h * 2 * math.pi) * s * (self.r - 1)
        self.coords(self.ring_outer, x - 7, y - 7, x + 7, y + 7)
        self.coords(self.ring_inner, x - 6, y - 6, x + 6, y + 6)

    def _drag(self, e) -> None:
        c = self.size / 2
        dx, dy = e.x - c, c - e.y
        h = (math.atan2(dy, dx) / (2 * math.pi)) % 1
        s = min(math.hypot(dx, dy) / self.r, 1.0)
        self.set(h, s)
        self.on_change(h, s)


class Swatch(tk.Canvas):
    """Small rounded color chip. set(None) shows an empty, disabled chip."""

    def __init__(self, master, command=None, width=24, height=24, bg=theme.CARD):
        super().__init__(master, width=width, height=height, highlightthickness=0, bg=bg)
        self.command, self.color = command, None
        self.shape = round_rect(self, 1, 1, width - 1, height - 1, 6, fill=bg, outline=theme.BORDER, width=1)
        self.bind("<Button-1>", lambda e: self.command and self.color and self.command())
        self.set(None)

    def set(self, color: str | None) -> None:
        self.color = color
        self.itemconfigure(self.shape, fill=color or self["bg"], outline=theme.KEY_EDGE if color else theme.BORDER,
                           dash="" if color else (2, 2))
        self.configure(cursor="hand2" if color and self.command else "")


class KeyboardMap(tk.Canvas):
    """Clickable keyboard. Click selects one key, shift/ctrl-click toggles, drag draws a selection box.
    on_select(selected_keys) is called after every selection change."""

    U = 44
    PAD = 10

    def __init__(self, master, colors: dict[str, str], on_select):
        U, P = self.U, self.PAD
        w, h = round(P * 2 + WIDTH_U * U), round(P * 2 + HEIGHT_U * U)
        super().__init__(master, width=w, height=h, bg=theme.MAP_BG, highlightthickness=0)
        self.colors, self.on_select = colors, on_select
        self.display: dict[str, str] | None = None  # live preview colors (effects), overrides colors
        self.selected: set[str] = set()
        self.items: dict[str, tuple[int, int | None]] = {}
        self.hit: dict[int, str] = {}
        self.box: dict[str, tuple[float, float, float, float]] = {}

        for k, label, x, y, w, h in LAYOUT:
            x1, y1, x2, y2 = P + x * U + 2, P + y * U + 2, P + (x + w) * U - 2, P + (y + h) * U - 2
            shape = round_rect(self, x1, y1, x2, y2, 6, width=1)
            font = theme.FONTS["key_small"] if len(label) > 2 else theme.FONTS["key"]
            text = self.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=label, font=font)
            self._add(k, shape, text, (x1, y1, x2, y2))
        for k, label, x, y in INDICATOR_DOTS:
            cx, cy = P + x * U, P + y * U
            shape = self.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, width=1)
            text = self.create_text(cx, cy + 16, text=label, fill=theme.MUTED, font=theme.FONTS["key_small"])
            self._add(k, shape, None, (cx - 14, cy - 12, cx + 14, cy + 22), label_id=text)

        self.veil = self.create_rectangle(0, 0, w, h, fill=theme.MAP_BG, stipple="gray50", outline="",
                                          state="hidden")
        self.veil_text = self.create_text(w / 2, h / 2, fill=theme.FG, font=theme.FONTS["heading"],
                                          state="hidden", justify="center")
        self.band = None
        self.bind("<Button-1>", self._press)
        self.bind("<Shift-Button-1>", lambda e: self._press(e, add=True))
        self.bind("<Control-Button-1>", lambda e: self._press(e, add=True))
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.refresh()

    def _add(self, k, shape, text, box, label_id=None):
        self.items[k] = (shape, text)
        self.hit[shape] = k
        if text is not None:
            self.hit[text] = k
        if label_id is not None:
            self.hit[label_id] = k
        self.box[k] = box

    # --- drawing ---
    def color_of(self, k: str) -> str:
        return (self.display or self.colors).get(k) or self.colors[k]

    def refresh(self, keys=None) -> None:
        for k in keys if keys is not None else self.items:
            if k not in self.items:  # keys that aren't on the US layout (ISO/ABNT)
                continue
            shape, text = self.items[k]
            color = self.color_of(k)
            selected = k in self.selected
            self.itemconfigure(shape, fill=color, outline=theme.ACCENT if selected else theme.KEY_EDGE,
                               width=3 if selected else 1)
            if text is not None:
                self.itemconfigure(text, fill=readable_on(color))

    def show_frame(self, frame: dict[str, str] | None) -> None:
        """Paint animated colors (None = back to the saved colors)."""
        self.display = frame
        self.refresh()

    def set_veil(self, message: str | None) -> None:
        state = "normal" if message else "hidden"
        self.itemconfigure(self.veil, state=state)
        self.itemconfigure(self.veil_text, state=state, text=message or "")
        self.tag_raise(self.veil)
        self.tag_raise(self.veil_text)

    # --- selection ---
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

    def _press(self, e, add=False):
        self.start, self.add, self.band = (e.x, e.y), add, None
        return "break"

    def _motion(self, e):
        x0, y0 = self.start
        if self.band is None and abs(e.x - x0) + abs(e.y - y0) < 5:
            return
        if self.band is None:
            self.band = self.create_rectangle(x0, y0, e.x, e.y, outline=theme.ACCENT, dash=(4, 2))
        self.coords(self.band, x0, y0, e.x, e.y)

    def _release(self, e):
        if self.band is not None:
            bx1, by1, bx2, by2 = self.coords(self.band)
            bx1, bx2 = sorted((bx1, bx2))
            by1, by2 = sorted((by1, by2))
            self.delete(self.band)
            self.band = None
            keys = [k for k, (x1, y1, x2, y2) in self.box.items()
                    if x1 < bx2 and x2 > bx1 and y1 < by2 and y2 > by1]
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
