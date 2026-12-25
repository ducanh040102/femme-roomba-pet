"""Visual polish overlays: soft ground shadow, throw sparkle trail, dizzy halo, and Mini HUD."""

from __future__ import annotations

import math
import random
import tkinter as tk
from typing import Callable, List, Tuple

import win_utils

CHROMA_HEX = "#010203"


class GroundShadow:
    """Subtle translucent elliptical shadow anchored under a pet on the floor/taskbar."""

    def __init__(self, master: tk.Misc) -> None:
        self.closed = False
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)
        try:
            self.win.attributes("-alpha", 0.30)
        except Exception:
            pass

        self.w = 76
        self.h = 16
        self.canvas = tk.Canvas(
            self.win,
            width=self.w,
            height=self.h,
            bg=CHROMA_HEX,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.oval = self.canvas.create_oval(
            4, 2, self.w - 4, self.h - 2, fill="#0b0712", outline=""
        )

        self.hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(self.hwnd, True)
        self._last_geom: Tuple[int, int, int, int] | None = None
        self._visible = True

    def update_for_pet(
        self,
        pet_x: float,
        pet_y: float,
        pet_w: int,
        pet_h: int,
        floor_y: float,
        visible: bool = True,
    ) -> None:
        if self.closed:
            return
        if not visible:
            if self._visible:
                self._visible = False
                try:
                    self.win.withdraw()
                except Exception:
                    pass
            return

        if not self._visible:
            self._visible = True
            try:
                self.win.deiconify()
                self.win.attributes("-topmost", True)
            except Exception:
                pass

        # Shrink shadow gently as pet rises above the floor (dragging / throwing)
        height_above = max(0.0, floor_y - (pet_y + pet_h))
        scale = max(0.35, 1.0 - height_above / 650.0)
        sw = max(24, int(round(pet_w * 0.72 * scale)))
        sh = max(8, int(round(13 * scale)))

        cx = pet_x + pet_w / 2.0
        sx = int(round(cx - sw / 2.0))
        sy = int(round(floor_y - sh * 0.72))

        if self._last_geom == (sw, sh, sx, sy):
            return

        size_changed = self._last_geom is None or self._last_geom[0] != sw or self._last_geom[1] != sh
        if size_changed:
            self.w, self.h = sw, sh
            self.canvas.configure(width=sw, height=sh)
            self.canvas.coords(self.oval, 2, 1, max(4, sw - 2), max(3, sh - 1))
            self.win.geometry(f"{sw}x{sh}+{sx}+{sy}")
            if not self.hwnd:
                self.hwnd = win_utils.get_tk_hwnd(self.win)
        else:
            if not (self.hwnd and win_utils.move_window_fast(self.hwnd, sx, sy)):
                self.win.geometry(f"{sw}x{sh}+{sx}+{sy}")
        self._last_geom = (sw, sh, sx, sy)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except Exception:
            pass


class DizzyHalo:
    """Animated orbiting dizzy stars floating above the pet while shaken."""

    def __init__(self, master: tk.Misc) -> None:
        self.closed = False
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)

        self.w = 88
        self.h = 34
        self.canvas = tk.Canvas(
            self.win,
            width=self.w,
            height=self.h,
            bg=CHROMA_HEX,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        self.hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(self.hwnd, True)

        self._phase = 0.0
        self._job: str | None = None
        self._last_pos: Tuple[int, int] | None = None
        self._stars = [
            self.canvas.create_text(0, 0, text="★", font=("Segoe UI", 12, "bold"), fill="#ffe066"),
            self.canvas.create_text(0, 0, text="✦", font=("Segoe UI", 11, "bold"), fill="#ff7eb6"),
            self.canvas.create_text(0, 0, text="★", font=("Segoe UI", 10, "bold"), fill="#8be9fd"),
        ]
        self._animate()

    def follow(self, pet_x: float, pet_y: float, pet_w: int) -> None:
        if self.closed:
            return
        ix = int(round(pet_x + pet_w / 2.0 - self.w / 2.0))
        iy = int(round(pet_y - self.h + 4))
        if self._last_pos == (ix, iy):
            return
        if self._last_pos is not None and self.hwnd:
            if win_utils.move_window_fast(self.hwnd, ix, iy):
                self._last_pos = (ix, iy)
                return
        self.win.geometry(f"{self.w}x{self.h}+{ix}+{iy}")
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._last_pos = (ix, iy)

    def _animate(self) -> None:
        if self.closed:
            return
        self._phase += 0.28
        cx, cy = self.w / 2.0, self.h / 2.0 + 2
        rx, ry = 30.0, 9.0
        for idx, item in enumerate(self._stars):
            ang = self._phase + idx * (math.tau / len(self._stars))
            sx = cx + math.cos(ang) * rx
            sy = cy + math.sin(ang) * ry
            self.canvas.coords(item, sx, sy)
        self._job = self.win.after(24, self._animate)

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


class ThrowSparkleTrail:
    """Click-through transparent sparkle trail overlay that auto-closes when particles fade."""

    COLORS = ("#ff8ac4", "#ffe082", "#ffffff", "#b388ff", "#80deea")

    def __init__(self, master: tk.Misc, bounds: Tuple[int, int, int, int]) -> None:
        self.closed = False
        self.bl, self.bt, self.br, self.bb = bounds
        w = max(100, self.br - self.bl)
        h = max(100, self.bb - self.bt)

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)
        self.win.geometry(f"{w}x{h}+{self.bl}+{self.bt}")

        self.canvas = tk.Canvas(
            self.win, width=w, height=h, bg=CHROMA_HEX, highlightthickness=0, bd=0
        )
        self.canvas.pack()

        hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(hwnd, True)

        # Each particle: [item_id, x, y, vx, vy, life, max_life, radius]
        self.particles: List[List] = []
        self._job: str | None = None
        self._tick()

    def emit(self, screen_x: float, screen_y: float, count: int = 2) -> None:
        if self.closed:
            return
        lx = screen_x - self.bl
        ly = screen_y - self.bt
        for _ in range(count):
            if len(self.particles) >= 48:
                break
            r = random.uniform(2.5, 5.2)
            px = lx + random.uniform(-12.0, 12.0)
            py = ly + random.uniform(-12.0, 12.0)
            vx = random.uniform(-1.6, 1.6)
            vy = random.uniform(-1.8, 0.8)
            col = random.choice(self.COLORS)
            item = self.canvas.create_oval(
                px - r, py - r, px + r, py + r, fill=col, outline=""
            )
            life = random.randint(12, 20)
            self.particles.append([item, px, py, vx, vy, life, life, r])

    def _tick(self) -> None:
        if self.closed:
            return
        alive: List[List] = []
        for p in self.particles:
            item, x, y, vx, vy, life, max_life, r = p
            life -= 1
            if life <= 0:
                self.canvas.delete(item)
                continue
            x += vx
            y += vy
            vy += 0.08
            frac = life / max_life
            nr = max(0.8, r * frac)
            self.canvas.coords(item, x - nr, y - nr, x + nr, y + nr)
            p[1], p[2], p[4], p[5] = x, y, vy, life
            alive.append(p)
        self.particles = alive
        if self.particles:
            self._job = self.win.after(20, self._tick)
        else:
            self.close()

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


