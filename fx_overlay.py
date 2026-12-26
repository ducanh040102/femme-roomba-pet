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

        # Keep fixed window dimensions to avoid expensive Win32/Tk resizes every frame!
        box_w = max(48, int(round(pet_w * 0.76)))
        box_h = 16
        cx = pet_x + pet_w / 2.0
        sx = int(round(cx - box_w / 2.0))
        sy = int(round(floor_y - box_h * 0.72))

        # Quantize oval size to 3px steps so canvas only redraws when visibly needed
        q_sw = (sw // 3) * 3
        q_sh = (sh // 2) * 2
        if self._last_geom == (box_w, box_h, sx, sy, q_sw, q_sh):
            return

        need_box_resize = (
            self._last_geom is None
            or self._last_geom[0] != box_w
            or self._last_geom[1] != box_h
        )
        need_oval_update = (
            need_box_resize
            or self._last_geom[4] != q_sw
            or self._last_geom[5] != q_sh
        )
        if need_oval_update:
            ox0 = max(1, (box_w - sw) // 2)
            oy0 = max(1, (box_h - sh) // 2)
            self.canvas.coords(self.oval, ox0, oy0, ox0 + sw, oy0 + sh)
        if need_box_resize:
            self.w, self.h = box_w, box_h
            self.canvas.configure(width=box_w, height=box_h)
            self.win.geometry(f"{box_w}x{box_h}+{sx}+{sy}")
            if not self.hwnd:
                self.hwnd = win_utils.get_tk_hwnd(self.win)
        else:
            if not (self.hwnd and win_utils.move_window_fast(self.hwnd, sx, sy)):
                self.win.geometry(f"{box_w}x{box_h}+{sx}+{sy}")
        self._last_geom = (box_w, box_h, sx, sy, q_sw, q_sh)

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
    """Ultra-lightweight pooled micro-window sparkle trail (zero full-screen GDI colorkey lag)."""

    COLORS = ("#ff8ac4", "#ffe082", "#ffffff", "#b388ff", "#80deea")
    POOL_SIZE = 10

    def __init__(self, master: tk.Misc, bounds: Tuple[int, int, int, int]) -> None:
        self.closed = False
        self.master = master
        self.bl, self.bt, self.br, self.bb = bounds
        # Pool of tiny 7x7 click-through dot windows moved via SetWindowPos (sub-0.05ms!)
        self._pool: List[Tuple[tk.Toplevel, int]] = []
        for i in range(self.POOL_SIZE):
            w = tk.Toplevel(master)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.configure(bg=self.COLORS[i % len(self.COLORS)])
            try:
                w.attributes("-alpha", 0.85)
            except Exception:
                pass
            w.geometry("7x7+-2000+-2000")
            hwnd = win_utils.get_tk_hwnd(w)
            win_utils.set_click_through(hwnd, True)
            w.withdraw()
            self._pool.append((w, hwnd))
        # Each active particle: [pool_idx, x, y, vx, vy, life]
        self.particles: List[List] = []
        self._free_indices: List[int] = list(range(self.POOL_SIZE))
        self._job: str | None = None

    def emit(self, screen_x: float, screen_y: float, count: int = 1) -> None:
        if self.closed:
            return
        for _ in range(count):
            if not self._free_indices:
                break
            idx = self._free_indices.pop()
            w, hwnd = self._pool[idx]
            px = screen_x + random.uniform(-14.0, 14.0)
            py = screen_y + random.uniform(-14.0, 14.0)
            vx = random.uniform(-1.8, 1.8)
            vy = random.uniform(-2.0, 0.8)
            try:
                w.deiconify()
                win_utils.move_window_fast(hwnd, int(px), int(py))
            except Exception:
                pass
            self.particles.append([idx, px, py, vx, vy, random.randint(10, 16)])
        if self.particles and self._job is None:
            self._job = self.master.after(16, self._tick)

    def _tick(self) -> None:
        self._job = None
        if self.closed:
            return
        alive: List[List] = []
        for p in self.particles:
            idx, x, y, vx, vy, life = p
            life -= 1
            if life <= 0:
                try:
                    self._pool[idx][0].withdraw()
                except Exception:
                    pass
                self._free_indices.append(idx)
                continue
            x += vx
            y += vy
            vy += 0.12
            win_utils.move_window_fast(self._pool[idx][1], int(x), int(y))
            p[1], p[2], p[4], p[5] = x, y, vy, life
            alive.append(p)
        self.particles = alive
        if self.particles:
            self._job = self.master.after(16, self._tick)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._job:
            try:
                self.master.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        for w, _hwnd in self._pool:
            try:
                w.destroy()
            except Exception:
                pass
        self._pool.clear()
        self.particles.clear()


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
            ("⚙", "Cài đặt", lambda: app.open_settings_window(), False),
            ("⏯", "Tạm dừng / Tiếp tục", lambda: app.toggle_pause(), False),
            (
                "⏹",
                "Dừng ở frame cuối clip",
                lambda: (
                    app.hold_last_frame_var.set(not app.hold_last_frame),
                    app.toggle_hold_last_frame(),
                ),
                bool(getattr(app, "hold_last_frame", False)),
            ),
            (
                "🎵",
                "Nhảy theo nhạc",
                lambda: (
                    app.audio_bounce_var.set(not app.audio_bounce_enabled),
                    app.toggle_audio_bounce(),
                ),
                bool(getattr(app, "audio_bounce_enabled", False)),
            ),
            ("🥃", "Thả ly rượu", lambda: app.drop_drink(), False),
            ("🍷", "Mời 1 ly rượu (+25% say)", lambda: app.serve_drink(alcohol=True), False),
            ("💧", "Uống nước giải say (-25% say)", lambda: app.serve_drink(alcohol=False), False),
            ("🎲", "Shot Roulette (2 ly)", lambda: app.open_shot_roulette(), False),
            ("🎯", "Rình bắt chuột", lambda: app.trigger_cursor_ambush(), False),
            ("🏆", "Thành tựu & Thống kê", lambda: app.open_stats_window(), False),
            ("✖", "Đóng thanh nhanh", self.close, False),
        ]
        for icon, _tip, cmd, active in actions:
            btn = tk.Button(
                frame,
                text=icon,
                command=lambda c=cmd: self._run_action(c),
                font=("Segoe UI Emoji", 10),
                bg="#E94D88" if active else "#2e233b",
                fg="#ffffff" if active else "#fff2f8",
                activebackground="#ff6fa5" if active else "#4c3563",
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


class HeartBurst:
    """Compact click-through floating heart particles right above the pet's head on headpat."""

    COLORS = ("#ff6fa5", "#ff9ec4", "#ff4d7e", "#f5c469", "#ffd6e7")
    GLYPHS = ("♥", "♡", "♥", "✦")

    def __init__(self, master: tk.Misc, center_x: float, top_y: float) -> None:
        self.closed = False
        self.w = 140
        self.h = 110
        wx = int(round(center_x - self.w / 2.0))
        wy = int(round(top_y - self.h + 18.0))

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)
        self.win.geometry(f"{self.w}x{self.h}+{wx}+{wy}")

        self.canvas = tk.Canvas(
            self.win,
            width=self.w,
            height=self.h,
            bg=CHROMA_HEX,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(hwnd, True)

        self.particles: List[List] = []
        count = random.randint(6, 8)
        for i in range(count):
            px = self.w / 2.0 + random.uniform(-34.0, 34.0)
            py = self.h - random.uniform(14.0, 30.0)
            vy = random.uniform(-2.6, -1.6)
            phase = random.uniform(0.0, math.tau)
            amp = random.uniform(0.5, 1.3)
            life = random.randint(24, 34)
            glyph = self.GLYPHS[i % len(self.GLYPHS)]
            col = random.choice(self.COLORS)
            sz = random.choice((11, 13, 15))
            item = self.canvas.create_text(
                px, py, text=glyph, fill=col, font=("Segoe UI Symbol", sz, "bold")
            )
            self.particles.append([item, px, py, vy, phase, amp, life])

        self._job: str | None = self.win.after(24, self._tick)

    def _tick(self) -> None:
        if self.closed:
            return
        alive: List[List] = []
        for p in self.particles:
            item, x, y, vy, phase, amp, life = p
            life -= 1
            if life <= 0:
                self.canvas.delete(item)
                continue
            phase += 0.25
            x += math.sin(phase) * amp
            y += vy
            self.canvas.coords(item, x, y)
            p[1], p[2], p[4], p[6] = x, y, phase, life
            alive.append(p)
        self.particles = alive
        if self.particles:
            self._job = self.win.after(24, self._tick)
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
