"""Comic-style transparent click-through speech bubble with typewriter effect."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Tuple

import win_utils

CHROMA_HEX = "#010203"
BG_FILL = "#fff5f8"
BORDER_COLOR = "#1d151c"
TEXT_COLOR = "#2d1a26"
ACCENT_COLOR = "#e04882"


class SpeechBubble:
    """Floating speech bubble anchored near a PetActor with typewriter reveal."""

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        anchor_fn: Callable[[], Tuple[float, float, float, float, Tuple[int, int, int, int]]],
        on_close: Callable[[SpeechBubble], None] | None = None,
    ) -> None:
        self.master = master
        self.full_text = text.strip()
        self.anchor_fn = anchor_fn
        self.on_close = on_close
        self.closed = False
        self._after_job: str | None = None
        self._pos_job: str | None = None

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)

        self.font = tkfont.Font(family="Segoe UI", size=10, weight="bold")
        self.name_font = tkfont.Font(family="Segoe UI", size=8, weight="bold")

        # Measure wrapped box size using a temporary canvas text item
        self.max_text_w = 240
        pad_x = 14
        pad_top = 20
        pad_bottom = 11
        self.tail_h = 11

        tmp_c = tk.Canvas(self.win, bg=CHROMA_HEX, highlightthickness=0, bd=0)
        tid = tmp_c.create_text(
            0, 0, text=self.full_text, font=self.font, width=self.max_text_w, anchor="nw"
        )
        bb = tmp_c.bbox(tid) or (0, 0, 100, 20)
        tmp_c.destroy()

        tw = max(92, bb[2] - bb[0])
        th = max(20, bb[3] - bb[1])
        self.box_w = tw + pad_x * 2
        self.box_h = th + pad_top + pad_bottom
        self.win_w = self.box_w + 8
        self.win_h = self.box_h + self.tail_h + 6

        self.canvas = tk.Canvas(
            self.win,
            width=self.win_w,
            height=self.win_h,
            bg=CHROMA_HEX,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        self.hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(self.hwnd, True)

        self.pad_x = pad_x
        self.pad_top = pad_top
        self.text_w = tw
        self.shown_chars = 0
        self.tail_on_bottom = True
        self._last_tail_x: float | None = None
        self._last_pos: Tuple[int, int] | None = None
        self._draw_bubble(tail_on_bottom=True)

        self.reposition()
        self._type_step()
        self._track_step()

    def _draw_rounded_rect(self, x0: int, y0: int, x1: int, y1: int, r: int) -> None:
        pts = [
            x0 + r, y0,
            x1 - r, y0,
            x1, y0,
            x1, y0 + r,
            x1, y1 - r,
            x1, y1,
            x1 - r, y1,
            x0 + r, y1,
            x0, y1,
            x0, y1 - r,
            x0, y0 + r,
            x0, y0,
        ]
        self.canvas.create_polygon(
            pts, smooth=True, fill=BG_FILL, outline=BORDER_COLOR, width=3
        )

    def _draw_bubble(self, tail_on_bottom: bool, tail_x: float | None = None) -> None:
        self.canvas.delete("all")
        x0, x1 = 4, 4 + self.box_w
        if tail_on_bottom:
            y0, y1 = 3, 3 + self.box_h
        else:
            y0, y1 = 3 + self.tail_h, 3 + self.tail_h + self.box_h

        self._draw_rounded_rect(x0, y0, x1, y1, 12)

        tx = (x0 + x1) / 2.0 if tail_x is None else max(x0 + 20, min(tail_x, x1 - 20))
        if tail_on_bottom:
            tail_pts = [tx - 8, y1 - 2, tx + 8, y1 - 2, tx, y1 + self.tail_h]
            line_pts = [(tx - 8, y1 - 1, tx, y1 + self.tail_h), (tx + 8, y1 - 1, tx, y1 + self.tail_h)]
        else:
            tail_pts = [tx - 8, y0 + 2, tx + 8, y0 + 2, tx, y0 - self.tail_h]
            line_pts = [(tx - 8, y0 + 1, tx, y0 - self.tail_h), (tx + 8, y0 + 1, tx, y0 - self.tail_h)]
        self.canvas.create_polygon(tail_pts, fill=BG_FILL, outline="")
        for seg in line_pts:
            self.canvas.create_line(*seg, fill=BORDER_COLOR, width=3, capstyle=tk.ROUND)

        self.canvas.create_text(
            x0 + self.pad_x,
            y0 + 5,
            text="Femme Soule",
            font=self.name_font,
            fill=ACCENT_COLOR,
            anchor="nw",
        )
        self.text_item = self.canvas.create_text(
            x0 + self.pad_x,
            y0 + self.pad_top,
            text=self.full_text[: self.shown_chars],
            font=self.font,
            fill=TEXT_COLOR,
            width=self.max_text_w,
            anchor="nw",
        )

    def reposition(self) -> None:
        if self.closed:
            return
        px, py, pw, ph, (bl, bt, br, bb) = self.anchor_fn()
        cx = px + pw / 2.0

        wx = int(round(max(bl + 4, min(cx - self.win_w / 2.0, br - self.win_w - 4))))
        above_y = py - self.win_h - 4
        if above_y >= bt + 4:
            wy = int(round(above_y))
            tail_on_bottom = True
        else:
            wy = int(round(min(bb - self.win_h - 4, py + ph + 4)))
            tail_on_bottom = False

        tail_local_x = cx - wx
        if (
            tail_on_bottom != self.tail_on_bottom
            or self._last_tail_x is None
            or abs(tail_local_x - self._last_tail_x) >= 2.0
        ):
            self.tail_on_bottom = tail_on_bottom
            self._last_tail_x = tail_local_x
            self._draw_bubble(tail_on_bottom=tail_on_bottom, tail_x=tail_local_x)

        if self._last_pos == (wx, wy):
            return
        if self._last_pos is not None and self.hwnd:
            if win_utils.move_window_fast(self.hwnd, wx, wy):
                self._last_pos = (wx, wy)
                return
        self.win.geometry(f"{self.win_w}x{self.win_h}+{wx}+{wy}")
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._last_pos = (wx, wy)

    def _type_step(self) -> None:
        if self.closed:
            return
        if self.shown_chars < len(self.full_text):
            self.shown_chars = min(len(self.full_text), self.shown_chars + 2)
            try:
                self.canvas.itemconfigure(
                    self.text_item, text=self.full_text[: self.shown_chars]
                )
            except Exception:
                self.close()
                return
            self._after_job = self.win.after(24, self._type_step)
        else:
            hold_ms = max(2600, min(5500, 2000 + len(self.full_text) * 42))
            self._after_job = self.win.after(hold_ms, self.close)

    def _track_step(self) -> None:
        if self.closed:
            return
        try:
            self.reposition()
            self._pos_job = self.win.after(16, self._track_step)
        except Exception:
            self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        for job in (self._after_job, self._pos_job):
            if job:
                try:
                    self.win.after_cancel(job)
                except Exception:
                    pass
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_close:
            try:
                self.on_close(self)
            except Exception:
                pass
