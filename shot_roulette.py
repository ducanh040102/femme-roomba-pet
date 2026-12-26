"""Minimalist in-place 2-glass mystery shot interaction directly above Femme Soule's hands."""

from __future__ import annotations

import math
import os
import random
import tkinter as tk
from typing import Callable, List

from PIL import Image, ImageTk

import confetti
import sound_fx

CHROMA_HEX = "#010203"
CHROMA_RGB = (1, 2, 3)


def _to_chroma_photo(rgba: Image.Image, target_h: int) -> ImageTk.PhotoImage:
    w, h = rgba.size
    sc = target_h / max(1, h)
    nw = max(1, int(round(w * sc)))
    nh = max(1, int(round(target_h)))
    resized = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (nw, nh), CHROMA_RGB)
    sp = resized.load()
    op = out.load()
    for y in range(nh):
        for x in range(nw):
            r, g, b, a = sp[x, y]
            if a < 128:
                op[x, y] = CHROMA_RGB
            elif (r, g, b) == CHROMA_RGB:
                op[x, y] = (1, 2, 4)
            else:
                op[x, y] = (r, g, b)
    return ImageTk.PhotoImage(out)


class ShotRouletteWindow:
    """Borderless transparent 2-glass inline mystery game right above Femme's hands.

    Both glasses start HIDDEN (mystery '?'). Pick one at random — both reveal their
    true level! Picking the glass with LESS liquid wins!
    """

    def __init__(self, app, on_close: Callable[[], None] | None = None) -> None:
        self.app = app
        self.on_close = on_close
        self.closed = False
        self.revealed = False
        self._bob_job: str | None = None
        self._timeout_job: str | None = None
        self._reveal_job: str | None = None
        self._phase = 0.0

        pet = app.main_pet
        proposal_entry = app.proposal_entry
        if proposal_entry is not None:
            pet.start_reaction("click", forced_entry=proposal_entry)
            pet.reaction_loops_left = 999

        # Randomly hide the LESS liquid glass on left (0) or right (1)
        self.low_side = random.choice((0, 1))
        self.glass_h = max(58, min(92, int(round(app.target_height * 0.64))))
        self.glass_h_hover = int(round(self.glass_h * 1.14))

        assets_dir = os.path.join(app.script_dir, "assets")
        mystery_img = Image.open(os.path.join(assets_dir, "shot_mystery.png")).convert("RGBA")
        full_img = Image.open(os.path.join(assets_dir, "shot_full.png")).convert("RGBA")
        low_img = Image.open(os.path.join(assets_dir, "shot_low.png")).convert("RGBA")

        self.photos_mystery = [
            _to_chroma_photo(mystery_img, self.glass_h),
            _to_chroma_photo(mystery_img, self.glass_h),
        ]
        self.photos_mystery_hover = [
            _to_chroma_photo(mystery_img, self.glass_h_hover),
            _to_chroma_photo(mystery_img, self.glass_h_hover),
        ]
        self.photos_revealed = [
            _to_chroma_photo(low_img if self.low_side == 0 else full_img, self.glass_h),
            _to_chroma_photo(low_img if self.low_side == 1 else full_img, self.glass_h),
        ]
        self.photos_revealed_pick = [
            _to_chroma_photo(low_img if self.low_side == 0 else full_img, self.glass_h_hover),
            _to_chroma_photo(low_img if self.low_side == 1 else full_img, self.glass_h_hover),
        ]

        self.glass_wins: List[tk.Toplevel] = []
        self.glass_lbls: List[tk.Label] = []
        self.hovered = [False, False]
        self.picked_side: int | None = None

        for side in (0, 1):
            w = tk.Toplevel(app.root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.configure(bg=CHROMA_HEX)
            w.wm_attributes("-transparentcolor", CHROMA_HEX)
            lbl = tk.Label(
                w,
                image=self.photos_mystery[side],
                bg=CHROMA_HEX,
                bd=0,
                highlightthickness=0,
                cursor="hand2",
            )
            lbl.pack()
            lbl.bind("<ButtonRelease-1>", lambda _e, s=side: self._pick(s))
            lbl.bind("<Button-3>", lambda _e: self.close(resume_pet=True))
            lbl.bind("<Enter>", lambda _e, s=side: self._set_hover(s, True))
            lbl.bind("<Leave>", lambda _e, s=side: self._set_hover(s, False))
            w.bind("<Escape>", lambda _e: self.close(resume_pet=True))
            self.glass_wins.append(w)
            self.glass_lbls.append(lbl)

        self.win = self.glass_wins[0]
        self._position_glasses()
        self._bob_step()
        self._timeout_job = self.app.root.after(12000, lambda: self.close(resume_pet=True))

    def _active_photo(self, side: int) -> ImageTk.PhotoImage:
        if self.revealed:
            if side == self.picked_side:
                return self.photos_revealed_pick[side]
            return self.photos_revealed[side]
        return self.photos_mystery_hover[side] if self.hovered[side] else self.photos_mystery[side]

    def _set_hover(self, side: int, is_on: bool) -> None:
        if self.closed or self.revealed:
            return
        self.hovered[side] = is_on
        self.glass_lbls[side].configure(image=self._active_photo(side))
        self._position_glasses()

    def _position_glasses(self) -> None:
        if self.closed:
            return
        pet = self.app.main_pet
        bl, bt, br, bb = self.app.get_bounds()
        cx = pet.x + pet.pet_w / 2.0
        spread = max(56.0, pet.pet_w * 0.44)
        base_y = pet.y - self.glass_h * 0.42
        if base_y < bt + 8:
            base_y = pet.y + pet.pet_h - 6

        for side in (0, 1):
            photo = self._active_photo(side)
            gw, gh = photo.width(), photo.height()
            bob = 0.0 if self.revealed else math.sin(self._phase + side * math.pi) * 4.0
            gx = cx + (-spread if side == 0 else spread) - gw / 2.0
            gy = base_y + bob - (gh - self.glass_h) / 2.0
            gx = max(float(bl + 4), min(gx, float(br - gw - 4)))
            gy = max(float(bt + 4), min(gy, float(bb - gh - 4)))
            self.glass_wins[side].geometry(f"{gw}x{gh}+{int(gx)}+{int(gy)}")

    def _bob_step(self) -> None:
        if self.closed or self.revealed:
            return
        self._phase += 0.14
        self._position_glasses()
        self._bob_job = self.app.root.after(30, self._bob_step)

    def _pick(self, side: int) -> None:
        if self.closed or self.revealed:
            return
        self.revealed = True
        self.picked_side = side
        if self._timeout_job:
            try:
                self.app.root.after_cancel(self._timeout_job)
            except Exception:
                pass
            self._timeout_job = None

        # Reveal BOTH glasses so the user clearly sees which one had less!
        for s in (0, 1):
            self.glass_lbls[s].configure(image=self._active_photo(s))
        self._position_glasses()

        # Pause ~950ms on the reveal, then resolve outcome!
        self._reveal_job = self.app.root.after(950, lambda: self._resolve(side))

    def _resolve(self, side: int) -> None:
        if self.closed:
            return
        won = side == self.low_side
        pet = self.app.main_pet
        cx = pet.x + pet.pet_w / 2.0
        cy = pet.y + pet.pet_h / 2.0
        bounds = self.app.get_bounds()

        self.close(resume_pet=False)

        if won:
            self.app.roulette_streak += 1
            self.app.roulette_best = max(self.app.roulette_best, self.app.roulette_streak)
            self.app.record_stat("roulette_wins")
            # Player won (chose water/low) -> Femme drinks strong alcohol (Drink A2/B2/C2)
            will_waste = self.app.drunk_enabled and (self.app.drunk_level + 25) >= 100
            if not will_waste:
                alc_entry = self.app.pick_random_entry(
                    self.app.drink_pool("alcohol"), pet.last_click_id, bag_key="drink_alcohol"
                )
                if alc_entry is not None:
                    pet.start_reaction("corner", forced_entry=alc_entry)
            self.app.add_drunk(25, trigger_wasted=True)
            if self.app.corner_confetti:
                confetti.ConfettiBurst(self.app.root, cx, cy, bounds)
            self.app.speak_event(pet, "roulette_win", fallback_quote="win")
        else:
            self.app.roulette_streak = 0
            # Femme won (got water/low) -> Femme drinks water (Drink A1/B1/C1) & sobers slightly
            water_entry = self.app.pick_random_entry(
                self.app.drink_pool("water"), pet.last_click_id, bag_key="drink_water"
            )
            if water_entry is not None:
                pet.start_reaction("corner", forced_entry=water_entry)
            self.app.add_drunk(-10, trigger_wasted=False)
            self.app.speak_event(pet, "roulette_lose", fallback_quote="lose")

        self.app.save_config()

    def _say_custom(self, pet, text: str) -> None:
        import speech

        pet.close_bubble()

        def _anchor():
            return (pet.x, pet.y, pet.pet_w, pet.pet_h, self.app.get_bounds())

        def _on_close(b):
            if pet.active_bubble is b:
                pet.active_bubble = None

        pet.active_bubble = speech.SpeechBubble(
            self.app.root, text, _anchor, on_close=_on_close
        )

    def _update_status_bars(self) -> None:
        pass

    def close(self, resume_pet: bool = True) -> None:
        if self.closed:
            return
        self.closed = True
        for job in (self._bob_job, self._timeout_job, self._reveal_job):
            if job:
                try:
                    self.app.root.after_cancel(job)
                except Exception:
                    pass
        for w in self.glass_wins:
            try:
                w.destroy()
            except Exception:
                pass
        self.glass_wins.clear()
        if resume_pet and self.app.main_pet.alive and self.app.main_pet.reaction_mode is not None:
            self.app.main_pet.exit_reaction()
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass
