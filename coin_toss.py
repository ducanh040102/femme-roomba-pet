"""Gothic-bar styled Coin Toss minigame popup for Femme Soule Roomba Pet."""

from __future__ import annotations

import os
import random
import tkinter as tk
from typing import Callable, List

from PIL import Image, ImageTk

import confetti
import win_utils

BG_OUTER = "#0B0910"
BG_PANEL = "#13101B"
BG_BTN = "#261F36"
BG_BTN_HOVER = "#352A4A"
BORDER_GOTHIC = "#4A3B5C"
BORDER_BRIGHT = "#F06292"
ACCENT = "#E94D88"
ACCENT_HOVER = "#FF6FA5"
TEXT_MAIN = "#F5EFF8"
TEXT_SUB = "#A79AB8"
TEXT_GOLD = "#F5C469"


class CoinTossWindow:
    """Borderless gothic-bar Coin Toss (Heads / Tails) popup positioned above Femme Soule."""

    def __init__(self, app, on_close: Callable[[], None] | None = None) -> None:
        self.app = app
        self.on_close_cb = on_close
        self.closed = False
        self.flipping = False
        self.finished = False
        self._flip_job: str | None = None
        self._close_job: str | None = None
        self._flip_step = 0
        self._picked: str | None = None
        self._result: str | None = None
        self._preview_frames: List[ImageTk.PhotoImage] = []
        self._frame_idx = 0

        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=BG_OUTER)
        self.win.bind("<Escape>", lambda _e: self.close())

        outer = tk.Frame(
            self.win,
            bg=BG_PANEL,
            padx=12,
            pady=10,
            highlightthickness=2,
            highlightbackground=BORDER_BRIGHT,
        )
        outer.pack()

        # Header
        hdr = tk.Frame(outer, bg=BG_PANEL)
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text="✦  TUNG ĐỒNG XU  ✦",
            font=("Georgia", 10, "bold"),
            bg=BG_PANEL,
            fg=TEXT_GOLD,
        ).pack(side="left", padx=(0, 12))
        tk.Button(
            hdr,
            text="✖",
            font=("Segoe UI", 8, "bold"),
            bg=BG_PANEL,
            fg=TEXT_SUB,
            activebackground=ACCENT,
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=5,
            pady=1,
            cursor="hand2",
            command=self.close,
        ).pack(side="right")

        tk.Frame(outer, bg=BORDER_GOTHIC, height=1).pack(fill="x", pady=(6, 8))

        # Coin preview area (uses Darling_Trick_CoinToss.webp if available, plus animated gold coin canvas)
        self._load_preview_frames()
        self.coin_canvas = tk.Canvas(
            outer, width=116, height=76, bg=BG_PANEL, highlightthickness=0, bd=0
        )
        self.coin_canvas.pack(pady=(0, 6))
        self._draw_coin_face("?", width_scale=1.0, glow=BORDER_GOTHIC)

        self.status_lbl = tk.Label(
            outer,
            text="Chọn mặt Sấp hoặc Ngửa!",
            font=("Segoe UI", 9, "bold"),
            bg=BG_PANEL,
            fg=TEXT_MAIN,
        )
        self.status_lbl.pack(pady=(0, 8))

        # Two choice buttons
        btn_row = tk.Frame(outer, bg=BG_PANEL)
        btn_row.pack(fill="x")
        self.btn_heads = tk.Button(
            btn_row,
            text="🪙 Mặt Sấp (Heads)",
            font=("Segoe UI", 8, "bold"),
            bg=BG_BTN,
            fg=TEXT_MAIN,
            activebackground=ACCENT,
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=10,
            pady=6,
            cursor="hand2",
            command=lambda: self._choose("heads"),
        )
        self.btn_heads.pack(side="left", padx=(0, 4))

        self.btn_tails = tk.Button(
            btn_row,
            text="✨ Mặt Ngửa (Tails)",
            font=("Segoe UI", 8, "bold"),
            bg=BG_BTN,
            fg=TEXT_MAIN,
            activebackground=ACCENT,
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=10,
            pady=6,
            cursor="hand2",
            command=lambda: self._choose("tails"),
        )
        self.btn_tails.pack(side="left", padx=(4, 0))

        self.win.update_idletasks()
        self.w = self.win.winfo_reqwidth()
        self.h = self.win.winfo_reqheight()
        self._position_above_pet()

    def _load_preview_frames(self) -> None:
        path = os.path.join(
            self.app.script_dir, "library", "darling", "Darling_Trick_CoinToss.webp"
        )
        if not os.path.isfile(path):
            return
        try:
            im = Image.open(path)
            n = getattr(im, "n_frames", 1)
            step = max(1, n // 12)
            for i in range(0, n, step):
                im.seek(i)
                fr = im.convert("RGBA")
                fr.thumbnail((110, 72), Image.Resampling.LANCZOS)
                bg = Image.new("RGBA", fr.size, (19, 16, 27, 255))
                bg.alpha_composite(fr)
                self._preview_frames.append(ImageTk.PhotoImage(bg))
        except Exception:
            self._preview_frames.clear()

    def _draw_coin_face(
        self, symbol: str, width_scale: float = 1.0, glow: str = TEXT_GOLD
    ) -> None:
        self.coin_canvas.delete("all")
        cx, cy = 58, 38
        rx = max(4, int(round(28 * width_scale)))
        ry = 28
        self.coin_canvas.create_oval(
            cx - rx - 3, cy - ry - 3, cx + rx + 3, cy + ry + 3, outline=glow, width=2
        )
        self.coin_canvas.create_oval(
            cx - rx, cy - ry, cx + rx, cy + ry, fill="#D9A441", outline="#FFF0B8", width=2
        )
        if width_scale > 0.35:
            self.coin_canvas.create_text(
                cx, cy, text=symbol, font=("Georgia", 13, "bold"), fill="#2B1C06"
            )

    def _position_above_pet(self) -> None:
        pet = self.app.main_pet
        bl, bt, br, bb = self.app.get_bounds()
        cx = pet.x + pet.pet_w / 2.0
        wx = int(round(max(bl + 8, min(cx - self.w / 2.0, br - self.w - 8))))
        wy = int(round(pet.y - self.h - 12))
        if wy < bt + 8:
            wy = int(round(min(bb - self.h - 8, pet.y + pet.pet_h + 12)))
        self.win.geometry(f"{self.w}x{self.h}+{wx}+{wy}")

    def _choose(self, side: str) -> None:
        if self.closed or self.flipping or self.finished:
            return
        self.flipping = True
        self._picked = side
        self._result = random.choice(("heads", "tails"))
        self.btn_heads.configure(state="disabled", bg="#1B1626", fg="#6D637A")
        self.btn_tails.configure(state="disabled", bg="#1B1626", fg="#6D637A")
        self.status_lbl.configure(text="Đang tung đồng xu...", fg=TEXT_GOLD)
        self.app.play_sfx_event("cointoss", cooldown=0.0)
        self._flip_step = 0
        self._animate_flip()

    def _animate_flip(self) -> None:
        if self.closed:
            return
        total_steps = 14
        if self._flip_step < total_steps:
            self._flip_step += 1
            if self._preview_frames:
                self.coin_canvas.delete("all")
                fr = self._preview_frames[self._frame_idx % len(self._preview_frames)]
                self._frame_idx += 1
                self.coin_canvas.create_image(58, 38, image=fr)
            else:
                import math
                sc = abs(math.cos(self._flip_step * 0.55))
                sym = "S" if (self._flip_step % 2 == 0) else "N"
                self._draw_coin_face(sym, width_scale=max(0.12, sc), glow=BORDER_BRIGHT)
            self._flip_job = self.win.after(46, self._animate_flip)
            return

        self._reveal()

    def _reveal(self) -> None:
        if self.closed:
            return
        self.flipping = False
        self.finished = True
        won = self._picked == self._result
        face_sym = "SẤP" if self._result == "heads" else "NGỬA"
        self._draw_coin_face(
            face_sym,
            width_scale=1.0,
            glow="#7CFF9B" if won else "#FF6B81",
        )
        if won:
            self.status_lbl.configure(text=f"Ra mặt {face_sym}! Bạn THẮNG! 🎉", fg="#7CFF9B")
        else:
            self.status_lbl.configure(text=f"Ra mặt {face_sym}! Bạn THUA rồi~", fg="#FF7E96")

        self.app.play_sfx_event("cointoss_done", cooldown=0.0)
        pet = self.app.main_pet
        if pet and pet.alive:
            cx = pet.x + pet.pet_w / 2.0
            cy = pet.y + pet.pet_h / 2.0
            bounds = self.app.get_bounds()
            if won:
                if self.app.corner_confetti:
                    confetti.ConfettiBurst(self.app.root, cx, cy, bounds)
                if self.app.cheers_entry is not None:
                    pet.start_reaction("corner", forced_entry=self.app.cheers_entry)
                self.app.speak_event(pet, "cheers", fallback_quote="win")
            else:
                lose_entry = self.app.victory_entry or self.app.cheers_entry
                if lose_entry is not None:
                    pet.start_reaction("click", forced_entry=lose_entry)
                self.app.speak_event(pet, "roulette_lose", fallback_quote="lose")

        self._close_job = self.win.after(1800, self.close)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        for attr in ("_flip_job", "_close_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.win.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_close_cb:
            self.on_close_cb()