class QuickHud:
    """Compact floating quick-action toolbar anchored above Femme Soule."""

    def __init__(
        self,
        app,
        anchor_fn: Callable[[], Tuple[float, float, int, int, Tuple[int, int, int, int]]],
        on_close: Callable[["QuickHud"], None] | None = None,
    ) -> None:
        self.app = app
        self.anchor_fn = anchor_fn
        self.on_close = on_close
        self.closed = False
        self._auto_job: str | None = None
        self._pos_job: str | None = None

        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#201829")
        try:
            self.win.attributes("-alpha", 0.94)
        except Exception:
            pass

        frame = tk.Frame(
            self.win,
            bg="#201829",
            padx=5,
            pady=4,
            highlightthickness=1,
            highlightbackground="#ff7eb6",
        )
        frame.pack()

        actions = [
            ("⏯", "Tạm dừng / Tiếp tục", lambda: app.toggle_pause()),
            ("🥃", "Thả ly rượu", lambda: app.drop_drink()),
            ("🎲", "Shot Roulette (2 ly)", lambda: app.open_shot_roulette()),
            ("🎯", "Rình bắt chuột", lambda: app.trigger_cursor_ambush()),
            ("🏆", "Thành tựu & Thống kê", lambda: app.open_stats_window()),
            ("✖", "Đóng thanh nhanh", self.close),
        ]
        for icon, _tip, cmd in actions:
            btn = tk.Button(
                frame,
                text=icon,
                command=lambda c=cmd: self._run_action(c),
                font=("Segoe UI Emoji", 10),
                bg="#2e233b",
                fg="#fff2f8",
                activebackground="#4c3563",
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                padx=6,
                pady=2,
                cursor="hand2",
            )
            btn.pack(side="left", padx=2)

        self.win.bind("<Enter>", lambda _e: self._cancel_autoclose())
        self.win.bind("<Leave>", lambda _e: self._schedule_autoclose(2400))

        self.win.update_idletasks()
        self.w = self.win.winfo_reqwidth()
        self.h = self.win.winfo_reqheight()
        self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._last_pos: Tuple[int, int] | None = None

        self.reposition()
        self._schedule_autoclose(4500)
        self._track_step()

    def _run_action(self, fn: Callable[[], None]) -> None:
        if fn is self.close:
            self.close()
            return
        try:
            fn()
        finally:
            self.close()

    def _cancel_autoclose(self) -> None:
        if self._auto_job:
            try:
                self.win.after_cancel(self._auto_job)
            except Exception:
                pass
            self._auto_job = None

    def _schedule_autoclose(self, ms: int) -> None:
        self._cancel_autoclose()
        if not self.closed:
            self._auto_job = self.win.after(ms, self.close)

    def reposition(self) -> None:
        if self.closed:
            return
        px, py, pw, ph, (bl, bt, br, bb) = self.anchor_fn()
        cx = px + pw / 2.0
        wx = int(round(max(bl + 6, min(cx - self.w / 2.0, br - self.w - 6))))
        wy = int(round(py - self.h - 8))
        if wy < bt + 6:
            wy = int(round(min(bb - self.h - 6, py + ph + 8)))
        if self._last_pos == (wx, wy):
            return
        if self._last_pos is not None and self.hwnd:
            if win_utils.move_window_fast(self.hwnd, wx, wy):
                self._last_pos = (wx, wy)
                return
        self.win.geometry(f"{self.w}x{self.h}+{wx}+{wy}")
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._last_pos = (wx, wy)

    def _track_step(self) -> None:
        if self.closed:
            return
        self.reposition()
        self._pos_job = self.win.after(20, self._track_step)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self._cancel_autoclose()
        if self._pos_job:
            try:
                self.win.after_cancel(self._pos_job)
            except Exception:
                pass
            self._pos_job = None
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_close:
            try:
                self.on_close(self)
            except Exception:
                pass
