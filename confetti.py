"""Transparent click-through confetti burst popup for DVD corner hits."""

from __future__ import annotations

import math
import random
import tkinter as tk
from typing import List, Tuple

import win_utils

CHROMA_HEX = "#010203"
COLORS = [
    "#ff6fa5",  # Femme pink
    "#ff3d81",  # Hot magenta
    "#ffd166",  # Gold
    "#7bdff2",  # Cyan
    "#c77dff",  # Lavender
    "#fff3b0",  # Cream
    "#ff9f1c",  # Orange
]


class ConfettiBurst:
    """Short-lived transparent overlay bursting colorful confetti particles."""

    def __init__(self, master: tk.Misc, cx: float, cy: float, bounds: Tuple[int, int, int, int]) -> None:
        win_w, win_h = 340, 340
        bl, bt, br, bb = bounds
        wx = int(max(bl, min(cx - win_w / 2, br - win_w)))
        wy = int(max(bt, min(cy - win_h / 2, bb - win_h)))
        local_cx = cx - wx
        local_cy = cy - wy

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)
        self.win.geometry(f"{win_w}x{win_h}+{wx}+{wy}")

        self.canvas = tk.Canvas(
            self.win, width=win_w, height=win_h, bg=CHROMA_HEX, highlightthickness=0, bd=0
        )
        self.canvas.pack()

        hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(hwnd, True)

        self.particles: List[dict] = []
        for _ in range(44):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(3.2, 9.8)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed - 3.0
            sz = random.randint(5, 10)
            color = random.choice(COLORS)
            if random.random() < 0.65:
                item = self.canvas.create_rectangle(
                    local_cx, local_cy, local_cx + sz, local_cy + sz * 0.65,
                    fill=color, outline="",
                )
            else:
                item = self.canvas.create_oval(
                    local_cx, local_cy, local_cx + sz, local_cy + sz,
                    fill=color, outline="",
                )
            self.particles.append({"item": item, "vx": vx, "vy": vy})

        self.ticks = 0
        self.max_ticks = 48  # ~1.3s
        self._step()

    def _step(self) -> None:
        self.ticks += 1
        if self.ticks >= self.max_ticks:
            try:
                self.win.destroy()
            except Exception:
                pass
            return

        for p in self.particles:
            p["vy"] += 0.34  # gravity
            p["vx"] *= 0.96  # drag
            self.canvas.move(p["item"], p["vx"], p["vy"])

        try:
            self.win.after(26, self._step)
        except Exception:
            pass
