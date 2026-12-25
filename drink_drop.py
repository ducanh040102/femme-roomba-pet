"""Dropped shot glass prop that falls onto the taskbar for Femme Soule to chase and drink."""

from __future__ import annotations

import os
import time
import tkinter as tk
from typing import Tuple

from PIL import Image, ImageTk

import win_utils

CHROMA_HEX = "#010203"


class DroppedDrink:
    """Transparent click-through shot glass that drops onto the taskbar."""

    def __init__(
        self,
        master: tk.Misc,
        asset_path: str,
        start_x: float,
        start_y: float,
        bounds: Tuple[int, int, int, int],
        on_close=None,
    ) -> None:
        self.master = master
        self.bounds = bounds
        self.on_close = on_close
        self.closed = False
        self.settled = False
        self._job: str | None = None

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)

        # Load shot_full.png scaled cleanly to ~46px tall
        self.w = 40
        self.h = 46
        self._photo: ImageTk.PhotoImage | None = None
        if asset_path and os.path.isfile(asset_path):
            try:
                im = Image.open(asset_path).convert("RGBA")
                scale = 46.0 / max(1, im.height)
                nw = max(16, int(round(im.width * scale)))
                nh = max(16, int(round(im.height * scale)))
                im = im.resize((nw, nh), Image.Resampling.LANCZOS)
                # Matte semi-transparent edges cleanly onto chroma key
                bg = Image.new("RGBA", (nw, nh), (1, 2, 3, 255))
                bg.alpha_composite(im)
                self._photo = ImageTk.PhotoImage(bg.convert("RGB"))
                self.w, self.h = nw, nh
            except Exception:
                self._photo = None

        if self._photo is not None:
            self.lbl = tk.Label(
                self.win, image=self._photo, bg=CHROMA_HEX, bd=0, highlightthickness=0
            )
            self.lbl.pack()
        else:
            self.lbl = tk.Label(
                self.win,
                text="🥃",
                font=("Segoe UI Emoji", 24),
                bg=CHROMA_HEX,
                fg="#ffaa44",
                bd=0,
            )
            self.lbl.pack()

        self.hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(self.hwnd, True)

        bl, bt, br, bb = bounds
        self.x = max(float(bl + 20), min(float(start_x - self.w / 2.0), float(br - self.w - 20)))
        self.y = max(float(bt + 10), min(float(start_y - self.h / 2.0), float(bb - self.h)))
        self.floor_y = float(bb - self.h)
        self.vy = 0.0
        self._last_ts = time.perf_counter()
        self._placed = False

        self._place()
        self._tick()

    @property
    def center_x(self) -> float:
        return self.x + self.w / 2.0

    @property
    def center_y(self) -> float:
        return self.y + self.h / 2.0

    def _place(self) -> None:
        if self.closed:
            return
        ix = int(round(self.x))
        iy = int(round(self.y))
        if self._placed and self.hwnd:
            if win_utils.move_window_fast(self.hwnd, ix, iy):
                return
        self.win.geometry(f"{self.w}x{self.h}+{ix}+{iy}")
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._placed = True

    def _tick(self) -> None:
        if self.closed:
            return
        now = time.perf_counter()
        dt = max(0.004, min(0.045, now - self._last_ts))
        self._last_ts = now

        if not self.settled:
            prev_vy = self.vy
            self.vy += 2600.0 * dt
            self.y += 0.5 * (prev_vy + self.vy) * dt
            if self.y >= self.floor_y:
                self.y = self.floor_y
                if abs(self.vy) > 220.0:
                    self.vy = -abs(self.vy) * 0.36
                else:
                    self.vy = 0.0
                    self.settled = True
            self._place()
            if not self.settled:
                self._job = self.win.after(14, self._tick)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._job:
            try:
                self.win.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_close:
            try:
                self.on_close(self)
            except Exception:
                pass
