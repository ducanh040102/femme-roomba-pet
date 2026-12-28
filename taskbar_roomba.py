"""Desktop Roomba Pet: Femme Soule desktop companion with 4-edge slide, DVD bounce,
follow-mouse, window perching, multi-monitor support, clone army, SFX/music, confetti,
and click-through + Windows System Tray icon."""

from __future__ import annotations

from collections import OrderedDict, deque
import datetime
import gc
import glob
import json
import math
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Dict, List, Set, Tuple

from PIL import Image, ImageChops, ImageOps, ImageSequence, ImageTk

import audio_meter
import coin_toss
import confetti
import drink_drop
import fx_overlay
import settings_ui
import shot_roulette
import sound_fx
import speech
import stats_ui
import updater
import win_utils

CHROMA_HEX = "#010203"
CHROMA_RGB = (1, 2, 3)

VALID_EDGES = ("bottom", "left", "top", "right")
VALID_MODES = (
    "bottom",
    "top",
    "left",
    "right",
    "perimeter",
    "dvd",
    "follow_mouse",
    "window_perch",
)
VALID_DIRS = ("cw", "ccw", "bounce")
VALID_AUDIO_MODES = ("normal", "pause_on_other_app", "mute")
IDLE_RANGES = {
    "often": (4.0, 9.0),
    "medium": (8.0, 18.0),
    "rare": (20.0, 40.0),
}
CW_NEXT = {"bottom": "left", "left": "top", "top": "right", "right": "bottom"}
CCW_NEXT = {"bottom": "right", "right": "top", "top": "left", "left": "bottom"}

MAX_CACHED_CLIPS = 3
MAX_CLIP_CACHE_BYTES = 18 * 1024 * 1024
MAX_CLONES = 25
CONFIG_NAME = "config.json"

# Tray command IDs
CMD_TOGGLE_CLICK_THROUGH = 1001
CMD_TOGGLE_PAUSE = 1002
CMD_SPAWN_5 = 1003
CMD_CLEAR_CLONES = 1004
CMD_TOGGLE_MUSIC = 1005
CMD_RESET_DEFAULTS = 1006
CMD_QUIT = 1007
CMD_TOGGLE_HIDE = 1008
CMD_DROP_DRINK = 1009
CMD_OPEN_SETTINGS = 1010
CMD_OPEN_STATS = 1011
CMD_RING_BELL = 1012
CMD_OPEN_ROULETTE = 1013
CMD_OPEN_COIN_TOSS = 1014
CMD_NEXT_BGM = 1015
CMD_SNAP_ALL = 1016


def strip_corner_background(img: Image.Image, tolerance: int = 28) -> Image.Image:
    """Edge-connected flood-fill background removal preserving interior highlights/eyes."""
    rgba = img.convert("RGBA")
    pixels = rgba.load()
    w, h = rgba.size
    if w == 0 or h == 0:
        return rgba

    br, bg, bb, ba = pixels[0, 0]
    if ba < 128:
        return rgba

    tol_sq = tolerance * tolerance * 3

    def matches(r: int, g: int, b: int, a: int) -> bool:
        if a < 128:
            return True
        dr = r - br
        dg = g - bg
        db = b - bb
        return dr * dr + dg * dg + db * db <= tol_sq

    visited = [[False] * w for _ in range(h)]
    q: deque[Tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            r, g, b, a = pixels[x, y]
            if matches(r, g, b, a):
                visited[y][x] = True
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not visited[y][x]:
                r, g, b, a = pixels[x, y]
                if matches(r, g, b, a):
                    visited[y][x] = True
                    q.append((x, y))

    while q:
        cx, cy = q.popleft()
        pixels[cx, cy] = (0, 0, 0, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b, a = pixels[nx, ny]
                if matches(r, g, b, a):
                    visited[ny][nx] = True
                    q.append((nx, ny))
    return rgba


def orient_rgba(
    rgba: Image.Image, edge: str, flipped: bool, rotate_to_edge: bool
) -> Image.Image:
    """Orient base sprite (drawn upright, facing left) for the given edge and direction."""
    img = ImageOps.mirror(rgba) if flipped else rgba
    if not rotate_to_edge or edge == "bottom":
        return img
    if edge == "top":
        return img.rotate(180, expand=True)
    if edge == "left":
        return img.rotate(-90, expand=True)
    if edge == "right":
        return img.rotate(90, expand=True)
    return img


def prepare_tk_frame(
    rgba: Image.Image,
    target_height: int,
    remove_bg: bool = False,
    edge: str = "bottom",
    flipped: bool = False,
    rotate_to_edge: bool = True,
    crop_bottom_ratio: float = 0.0,
) -> ImageTk.PhotoImage:
    """Resize RGBA frame cleanly, orient for edge/direction, and apply chroma key."""
    w, h = rgba.size
    if h <= 0 or w <= 0:
        w, h = 1, 1
    scale = target_height / h
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(target_height)))
    if w == new_w and h == new_h:
        resized = rgba
    else:
        resized = rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)
    if remove_bg:
        resized = strip_corner_background(resized)
    if crop_bottom_ratio > 0.0:
        keep_h = max(1, int(round(new_h * (1.0 - min(0.6, crop_bottom_ratio)))))
        resized = resized.crop((0, 0, new_w, keep_h))

    oriented = orient_rgba(resized, edge, flipped, rotate_to_edge)
    ow, oh = oriented.size

    alpha = oriented.getchannel("A")
    mask = alpha.point(lambda a: 255 if a >= 128 else 0, mode="1")
    rgb = oriented.convert("RGB")
    chroma_img = Image.new("RGB", (ow, oh), CHROMA_RGB)
    diff = ImageChops.difference(rgb, chroma_img)
    r_d, g_d, b_d = diff.split()
    max_diff = ImageChops.lighter(r_d, ImageChops.lighter(g_d, b_d))
    eq_mask = max_diff.point(lambda v: 255 if v == 0 else 0, mode="1")
    if eq_mask.getbbox() is not None:
        rgb.paste((1, 2, 4), mask=eq_mask)
    chroma_img.paste(rgb, mask=mask)
    return ImageTk.PhotoImage(chroma_img)


def load_animation_frames(
    path: str,
    strip_blank_edges: bool = False,
    max_height: int | None = None,
) -> Tuple[List[Image.Image], List[int]]:
    """Extract composited RGBA frames and per-frame durations (ms) from GIF/WebP/PNG.

    When max_height is provided, frames taller than max_height are downscaled
    immediately during decode so full-resolution bitmaps are never retained in RAM.
    """
    raw_frames: List[Image.Image] = []
    durations: List[int] = []

    def _fit_height(im: Image.Image) -> Image.Image:
        if max_height is not None and max_height > 0 and im.height > max_height:
            new_w = max(1, int(round(im.width * (max_height / im.height))))
            return im.resize((new_w, max_height), Image.Resampling.LANCZOS)
        return im

    with Image.open(path) as img:
        base_duration = img.info.get("duration", 60) or 60
        is_animated = getattr(img, "is_animated", False)

        if not is_animated:
            raw_frames.append(_fit_height(img.convert("RGBA")))
            durations.append(100)
        elif img.format == "WEBP":
            for frame in ImageSequence.Iterator(img):
                dur = int(frame.info.get("duration", base_duration) or base_duration)
                dur = max(20, min(dur, 2000))
                raw_frames.append(_fit_height(frame.convert("RGBA")))
                durations.append(dur)
        else:
            canvas = Image.new("RGBA", img.size, (0, 0, 0, 0))
            for frame in ImageSequence.Iterator(img):
                dur = int(frame.info.get("duration", base_duration) or base_duration)
                dur = max(20, min(dur, 2000))
                rgba = frame.convert("RGBA")
                canvas = Image.alpha_composite(canvas, rgba)
                disposal = getattr(frame, "disposal_method", img.info.get("disposal", 0))
                fitted = _fit_height(canvas)
                raw_frames.append(canvas.copy() if fitted is canvas else fitted)
                durations.append(dur)
                if disposal == 2:
                    canvas = Image.new("RGBA", img.size, (0, 0, 0, 0))

    if strip_blank_edges:
        while len(raw_frames) > 1 and raw_frames[0].getbbox() is None:
            raw_frames.pop(0)
            durations.pop(0)
        while len(raw_frames) > 1 and raw_frames[-1].getbbox() is None:
            raw_frames.pop()
            durations.pop()

    if not raw_frames:
        raise ValueError("Không đọc được frame nào từ file ảnh.")
    return raw_frames, durations


def get_bundle_dir() -> str:
    """Directory containing bundled read-only assets (PyInstaller _MEIPASS or source dir)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return str(sys._MEIPASS)
    return os.path.dirname(os.path.abspath(__file__))


def get_user_data_dir() -> str:
    """Writable directory for config.json and audio/ (next to .exe or source dir)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_default_image(script_dir: str) -> str | None:
    preferred = (
        "TYPEC_01_pet.webp",
        "TYPEC_01_scroll.gif",
        "femme_slide.png",
        "roomba.gif",
        "roomba.webp",
        "roomba.png",
        "femme.gif",
        "femme.webp",
    )
    for name in preferred:
        candidate = os.path.join(script_dir, name)
        if os.path.isfile(candidate):
            return candidate
    for pattern in ("*.gif", "*.webp", "*.png"):
        matches = sorted(glob.glob(os.path.join(script_dir, pattern)))
        if matches:
            return matches[0]
    return None


def ensure_tray_icon_file(script_dir: str, src_image: str | None) -> str | None:
    ico_path = os.path.join(script_dir, "tray.ico")
    if os.path.isfile(ico_path):
        return ico_path
    if not src_image or not os.path.isfile(src_image):
        return None
    try:
        with Image.open(src_image) as im:
            frame = im.convert("RGBA")
        # Fit into square 64x64 transparent icon
        side = max(frame.width, frame.height)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(frame, ((side - frame.width) // 2, (side - frame.height) // 2))
        sq = sq.resize((64, 64), Image.Resampling.LANCZOS)
        sq.save(ico_path, format="ICO", sizes=[(64, 64), (32, 32), (16, 16)])
        return ico_path
    except Exception:
        return None


class PetActor:
    """Single pet window (main pet or clone), sharing frame caches via owner app."""

    def __init__(
        self,
        app: TaskbarRoombaApp,
        window: tk.Tk | tk.Toplevel,
        is_clone: bool = False,
        clone_idx: int = 0,
        role: str = "main",
    ) -> None:
        self.app = app
        self.win = window
        self.is_clone = is_clone
        self.clone_idx = clone_idx
        self.role = role  # "main" | "clone" | "darling_companion"
        self.alive = True

        self.win.title("Taskbar Roomba Pet" if not is_clone else f"Taskbar Roomba Clone {clone_idx}")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA_HEX)
        self.win.wm_attributes("-transparentcolor", CHROMA_HEX)

        self.label = tk.Label(self.win, bg=CHROMA_HEX, bd=0, highlightthickness=0)
        self.label.pack()

        self.hwnd = win_utils.get_tk_hwnd(self.win)
        if self.app.click_through:
            win_utils.set_click_through(self.hwnd, True)
        if self.hwnd:
            win_utils.ensure_topmost(self.hwnd, force=True)

        # Motion state
        self.current_edge = app.current_edge
        self.bounce_sign = -1 if app.slide_dir != "ccw" else 1
        angle = math.radians(38 + (clone_idx * 23) % 50)
        sx = -1.0 if clone_idx % 2 == 0 else 1.0
        sy = -1.0 if (clone_idx // 2) % 2 == 0 else 1.0
        self.dvd_dx = sx * math.cos(angle)
        self.dvd_dy = sy * math.sin(angle)
        self.follow_sign = -1
        # Orbital offset around cursor for clones in follow_mouse mode
        self.follow_angle = (clone_idx * 1.15) % math.tau
        self.follow_radius = 0.0 if not is_clone else 52.0 + (clone_idx % 4) * 24.0

        # Perch window state
        self.perch_hwnd: int | None = None
        self.perch_last_scan = 0.0

        # Drag / click / throw / shake state
        self.dragging = False
        self.drag_moved = False
        self.drag_start_root = (0, 0)
        self.drag_offset_x = 0
        self.drag_offset_y = 0
        self.drag_history: deque[Tuple[float, int, int]] = deque(maxlen=64)
        self.throwing = False
        self.throw_vx = 0.0
        self.throw_vy = 0.0
        self.throw_last_ts = 0.0
        self._last_placed: Tuple[int, int, int, int] | None = None
        self.shake_last_dir_x = 0
        self.shake_last_dir_y = 0
        self.shake_last_x = 0
        self.shake_last_y = 0
        self.shake_flip_times: deque[float] = deque(maxlen=24)
        self.shake_dizzy_pending = False

        # Reaction state: None | "hover" | "click" | "idle" | "corner"
        self.reaction_mode: str | None = None
        self.active_clip: Dict | None = None
        self.last_hover_id: str | None = None
        self.last_click_id: str | None = None
        self.last_idle_id: str | None = None
        self.last_music_id: str | None = None
        self.music_clip_started_at = 0.0
        self.music_tier = -1
        self.ambush_state: str | None = None  # None | "chase" | "cling" | "return"
        self.ambush_until = 0.0
        self.ambush_vx = 0.0
        self.ambush_vy = 0.0
        self.ambush_last_ts = 0.0
        self._ambush_cursor_x = 0.0
        self._ambush_cursor_y = 0.0
        self._ambush_drag_sx = 0.0
        self._ambush_drag_sy = 0.0
        self._ambush_drag_tx = 0.0
        self._ambush_drag_ty = 0.0
        self._ambush_drag_t0 = 0.0
        self._ambush_drag_dur = 1.2
        self._ambush_bounds: Tuple[int, int, int, int] | None = None
        self._ambush_last_set: Tuple[int, int] | None = None
        self._ambush_shadow_tick = 0
        self._ambush_timer_active = False
        self._last_clone_party_at = 0.0
        self.dizzy_halo: fx_overlay.DizzyHalo | None = None
        self._throw_sparkle_tick = 0
        # Headpat detection state
        self.pat_last_x = 0
        self.pat_last_dir = 0
        self.pat_flips: deque[float] = deque(maxlen=16)
        self.pat_cooldown_until = 0.0
        # Throw-to-perch cache
        self._throw_perch_cache: Tuple[float, List[Dict]] = (0.0, [])
        self.frame_index = clone_idx % max(1, len(app.raw_frames))
        self.reaction_frame_idx = 0
        self.reaction_loops_left = 0
        self.reaction_target_ms = 0
        self.reaction_hold_ms = 0
        self.reaction_holding = False
        self.next_idle_at = time.monotonic() + random.uniform(*app.idle_range)
        self.active_bubble: speech.SpeechBubble | None = None
        self.last_quote_text: str | None = None
        self.drunk_phase = random.uniform(0.0, math.tau)
        self._vib_x = 0.0
        self._vib_y = 0.0
        self._vib_tick = 0
        self.anchor_center = 0.0
        self.anchor_xy = (0.0, 0.0)
        self.hover_box = (0.0, 0.0, 0.0, 0.0)
        self.hover_leave_ticks = 0

        # Initial position
        bl, bt, br, bb = app.get_bounds()
        self.pet_w = app.target_height
        self.pet_h = app.target_height
        if is_clone:
            if app.edge_mode == "dvd":
                self.x = float(random.randint(bl + 40, max(bl + 60, br - 180)))
                self.y = float(random.randint(bt + 40, max(bt + 60, bb - 180)))
            else:
                offset = ((clone_idx % 8) + 1) * 95.0
                self.x = float(max(bl, min(app.main_pet.x + offset, br - 140)))
                self.y = float(app.main_pet.y)
        else:
            self.x = float(br - 160)
            self.y = float(bb - app.target_height)

        self.anim_job: str | None = None
        self.move_job: str | None = None

        # Bindings
        self.label.bind("<ButtonPress-1>", self.on_press)
        self.label.bind("<B1-Motion>", self.on_drag_move)
        self.label.bind("<ButtonRelease-1>", self.on_release)
        self.label.bind("<Button-2>", lambda _e: app.open_settings_window())
        self.label.bind("<Button-3>", app.show_menu)
        self.win.bind("<Escape>", lambda _e: app.quit_app())
        self.win.bind("<space>", app.toggle_pause)

    def start_loops(self) -> None:
        self.render_current_frame()
        self.snap_to_edge()
        self.animate_step()
        self.move_step()

    def _stop_throwing(self) -> None:
        if self.throwing:
            self.throwing = False
            self.throw_vx = 0.0
            self.throw_vy = 0.0
            self.throw_last_ts = 0.0
            win_utils.end_high_res_timer()

    def _stop_ambush(self) -> None:
        self.ambush_state = None
        self.ambush_vx = 0.0
        self.ambush_vy = 0.0
        self.ambush_last_ts = 0.0
        self._ambush_last_set = None
        self._ambush_bounds = None
        if self._ambush_timer_active:
            self._ambush_timer_active = False
            win_utils.end_high_res_timer()

    def _begin_ambush(self, duration: float = 3.8) -> None:
        if not self._ambush_timer_active:
            win_utils.begin_high_res_timer()
            self._ambush_timer_active = True
        self.ambush_state = "chase"
        self.ambush_until = time.monotonic() + duration
        self.ambush_vx = 0.0
        self.ambush_vy = 0.0
        self.ambush_last_ts = time.perf_counter()
        self._ambush_bounds = self.app.get_bounds()
        self._ambush_shadow_tick = 0
        # Pre-warm ambush reaction clip frames so catching the cursor has zero stutter
        amb_entry = self.app.proposal_entry or self.app.cheers_entry
        if amb_entry is not None:
            clip = self.app.get_or_load_clip(amb_entry)
            if clip is not None:
                self.app.get_clip_frames(clip, "bottom")

    def _close_dizzy_halo(self) -> None:
        if self.dizzy_halo is not None:
            h = self.dizzy_halo
            self.dizzy_halo = None
            h.close()

    def stop_and_destroy(self) -> None:
        self.alive = False
        self._stop_throwing()
        self._stop_ambush()
        self._close_dizzy_halo()
        self._vib_x = 0.0
        self._vib_y = 0.0
        self.close_bubble()
        if self.anim_job:
            try:
                self.win.after_cancel(self.anim_job)
            except Exception:
                pass
            self.anim_job = None
        if self.move_job:
            try:
                self.win.after_cancel(self.move_job)
            except Exception:
                pass
            self.move_job = None
        if self.is_clone:
            try:
                self.win.destroy()
            except Exception:
                pass

    def apply_click_through(self, enabled: bool) -> None:
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        win_utils.set_click_through(self.hwnd, enabled)

    def _is_free_mode(self) -> bool:
        return self.app.edge_mode in ("dvd", "follow_mouse")

    def _visual_edge(self) -> str:
        if (
            self._is_free_mode()
            or self.app.edge_mode == "window_perch"
            or self.throwing
            or self.dragging
            or self.ambush_state is not None
            or (self.role == "main" and self.app.active_drink is not None)
        ):
            return "bottom"
        return self.current_edge

    def _is_flipped_for_motion(self) -> bool:
        if not self.app.flip_on_reverse:
            return False
        em = self.app.edge_mode
        if em == "dvd":
            return self.dvd_dx > 0
        if em == "follow_mouse" or self.ambush_state is not None or (self.role == "main" and self.app.active_drink is not None):
            return self.follow_sign > 0
        if em == "window_perch":
            if self.app.slide_dir == "ccw":
                return True
            if self.app.slide_dir == "bounce":
                return self.bounce_sign > 0
            return False
        if self.app.slide_dir == "cw":
            return False
        if self.app.slide_dir == "ccw":
            return True
        if self.current_edge in ("bottom", "left"):
            return self.bounce_sign > 0
        return self.bounce_sign < 0

    def _motion_step_vector(self) -> Tuple[int, int]:
        if self.app.edge_mode == "window_perch":
            if self.app.slide_dir == "cw":
                return (-1, 0)
            if self.app.slide_dir == "ccw":
                return (1, 0)
            return (self.bounce_sign, 0)
        if self.app.slide_dir == "cw":
            return {
                "bottom": (-1, 0),
                "left": (0, -1),
                "top": (1, 0),
                "right": (0, 1),
            }[self.current_edge]
        if self.app.slide_dir == "ccw":
            return {
                "bottom": (1, 0),
                "right": (0, -1),
                "top": (-1, 0),
                "left": (0, 1),
            }[self.current_edge]
        if self.current_edge in ("bottom", "top"):
            return (self.bounce_sign, 0)
        return (0, self.bounce_sign)

    def _own_raw_frames(self) -> Tuple[List[Image.Image], List[int]]:
        if self.role == "darling_companion" and self.app.darling_main_frames:
            return self.app.darling_main_frames, self.app.darling_main_durs
        return self.app.raw_frames, self.app.durations

    def _should_peek(self) -> bool:
        return (
            self.app.character_mode == "femme"
            and self.role != "darling_companion"
            and self.reaction_mode is None
            and not self.dragging
            and not self.throwing
            and self.ambush_state is None
            and self.app.edge_mode not in ("dvd", "follow_mouse")
        )

    def render_current_frame(self) -> None:
        if not self.alive:
            return
        vedge = self._visual_edge()
        if self.reaction_mode is not None and self.active_clip is not None:
            clip_frames = self.app.get_clip_frames(self.active_clip, vedge)
            if clip_frames:
                img = clip_frames[self.reaction_frame_idx % len(clip_frames)]
                self.label.configure(image=img)
                self.pet_w = img.width()
                self.pet_h = img.height()
                return
        if self.role == "darling_companion" and self.app.darling_main_frames:
            frames = self.app.get_darling_main_frames(vedge, self._is_flipped_for_motion())
            img = frames[self.frame_index % len(frames)]
            self.label.configure(image=img)
            self.pet_w = img.width()
            self.pet_h = img.height()
            return
        if not self.app.raw_frames:
            return
        frames = self.app.get_main_frames(
            vedge, self._is_flipped_for_motion(), peek=self._should_peek()
        )
        img = frames[self.frame_index % len(frames)]
        self.label.configure(image=img)
        self.pet_w = img.width()
        self.pet_h = img.height()

    def ensure_topmost(self, force: bool = True) -> None:
        if not self.alive:
            return
        try:
            self.win.attributes("-topmost", True)
        except Exception:
            pass
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        if self.hwnd:
            win_utils.ensure_topmost(self.hwnd, force=force)

    def place_window(self) -> None:
        if not self.alive:
            return
        bx, by = 0.0, 0.0
        if (
            self.app._typing_bounce_px > 0.25
            and self.reaction_mode is None
            and not self.dragging
            and not self.throwing
        ):
            b = self.app._typing_bounce_px
            em = self.app.edge_mode
            if em in ("dvd", "follow_mouse", "window_perch") or self.current_edge == "bottom":
                by = -b
            elif self.current_edge == "top":
                by = b
            elif self.current_edge == "left":
                bx = b
            else:
                bx = -b
        ix = int(round(self.x + self._vib_x + bx))
        iy = int(round(self.y + self._vib_y + by))
        w = self.pet_w
        h = self.pet_h
        prev = self._last_placed
        if prev is not None and prev == (w, h, ix, iy):
            return
        if prev is not None and prev[0] == w and prev[1] == h and self.hwnd:
            if win_utils.move_window_fast(self.hwnd, ix, iy):
                self._last_placed = (w, h, ix, iy)
                self._sync_attached_overlays()
                return
        self.win.geometry(f"{w}x{h}+{ix}+{iy}")
        if not self.hwnd:
            self.hwnd = win_utils.get_tk_hwnd(self.win)
        self._last_placed = (w, h, ix, iy)
        self._sync_attached_overlays()

    def _sync_attached_overlays(self) -> None:
        if self.active_bubble is not None and not self.active_bubble.closed:
            self.active_bubble.reposition()
        if self.dizzy_halo is not None and not self.dizzy_halo.closed:
            self.dizzy_halo.follow(self.x, self.y, self.pet_w)
        if not self.is_clone and self.role == "main":
            if self.ambush_state is not None:
                self._ambush_shadow_tick += 1
                if self._ambush_shadow_tick % 2 != 0:
                    return
            self.app.update_ground_shadow()

    def snap_to_edge(self) -> None:
        bl, bt, br, bb = self.app.get_bounds()
        min_x = float(bl)
        max_x = float(max(bl, br - self.pet_w))
        min_y = float(bt)
        max_y = float(max(bt, bb - self.pet_h))

        if self._is_free_mode():
            self.x = max(min_x, min(self.x, max_x))
            self.y = max(min_y, min(self.y, max_y))
            self.place_window()
            return

        if self.app.edge_mode == "window_perch":
            rect = self._resolve_perch_window(prefer_near=True)
            if rect:
                wl, wt, wr, _wb = rect
                self.x = max(float(wl), min(self.x, float(max(wl, wr - self.pet_w))))
                self.y = float(wt - self.pet_h)
            else:
                self.y = max_y
                self.x = max(min_x, min(self.x, max_x))
            self.place_window()
            return

        if self.current_edge == "bottom":
            self.y = max_y
            self.x = max(min_x, min(self.x, max_x))
        elif self.current_edge == "top":
            self.y = min_y
            self.x = max(min_x, min(self.x, max_x))
        elif self.current_edge == "left":
            self.x = min_x
            self.y = max(min_y, min(self.y, max_y))
        elif self.current_edge == "right":
            self.x = max_x
            self.y = max(min_y, min(self.y, max_y))
        self.place_window()

    def _align_centered_on_edge(self, center: float) -> None:
        bl, bt, br, bb = self.app.get_bounds()
        min_x = float(bl)
        max_x = float(max(bl, br - self.pet_w))
        min_y = float(bt)
        max_y = float(max(bt, bb - self.pet_h))

        if self.app.edge_mode == "window_perch":
            rect = self._resolve_perch_window(prefer_near=False)
            if rect:
                wl, wt, wr, _wb = rect
                self.x = max(float(wl), min(center - self.pet_w / 2.0, float(max(wl, wr - self.pet_w))))
                self.y = float(wt - self.pet_h)
                self.place_window()
                return
            self.x = max(min_x, min(center - self.pet_w / 2.0, max_x))
            self.y = max_y
            self.place_window()
            return

        if self.current_edge in ("bottom", "top"):
            self.x = max(min_x, min(center - self.pet_w / 2.0, max_x))
            self.y = max_y if self.current_edge == "bottom" else min_y
        else:
            self.y = max(min_y, min(center - self.pet_h / 2.0, max_y))
            self.x = min_x if self.current_edge == "left" else max_x
        self.place_window()

    def _align_centered_free(self, cx: float, cy: float) -> None:
        bl, bt, br, bb = self.app.get_bounds()
        min_x = float(bl)
        max_x = float(max(bl, br - self.pet_w))
        min_y = float(bt)
        max_y = float(max(bt, bb - self.pet_h))
        self.x = max(min_x, min(cx - self.pet_w / 2.0, max_x))
        self.y = max(min_y, min(cy - self.pet_h / 2.0, max_y))
        self.place_window()

    def _resolve_perch_window(self, prefer_near: bool = False) -> Tuple[int, int, int, int] | None:
        now = time.monotonic()
        if not prefer_near and self.perch_hwnd:
            # Verify existing perch window is still valid & un-minimized
            if (
                win_utils.user32.IsWindow(self.perch_hwnd)
                and win_utils.user32.IsWindowVisible(self.perch_hwnd)
                and not win_utils.user32.IsIconic(self.perch_hwnd)
                and not win_utils.user32.IsZoomed(self.perch_hwnd)
                and not win_utils.is_window_cloaked(self.perch_hwnd)
            ):
                rect = win_utils.get_window_rect(self.perch_hwnd)
                if rect:
                    bl, bt, br, bb = self.app.get_bounds()
                    l, t, r, _b = rect
                    if (r - l) >= 180 and bt + 36 <= t <= bb - 20:
                        return rect
            self.perch_hwnd = None

        if not prefer_near and (now - self.perch_last_scan) < 0.35:
            return None
        self.perch_last_scan = now

        exclude = self.app.get_all_hwnds()
        wins = win_utils.list_perch_windows(exclude, self.app.multi_monitor)
        if not wins:
            self.perch_hwnd = None
            return None

        if prefer_near:
            # Pick window whose top edge is closest to where user dropped the pet
            cx = self.x + self.pet_w / 2.0
            by = self.y + self.pet_h
            best = min(
                wins,
                key=lambda w: (
                    0 if w["left"] - 40 <= cx <= w["right"] + 40 else 300,
                    abs(w["top"] - by),
                ),
            )
            self.perch_hwnd = best["hwnd"]
            return (best["left"], best["top"], best["right"], best["bottom"])

        # Default: top-most visible window
        chosen = wins[self.clone_idx % len(wins)] if self.is_clone and len(wins) > 1 else wins[0]
        self.perch_hwnd = chosen["hwnd"]
        return (chosen["left"], chosen["top"], chosen["right"], chosen["bottom"])

    def _pointer_in_rect(
        self, px: int, py: int, box: Tuple[float, float, float, float]
    ) -> bool:
        x0, y0, x1, y1 = box
        return x0 <= px <= x1 and y0 <= py <= y1

    def _capture_anchor(self) -> Tuple[float, float, float, float]:
        orig_box = (
            self.x - 10,
            self.y - 10,
            self.x + self.pet_w + 10,
            self.y + self.pet_h + 10,
        )
        if self._is_free_mode() or self.ambush_state is not None:
            self.anchor_xy = (self.x + self.pet_w / 2.0, self.y + self.pet_h / 2.0)
        elif self.app.edge_mode == "window_perch" or self.current_edge in ("bottom", "top"):
            self.anchor_center = self.x + self.pet_w / 2.0
        else:
            self.anchor_center = self.y + self.pet_h / 2.0
        return orig_box

    def _realign_to_anchor(self) -> None:
        if self._is_free_mode() or self.ambush_state is not None:
            self._align_centered_free(*self.anchor_xy)
        else:
            self._align_centered_on_edge(self.anchor_center)

    def _schedule_next_idle(self) -> None:
        self.next_idle_at = time.monotonic() + random.uniform(*self.app.idle_range)

    def start_reaction(self, mode: str, forced_entry: Dict | None = None) -> bool:
        if forced_entry is not None:
            entry = forced_entry
        elif mode == "music":
            tier = self.app.current_music_tier()
            self.music_tier = tier
            entry = self.app.music_clip_for_tier(
                tier, is_darling=(self.role == "darling_companion")
            )
        elif self.role == "darling_companion":
            entry = self.app.pick_random_entry(self.app.darling_catalog, self.last_click_id, bag_key="darling")
        elif mode == "hover":
            entry = self.app.pick_random_entry(self.app.hover_pool(), self.last_hover_id, bag_key="hover")
        elif mode == "click":
            entry = self.app.pick_random_entry(self.app.click_pool(), self.last_click_id, bag_key="click")
        else:
            entry = self.app.pick_random_entry(self.app.idle_pool(), self.last_idle_id, bag_key="idle")
        if entry is None:
            return False
        clip = self.app.get_or_load_clip(entry)
        if clip is None:
            return False

        orig_box = self._capture_anchor() if self.reaction_mode is None else self.hover_box

        total_ms = sum(clip["durations"])
        if mode == "hover":
            self.last_hover_id = entry["id"]
            self.reaction_loops_left = 0
        elif mode == "music":
            self.last_music_id = entry["id"]
            self.reaction_loops_left = 0
            self.music_clip_started_at = time.monotonic()
        elif mode in ("click", "corner"):
            self.last_click_id = entry["id"]
            self.reaction_loops_left = 2 if total_ms < 700 else 1
        else:
            self.last_idle_id = entry["id"]
            self.reaction_loops_left = 3 if total_ms < 700 else (2 if total_ms < 1500 else 1)

        prev_clip = self.active_clip
        self.reaction_mode = mode
        self.active_clip = clip
        self.reaction_frame_idx = 0
        self.reaction_target_ms = 0
        self.reaction_hold_ms = 0
        self.reaction_holding = False
        self._vib_x = 0.0
        self._vib_y = 0.0
        self.hover_leave_ticks = 0

        self.render_current_frame()
        if prev_clip is not None and prev_clip is not clip:
            self.app.on_clip_released(prev_clip)
        self._realign_to_anchor()
        self.hover_box = (
            min(orig_box[0], self.x - 10),
            min(orig_box[1], self.y - 10),
            max(orig_box[2], self.x + self.pet_w + 10),
            max(orig_box[3], self.y + self.pet_h + 10),
        )
        return True

    def exit_reaction(self) -> None:
        prev_clip = self.active_clip
        self.reaction_mode = None
        self.active_clip = None
        self.reaction_frame_idx = 0
        self.reaction_loops_left = 0
        self.reaction_target_ms = 0
        self.reaction_hold_ms = 0
        self.reaction_holding = False
        self.hover_leave_ticks = 0
        self._schedule_next_idle()
        self.render_current_frame()
        if prev_clip is not None:
            self.app.on_clip_released(prev_clip)
        if self.app.moving:
            self._realign_to_anchor()
        else:
            self.place_window()

    def _advance_perimeter_corner(self, next_edge: str) -> None:
        self.current_edge = next_edge
        self.render_current_frame()
        bl, bt, br, bb = self.app.get_bounds()
        min_x = float(bl)
        max_x = float(max(bl, br - self.pet_w))
        min_y = float(bt)
        max_y = float(max(bt, bb - self.pet_h))

        if next_edge == "left":
            self.x = min_x
            self.y = max_y if self.app.slide_dir == "cw" else min_y
        elif next_edge == "right":
            self.x = max_x
            self.y = min_y if self.app.slide_dir == "cw" else max_y
        elif next_edge == "top":
            self.y = min_y
            self.x = min_x if self.app.slide_dir == "cw" else max_x
        elif next_edge == "bottom":
            self.y = max_y
            self.x = max_x if self.app.slide_dir == "cw" else min_x

    def close_bubble(self) -> None:
        if self.active_bubble is not None:
            b = self.active_bubble
            self.active_bubble = None
            b.close()

    def say_text(self, text: str) -> str | None:
        if not self.alive or not self.app.quotes_enabled or not text:
            return None
        self.last_quote_text = text
        self.close_bubble()

        def _anchor():
            return (self.x, self.y, self.pet_w, self.pet_h, self.app.get_bounds())

        def _on_close(b: speech.SpeechBubble) -> None:
            if self.active_bubble is b:
                self.active_bubble = None

        self.active_bubble = speech.SpeechBubble(
            self.app.root, text, _anchor, on_close=_on_close
        )
        return text

    def say_quote(self, category: str = "click", play_vocal: bool = True) -> str | None:
        if not self.alive or not self.app.quotes_enabled:
            return None
        text = self.app.pick_quote(category, self.last_quote_text)
        if not text:
            return None
        if play_vocal:
            self.app.play_sfx_event("short_vocal", cooldown=0.35)
        return self.say_text(text)

    def _trigger_corner_hit(self, cx: float, cy: float) -> None:
        self.app.record_stat("dvd_corners")
        bounds = self.app.get_bounds()
        if self.app.corner_confetti:
            confetti.ConfettiBurst(self.app.root, cx, cy, bounds)
        cheers = self.app.cheers_entry
        if cheers is not None:
            self.start_reaction("corner", forced_entry=cheers)
        self.app.speak_event(self, "corner", fallback_quote="corner")

    def _finish_reaction(self) -> None:
        px = self.win.winfo_pointerx()
        py = self.win.winfo_pointery()
        if (
            self.reaction_mode != "corner"
            and not self.app.click_through
            and self.app.hover_enabled
            and self.app.hover_pool()
            and self._pointer_in_rect(px, py, self.hover_box)
        ):
            self.start_reaction("hover")
        else:
            self.exit_reaction()

    def animate_step(self) -> None:
        if not self.alive:
            return
        delay = 60
        if not self.app.paused:
            if self.reaction_mode is not None and self.active_clip is not None:
                durs = self.active_clip["durations"]
                n = self.active_clip.get("frame_count", len(durs))
                if n > 0:
                    if self.reaction_mode in ("click", "idle", "corner"):
                        if self.reaction_holding:
                            if self.reaction_hold_ms > 0:
                                step_ms = min(60, self.reaction_hold_ms)
                                self.reaction_hold_ms -= step_ms
                                delay = step_ms
                            else:
                                self._finish_reaction()
                        else:
                            next_idx = self.reaction_frame_idx + 1
                            if next_idx >= n:
                                if self.app.hold_last_frame and self.reaction_loops_left < 999:
                                    total_ms = sum(durs)
                                    if self.reaction_target_ms > 0:
                                        remaining_ms = max(0, self.reaction_target_ms - total_ms)
                                    else:
                                        remaining_ms = max(0, (self.reaction_loops_left - 1) * total_ms)
                                    if remaining_ms > 0:
                                        self.reaction_holding = True
                                        step_ms = min(60, remaining_ms)
                                        self.reaction_hold_ms = remaining_ms - step_ms
                                        self.reaction_frame_idx = n - 1
                                        delay = step_ms
                                    else:
                                        self._finish_reaction()
                                else:
                                    self.reaction_loops_left -= 1
                                    if self.reaction_loops_left <= 0:
                                        self._finish_reaction()
                                    else:
                                        self.reaction_frame_idx = 0
                                        self.render_current_frame()
                                        delay = durs[0] if durs else 45
                            else:
                                self.reaction_frame_idx = next_idx
                                self.render_current_frame()
                                delay = durs[self.reaction_frame_idx % len(durs)] if durs else 45
                    elif self.reaction_mode == "hover" and self.reaction_holding:
                        if not self.app.hold_last_frame:
                            self.reaction_holding = False
                            self.reaction_frame_idx = 0
                            self.render_current_frame()
                            delay = durs[0] if durs else 45
                        else:
                            delay = 60
                    else:
                        next_idx = self.reaction_frame_idx + 1
                        if self.reaction_mode == "hover" and self.app.hold_last_frame and next_idx >= n:
                            self.reaction_holding = True
                            self.reaction_frame_idx = n - 1
                            delay = 60
                        else:
                            self.reaction_frame_idx = next_idx % n
                            self.render_current_frame()
                            delay = durs[self.reaction_frame_idx % len(durs)] if durs else 45
            else:
                own_frames, own_durs = self._own_raw_frames()
                if own_frames:
                    self.frame_index = (self.frame_index + 1) % len(own_frames)
                    self.render_current_frame()
                    delay = own_durs[self.frame_index] if own_durs else 60
        self.anim_job = self.win.after(delay, self.animate_step)

    def move_step(self) -> None:
        if not self.alive:
            return

        # Poll tray command queue & passive sobering from main pet only
        # (skip heavy background polls during high-FPS throw/ambush for zero stutter)
        if not self.is_clone:
            self.app.poll_tray_queue()
            if not self.throwing and self.ambush_state is None:
                self.app.tick_drunk_and_companion()

        # Hover & idle state machine (disabled while dragging, airborne, ambushing, or chasing a drink)
        chasing_drink = (
            self.role == "main"
            and self.app.active_drink is not None
            and not self.app.active_drink.closed
        )
        # Headpat detection (rub cursor back and forth on top 45% of pet!)
        if (
            self.app.headpat_enabled
            and not self.app.paused
            and not self.app.click_through
            and not self.dragging
            and not self.throwing
            and self.ambush_state is None
            and not chasing_drink
        ):
            ppx = self.win.winfo_pointerx()
            ppy = self.win.winfo_pointery()
            in_head = (
                self.x <= ppx <= self.x + self.pet_w
                and self.y <= ppy <= self.y + self.pet_h * 0.45
            )
            if in_head:
                now_hp = time.monotonic()
                if self.pat_last_x == 0:
                    self.pat_last_x = ppx
                dx_hp = ppx - self.pat_last_x
                if abs(dx_hp) >= 12:
                    cur_dir = 1 if dx_hp > 0 else -1
                    if self.pat_last_dir != 0 and cur_dir != self.pat_last_dir:
                        self.pat_flips.append(now_hp)
                        while self.pat_flips and (now_hp - self.pat_flips[0]) > 1.0:
                            self.pat_flips.popleft()
                    self.pat_last_dir = cur_dir
                    self.pat_last_x = ppx
                if len(self.pat_flips) >= 3 and now_hp >= self.pat_cooldown_until:
                    self.pat_flips.clear()
                    self.pat_last_dir = 0
                    self.pat_cooldown_until = now_hp + 2.4
                    if self.app.is_sleeping and not self.is_clone:
                        self.app.wake_up_from_sleep()
                    fx_overlay.HeartBurst(
                        self.app.root, self.x + self.pet_w / 2.0, self.y + 8.0
                    )
                    self.app.play_sfx_event("headpat", cooldown=0.0)
                    if self.app.drunk_enabled and self.app.drunk_level > 0 and self.role != "darling_companion":
                        self.app.add_drunk(-5, trigger_wasted=False)
            else:
                self.pat_last_x = 0
                self.pat_last_dir = 0

        if not self.app.paused and not self.dragging and not self.throwing and self.ambush_state is None and not chasing_drink and not (self.app.is_sleeping and not self.is_clone):
            px = self.win.winfo_pointerx()
            py = self.win.winfo_pointery()
            if self.reaction_mode in ("click", "corner"):
                pass
            elif self.reaction_mode == "music":
                if not self.app.audio_bounce_enabled or not self.app.music_playing_detected:
                    self.exit_reaction()
                else:
                    target_tier = self.app.current_music_tier(self.music_tier)
                    if (
                        target_tier != self.music_tier
                        and (time.monotonic() - self.music_clip_started_at) >= 1.5
                    ):
                        self.start_reaction("music")
            elif self.app.click_through:
                if self.reaction_mode == "hover":
                    self.exit_reaction()
            elif self.reaction_mode == "idle":
                if (
                    self.app.hover_enabled
                    and self.app.hover_pool()
                    and self._pointer_in_rect(px, py, self.hover_box)
                ):
                    self.reaction_mode = "hover"
                    self.reaction_loops_left = 0
                    self.reaction_target_ms = 0
                    self.reaction_hold_ms = 0
                    self.hover_leave_ticks = 0
            elif self.app.hover_enabled and self.app.hover_pool():
                if self.reaction_mode is None:
                    hit_box = (self.x, self.y, self.x + self.pet_w, self.y + self.pet_h)
                    if self._pointer_in_rect(px, py, hit_box):
                        now_m = time.monotonic()
                        if (
                            not self.is_clone
                            and self.role == "main"
                            and self.app.roulette_on_click
                            and self.app.roulette_win is None
                            and (now_m - self.app._last_hover_roulette_at) >= 25.0
                            and random.random() < 0.12
                        ):
                            self.app._last_hover_roulette_at = now_m
                            self.app.open_shot_roulette()
                        else:
                            self.start_reaction("hover")
                elif self.reaction_mode == "hover":
                    if self._pointer_in_rect(px, py, self.hover_box):
                        self.hover_leave_ticks = 0
                    else:
                        self.hover_leave_ticks += 1
                        if self.hover_leave_ticks >= 10:
                            self.exit_reaction()
            elif self.reaction_mode == "hover":
                self.exit_reaction()

            if (
                self.reaction_mode is None
                and self.app.audio_bounce_enabled
                and self.app.music_playing_detected
                and self.app.roulette_win is None
            ):
                self.start_reaction("music")

            if (
                self.reaction_mode is None
                and self.app.idle_enabled
                and self.app.idle_pool()
                and time.monotonic() >= self.next_idle_at
            ):
                if not self.start_reaction("idle"):
                    self._schedule_next_idle()
        elif self.reaction_mode is not None and self.dragging:
            self.exit_reaction()

        # Cursor Ambush cling & smooth return phases (1ms timer, 120Hz delta-time smoothed)
        if not self.app.paused and not self.dragging and self.ambush_state in ("cling", "return"):
            now_pc = time.perf_counter()
            dt = now_pc - self.ambush_last_ts if self.ambush_last_ts > 0.0 else 0.008
            self.ambush_last_ts = now_pc
            dt = max(0.001, min(0.033, dt))
            bl, bt, br, bb = self._ambush_bounds or self.app.get_bounds()
            min_x = float(bl)
            max_x = float(max(bl, br - self.pet_w))
            min_y = float(bt)
            max_y = float(max(bt, bb - self.pet_h))

            if self.ambush_state == "cling":
                pos = win_utils.get_cursor_pos()
                if pos is not None:
                    px, py = pos
                else:
                    px, py = self.win.winfo_pointerx(), self.win.winfo_pointery()
                # Let the user break free immediately if they yank the mouse away
                user_escaped = False
                if self._ambush_last_set is not None:
                    lx, ly = self._ambush_last_set
                    if math.hypot(px - lx, py - ly) > 48.0:
                        user_escaped = True
                elapsed = now_pc - self._ambush_drag_t0
                t_norm = min(1.0, max(0.0, elapsed / max(0.2, self._ambush_drag_dur)))
                if user_escaped or t_norm >= 1.0:
                    self._ambush_last_set = None
                    if self.reaction_mode is not None:
                        # Update anchor to current position so exit_reaction never jumps backwards
                        self.anchor_xy = (self.x + self.pet_w / 2.0, self.y + self.pet_h / 2.0)
                        saved_x, saved_y = self.x, self.y
                        self.exit_reaction()
                        self.x, self.y = saved_x, saved_y
                    if self._is_free_mode():
                        self._stop_ambush()
                        self.place_window()
                    else:
                        self.ambush_state = "return"
                else:
                    # Smooth cubic ease-in-out curve for the stolen cursor
                    u = t_norm * t_norm * (3.0 - 2.0 * t_norm)
                    prev_cx, prev_cy = self._ambush_cursor_x, self._ambush_cursor_y
                    self._ambush_cursor_x = self._ambush_drag_sx + (self._ambush_drag_tx - self._ambush_drag_sx) * u
                    self._ambush_cursor_y = self._ambush_drag_sy + (self._ambush_drag_ty - self._ambush_drag_sy) * u
                    cx_i = int(round(self._ambush_cursor_x))
                    cy_i = int(round(self._ambush_cursor_y))
                    win_utils.set_cursor_pos(cx_i, cy_i)
                    self._ambush_last_set = (cx_i, cy_i)
                    # Carry velocity into return phase smoothly
                    self.ambush_vx = (self._ambush_cursor_x - prev_cx) / dt
                    self.ambush_vy = (self._ambush_cursor_y - prev_cy) / dt
                    dx_d = self._ambush_drag_tx - self._ambush_drag_sx
                    offset_x = -self.pet_w * 0.25 if dx_d >= 0 else -self.pet_w * 0.75
                    tx = max(min_x, min(self._ambush_cursor_x + offset_x, max_x))
                    ty = max(min_y, min(self._ambush_cursor_y - self.pet_h * 0.55, max_y))
                    alpha = 1.0 - math.exp(-20.0 * dt)
                    self.x += (tx - self.x) * alpha
                    self.y += (ty - self.y) * alpha
                    self.place_window()
            elif self.ambush_state == "return":
                # Smooth spring-steered glide back to the active edge
                if self.current_edge == "top":
                    tx, ty = max(min_x, min(self.x, max_x)), min_y
                elif self.current_edge == "left":
                    tx, ty = min_x, max(min_y, min(self.y, max_y))
                elif self.current_edge == "right":
                    tx, ty = max_x, max(min_y, min(self.y, max_y))
                else:
                    tx, ty = max(min_x, min(self.x, max_x)), max_y
                dx, dy = tx - self.x, ty - self.y
                dist = math.hypot(dx, dy)
                if dist < 4.0:
                    self.x, self.y = tx, ty
                    self._stop_ambush()
                    self.render_current_frame()
                    self.snap_to_edge()
                else:
                    desired_spd = min(1150.0, max(160.0, dist * 7.5))
                    dvx = (dx / dist) * desired_spd
                    dvy = (dy / dist) * desired_spd
                    steer = 1.0 - math.exp(-14.0 * dt)
                    self.ambush_vx += (dvx - self.ambush_vx) * steer
                    self.ambush_vy += (dvy - self.ambush_vy) * steer
                    self.x = max(min_x, min(self.x + self.ambush_vx * dt, max_x))
                    self.y = max(min_y, min(self.y + self.ambush_vy * dt, max_y))
                    self.place_window()
            self.move_job = self.win.after(8 if self.ambush_state else 16, self.move_step)
            return

        # Movement tick
        if not self.app.paused and self.app.moving and not self.dragging and self.reaction_mode is None:
            bl, bt, br, bb = self.app.get_bounds()
            min_x = float(bl)
            max_x = float(max(bl, br - self.pet_w))
            min_y = float(bt)
            max_y = float(max(bt, bb - self.pet_h))

            if self.throwing:
                now_pc = time.perf_counter()
                dt = now_pc - self.throw_last_ts if self.throw_last_ts > 0.0 else 0.008
                self.throw_last_ts = now_pc
                dt = max(0.001, min(0.033, dt))

                # Crisp arcade-smooth gravity & light air drag (px/s, px/s^2)
                gravity = 2400.0
                drag_x = math.pow(0.72, dt)
                drag_y = math.pow(0.88, dt)
                prev_vy = self.throw_vy
                prev_bottom = self.y + self.pet_h
                self.throw_vx *= drag_x
                self.throw_vy = (self.throw_vy + gravity * dt) * drag_y
                self.x += self.throw_vx * dt
                self.y += 0.5 * (prev_vy + self.throw_vy) * dt

                bounced = False
                landed_on_window = False
                if (
                    self.app.throw_perch_enabled
                    and self.throw_vy > 0.0
                    and not self.shake_dizzy_pending
                ):
                    now_tp = time.monotonic()
                    cache_ts, cache_wins = self._throw_perch_cache
                    if (now_tp - cache_ts) >= 0.25:
                        cache_wins = win_utils.list_perch_windows(
                            self.app.get_all_hwnds(), self.app.multi_monitor
                        )
                        self._throw_perch_cache = (now_tp, cache_wins)
                    new_bottom = self.y + self.pet_h
                    cx_p = self.x + self.pet_w / 2.0
                    for w in cache_wins:
                        wl, wt, wr, _wb = w["left"], w["top"], w["right"], w["bottom"]
                        if wl <= cx_p <= wr and prev_bottom <= wt + 12.0 and new_bottom >= wt:
                            self.y = float(wt - self.pet_h)
                            self.perch_hwnd = w["hwnd"]
                            if abs(self.throw_vy) > 320.0:
                                self.throw_vy = -abs(self.throw_vy) * 0.35
                                self.throw_vx *= 0.72
                                bounced = True
                            else:
                                self._stop_throwing()
                                landed_on_window = True
                                if not self.is_clone:
                                    self.app.edge_mode = "window_perch"
                                    self.app._sync_menu_vars()
                                    self.app.save_config()
                            break
                if landed_on_window:
                    self.place_window()
                    self.move_job = self.win.after(16, self.move_step)
                    return
                if self.x <= min_x:
                    self.x = min_x
                    if self.throw_vx < -40.0:
                        bounced = True
                    self.throw_vx = abs(self.throw_vx) * 0.72
                elif self.x >= max_x:
                    self.x = max_x
                    if self.throw_vx > 40.0:
                        bounced = True
                    self.throw_vx = -abs(self.throw_vx) * 0.72

                local_top, local_bot = self.app.get_local_y_bounds(self.x + self.pet_w / 2.0)
                min_y = float(local_top)
                max_y = float(max(local_top, local_bot - self.pet_h))

                if self.y <= min_y:
                    self.y = min_y
                    if self.throw_vy < -40.0:
                        bounced = True
                    self.throw_vy = abs(self.throw_vy) * 0.62
                elif self.y >= max_y:
                    self.y = max_y
                    if abs(self.throw_vy) > 220.0:
                        self.throw_vy = -abs(self.throw_vy) * 0.52
                        self.throw_vx *= 0.84
                        bounced = True
                    else:
                        # Smooth floor skid before settling cleanly
                        self.throw_vy = 0.0
                        self.throw_vx *= math.pow(0.015, dt)
                        settle_v = 150.0 if self.shake_dizzy_pending else 45.0
                        if abs(self.throw_vx) < settle_v:
                            self._stop_throwing()
                            if self.app.edge_mode == "perimeter":
                                self.current_edge = "bottom"
                                self.render_current_frame()
                                if not self.is_clone:
                                    self.app.current_edge = "bottom"
                                    self.app.save_config()
                            elif self.app.edge_mode not in ("dvd", "follow_mouse", "window_perch"):
                                self.snap_to_edge()
                            if self.shake_dizzy_pending:
                                self._trigger_dizzy()
                if bounced:
                    self.app.play_bonk_sfx()
                self._throw_sparkle_tick += 1
                if (
                    self.app.throw_trail_enabled
                    and (self._throw_sparkle_tick % 3 == 0)
                    and math.hypot(self.throw_vx, self.throw_vy) > 220.0
                ):
                    self.app.emit_throw_sparkle(
                        self.x + self.pet_w / 2.0, self.y + self.pet_h / 2.0
                    )
                self.place_window()
                self.move_job = self.win.after(8 if self.throwing else 16, self.move_step)
                return

            spd = float(abs(self.app.speed_px_per_tick))

            # Dropped drink chase (main pet rushes over to drink the shot!)
            if chasing_drink and self.app.active_drink is not None:
                drink = self.app.active_drink
                tx = max(min_x, min(drink.center_x - self.pet_w / 2.0, max_x))
                ty = max(min_y, min(drink.floor_y + drink.h - self.pet_h, max_y))
                dx, dy = tx - self.x, ty - self.y
                dist = math.hypot(dx, dy)
                if dist < 40.0 and drink.settled:
                    drink.close()
                    self.app.active_drink = None
                    if self.app.edge_mode == "perimeter":
                        self.current_edge = "bottom"
                    drink_entry = self.app.pick_random_entry(
                        self.app.drink_pool("alcohol"), self.last_click_id, bag_key="drink_alcohol"
                    )
                    if drink_entry is not None:
                        self.start_reaction("corner", forced_entry=drink_entry)
                    self.app.speak_event(self, "drink", fallback_quote="drink_drop")
                    if self.app.drunk_enabled:
                        self.app.add_drunk(25, trigger_wasted=True)
                else:
                    step = min(dist, max(6.0, spd * 2.4))
                    if dist > 0.1:
                        self.x += (dx / dist) * step
                        self.y += (dy / dist) * step
                        if abs(dx) > 3.0:
                            ns = 1 if dx > 0 else -1
                            if ns != self.follow_sign:
                                self.follow_sign = ns
                                self.render_current_frame()
                self.place_window()
                self.move_job = self.win.after(16, self.move_step)
                return

            # Cursor Ambush chase phase (1ms timer, 120Hz smooth spring-steered pursuit!)
            if self.ambush_state == "chase":
                now_m = time.monotonic()
                now_pc = time.perf_counter()
                dt = now_pc - self.ambush_last_ts if self.ambush_last_ts > 0.0 else 0.008
                self.ambush_last_ts = now_pc
                dt = max(0.001, min(0.033, dt))
                bl, bt, br, bb = self._ambush_bounds or (bl, bt, br, bb)
                min_x = float(bl)
                max_x = float(max(bl, br - self.pet_w))
                min_y = float(bt)
                max_y = float(max(bt, bb - self.pet_h))
                if now_m >= self.ambush_until:
                    if self._is_free_mode():
                        self._stop_ambush()
                    else:
                        self.ambush_state = "return"
                    self.move_job = self.win.after(8 if self.ambush_state else 16, self.move_step)
                    return
                pos = win_utils.get_cursor_pos()
                if pos is not None:
                    px, py = pos
                else:
                    px, py = self.win.winfo_pointerx(), self.win.winfo_pointery()
                tx = max(min_x, min(float(px + 12), max_x))
                ty = max(min_y, min(float(py - self.pet_h * 0.58), max_y))
                dx, dy = tx - self.x, ty - self.y
                dist = math.hypot(dx, dy)
                if dist < 52.0:
                    self.ambush_state = "cling"
                    self.ambush_vx = 0.0
                    self.ambush_vy = 0.0
                    self._ambush_cursor_x = float(px)
                    self._ambush_cursor_y = float(py)
                    self._ambush_drag_sx = float(px)
                    self._ambush_drag_sy = float(py)
                    self._ambush_drag_t0 = now_pc
                    self._ambush_last_set = (int(px), int(py))
                    # Pick a playful steal destination 220-340px away inside safe bounds
                    pad = 90.0
                    safe_l, safe_r = bl + pad, max(bl + pad, br - pad)
                    safe_t, safe_b = bt + pad, max(bt + pad, bb - pad)
                    pull_dist = random.uniform(220.0, 340.0)
                    cx_mid = (safe_l + safe_r) * 0.5
                    cy_mid = (safe_t + safe_b) * 0.5
                    base_ang = math.atan2(cy_mid - py, cx_mid - px) + random.uniform(-0.85, 0.85)
                    self._ambush_drag_tx = max(safe_l, min(px + math.cos(base_ang) * pull_dist, safe_r))
                    self._ambush_drag_ty = max(safe_t, min(py + math.sin(base_ang) * pull_dist, safe_b))
                    actual_dist = math.hypot(self._ambush_drag_tx - px, self._ambush_drag_ty - py)
                    self._ambush_drag_dur = max(0.85, min(1.45, actual_dist / 240.0))
                    self.ambush_until = now_m + self._ambush_drag_dur + 0.1
                    saved_x, saved_y = self.x, self.y
                    amb_entry = self.app.proposal_entry or self.app.cheers_entry
                    if amb_entry is not None:
                        self.start_reaction("corner", forced_entry=amb_entry)
                        # Keep reaction active for the entire drag so exit_reaction never teleports mid-drag
                        self.reaction_loops_left = 999
                        self.x, self.y = saved_x, saved_y
                    self.app.speak_event(self, "ambush", fallback_quote="ambush")
                else:
                    # Smooth spring-damped steering with speed cap
                    desired_spd = min(1550.0, max(420.0, dist * 5.2))
                    dvx = (dx / dist) * desired_spd
                    dvy = (dy / dist) * desired_spd
                    steer = 1.0 - math.exp(-12.0 * dt)
                    self.ambush_vx += (dvx - self.ambush_vx) * steer
                    self.ambush_vy += (dvy - self.ambush_vy) * steer
                    self.x = max(min_x, min(self.x + self.ambush_vx * dt, max_x))
                    self.y = max(min_y, min(self.y + self.ambush_vy * dt, max_y))
                    if abs(self.ambush_vx) > 25.0:
                        ns = 1 if self.ambush_vx > 0 else -1
                        if ns != self.follow_sign:
                            self.follow_sign = ns
                            self.render_current_frame()
                self.place_window()
                self.move_job = self.win.after(8, self.move_step)
                return

            em = self.app.edge_mode
            if self.app.drunk_enabled and self.app.drunk_level >= 15 and self.role != "darling_companion":
                # Gentle Roomba / vacuum-cleaner motor vibration scaling with drunk level
                self._vib_tick += 1
                intensity = min(1.0, (self.app.drunk_level - 15) / 85.0)
                amp_perp = 0.8 + intensity * 2.7
                amp_along = 0.5 + intensity * 1.8
                sign = 1.0 if (self._vib_tick % 2 == 0) else -1.0
                j_perp = random.uniform(0.45, 1.0) * amp_perp
                j_along = sign * random.uniform(0.5, 1.0) * amp_along
                if em in ("dvd", "follow_mouse"):
                    self._vib_x = j_along
                    self._vib_y = (-sign) * j_perp
                elif em == "window_perch" or self.current_edge == "bottom":
                    self._vib_x = j_along
                    self._vib_y = -j_perp if (self._vib_tick % 2 == 0) else 0.0
                elif self.current_edge == "top":
                    self._vib_x = j_along
                    self._vib_y = j_perp if (self._vib_tick % 2 == 0) else 0.0
                elif self.current_edge == "left":
                    self._vib_x = j_perp if (self._vib_tick % 2 == 0) else 0.0
                    self._vib_y = j_along
                else:
                    self._vib_x = -j_perp if (self._vib_tick % 2 == 0) else 0.0
                    self._vib_y = j_along
            else:
                self._vib_x = 0.0
                self._vib_y = 0.0

            if self.role == "darling_companion":
                # Follow slightly behind Femme Soule on the same desktop!
                target_x = self.app.main_pet.x + (135.0 if self.app.slide_dir != "ccw" else -135.0)
                target_y = self.app.main_pet.y + (self.app.main_pet.pet_h - self.pet_h)
                cx, cy = self.x, self.y
                dx, dy = target_x - cx, target_y - cy
                dist = math.hypot(dx, dy)
                if dist > 6.0:
                    step = min(dist, max(0.25, spd * 0.92))
                    self.x += (dx / dist) * step
                    self.y += (dy / dist) * step
                    if abs(dx) > 4.0:
                        ns = 1 if dx > 0 else -1
                        if ns != self.follow_sign:
                            self.follow_sign = ns
                            self.render_current_frame()
                self.x = max(min_x, min(self.x, max_x))
                self.y = max(min_y, min(self.y, max_y))
                self.place_window()
                self.move_job = self.win.after(16, self.move_step)
                return

            if em == "dvd":
                self.x += self.dvd_dx * spd
                self.y += self.dvd_dy * spd
                local_top, local_bot = self.app.get_local_y_bounds(self.x + self.pet_w / 2.0)
                min_y = float(local_top)
                max_y = float(max(local_top, local_bot - self.pet_h))
                hit_x = False
                hit_y = False
                if self.x <= min_x:
                    self.x = min_x
                    self.dvd_dx = abs(self.dvd_dx)
                    hit_x = True
                elif self.x >= max_x:
                    self.x = max_x
                    self.dvd_dx = -abs(self.dvd_dx)
                    hit_x = True
                if self.y <= min_y:
                    self.y = min_y
                    self.dvd_dy = abs(self.dvd_dy)
                    hit_y = True
                elif self.y >= max_y:
                    self.y = max_y
                    self.dvd_dy = -abs(self.dvd_dy)
                    hit_y = True

                # Check near-corner hit (within 14px of both X and Y wall)
                near_x = (self.x - min_x <= 14.0) or (max_x - self.x <= 14.0)
                near_y = (self.y - min_y <= 14.0) or (max_y - self.y <= 14.0)
                if (hit_x or hit_y) and near_x and near_y:
                    cx = self.x + self.pet_w / 2.0
                    cy = self.y + self.pet_h / 2.0
                    self.place_window()
                    self._trigger_corner_hit(cx, cy)
                    self.move_job = self.win.after(16, self.move_step)
                    return

                if hit_x or hit_y:
                    self.app.play_bonk_sfx()
                    if hit_x:
                        self.render_current_frame()
                self.place_window()
                self.move_job = self.win.after(16, self.move_step)
                return

            if em == "follow_mouse":
                px = float(self.win.winfo_pointerx()) + math.cos(self.follow_angle) * self.follow_radius
                py = float(self.win.winfo_pointery()) + math.sin(self.follow_angle) * self.follow_radius
                cx = self.x + self.pet_w / 2.0
                cy = self.y + self.pet_h / 2.0
                dx = px - cx
                dy = py - cy
                dist = math.hypot(dx, dy)
                stop_dist = 0.0 if (not self.is_clone and not self.app.click_through and self.app.hover_enabled and self.app.hover_pool()) else 12.0
                if dist > stop_dist and dist > 0.5:
                    step = min(dist, max(0.25, spd))
                    self.x += (dx / dist) * step
                    self.y += (dy / dist) * step
                    if abs(dx) > 4.0:
                        new_sign = 1 if dx > 0 else -1
                        if new_sign != self.follow_sign:
                            self.follow_sign = new_sign
                            self.render_current_frame()
                    self.x = max(min_x, min(self.x, max_x))
                    self.y = max(min_y, min(self.y, max_y))
                self.place_window()
                self.move_job = self.win.after(16, self.move_step)
                return

            if em == "window_perch":
                rect = self._resolve_perch_window(prefer_near=False)
                if rect:
                    wl, wt, wr, _wb = rect
                    pmin_x = float(wl)
                    pmax_x = float(max(wl, wr - self.pet_w))
                    self.y = float(wt - self.pet_h)
                    vx, _ = self._motion_step_vector()
                    self.x += vx * spd
                    if self.app.slide_dir == "bounce":
                        if self.x >= pmax_x:
                            self.x = pmax_x
                            self.bounce_sign = -1
                            self.render_current_frame()
                        elif self.x <= pmin_x:
                            self.x = pmin_x
                            self.bounce_sign = 1
                            self.render_current_frame()
                    elif vx < 0 and self.x < pmin_x:
                        self.x = pmax_x
                    elif vx > 0 and self.x > pmax_x:
                        self.x = pmin_x
                else:
                    # Fallback to bottom taskbar if no perchable window is open
                    self.y = max_y
                    vx, _ = self._motion_step_vector()
                    self.x += vx * spd
                    if vx < 0 and self.x < float(bl - self.pet_w):
                        self.x = float(br)
                    elif vx > 0 and self.x > float(br):
                        self.x = float(bl - self.pet_w)
                self.place_window()
                self.move_job = self.win.after(16, self.move_step)
                return

            vx, vy = self._motion_step_vector()
            self.x += vx * spd
            self.y += vy * spd

            if em == "perimeter":
                table = CW_NEXT if self.app.slide_dir != "ccw" else CCW_NEXT
                if self.current_edge == "bottom":
                    self.y = max_y
                    if (vx < 0 and self.x < min_x) or (vx > 0 and self.x > max_x):
                        self._advance_perimeter_corner(table["bottom"])
                elif self.current_edge == "top":
                    self.y = min_y
                    if (vx < 0 and self.x < min_x) or (vx > 0 and self.x > max_x):
                        self._advance_perimeter_corner(table["top"])
                elif self.current_edge == "left":
                    self.x = min_x
                    if (vy < 0 and self.y < min_y) or (vy > 0 and self.y > max_y):
                        self._advance_perimeter_corner(table["left"])
                elif self.current_edge == "right":
                    self.x = max_x
                    if (vy < 0 and self.y < min_y) or (vy > 0 and self.y > max_y):
                        self._advance_perimeter_corner(table["right"])
            elif self.app.slide_dir == "bounce":
                if self.current_edge in ("bottom", "top"):
                    self.y = max_y if self.current_edge == "bottom" else min_y
                    if self.x >= max_x:
                        self.x = max_x
                        self.bounce_sign = -1
                        self.render_current_frame()
                    elif self.x <= min_x:
                        self.x = min_x
                        self.bounce_sign = 1
                        self.render_current_frame()
                else:
                    self.x = min_x if self.current_edge == "left" else max_x
                    if self.y >= max_y:
                        self.y = max_y
                        self.bounce_sign = -1
                        self.render_current_frame()
                    elif self.y <= min_y:
                        self.y = min_y
                        self.bounce_sign = 1
                        self.render_current_frame()
            else:
                if self.current_edge in ("bottom", "top"):
                    self.y = max_y if self.current_edge == "bottom" else min_y
                    if vx < 0 and self.x < float(bl - self.pet_w):
                        self.x = float(br)
                    elif vx > 0 and self.x > float(br):
                        self.x = float(bl - self.pet_w)
                else:
                    self.x = min_x if self.current_edge == "left" else max_x
                    if vy < 0 and self.y < float(bt - self.pet_h):
                        self.y = float(bb)
                    elif vy > 0 and self.y > float(bb):
                        self.y = float(bt - self.pet_h)

            self.place_window()

        self.move_job = self.win.after(16, self.move_step)

    def _nearest_edge(self) -> str:
        bl, bt, br, bb = self.app.get_bounds()
        cx = self.x + self.pet_w / 2.0
        cy = self.y + self.pet_h / 2.0
        dists = {
            "bottom": abs(bb - cy),
            "top": abs(cy - bt),
            "left": abs(cx - bl),
            "right": abs(br - cx),
        }
        return min(dists, key=dists.get)

    def _trigger_dizzy(self) -> None:
        self.shake_flip_times.clear()
        self.shake_last_dir_x = 0
        self.shake_last_dir_y = 0
        self.shake_dizzy_pending = False
        self._close_dizzy_halo()
        self.app.record_stat("shakes")
        if self.app.drunk_enabled and self.role != "darling_companion":
            self.app.add_drunk(15, trigger_wasted=False)
        if self.role == "darling_companion" or self.app.character_mode == "darling":
            darling_puke = [
                e
                for e in self.app.darling_catalog
                if "PUKE" in e["id"].upper() or "COUGH_BLOOD" in e["id"].upper()
            ]
            pool = darling_puke or self.app.puke_catalog
        else:
            pool = self.app.puke_catalog
        dizzy_entry = self.app.pick_random_entry(pool, self.last_click_id, bag_key="puke") if pool else None
        if dizzy_entry is not None and self.start_reaction("corner", forced_entry=dizzy_entry):
            if self.active_clip is not None:
                total_ms = sum(self.active_clip["durations"])
                self.reaction_target_ms = 3500
                self.reaction_loops_left = max(1, math.ceil(3500.0 / max(1, total_ms)))
        self.app.speak_event(self, "puke", fallback_quote="win")

    def on_press(self, event: tk.Event) -> None:
        if self.app.is_sleeping and not self.is_clone:
            self.app.wake_up_from_sleep()
        self._stop_throwing()
        self._stop_ambush()
        self._close_dizzy_halo()
        self._vib_x = 0.0
        self._vib_y = 0.0
        self.drag_start_root = (event.x_root, event.y_root)
        self.drag_moved = False
        self.dragging = False
        self.drag_offset_x = event.x_root - int(round(self.x))
        self.drag_offset_y = event.y_root - int(round(self.y))
        self.drag_history.clear()
        now_pc = time.perf_counter()
        self.drag_history.append((now_pc, event.x_root, event.y_root))
        self.shake_last_dir_x = 0
        self.shake_last_dir_y = 0
        self.shake_last_x = event.x_root
        self.shake_last_y = event.y_root
        self.shake_flip_times.clear()
        self.shake_dizzy_pending = False

    def on_drag_move(self, event: tk.Event) -> None:
        now = time.perf_counter()
        if not self.drag_moved:
            sx, sy = self.drag_start_root
            if math.hypot(event.x_root - sx, event.y_root - sy) < 6:
                return
            self.drag_moved = True
            self.dragging = True
            if self.reaction_mode is not None:
                self.exit_reaction()
            # Orient upright smoothly while held in hand
            self.render_current_frame()
            self.drag_offset_x = max(0, min(self.pet_w, event.x_root - int(round(self.x))))
            self.drag_offset_y = max(0, min(self.pet_h, event.y_root - int(round(self.y))))

        if self.dragging:
            self.x = float(event.x_root - self.drag_offset_x)
            self.y = float(event.y_root - self.drag_offset_y)
            self.place_window()
            self.drag_history.append((now, event.x_root, event.y_root))

            # Detect rapid horizontal/vertical shaking with a true sliding window;
            # let user shake as long as they want, then puke on release or landing!
            flipped = False
            dx_shake = event.x_root - self.shake_last_x
            if abs(dx_shake) >= 14:
                cur_dir_x = 1 if dx_shake > 0 else -1
                if self.shake_last_dir_x != 0 and cur_dir_x != self.shake_last_dir_x:
                    flipped = True
                self.shake_last_dir_x = cur_dir_x
                self.shake_last_x = event.x_root
            dy_shake = event.y_root - self.shake_last_y
            if abs(dy_shake) >= 14:
                cur_dir_y = 1 if dy_shake > 0 else -1
                if self.shake_last_dir_y != 0 and cur_dir_y != self.shake_last_dir_y:
                    flipped = True
                self.shake_last_dir_y = cur_dir_y
                self.shake_last_y = event.y_root
            if flipped:
                self.shake_flip_times.append(now)
                while self.shake_flip_times and (now - self.shake_flip_times[0]) > 1.2:
                    self.shake_flip_times.popleft()
                if len(self.shake_flip_times) >= 3:
                    self.shake_dizzy_pending = True
                    if self.app.throw_trail_enabled and (self.dizzy_halo is None or self.dizzy_halo.closed):
                        self.dizzy_halo = fx_overlay.DizzyHalo(self.app.root)
                        self.dizzy_halo.follow(self.x, self.y, self.pet_w)

    def _compute_throw_velocity(self) -> Tuple[float, float]:
        """Compute release velocity in pixels/second from recent pointer samples."""
        if len(self.drag_history) < 2:
            return 0.0, 0.0
        now = time.perf_counter()
        # If user held the mouse still before releasing, treat as a gentle drop
        if (now - self.drag_history[-1][0]) > 0.085:
            return 0.0, 0.0
        recent = [s for s in self.drag_history if (now - s[0]) <= 0.085]
        if len(recent) < 2:
            recent = [s for s in self.drag_history if (now - s[0]) <= 0.14]
        if len(recent) < 2:
            return 0.0, 0.0
        t0, x0, y0 = recent[0]
        t1, x1, y1 = recent[-1]
        dt = t1 - t0
        if dt < 0.006:
            return 0.0, 0.0
        vx = (x1 - x0) / dt
        vy = (y1 - y0) / dt
        # Clamp magnitude while preserving exact throw angle
        max_speed = 2400.0
        speed = math.hypot(vx, vy)
        if speed > max_speed:
            scale = max_speed / speed
            vx *= scale
            vy *= scale
        return vx, vy

    def on_release(self, _event: tk.Event) -> None:
        if self.drag_moved:
            self.dragging = False
            self.drag_moved = False
            vx, vy = self._compute_throw_velocity()
            speed = math.hypot(vx, vy)
            if self.app.physics_throw_enabled and self.app.moving and speed >= 420.0:
                if self.app.edge_mode == "dvd" and not self.shake_dizzy_pending:
                    self.dvd_dx = vx / speed
                    self.dvd_dy = vy / speed
                    self.render_current_frame()
                else:
                    if not self.throwing:
                        win_utils.begin_high_res_timer()
                    self.throwing = True
                    self.throw_vx = vx
                    self.throw_vy = vy
                    self.throw_last_ts = time.perf_counter()
                    self.app.record_stat("throws")
                    self.app.play_sfx_event("throw", cooldown=0.14)
                    # Reschedule move_step immediately so first throw frame has zero delay
                    if self.move_job:
                        try:
                            self.win.after_cancel(self.move_job)
                        except Exception:
                            pass
                    self.move_job = self.win.after(8, self.move_step)
                    return
            if self.app.moving:
                if self.app.edge_mode == "perimeter":
                    self.current_edge = self._nearest_edge()
                    if not self.is_clone:
                        self.app.current_edge = self.current_edge
                        self.app.save_config()
                elif self.app.edge_mode == "window_perch":
                    self._resolve_perch_window(prefer_near=True)
                self.render_current_frame()
                self.snap_to_edge()
            else:
                self.render_current_frame()
            if self.shake_dizzy_pending:
                self._trigger_dizzy()
        elif not self.app.paused:
            if (
                not self.is_clone
                and self.app.roulette_on_click
                and self.app.roulette_win is None
                and random.random() < self.app.roulette_chance
            ):
                self.app.open_shot_roulette()
                return
            if self.app.click_enabled:
                self.start_reaction("click")
            self.app.record_stat("clicks")
            self.app.speak_event(self, "click", fallback_quote="click")
            if self.app.drunk_enabled and self.role != "darling_companion":
                self.app.add_drunk(4, trigger_wasted=True)


class TaskbarRoombaApp:
    """Shared controller, caches, menu, audio, tray icon, and clone army manager."""

    def __init__(self, image_path: str | None = None, enable_tray: bool = True) -> None:
        self.script_dir = get_bundle_dir()
        self.user_dir = get_user_data_dir()
        self.config_path = os.path.join(self.user_dir, CONFIG_NAME)
        self.audio_dir = os.path.join(self.user_dir, "audio")

        self.root = tk.Tk()

        # Shared settings (defaults; overridden by config.json)
        self.target_height = 112
        self.speed_px_per_tick: float = 1
        self.moving = True
        self.paused = False
        self.edge_mode = "bottom"
        self.current_edge = "bottom"
        self.slide_dir = "cw"
        self.rotate_to_edge = True
        self.flip_on_reverse = True
        self.remove_bg = False
        self.hover_enabled = True
        self.click_enabled = True
        self.idle_enabled = True
        self.idle_freq = "medium"
        self.idle_range = IDLE_RANGES[self.idle_freq]
        self.include_puke = False
        self.hold_last_frame = False
        self.multi_monitor = False
        self.sfx_enabled = True
        self.music_enabled = False
        self.music_path: str | None = None
        self.bgm_volume = 70
        self.voice_volume = 85
        self.sfx_volume = 80
        self.headpat_enabled = True
        self.sleepy_enabled = True
        self.sleepy_timeout_sec = 180
        self.throw_perch_enabled = True
        self.corner_confetti = True
        self.quotes_enabled = True
        self.quotes_lang = "en"  # "vi" | "en"
        self.ui_lang = "vi"  # "vi" | "en"
        self.character_mode = "femme"  # "femme" | "darling"
        self.roulette_on_click = True
        self.roulette_chance = 0.15
        self.roulette_streak = 0
        self.roulette_best = 0
        self.drunk_enabled = True
        self.drunk_level = 0
        self.pomodoro_enabled = True
        self.pomodoro_minutes = 25
        self.physics_throw_enabled = True
        self.auto_hide_fullscreen = True
        self.global_hotkeys_enabled = True
        self.context_aware_enabled = True
        self.audio_bounce_enabled = True
        self.audio_mode = "normal"  # "normal" | "pause_on_other_app" | "mute"
        self._other_app_audio_paused = False
        self._other_app_audio_last_seen = 0.0
        self._last_audio_mode_check_at = 0.0
        self.typing_cheer_enabled = True
        self.ambush_enabled = True
        self.time_of_day_enabled = True
        self.clone_party_enabled = True
        self.shadow_enabled = True
        self.throw_trail_enabled = True
        self.auto_check_updates = True
        self.update_state: Dict[str, object] = {
            "checking": False,
            "info": None,
            "error": None,
            "checked_once": False,
            "downloading": False,
            "done": 0,
            "total": 0,
            "status_msg": "",
            "cancel_event": None,
        }
        self.pack_assets: Dict[str, updater.RemotePackAsset] = {}
        self.pack_state: Dict[str, Dict[str, object]] = {
            p.pack_id: {
                "busy": False,
                "phase": "",
                "done": 0,
                "total": 0,
                "error": None,
                "cancel_event": None,
            }
            for p in updater.AUDIO_PACKS
        }
        self._pack_queue_busy = False
        self.stats: Dict[str, int] = dict(stats_ui.DEFAULT_STATS)
        self.unlocked_achievements: List[str] = []
        self.click_through = False  # Always start interactive for safety
        self.saved_image_path: str | None = None
        self.load_config()
        self.quotes_data: Dict[str, List[Dict[str, str]]] = {
            "click": [],
            "corner": [],
            "win": [],
            "lose": [],
            "break": [],
            "ctx_coding": [],
            "ctx_music": [],
            "ctx_video": [],
            "ctx_chat": [],
            "ctx_gaming": [],
            "tod_morning": [],
            "tod_noon": [],
            "tod_evening": [],
            "tod_late_night": [],
            "ambush": [],
            "drink_drop": [],
        }
        self._voice_chatter_pool: List[Dict[str, str]] = []
        self._quote_bags: Dict[str, List[str]] = {}
        self.load_quotes()
        self._last_sober_at = time.monotonic()
        self._last_cheers_pair_at = 0.0
        self._last_hover_roulette_at = 0.0
        self._last_pomo_label_at = 0.0
        self._last_fs_check_at = 0.0
        self._last_topmost_check_at = 0.0
        self._last_ctx_check_at = 0.0
        self._last_ctx_react_at = time.monotonic() - 60.0
        self._last_ctx_cat: str | None = None
        self._last_ambush_at = time.monotonic()
        self._last_tod_check_at = time.monotonic() - 40.0
        self._last_tod_period: str | None = None
        self._last_tod_late_at = 0.0
        self._last_clone_check_at = 0.0
        self.active_drink: drink_drop.DroppedDrink | None = None
        self.ground_shadow: fx_overlay.GroundShadow | None = None
        self.sparkle_trail: fx_overlay.ThrowSparkleTrail | None = None
        self.current_beat_px = 0.0
        self.audio_intensity = 0.0
        self._audio_peak_ref = 0.12
        self._last_audio_at = 0.0
        self._audio_active_streak = 0
        self.music_playing_detected = False
        self.audio_meter = audio_meter.SystemAudioMeter()
        self.key_poller = win_utils.KeyActivityPoller()
        self.typing_combo = 0
        self._typing_next_milestone = 50
        self._typing_timestamps: deque[float] = deque(maxlen=128)
        self._last_key_at = 0.0
        self._last_typing_cheer_at = 0.0
        self._typing_bounce_px = 0.0
        self.stats_win: stats_ui.StatsWindow | None = None
        self.settings_win: settings_ui.SettingsWindow | None = None
        self.coin_win: coin_toss.CoinTossWindow | None = None
        self.is_sleeping = False
        self.sleep_entry: Dict | None = None
        self._last_sleep_check_at = 0.0
        self.hidden_for_fullscreen = False
        self.hidden_by_user = False
        self._quitting = False
        self._quit_job: str | None = None
        self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
        self.roulette_win: shot_roulette.ShotRouletteWindow | None = None
        self.darling_companion: PetActor | None = None

        # Audio setup
        self.bonk_wav, self.corner_wav = sound_fx.ensure_sfx_files(self.audio_dir)
        vl_user = os.path.join(self.user_dir, "voice_lines.json")
        vl_path = vl_user if os.path.isfile(vl_user) else os.path.join(self.script_dir, "voice_lines.json")
        self.audio_bank = sound_fx.GameAudioBank(
            self.audio_dir, self.bonk_wav, self.corner_wav, voice_lines_path=vl_path
        )
        self.last_bonk_at = 0.0
        self.music_player = sound_fx.MusicPlayer()
        self.music_player.volume = self.bgm_volume
        if not self.music_path:
            self.music_path = sound_fx.find_default_music(self.audio_dir)

        # Shared frame caches
        self.raw_frames: List[Image.Image] = []
        self._clip_bags: Dict[str, List[str]] = {}
        self.durations: List[int] = []
        self.main_cache: Dict[Tuple[str, bool], List[ImageTk.PhotoImage]] = {}
        self.darling_main_frames: List[Image.Image] = []
        self.darling_main_durs: List[int] = []
        self.darling_main_cache: Dict[Tuple[str, bool], List[ImageTk.PhotoImage]] = {}
        self.current_path: str | None = None

        # Reaction catalogs & shared LRU cache
        self.hover_catalog: List[Dict] = []
        self.click_catalog: List[Dict] = []
        self.drink_catalog: List[Dict] = []
        self.puke_catalog: List[Dict] = []
        self.darling_catalog: List[Dict] = []
        self.darling_cheers_entry: Dict | None = None
        self.cheers_entry: Dict | None = None
        self.proposal_entry: Dict | None = None
        self.victory_entry: Dict | None = None
        self.clip_cache: OrderedDict[str, Dict] = OrderedDict()
        self.build_reaction_catalogs()

        # Menu & tray command queue
        self.tray_queue: queue.SimpleQueue[int] = queue.SimpleQueue()
        self.tray: win_utils.TrayIcon | None = None
        self.clones: List[PetActor] = []
        self._clone_counter = 0

        self.build_menu()
        self.key_poller.set_active(self.typing_cheer_enabled)
        self.key_poller.start()

        # Choose initial image
        self.closed = False
        if not image_path and self.saved_image_path and os.path.isfile(self.saved_image_path):
            image_path = self.saved_image_path
        if not image_path:
            image_path = self.prompt_for_image()
        if not image_path:
            self.closed = True
            self.root.destroy()
            return

        if not self.load_image(image_path, apply_actors=False):
            self.closed = True
            self.root.destroy()
            return

        self.main_pet = PetActor(self, self.root, is_clone=False, clone_idx=0)
        if self.shadow_enabled:
            self.ground_shadow = fx_overlay.GroundShadow(self.root)
        self.main_pet.start_loops()

        if self.audio_mode == "pause_on_other_app":
            if self.audio_meter.has_other_app_audio(threshold=0.008):
                self._other_app_audio_paused = True
                self._other_app_audio_last_seen = time.monotonic()

        if (
            self.music_enabled
            and not self.is_audio_suppressed()
            and self.music_path
            and os.path.isfile(self.music_path)
        ):
            self.music_player.play_loop(self.music_path)

        if enable_tray:
            self._start_tray()

        # Re-assert topmost & work-area snap after Windows startup settles
        for delay_ms in (500, 2000, 5000, 10000):
            self.root.after(
                delay_ms,
                lambda: self.ensure_all_topmost(force=True, resnap=True),
            )

        if self.auto_check_updates:
            self.root.after(4500, lambda: self.check_updates_async(silent=True))

        self.save_config()

    def _start_tray(self) -> None:
        ico_path = ensure_tray_icon_file(self.script_dir, self.current_path)
        mods = win_utils.MOD_CONTROL | win_utils.MOD_ALT | win_utils.MOD_NOREPEAT
        hotkeys = [
            (CMD_TOGGLE_CLICK_THROUGH, mods, ord("R")),
            (CMD_TOGGLE_HIDE, mods, ord("H")),
            (CMD_TOGGLE_PAUSE, mods, ord("P")),
            (CMD_DROP_DRINK, mods, ord("D")),
        ]
        self.tray = win_utils.TrayIcon(
            icon_path=ico_path,
            tooltip="Femme Soule Roomba Pet (Click: Cài đặt | Chuột phải: Menu)",
            menu_provider=self._build_tray_menu,
            on_command=lambda cmd: self.tray_queue.put(cmd),
            on_left_click=lambda: self.tray_queue.put(CMD_OPEN_SETTINGS),
            hotkeys=hotkeys,
            hotkeys_enabled=self.global_hotkeys_enabled,
        )
        self.tray.start()

    def _build_tray_menu(self) -> List[Tuple[int, str, bool, bool]]:
        return [
            (CMD_OPEN_SETTINGS, "⚙  Mở Cài đặt (Settings)...", False, False),
            (CMD_OPEN_STATS, "🏆  Thành tựu & Thống kê...", False, False),
            (0, "", False, True),
            (CMD_RING_BELL, "🔔  Rung chuông gọi Femme", False, False),
            (CMD_DROP_DRINK, "🍸  Thả ly rượu (Ctrl+Alt+D)", False, False),
            (CMD_OPEN_ROULETTE, "🥃  Chơi Shot Roulette (2 ly)", False, False),
            (CMD_OPEN_COIN_TOSS, "🪙  Tung đồng xu (Sấp / Ngửa)", False, False),
            (0, "", False, True),
            (CMD_TOGGLE_MUSIC, "🎵  Nhạc nền BGM", self.music_enabled, False),
            (CMD_NEXT_BGM, "⏭  Đổi bài BGM tiếp theo", False, False),
            (0, "", False, True),
            (CMD_TOGGLE_CLICK_THROUGH, "👻  Xuyên chuột (Ctrl+Alt+R)", self.click_through, False),
            (CMD_TOGGLE_HIDE, "👁  Ẩn pet (Ctrl+Alt+H)", self.hidden_by_user, False),
            (CMD_TOGGLE_PAUSE, "⏯  Tạm dừng (Ctrl+Alt+P)", self.paused, False),
            (CMD_SNAP_ALL, "📌  Đưa pet về cạnh màn hình", False, False),
            (0, "", False, True),
            (CMD_QUIT, "🚪  Thoát", False, False),
        ]

    def poll_tray_queue(self) -> None:
        while True:
            try:
                cmd = self.tray_queue.get_nowait()
            except queue.Empty:
                break
            if cmd == CMD_OPEN_SETTINGS:
                self.open_settings_window()
            elif cmd == CMD_OPEN_STATS:
                self.open_stats_window()
            elif cmd == CMD_RING_BELL:
                self.ring_bell()
            elif cmd == CMD_OPEN_ROULETTE:
                self.open_shot_roulette()
            elif cmd == CMD_OPEN_COIN_TOSS:
                self.open_coin_toss()
            elif cmd == CMD_NEXT_BGM:
                self.next_bgm()
            elif cmd == CMD_SNAP_ALL:
                if self.hidden_by_user:
                    self.toggle_hide_pet(notify_tray=False)
                self.snap_all()
            elif cmd == CMD_TOGGLE_CLICK_THROUGH:
                self.click_through_var.set(not self.click_through)
                self.toggle_click_through(notify_tray=True)
            elif cmd == CMD_TOGGLE_HIDE:
                self.toggle_hide_pet(notify_tray=True)
            elif cmd == CMD_DROP_DRINK:
                self.drop_drink()
            elif cmd == CMD_TOGGLE_PAUSE:
                self.toggle_pause()
            elif cmd == CMD_TOGGLE_MUSIC:
                self.music_var.set(not self.music_enabled)
                self.toggle_music()
            elif cmd == CMD_SPAWN_5:
                self.spawn_clones(5)
            elif cmd == CMD_CLEAR_CLONES:
                self.clear_clones()
            elif cmd == CMD_RESET_DEFAULTS:
                self.reset_defaults()
            elif cmd == CMD_QUIT:
                self.quit_app()

    def get_bounds(self) -> Tuple[int, int, int, int]:
        now = time.monotonic()
        cached = getattr(self, "_bounds_cache", None)
        if (
            cached is not None
            and cached[0] == self.multi_monitor
            and (now - cached[1]) < 0.5
        ):
            return cached[2]
        bounds = win_utils.get_work_bounds(self.multi_monitor)
        self._bounds_cache = (self.multi_monitor, now, bounds)
        return bounds

    def get_monitor_areas(self) -> List[Tuple[int, int, int, int]]:
        now = time.monotonic()
        cached = getattr(self, "_areas_cache", None)
        if cached is not None and (now - cached[0]) < 0.5:
            return cached[1]
        areas = win_utils.get_all_monitor_work_areas()
        self._areas_cache = (now, areas)
        return areas

    def get_local_y_bounds(self, cx: float) -> Tuple[int, int]:
        if not self.multi_monitor:
            _bl, bt, _br, bb = self.get_bounds()
            return bt, bb
        return win_utils.get_monitor_y_bounds_at(cx, self.get_monitor_areas())

    def get_all_hwnds(self) -> Set[int]:
        hwnds = {self.main_pet.hwnd} if hasattr(self, "main_pet") and self.main_pet.hwnd else set()
        for c in self.clones:
            if c.hwnd:
                hwnds.add(c.hwnd)
        if self.darling_companion and self.darling_companion.hwnd:
            hwnds.add(self.darling_companion.hwnd)
        return hwnds

    def all_actors(self) -> List[PetActor]:
        actors = [self.main_pet] if hasattr(self, "main_pet") else []
        actors.extend(c for c in self.clones if c.alive)
        if self.darling_companion and self.darling_companion.alive:
            actors.append(self.darling_companion)
        return actors

    def load_raw_clip_for_ui(self, path: str) -> Tuple[List[Image.Image], List[int]]:
        return load_animation_frames(path, strip_blank_edges=True)

    def add_drunk(self, delta: int, trigger_wasted: bool = True) -> None:
        if not self.drunk_enabled:
            return
        if delta > 0:
            self.record_stat("drinks_served")
        self.drunk_level = max(0, min(100, int(self.drunk_level + delta)))
        if hasattr(self, "drunk_status_lbl"):
            self._update_drunk_menu_label()
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win._update_status_bars()
        if trigger_wasted and self.drunk_level >= 100:
            self.drunk_level = 25
            if self.puke_catalog and hasattr(self, "main_pet"):
                wasted_entry = self.pick_random_entry(self.puke_catalog, self.main_pet.last_click_id, bag_key="puke")
                if wasted_entry is not None:
                    self.main_pet.start_reaction("corner", forced_entry=wasted_entry)
            if hasattr(self, "main_pet") and self.quotes_enabled:
                self.main_pet.say_quote("click")
            self.save_config()

    def _update_drunk_menu_label(self) -> None:
        try:
            self.drunk_menu.entryconfigure(0, label=f"Độ say hiện tại: {self.drunk_level}%")
        except Exception:
            pass

    def _update_pomo_menu_label(self) -> None:
        if not hasattr(self, "pomo_menu"):
            return
        try:
            if not self.pomodoro_enabled:
                self.pomo_menu.entryconfigure(0, label="Trạng thái: Đang tắt")
            else:
                rem = max(0, int(round(self.next_break_at - time.monotonic())))
                mm, ss = divmod(rem, 60)
                self.pomo_menu.entryconfigure(0, label=f"Còn lại: {mm:02d}:{ss:02d}")
        except Exception:
            pass

    def trigger_break_reminder(self, from_timer: bool = False) -> None:
        if from_timer:
            self.record_stat("pomo_done")
        self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
        self._update_pomo_menu_label()
        if not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        # Close inline roulette if open so reminder displays cleanly
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win.close(resume_pet=False)
        if self.settings_win and not self.settings_win.closed:
            self.settings_win.close()
        entry = self.cheers_entry or self.pick_random_entry(self.click_pool(), None)
        if entry is not None:
            self.main_pet.start_reaction("corner", forced_entry=entry)
        self.speak_event(self.main_pet, "break", fallback_quote="break")

    def tick_drunk_and_companion(self) -> None:
        now = time.monotonic()
        if self.drunk_level > 0 and (now - self._last_sober_at) >= 12.0:
            self._last_sober_at = now
            self.drunk_level = max(0, self.drunk_level - 1)
            self._update_drunk_menu_label()
            if self.roulette_win and not self.roulette_win.closed:
                self.roulette_win._update_status_bars()

        # AFK Sleepy Mode check every ~2s
        if (now - self._last_sleep_check_at) >= 2.0:
            self._last_sleep_check_at = now
            idle_sec = win_utils.get_idle_seconds()
            if (
                self.sleepy_enabled
                and not self.is_sleeping
                and not self.paused
                and not self.hidden_for_fullscreen
                and not self.hidden_by_user
                and not self._quitting
                and hasattr(self, "main_pet")
                and self.main_pet.alive
                and not self.main_pet.dragging
                and not self.main_pet.throwing
                and self.main_pet.ambush_state is None
                and self.roulette_win is None
                and self.coin_win is None
                and idle_sec >= self.sleepy_timeout_sec
            ):
                self.enter_sleep_mode()
            elif self.is_sleeping and idle_sec < 1.5:
                self.wake_up_from_sleep()

        if self.pomodoro_enabled and not self.paused and not self.hidden_for_fullscreen and not self.hidden_by_user:
            if now >= self.next_break_at:
                self.trigger_break_reminder(from_timer=True)
            elif (now - self._last_pomo_label_at) >= 1.0:
                self._last_pomo_label_at = now
                self._update_pomo_menu_label()

        # Auto-pause pet audio when another application is playing sound
        if (
            self.audio_mode == "pause_on_other_app"
            and not self._quitting
            and (now - self._last_audio_mode_check_at) >= 0.35
        ):
            self._last_audio_mode_check_at = now
            other_playing = self.audio_meter.has_other_app_audio(threshold=0.008)
            if other_playing:
                self._other_app_audio_last_seen = now
                if not self._other_app_audio_paused:
                    self._other_app_audio_paused = True
                    self._apply_audio_mode_state()
            elif self._other_app_audio_paused and (now - self._other_app_audio_last_seen) >= 1.5:
                self._other_app_audio_paused = False
                self._apply_audio_mode_state()

        # Audio-reactive dance animation detection & intensity tracking (WASAPI)
        if self.audio_bounce_enabled and not self.paused and not self.hidden_for_fullscreen and not self.hidden_by_user:
            peak = self.audio_meter.get_peak()
            if peak > 0.008:
                self._last_audio_at = now
                self._audio_active_streak = min(10, self._audio_active_streak + 1)
                if self._audio_active_streak >= 3:
                    self.music_playing_detected = True
                # Slow-decaying ceiling adapts to system volume while preserving song dynamics
                self._audio_peak_ref = max(0.06, self._audio_peak_ref * 0.9985, peak)
                norm = min(1.0, peak / max(0.06, self._audio_peak_ref))
                alpha = 0.25 if norm > self.audio_intensity else 0.08
                self.audio_intensity += (norm - self.audio_intensity) * alpha
            else:
                self.audio_intensity *= 0.88
                if self.audio_intensity < 0.01:
                    self.audio_intensity = 0.0
                if (now - self._last_audio_at) >= 2.2:
                    self._audio_active_streak = 0
                    self.music_playing_detected = False
        else:
            self.audio_intensity = 0.0
            self._audio_active_streak = 0
            self.music_playing_detected = False

        # Typing Cheer: rhythmic bounce while typing + milestone confetti & cheers
        typing_active = (
            self.typing_cheer_enabled
            and not self.paused
            and not self.hidden_for_fullscreen
            and not self.hidden_by_user
            and not self._quitting
        )
        self.key_poller.set_active(typing_active)
        if typing_active:
            new_keys = self.key_poller.consume_count()
            if new_keys > 0:
                self._last_key_at = now
                self.typing_combo += new_keys
                for _ in range(min(new_keys, 12)):
                    self._typing_timestamps.append(now)
                while self._typing_timestamps and (now - self._typing_timestamps[0]) > 3.0:
                    self._typing_timestamps.popleft()
                kps = len(self._typing_timestamps) / 3.0
                impulse = min(14.0, 4.5 + kps * 1.1)
                self._typing_bounce_px = max(self._typing_bounce_px, impulse)
                if self.typing_combo >= self._typing_next_milestone:
                    reached = self._typing_next_milestone
                    self._typing_next_milestone = self._next_typing_milestone(reached)
                    if (now - self._last_typing_cheer_at) >= 6.0:
                        self._last_typing_cheer_at = now
                        self._celebrate_typing_combo(reached)
            elif self.typing_combo > 0 and (now - self._last_key_at) >= 4.5:
                self.typing_combo = 0
                self._typing_next_milestone = 50
                self._typing_timestamps.clear()

            if self._typing_bounce_px > 0.25:
                self._typing_bounce_px *= 0.78
                if self._typing_bounce_px <= 0.25:
                    self._typing_bounce_px = 0.0
                if hasattr(self, "main_pet") and self.main_pet.alive:
                    self.main_pet.place_window()
        else:
            if self._typing_bounce_px > 0.0:
                self._typing_bounce_px = 0.0
                if hasattr(self, "main_pet") and self.main_pet.alive:
                    self.main_pet.place_window()

        # Context-aware foreground app reaction
        if (
            self.context_aware_enabled
            and not self.paused
            and not self.hidden_for_fullscreen
            and not self.hidden_by_user
            and not self._quitting
            and (now - self._last_ctx_check_at) >= 5.0
        ):
            self._last_ctx_check_at = now
            if (
                hasattr(self, "main_pet")
                and self.main_pet.alive
                and self.main_pet.reaction_mode is None
                and not self.main_pet.dragging
                and not self.main_pet.throwing
                and self.roulette_win is None
            ):
                title, exe_name = win_utils.get_foreground_window_info(self.get_all_hwnds())
                cat = win_utils.classify_foreground_context(title, exe_name)
                if cat is not None:
                    cooldown = 40.0 if cat != self._last_ctx_cat else 65.0
                    if (now - self._last_ctx_react_at) >= cooldown:
                        self._last_ctx_react_at = now
                        self._last_ctx_cat = cat
                        if self.quotes_enabled:
                            # Mix context-specific lines with general Femme Soule chatter
                            if random.random() < 0.58:
                                self.main_pet.say_quote(cat)
                            else:
                                self.speak_event(self.main_pet, "click", fallback_quote="click")
                        if self.idle_enabled and self.hover_pool():
                            self.main_pet.start_reaction("idle")

        # Auto-hide when a fullscreen game or video is active
        if self.auto_hide_fullscreen and not self._quitting and (now - self._last_fs_check_at) >= 1.0:
            self._last_fs_check_at = now
            fs = win_utils.is_fullscreen_app_active(self.get_all_hwnds())
            if fs and not self.hidden_for_fullscreen:
                self.hidden_for_fullscreen = True
                if self.roulette_win and not self.roulette_win.closed:
                    self.roulette_win.close(resume_pet=False)
                if self.active_drink and not self.active_drink.closed:
                    self.active_drink.close()
                    self.active_drink = None
                if self.ground_shadow and not self.ground_shadow.closed:
                    self.ground_shadow.update_for_pet(0, 0, 1, 1, 0, visible=False)
                for actor in self.all_actors():
                    actor.close_bubble()
                    try:
                        actor.win.withdraw()
                    except Exception:
                        pass
            elif not fs and self.hidden_for_fullscreen:
                self.hidden_for_fullscreen = False
                if not self.hidden_by_user:
                    for actor in self.all_actors():
                        try:
                            actor.win.deiconify()
                            actor.ensure_topmost(force=True)
                        except Exception:
                            pass

        # Periodically keep pet windows in the topmost Z-order band (e.g. after Explorer/taskbar boot or focus changes)
        if not self._quitting and (now - self._last_topmost_check_at) >= 3.0:
            self._last_topmost_check_at = now
            self.ensure_all_topmost(force=True, resnap=False)

        # Time-of-day greeting / late-night reminder (checked every 60s)
        if (
            self.time_of_day_enabled
            and not self.paused
            and not self.hidden_for_fullscreen
            and not self.hidden_by_user
            and not self._quitting
            and (now - self._last_tod_check_at) >= 60.0
        ):
            self._last_tod_check_at = now
            hr = datetime.datetime.now().hour
            if 5 <= hr <= 10:
                period = "tod_morning"
            elif 11 <= hr <= 13:
                period = "tod_noon"
            elif 18 <= hr <= 22:
                period = "tod_evening"
            elif hr >= 23 or hr <= 4:
                period = "tod_late_night"
            else:
                period = None
            should_say = False
            if period is not None:
                if period != self._last_tod_period:
                    should_say = True
                elif period == "tod_late_night" and (now - self._last_tod_late_at) >= 2700.0:
                    should_say = True
            if (
                should_say
                and hasattr(self, "main_pet")
                and self.main_pet.alive
                and self.main_pet.reaction_mode is None
                and not self.main_pet.dragging
                and not self.main_pet.throwing
                and self.roulette_win is None
            ):
                self._last_tod_period = period
                if period == "tod_late_night":
                    self._last_tod_late_at = now
                if self.quotes_enabled:
                    self.main_pet.say_quote(period)
                if self.cheers_entry is not None:
                    self.main_pet.start_reaction("corner", forced_entry=self.cheers_entry)

        # Occasional Cursor Ambush (~every 115s when idle & moving)
        if (
            self.ambush_enabled
            and self.moving
            and not self.paused
            and not self.click_through
            and not self.hidden_for_fullscreen
            and not self.hidden_by_user
            and not self._quitting
            and (now - self._last_ambush_at) >= 115.0
        ):
            if (
                hasattr(self, "main_pet")
                and self.main_pet.alive
                and self.main_pet.reaction_mode is None
                and self.main_pet.ambush_state is None
                and not self.main_pet.dragging
                and not self.main_pet.throwing
                and self.active_drink is None
                and self.roulette_win is None
            ):
                self.trigger_cursor_ambush()

        # Clone Party: nearby clones Cheers & bounce playfully!
        if (
            self.clone_party_enabled
            and self.clones
            and not self.paused
            and not self.hidden_for_fullscreen
            and not self.hidden_by_user
            and (now - self._last_clone_check_at) >= 0.45
        ):
            self._last_clone_check_at = now
            party_actors = [a for a in ([self.main_pet] + list(self.clones)) if a.alive]
            n_act = len(party_actors)
            for i in range(n_act):
                a = party_actors[i]
                if (
                    a.reaction_mode is not None
                    or a.dragging
                    or a.throwing
                    or a.ambush_state is not None
                    or (now - a._last_clone_party_at) < 14.0
                ):
                    continue
                ax = a.x + a.pet_w / 2.0
                ay = a.y + a.pet_h / 2.0
                for j in range(i + 1, n_act):
                    b = party_actors[j]
                    if (
                        b.reaction_mode is not None
                        or b.dragging
                        or b.throwing
                        or b.ambush_state is not None
                        or (now - b._last_clone_party_at) < 14.0
                    ):
                        continue
                    bx = b.x + b.pet_w / 2.0
                    by = b.y + b.pet_h / 2.0
                    if math.hypot(ax - bx, ay - by) < 68.0:
                        a._last_clone_party_at = now
                        b._last_clone_party_at = now
                        if self.edge_mode == "dvd":
                            a.dvd_dx = -a.dvd_dx
                            b.dvd_dx = -b.dvd_dx
                        if self.cheers_entry is not None:
                            a.start_reaction("corner", forced_entry=self.cheers_entry)
                            b.start_reaction("corner", forced_entry=self.cheers_entry)
                        self.play_bonk_sfx()
                        break

        # Cute pair Cheers when Darling companion catches up close to Femme Soule!
        if (
            self.darling_companion
            and self.darling_companion.alive
            and hasattr(self, "main_pet")
            and self.main_pet.reaction_mode is None
            and self.darling_companion.reaction_mode is None
            and (now - self._last_cheers_pair_at) >= 20.0
        ):
            dx = (self.main_pet.x + self.main_pet.pet_w / 2.0) - (
                self.darling_companion.x + self.darling_companion.pet_w / 2.0
            )
            dy = (self.main_pet.y + self.main_pet.pet_h / 2.0) - (
                self.darling_companion.y + self.darling_companion.pet_h / 2.0
            )
            if math.hypot(dx, dy) < 110.0:
                self._last_cheers_pair_at = now
                if self.cheers_entry:
                    self.main_pet.start_reaction("corner", forced_entry=self.cheers_entry)
                if self.darling_cheers_entry:
                    self.darling_companion.start_reaction("corner", forced_entry=self.darling_cheers_entry)
                if self.quotes_enabled:
                    self.main_pet.say_quote("corner")

    def open_shot_roulette(self) -> None:
        if self.click_through:
            return
        if self.roulette_win is not None and not self.roulette_win.closed:
            try:
                for gw in self.roulette_win.glass_wins:
                    gw.lift()
            except Exception:
                pass
            return

        def _on_close() -> None:
            self.roulette_win = None

        self.speak_event(self.main_pet, "roulette_open", fallback_quote=None)
        self.roulette_win = shot_roulette.ShotRouletteWindow(self, on_close=_on_close)

    def _ensure_darling_main_frames(self) -> None:
        if self.darling_main_frames:
            return
        standby = os.path.join(self.script_dir, "library", "darling", "Darling_Standby.gif")
        if os.path.isfile(standby):
            try:
                self.darling_main_frames, self.darling_main_durs = load_animation_frames(
                    standby, strip_blank_edges=True
                )
            except Exception:
                pass

    def get_darling_main_frames(self, edge: str, flipped: bool) -> List[ImageTk.PhotoImage]:
        self._ensure_darling_main_frames()
        key = (edge, flipped)
        frames = self.darling_main_cache.get(key)
        if frames is None:
            frames = [
                prepare_tk_frame(
                    fr,
                    int(round(self.target_height * 1.15)),
                    remove_bg=False,
                    edge=edge,
                    flipped=flipped,
                    rotate_to_edge=self.rotate_to_edge,
                )
                for fr in self.darling_main_frames
            ]
            self.darling_main_cache[key] = frames
        return frames

    def set_character_mode(self, mode: str) -> None:
        if mode not in ("femme", "darling"):
            return
        self.character_mode = mode
        self.char_var.set(mode)
        if mode == "darling":
            standby = os.path.join(self.script_dir, "library", "darling", "Darling_Standby.gif")
            if os.path.isfile(standby):
                self.load_image(standby, apply_actors=True)
        else:
            default_femme = os.path.join(self.script_dir, "TYPEC_01_pet.webp")
            if os.path.isfile(default_femme):
                self.load_image(default_femme, apply_actors=True)
        self.save_config()

    def toggle_darling_companion(self) -> None:
        want = self.darling_comp_var.get()
        if want:
            if self.darling_companion is None or not self.darling_companion.alive:
                self._ensure_darling_main_frames()
                if not self.darling_main_frames:
                    self.darling_comp_var.set(False)
                    return
                tl = tk.Toplevel(self.root)
                self.darling_companion = PetActor(
                    self, tl, is_clone=True, clone_idx=99, role="darling_companion"
                )
                self.darling_companion.start_loops()
        else:
            if self.darling_companion is not None:
                self.darling_companion.stop_and_destroy()
                self.darling_companion = None

    def load_quotes(self) -> None:
        user_q = os.path.join(self.user_dir, "quotes.json")
        qpath = user_q if os.path.isfile(user_q) else os.path.join(self.script_dir, "quotes.json")
        if not os.path.isfile(qpath):
            return
        try:
            with open(qpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.quotes_data = {
                    "click": list(data.get("click", [])),
                    "corner": list(data.get("corner", [])),
                    "win": list(data.get("win", [])),
                    "lose": list(data.get("lose", [])),
                    "break": list(data.get("break", [])),
                    "ctx_coding": list(data.get("ctx_coding", [])),
                    "ctx_music": list(data.get("ctx_music", [])),
                    "ctx_video": list(data.get("ctx_video", [])),
                    "ctx_chat": list(data.get("ctx_chat", [])),
                    "ctx_gaming": list(data.get("ctx_gaming", [])),
                    "tod_morning": list(data.get("tod_morning", [])),
                    "tod_noon": list(data.get("tod_noon", [])),
                    "tod_evening": list(data.get("tod_evening", [])),
                    "tod_late_night": list(data.get("tod_late_night", [])),
                    "ambush": list(data.get("ambush", [])),
                    "drink_drop": list(data.get("drink_drop", [])),
                }
        except Exception:
            pass
        # Also load conversational lines from voice_lines.json so EN/JP chatter has full variety
        self._voice_chatter_pool = []
        vl_prefixes = (
            "BAR_TALK_",
            "BAR_F_",
            "BATTLE_B-CHOICE_",
            "BATTLE_B-CONFIRM_",
            "BATTLE_B-CANCEL_",
            "BATTLE_CHEERS_",
            "BATTLE_BOTTLE_",
        )
        ab = getattr(self, "audio_bank", None)
        vl_src = getattr(ab, "voice_lines", None) or {}
        if not vl_src:
            vpath = os.path.join(self.script_dir, "voice_lines.json")
            if os.path.isfile(vpath):
                try:
                    with open(vpath, "r", encoding="utf-8") as f:
                        vl_src = json.load(f)
                except Exception:
                    vl_src = {}
        seen_en: Set[str] = set()
        for k, entry in vl_src.items():
            if not isinstance(entry, dict) or not k.startswith(vl_prefixes):
                continue
            en_txt = str(entry.get("en") or "").strip()
            jp_txt = str(entry.get("jp") or "").strip()
            if len(en_txt) < 10 or en_txt in seen_en:
                continue
            seen_en.add(en_txt)
            self._voice_chatter_pool.append({"en": en_txt, "jp": jp_txt or en_txt})
        self._quote_bags.clear()

    def pick_quote(self, category: str, last_text: str | None) -> str | None:
        items = list(self.quotes_data.get(category) or self.quotes_data.get("click") or [])
        lang = self.quotes_lang if self.quotes_lang in ("vi", "en", "jp") else "en"
        if category == "click" and lang in ("en", "jp") and self._voice_chatter_pool:
            items.extend(self._voice_chatter_pool)
        if not items:
            return None
        texts: List[str] = []
        seen_t: Set[str] = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            t = it.get(lang) or it.get("en") or it.get("vi")
            if isinstance(t, str):
                t = t.strip()
                if t and t not in seen_t:
                    seen_t.add(t)
                    texts.append(t)
        if not texts:
            return None
        if len(texts) == 1:
            return texts[0]
        bag_key = f"{lang}:{category}"
        bag = self._quote_bags.get(bag_key)
        if not bag:
            bag = list(texts)
            random.shuffle(bag)
            if last_text and len(bag) > 1 and bag[-1] == last_text:
                bag[0], bag[-1] = bag[-1], bag[0]
            self._quote_bags[bag_key] = bag
        return bag.pop()

    def is_audio_suppressed(self) -> bool:
        return self.audio_mode == "mute" or (
            self.audio_mode == "pause_on_other_app" and self._other_app_audio_paused
        )

    def _apply_audio_mode_state(self) -> None:
        if self.is_audio_suppressed():
            sound_fx.stop_sfx_channels()
            if self.music_player.playing_path:
                self.music_player.pause()
        else:
            if self.music_enabled:
                if self.music_player.playing_path and self.music_player.paused:
                    self.music_player.resume()
                elif (
                    not self.music_player.playing_path
                    and self.music_path
                    and os.path.isfile(self.music_path)
                ):
                    self.music_player.play_loop(self.music_path, volume=self.bgm_volume)

    def set_audio_mode(self, mode: str) -> None:
        if mode not in VALID_AUDIO_MODES:
            return
        self.audio_mode = mode
        if hasattr(self, "audio_mode_var"):
            self.audio_mode_var.set(mode)
        if mode != "pause_on_other_app":
            self._other_app_audio_paused = False
        else:
            self._last_audio_mode_check_at = 0.0
            other_playing = self.audio_meter.has_other_app_audio(threshold=0.008)
            self._other_app_audio_paused = other_playing
            if other_playing:
                self._other_app_audio_last_seen = time.monotonic()
        self._apply_audio_mode_state()
        if hasattr(self, "menu"):
            self._populate_context_menu()
        self.save_config()

    def play_sfx_event(self, event: str, cooldown: float = 0.16) -> str | None:
        if not self.sfx_enabled or self.is_audio_suppressed():
            return None
        now = time.monotonic()
        if event in ("bonk", "throw", "short_vocal") and (now - self.last_bonk_at) < cooldown:
            return None
        if event in ("bonk", "throw", "short_vocal"):
            self.last_bonk_at = now
        return self.audio_bank.play(
            event,
            lang=self.quotes_lang,
            play_audio=True,
            voice_volume=self.voice_volume,
            sfx_volume=self.sfx_volume,
        )

    def speak_event(
        self, actor: PetActor | None, event: str, fallback_quote: str | None = None
    ) -> None:
        """Play synced game voice+subtitle (EN/JP), or short vocalization for custom/VI quotes."""
        can_play = self.sfx_enabled and not self.is_audio_suppressed()
        if self.quotes_lang == "vi" and fallback_quote and actor is not None and actor.alive and self.quotes_enabled:
            sfx_ev = "puke" if event in ("puke", "roulette_win") else "short_vocal"
            self.audio_bank.play(
                sfx_ev,
                lang="en",
                play_audio=can_play,
                voice_volume=self.voice_volume,
                sfx_volume=self.sfx_volume,
            )
            actor.say_quote(fallback_quote, play_vocal=False)
            return

        line = self.audio_bank.play(
            event,
            lang=self.quotes_lang,
            play_audio=can_play,
            voice_volume=self.voice_volume,
            sfx_volume=self.sfx_volume,
        )
        if actor is None or not actor.alive or not self.quotes_enabled:
            return
        if line:
            actor.say_text(line)
        elif fallback_quote:
            actor.say_quote(fallback_quote, play_vocal=False)

    def play_bonk_sfx(self) -> None:
        self.play_sfx_event("bonk", cooldown=0.18)

    def play_corner_sfx(self) -> None:
        self.play_sfx_event("corner", cooldown=0.0)

    def build_reaction_catalogs(self) -> None:
        self.hover_catalog = []
        self.click_catalog = []
        self.drink_catalog = []
        self.puke_catalog = []
        self.cheers_entry = None
        self.proposal_entry = None
        self.victory_entry = None

        hover_dir = os.path.join(self.script_dir, "hover")
        meta: Dict[str, Dict] = {}
        meta_path = os.path.join(hover_dir, "meta.json")
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}

        if os.path.isdir(hover_dir):
            hd_names = sorted(meta.keys()) if meta else [
                os.path.basename(p)
                for p in sorted(
                    glob.glob(os.path.join(hover_dir, "*.webp"))
                    + glob.glob(os.path.join(hover_dir, "*.gif"))
                    + glob.glob(os.path.join(hover_dir, "*.png"))
                )
            ]
            for name in hd_names:
                path = os.path.join(hover_dir, name)
                if not os.path.isfile(path):
                    continue
                info = meta.get(name, {})
                entry = {
                    "id": f"hd:{name}",
                    "path": path,
                    "height_mult": float(info.get("height_mult", 1.0) or 1.0),
                    "durations": info.get("durations"),
                }
                self.hover_catalog.append(entry)
                if "CHEERS" in name.upper():
                    self.click_catalog.append(entry)
                    self.cheers_entry = entry

        hd_dup_skip_stems = {
            "FemmeSoule_Standby_B02",
            "FemmeSoule_Cheers_C1",
            "FemmeSoule_Standby_C07",
        }
        lib_dir = os.path.join(self.script_dir, "library", "femme_soule")
        if os.path.isdir(lib_dir):
            # Prefer HD .webp over .gif when both exist for the same stem
            stem_map: Dict[str, str] = {}
            for fn in sorted(os.listdir(lib_dir)):
                low = fn.lower()
                if not low.endswith((".webp", ".gif")):
                    continue
                stem = os.path.splitext(fn)[0]
                if stem in hd_dup_skip_stems:
                    continue
                if stem not in stem_map or low.endswith(".webp"):
                    stem_map[stem] = fn

            for stem in sorted(stem_map.keys()):
                fn = stem_map[stem]
                path = os.path.join(lib_dir, fn)
                entry = {
                    "id": f"lib:{stem}",
                    "path": path,
                    "height_mult": 1.25,
                    "durations": None,
                }
                if stem == "FemmeSoule_Standby_A_Close":
                    self.sleep_entry = entry
                elif stem.startswith("FemmeSoule_Drink_"):
                    self.drink_catalog.append(entry)
                elif stem.startswith(("FemmeSoule_Standby_", "FemmeSoule_Cheers_", "FemmeSoule_Proposal_")):
                    self.hover_catalog.append(entry)
                elif stem.startswith((
                    "FemmeSoule_Victory_",
                    "FemmeSoule_Bow",
                    "FemmeSoule_ProposalAccepted_",
                    "FemmeSoule_Result_",
                    "FemmeSoule_Shuffle_",
                )):
                    self.click_catalog.append(entry)
                elif stem.startswith("FemmeSoule_Puke_") or stem == "Blargh":
                    self.puke_catalog.append(entry)

                if stem.startswith("FemmeSoule_Cheers_"):
                    self.click_catalog.append(entry)
                    if self.cheers_entry is None:
                        self.cheers_entry = entry
                if stem == "FemmeSoule_Proposal_A":
                    self.proposal_entry = entry
                if stem == "FemmeSoule_Victory_B":
                    self.victory_entry = entry

        self.darling_catalog = []
        self.darling_cheers_entry = None
        darling_dir = os.path.join(self.script_dir, "library", "darling")
        if os.path.isdir(darling_dir):
            d_stem_map: Dict[str, str] = {}
            for fn in sorted(os.listdir(darling_dir)):
                low = fn.lower()
                if not low.endswith((".webp", ".gif")):
                    continue
                stem = os.path.splitext(fn)[0]
                if stem not in d_stem_map or low.endswith(".webp"):
                    d_stem_map[stem] = fn
            for stem in sorted(d_stem_map.keys()):
                fn = d_stem_map[stem]
                path = os.path.join(darling_dir, fn)
                entry = {
                    "id": f"darling:{stem}",
                    "path": path,
                    "height_mult": 1.25,
                    "durations": None,
                }
                self.darling_catalog.append(entry)
                if "CHEERS" in stem.upper():
                    self.darling_cheers_entry = entry

    def current_music_tier(self, prev_tier: int = -1) -> int:
        """Map smoothed audio intensity [0..1] to 0 (soft), 1 (medium), 2 (intense) with hysteresis."""
        v = self.audio_intensity
        if prev_tier == 0:
            if v >= 0.74:
                return 2
            return 1 if v >= 0.42 else 0
        if prev_tier == 1:
            if v >= 0.74:
                return 2
            if v < 0.33:
                return 0
            return 1
        if prev_tier == 2:
            if v < 0.33:
                return 0
            return 1 if v < 0.65 else 2
        if v >= 0.72:
            return 2
        if v >= 0.38:
            return 1
        return 0

    def music_clip_for_tier(self, tier: int, is_darling: bool = False) -> Dict | None:
        """Pick the intensity-matched clip: 0=Result_A2 (soft), 1=Result_B2 (mid), 2=Result_C (high)."""
        if is_darling or (self.character_mode == "darling" and self.darling_catalog):
            pref = [
                ("STANDBY", "TWOHAND"),
                ("BELL", "COINTOSS"),
                ("CHEERS",),
            ][max(0, min(2, tier))]
            for key in pref:
                for e in self.darling_catalog:
                    if key in e["id"].upper():
                        return e
            return self.darling_catalog[0] if self.darling_catalog else None

        ordered_ids = (
            "lib:FemmeSoule_Result_A2",
            "lib:FemmeSoule_Result_B2",
            "lib:FemmeSoule_Result_C",
        )
        wanted = ordered_ids[max(0, min(2, tier))]
        for e in self.click_catalog:
            if e["id"] == wanted:
                return e
        pool = [e for e in self.click_catalog if e["id"] in ordered_ids]
        return pool[0] if pool else (self.hover_catalog[0] if self.hover_catalog else None)

    def drink_pool(self, kind: str = "any") -> List[Dict]:
        if self.character_mode == "darling" and self.darling_catalog:
            d = [e for e in self.darling_catalog if "DRINK" in e["id"].upper()]
            return d or self.darling_catalog
        if kind == "water":
            water_ids = {
                "lib:FemmeSoule_Drink_A1",
                "lib:FemmeSoule_Drink_B1",
                "lib:FemmeSoule_Drink_C1",
            }
            d = [e for e in self.drink_catalog if e["id"] in water_ids]
            return d or self.drink_catalog or self.hover_pool()
        if kind == "alcohol":
            alc_ids = {
                "lib:FemmeSoule_Drink_A2",
                "lib:FemmeSoule_Drink_B2",
                "lib:FemmeSoule_Drink_C2",
            }
            d = [e for e in self.drink_catalog if e["id"] in alc_ids]
            return d or self.drink_catalog or self.hover_pool()
        return self.drink_catalog or self.hover_pool()

    def hover_pool(self) -> List[Dict]:
        if self.character_mode == "darling" and self.darling_catalog:
            return self.darling_catalog
        return self.hover_catalog + (self.puke_catalog if self.include_puke else [])

    def click_pool(self) -> List[Dict]:
        if self.character_mode == "darling" and self.darling_catalog:
            return self.darling_catalog
        return self.click_catalog + (self.puke_catalog if self.include_puke else [])

    def idle_pool(self) -> List[Dict]:
        if self.character_mode == "darling" and self.darling_catalog:
            return self.darling_catalog
        seen = set()
        pool: List[Dict] = []
        for entry in self.hover_catalog + self.click_catalog + (
            self.puke_catalog if self.include_puke else []
        ):
            if entry["id"] not in seen:
                seen.add(entry["id"])
                pool.append(entry)
        return pool

    def pick_random_entry(
        self,
        pool: List[Dict],
        last_id: str | None,
        bag_key: str | None = None,
    ) -> Dict | None:
        """Shuffle-bag picker: guarantees every clip in pool plays once per full cycle."""
        if not pool:
            return None
        by_id: Dict[str, Dict] = {}
        for e in pool:
            by_id[e["id"]] = e
        if len(by_id) == 1:
            return next(iter(by_id.values()))

        key = bag_key or f"pool:{len(by_id)}:{hash(tuple(sorted(by_id.keys())))}"
        bags = getattr(self, "_clip_bags", None)
        if bags is None:
            bags = {}
            self._clip_bags = bags

        bag = [cid for cid in bags.get(key, []) if cid in by_id]
        if not bag:
            bag = list(by_id.keys())
            random.shuffle(bag)
            # Avoid repeating the last clip from the previous cycle
            if last_id is not None and len(bag) > 1 and bag[-1] == last_id:
                swap_idx = random.randrange(0, len(bag) - 1)
                bag[-1], bag[swap_idx] = bag[swap_idx], bag[-1]

        chosen_id = bag.pop()
        bags[key] = bag
        return by_id[chosen_id]

    def _clip_memory_bytes(self, clip: Dict) -> int:
        single = int(clip.get("single_edge_bytes", 0))
        edges = len(clip.get("tk_cache", {}))
        raw_mult = 1 if clip.get("raw_frames") else 0
        return single * max(1, edges + raw_mult)

    def _evict_clip_cache(self, force_gc: bool = False) -> None:
        in_use = {
            id(a.active_clip) for a in self.all_actors() if a.active_clip is not None
        }
        evicted = False
        while True:
            total_bytes = sum(
                self._clip_memory_bytes(c) for c in self.clip_cache.values()
            )
            over_count = len(self.clip_cache) > MAX_CACHED_CLIPS
            over_bytes = total_bytes > MAX_CLIP_CACHE_BYTES
            if not over_count and not over_bytes:
                break
            victim_id = None
            for cid, c in self.clip_cache.items():
                if id(c) not in in_use:
                    victim_id = cid
                    break
            if victim_id is None:
                break
            victim = self.clip_cache.pop(victim_id)
            victim["raw_frames"] = None
            victim["tk_cache"].clear()
            evicted = True
        if evicted or force_gc:
            gc.collect()

    def on_clip_released(self, clip: Dict) -> None:
        in_use = {
            id(a.active_clip) for a in self.all_actors() if a.active_clip is not None
        }
        if id(clip) in in_use:
            return
        cid = clip.get("id")
        if self._clip_memory_bytes(clip) > MAX_CLIP_CACHE_BYTES:
            if cid in self.clip_cache and self.clip_cache[cid] is clip:
                self.clip_cache.pop(cid, None)
            clip["raw_frames"] = None
            clip["tk_cache"].clear()
            gc.collect()
        else:
            self._evict_clip_cache()

    def get_or_load_clip(self, entry: Dict) -> Dict | None:
        cid = entry["id"]
        cached = self.clip_cache.get(cid)
        if cached is not None:
            self.clip_cache.move_to_end(cid)
            return cached
        ch = max(48, int(round(self.target_height * entry["height_mult"])))
        try:
            raw_frames, durs = load_animation_frames(
                entry["path"], strip_blank_edges=True, max_height=ch
            )
        except Exception:
            return None
        custom_durs = entry.get("durations")
        if isinstance(custom_durs, list) and len(custom_durs) == len(raw_frames):
            durs = [max(20, min(int(d), 2000)) for d in custom_durs]
        single_bytes = sum(fr.width * fr.height * 4 for fr in raw_frames)
        clip = {
            "id": cid,
            "path": entry["path"],
            "raw_frames": raw_frames,
            "frame_count": len(raw_frames),
            "durations": durs,
            "height_mult": entry["height_mult"],
            "single_edge_bytes": single_bytes,
            "tk_cache": {},
        }
        self.clip_cache[cid] = clip
        self._evict_clip_cache()
        return clip

    def get_main_frames(self, edge: str, flipped: bool, peek: bool = False) -> List[ImageTk.PhotoImage]:
        key = (edge, flipped, peek)
        frames = self.main_cache.get(key)
        if frames is None:
            frames = [
                prepare_tk_frame(
                    fr,
                    self.target_height,
                    remove_bg=self.remove_bg,
                    edge=edge,
                    flipped=flipped,
                    rotate_to_edge=self.rotate_to_edge,
                    crop_bottom_ratio=0.28 if peek else 0.0,
                )
                for fr in self.raw_frames
            ]
            self.main_cache[key] = frames
        return frames

    def get_clip_frames(self, clip: Dict, edge: str) -> List[ImageTk.PhotoImage]:
        frames = clip["tk_cache"].get(edge)
        if frames is None:
            ch = max(48, int(round(self.target_height * clip["height_mult"])))
            raw_frames = clip.get("raw_frames")
            if raw_frames is None:
                try:
                    raw_frames, _ = load_animation_frames(
                        clip["path"], strip_blank_edges=True, max_height=ch
                    )
                except Exception:
                    return []
            frames = [
                prepare_tk_frame(
                    fr,
                    ch,
                    remove_bg=False,
                    edge=edge,
                    flipped=False,
                    rotate_to_edge=self.rotate_to_edge,
                )
                for fr in raw_frames
            ]
            clip["tk_cache"][edge] = frames
            # Drop intermediate PIL RGBA frames immediately; Tk PhotoImage holds the rendered pixels
            clip["raw_frames"] = None
            self._evict_clip_cache()
        return frames

    def clear_frame_caches(self) -> None:
        self.main_cache.clear()
        self.darling_main_cache.clear()
        for clip in self.clip_cache.values():
            clip["raw_frames"] = None
            clip["tk_cache"].clear()
        self.clip_cache.clear()
        for actor in self.all_actors():
            if actor.active_clip is not None:
                actor.active_clip["raw_frames"] = None
                actor.active_clip["tk_cache"].clear()
        gc.collect()

    def build_menu(self) -> None:
        # Keep shared Tk variables initialized for SettingsWindow & config sync
        self.roulette_on_click_var = tk.BooleanVar(value=self.roulette_on_click)
        self.moving_var = tk.BooleanVar(value=self.moving)
        self.edge_var = tk.StringVar(value=self.edge_mode)
        self.dir_var = tk.StringVar(value=self.slide_dir)
        self.multi_mon_var = tk.BooleanVar(value=self.multi_monitor)
        self.char_var = tk.StringVar(value=self.character_mode)
        self.darling_comp_var = tk.BooleanVar(value=False)
        self.drunk_var = tk.BooleanVar(value=self.drunk_enabled)
        self.pomo_enabled_var = tk.BooleanVar(value=self.pomodoro_enabled)
        self.pomo_min_var = tk.IntVar(value=self.pomodoro_minutes)
        self.rotate_var = tk.BooleanVar(value=self.rotate_to_edge)
        self.flip_var = tk.BooleanVar(value=self.flip_on_reverse)
        self.confetti_var = tk.BooleanVar(value=self.corner_confetti)
        self.throw_var = tk.BooleanVar(value=self.physics_throw_enabled)
        self.context_var = tk.BooleanVar(value=self.context_aware_enabled)
        self.audio_bounce_var = tk.BooleanVar(value=self.audio_bounce_enabled)
        self.typing_cheer_var = tk.BooleanVar(value=self.typing_cheer_enabled)
        self.ambush_var = tk.BooleanVar(value=self.ambush_enabled)
        self.tod_var = tk.BooleanVar(value=self.time_of_day_enabled)
        self.clone_party_var = tk.BooleanVar(value=self.clone_party_enabled)
        self.shadow_var = tk.BooleanVar(value=self.shadow_enabled)
        self.trail_var = tk.BooleanVar(value=self.throw_trail_enabled)
        self.autohide_var = tk.BooleanVar(value=self.auto_hide_fullscreen)
        self.hover_var = tk.BooleanVar(value=self.hover_enabled)
        self.click_var = tk.BooleanVar(value=self.click_enabled)
        self.quotes_var = tk.BooleanVar(value=self.quotes_enabled)
        self.quotes_lang_var = tk.StringVar(value=self.quotes_lang)
        self.ui_lang_var = tk.StringVar(value=self.ui_lang)
        self.idle_var = tk.BooleanVar(value=self.idle_enabled)
        self.idle_freq_var = tk.StringVar(value=self.idle_freq)
        self.puke_var = tk.BooleanVar(value=self.include_puke)
        self.hold_last_frame_var = tk.BooleanVar(value=self.hold_last_frame)
        self.sfx_var = tk.BooleanVar(value=self.sfx_enabled)
        self.music_var = tk.BooleanVar(value=self.music_enabled)
        self.audio_mode_var = tk.StringVar(value=self.audio_mode)
        self.remove_bg_var = tk.BooleanVar(value=self.remove_bg)
        self.click_through_var = tk.BooleanVar(value=self.click_through)
        self.hotkeys_var = tk.BooleanVar(value=self.global_hotkeys_enabled)
        self.autostart_var = tk.BooleanVar(value=win_utils.is_autostart_enabled())
        self.auto_check_updates_var = tk.BooleanVar(value=self.auto_check_updates)
        self.headpat_var = tk.BooleanVar(value=self.headpat_enabled)
        self.sleepy_var = tk.BooleanVar(value=self.sleepy_enabled)
        self.throw_perch_var = tk.BooleanVar(value=self.throw_perch_enabled)

        # Compact right-click menu with only frequently used quick actions
        self.menu = tk.Menu(self.root, tearoff=0)
        self._populate_context_menu()

    def _populate_context_menu(self) -> None:
        self.menu.delete(0, "end")
        en = self.ui_lang == "en"
        self.menu.add_command(
            label="⚙  Settings..." if en else "⚙  Cài đặt (Settings)...",
            command=self.open_settings_window,
        )
        self.menu.add_separator()
        self.menu.add_command(
            label="🥃  Shot Roulette (2 Glasses)" if en else "🥃  Chơi Shot Roulette (2 ly)",
            command=self.open_shot_roulette,
        )
        self.menu.add_command(
            label="🪙  Coin Toss (Heads / Tails)" if en else "🪙  Tung đồng xu (Sấp / Ngửa)",
            command=self.open_coin_toss,
        )
        self.menu.add_command(
            label="🔔  Ring Bell for Femme" if en else "🔔  Rung chuông gọi Femme",
            command=self.ring_bell,
        )
        self.menu.add_command(
            label="🍸  Drop Shot Glass (Ctrl+Alt+D)" if en else "🍸  Thả ly rượu (Ctrl+Alt+D)",
            command=self.drop_drink,
        )
        self.menu.add_command(
            label="🍷  Serve Liquor (+25% Drunk)" if en else "🍷  Mời 1 ly rượu (+25% say)",
            command=lambda: self.serve_drink(alcohol=True),
        )
        self.menu.add_command(
            label="💧  Serve Water (-25% Drunk)" if en else "💧  Uống nước giải say (-25% say)",
            command=lambda: self.serve_drink(alcohol=False),
        )
        self.menu.add_command(
            label="🎯  Ambush Cursor Now!" if en else "🎯  Rình bắt trỏ chuột ngay!",
            command=self.trigger_cursor_ambush,
        )
        self.menu.add_checkbutton(
            label="🎯  Auto Cursor Ambush" if en else "🎯  Tự động rình bắt chuột",
            variable=self.ambush_var,
            command=self.toggle_ambush_enabled,
        )
        self.menu.add_checkbutton(
            label="⏹  Hold Last Frame of Clips" if en else "⏹  Dừng ở frame cuối clip",
            variable=self.hold_last_frame_var,
            command=self.toggle_hold_last_frame,
        )
        self.menu.add_checkbutton(
            label="🎵  Dance to Music" if en else "🎵  Nhảy theo nhạc",
            variable=self.audio_bounce_var,
            command=self.toggle_audio_bounce,
        )
        # 3-mode Audio selector submenu right on Quick Menu
        self.audio_mode_menu = tk.Menu(self.menu, tearoff=0)
        self.audio_mode_menu.add_radiobutton(
            label="🔊  Normal (Always On)" if en else "🔊  Bình thường (Như hiện tại)",
            variable=self.audio_mode_var,
            value="normal",
            command=lambda: self.set_audio_mode("normal"),
        )
        self.audio_mode_menu.add_radiobutton(
            label="⏸  Pause While Other App Plays Audio" if en else "⏸  Tự dừng khi ứng dụng khác phát âm thanh",
            variable=self.audio_mode_var,
            value="pause_on_other_app",
            command=lambda: self.set_audio_mode("pause_on_other_app"),
        )
        self.audio_mode_menu.add_radiobutton(
            label="🔇  Mute All Audio" if en else "🔇  Tắt tiếng hoàn toàn (Mute)",
            variable=self.audio_mode_var,
            value="mute",
            command=lambda: self.set_audio_mode("mute"),
        )
        if self.audio_mode == "mute":
            am_lbl = "🔇  Audio: Muted" if en else "🔇  Âm thanh: Đã tắt (Mute)"
        elif self.audio_mode == "pause_on_other_app":
            am_lbl = "⏸  Audio: Auto-Pause" if en else "⏸  Âm thanh: Dừng khi app khác phát"
        else:
            am_lbl = "🔊  Audio: Normal" if en else "🔊  Âm thanh: Bình thường"
        self.menu.add_cascade(label=am_lbl, menu=self.audio_mode_menu)
        self.menu.add_separator()
        self.menu.add_command(
            label="⏯  Pause / Resume (Space)" if en else "⏯  Tạm dừng / Tiếp tục (Space)",
            command=self.toggle_pause,
        )
        self.menu.add_checkbutton(
            label="👻  Click-Through (Ctrl+Alt+R)" if en else "👻  Xuyên chuột (Ctrl+Alt+R)",
            variable=self.click_through_var,
            command=lambda: self.toggle_click_through(notify_tray=True),
        )
        self.menu.add_separator()
        self.menu.add_command(
            label="🚪  Quit" if en else "🚪  Thoát", command=self.quit_app
        )

    def load_config(self) -> None:
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return
        except Exception:
            return

        def _as_bool(key: str, default: bool) -> bool:
            v = data.get(key, default)
            return v if isinstance(v, bool) else default

        def _as_int(key: str, default: int, lo: int, hi: int) -> int:
            v = data.get(key, default)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return max(lo, min(hi, int(v)))
            return default

        def _as_float(key: str, default: float, lo: float, hi: float) -> float:
            v = data.get(key, default)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return max(lo, min(hi, float(v)))
            return default

        self.target_height = _as_int("target_height", self.target_height, 48, 400)
        self.speed_px_per_tick = _as_float("speed_px_per_tick", self.speed_px_per_tick, 0.25, 30.0)
        self.moving = _as_bool("moving", self.moving)

        em = data.get("edge_mode")
        if em in VALID_MODES:
            self.edge_mode = em
        ce = data.get("current_edge")
        if ce in VALID_EDGES:
            self.current_edge = ce
        elif self.edge_mode in VALID_EDGES:
            self.current_edge = self.edge_mode

        sd = data.get("slide_dir")
        if sd in VALID_DIRS:
            self.slide_dir = sd
        if self.edge_mode == "perimeter" and self.slide_dir == "bounce":
            self.slide_dir = "cw"

        self.rotate_to_edge = _as_bool("rotate_to_edge", self.rotate_to_edge)
        self.flip_on_reverse = _as_bool("flip_on_reverse", self.flip_on_reverse)
        self.remove_bg = _as_bool("remove_bg", self.remove_bg)
        self.hover_enabled = _as_bool("hover_enabled", self.hover_enabled)
        self.click_enabled = _as_bool("click_enabled", self.click_enabled)
        self.idle_enabled = _as_bool("idle_enabled", self.idle_enabled)
        self.include_puke = _as_bool("include_puke", self.include_puke)
        self.hold_last_frame = _as_bool("hold_last_frame", self.hold_last_frame)
        self.multi_monitor = _as_bool("multi_monitor", self.multi_monitor)
        self.sfx_enabled = _as_bool("sfx_enabled", self.sfx_enabled)
        self.music_enabled = _as_bool("music_enabled", self.music_enabled)
        am = data.get("audio_mode")
        if am in VALID_AUDIO_MODES:
            self.audio_mode = am
        self.corner_confetti = _as_bool("corner_confetti", self.corner_confetti)
        self.quotes_enabled = _as_bool("quotes_enabled", self.quotes_enabled)
        ql = data.get("quotes_lang")
        if ql in ("vi", "en", "jp"):
            self.quotes_lang = ql
        ul = data.get("ui_lang")
        if ul in ("vi", "en"):
            self.ui_lang = ul
        cm = data.get("character_mode")
        if cm in ("femme", "darling"):
            self.character_mode = cm
        self.roulette_on_click = _as_bool("roulette_on_click", self.roulette_on_click)
        self.roulette_streak = _as_int("roulette_streak", self.roulette_streak, 0, 9999)
        self.roulette_best = _as_int("roulette_best", self.roulette_best, 0, 9999)
        self.drunk_enabled = _as_bool("drunk_enabled", self.drunk_enabled)
        self.drunk_level = _as_int("drunk_level", self.drunk_level, 0, 100)
        self.pomodoro_enabled = _as_bool("pomodoro_enabled", self.pomodoro_enabled)
        self.pomodoro_minutes = _as_int("pomodoro_minutes", self.pomodoro_minutes, 1, 180)
        self.physics_throw_enabled = _as_bool("physics_throw_enabled", self.physics_throw_enabled)
        self.auto_hide_fullscreen = _as_bool("auto_hide_fullscreen", self.auto_hide_fullscreen)
        self.global_hotkeys_enabled = _as_bool("global_hotkeys_enabled", self.global_hotkeys_enabled)
        self.context_aware_enabled = _as_bool("context_aware_enabled", self.context_aware_enabled)
        self.audio_bounce_enabled = _as_bool("audio_bounce_enabled", self.audio_bounce_enabled)
        self.typing_cheer_enabled = _as_bool("typing_cheer_enabled", self.typing_cheer_enabled)
        self.ambush_enabled = _as_bool("ambush_enabled", self.ambush_enabled)
        self.time_of_day_enabled = _as_bool("time_of_day_enabled", self.time_of_day_enabled)
        self.clone_party_enabled = _as_bool("clone_party_enabled", self.clone_party_enabled)
        self.shadow_enabled = _as_bool("shadow_enabled", self.shadow_enabled)
        self.throw_trail_enabled = _as_bool("throw_trail_enabled", self.throw_trail_enabled)
        self.bgm_volume = _as_int("bgm_volume", self.bgm_volume, 0, 100)
        self.voice_volume = _as_int("voice_volume", self.voice_volume, 0, 100)
        self.sfx_volume = _as_int("sfx_volume", self.sfx_volume, 0, 100)
        self.headpat_enabled = _as_bool("headpat_enabled", self.headpat_enabled)
        self.sleepy_enabled = _as_bool("sleepy_enabled", self.sleepy_enabled)
        self.sleepy_timeout_sec = _as_int("sleepy_timeout_sec", self.sleepy_timeout_sec, 30, 3600)
        self.throw_perch_enabled = _as_bool("throw_perch_enabled", self.throw_perch_enabled)
        self.auto_check_updates = _as_bool("auto_check_updates", self.auto_check_updates)
        self.stats = stats_ui.normalize_stats(data.get("stats"))
        raw_ach = data.get("unlocked_achievements")
        if isinstance(raw_ach, list):
            self.unlocked_achievements = [str(x) for x in raw_ach if isinstance(x, str)]

        freq = data.get("idle_freq")
        if freq in IDLE_RANGES:
            self.idle_freq = freq
            self.idle_range = IDLE_RANGES[freq]

        img_p = data.get("image_path")
        if isinstance(img_p, str) and os.path.isfile(img_p):
            self.saved_image_path = img_p

        mp = data.get("music_path")
        if isinstance(mp, str) and os.path.isfile(mp):
            self.music_path = mp

    def save_config(self) -> None:
        data = {
            "image_path": self.current_path or self.saved_image_path,
            "target_height": self.target_height,
            "speed_px_per_tick": self.speed_px_per_tick,
            "moving": self.moving,
            "edge_mode": self.edge_mode,
            "current_edge": self.current_edge,
            "slide_dir": self.slide_dir,
            "rotate_to_edge": self.rotate_to_edge,
            "flip_on_reverse": self.flip_on_reverse,
            "remove_bg": self.remove_bg,
            "hover_enabled": self.hover_enabled,
            "click_enabled": self.click_enabled,
            "idle_enabled": self.idle_enabled,
            "idle_freq": self.idle_freq,
            "include_puke": self.include_puke,
            "hold_last_frame": self.hold_last_frame,
            "multi_monitor": self.multi_monitor,
            "sfx_enabled": self.sfx_enabled,
            "music_enabled": self.music_enabled,
            "audio_mode": self.audio_mode,
            "music_path": self.music_path,
            "corner_confetti": self.corner_confetti,
            "quotes_enabled": self.quotes_enabled,
            "quotes_lang": self.quotes_lang,
            "ui_lang": self.ui_lang,
            "character_mode": self.character_mode,
            "roulette_on_click": self.roulette_on_click,
            "roulette_streak": self.roulette_streak,
            "roulette_best": self.roulette_best,
            "drunk_enabled": self.drunk_enabled,
            "drunk_level": self.drunk_level,
            "pomodoro_enabled": self.pomodoro_enabled,
            "pomodoro_minutes": self.pomodoro_minutes,
            "physics_throw_enabled": self.physics_throw_enabled,
            "auto_hide_fullscreen": self.auto_hide_fullscreen,
            "global_hotkeys_enabled": self.global_hotkeys_enabled,
            "context_aware_enabled": self.context_aware_enabled,
            "audio_bounce_enabled": self.audio_bounce_enabled,
            "typing_cheer_enabled": self.typing_cheer_enabled,
            "ambush_enabled": self.ambush_enabled,
            "time_of_day_enabled": self.time_of_day_enabled,
            "clone_party_enabled": self.clone_party_enabled,
            "shadow_enabled": self.shadow_enabled,
            "throw_trail_enabled": self.throw_trail_enabled,
            "bgm_volume": self.bgm_volume,
            "voice_volume": self.voice_volume,
            "sfx_volume": self.sfx_volume,
            "headpat_enabled": self.headpat_enabled,
            "sleepy_enabled": self.sleepy_enabled,
            "sleepy_timeout_sec": self.sleepy_timeout_sec,
            "throw_perch_enabled": self.throw_perch_enabled,
            "auto_check_updates": self.auto_check_updates,
            "stats": self.stats,
            "unlocked_achievements": self.unlocked_achievements,
        }
        tmp_path = f"{self.config_path}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    def _sync_menu_vars(self) -> None:
        self.moving_var.set(self.moving)
        self.edge_var.set(self.edge_mode)
        self.dir_var.set(self.slide_dir)
        self.multi_mon_var.set(self.multi_monitor)
        self.rotate_var.set(self.rotate_to_edge)
        self.flip_var.set(self.flip_on_reverse)
        self.confetti_var.set(self.corner_confetti)
        self.throw_var.set(self.physics_throw_enabled)
        self.context_var.set(self.context_aware_enabled)
        self.audio_bounce_var.set(self.audio_bounce_enabled)
        self.typing_cheer_var.set(self.typing_cheer_enabled)
        self.ambush_var.set(self.ambush_enabled)
        self.tod_var.set(self.time_of_day_enabled)
        self.clone_party_var.set(self.clone_party_enabled)
        self.shadow_var.set(self.shadow_enabled)
        self.trail_var.set(self.throw_trail_enabled)
        self.autohide_var.set(self.auto_hide_fullscreen)
        self.hover_var.set(self.hover_enabled)
        self.click_var.set(self.click_enabled)
        self.quotes_var.set(self.quotes_enabled)
        self.quotes_lang_var.set(self.quotes_lang)
        self.ui_lang_var.set(self.ui_lang)
        self.char_var.set(self.character_mode)
        self.roulette_on_click_var.set(self.roulette_on_click)
        self.drunk_var.set(self.drunk_enabled)
        self._update_drunk_menu_label()
        self.pomo_enabled_var.set(self.pomodoro_enabled)
        self.pomo_min_var.set(self.pomodoro_minutes)
        self._update_pomo_menu_label()
        self.idle_var.set(self.idle_enabled)
        self.idle_freq_var.set(self.idle_freq)
        self.puke_var.set(self.include_puke)
        self.hold_last_frame_var.set(self.hold_last_frame)
        self.sfx_var.set(self.sfx_enabled)
        self.music_var.set(self.music_enabled)
        self.remove_bg_var.set(self.remove_bg)
        self.click_through_var.set(self.click_through)
        self.hotkeys_var.set(self.global_hotkeys_enabled)
        self.autostart_var.set(win_utils.is_autostart_enabled())
        self.auto_check_updates_var.set(self.auto_check_updates)
        self.headpat_var.set(self.headpat_enabled)
        self.sleepy_var.set(self.sleepy_enabled)
        self.throw_perch_var.set(self.throw_perch_enabled)

    def prompt_for_image(self) -> str | None:
        self.root.withdraw()
        path = filedialog.askopenfilename(
            title="Chọn ảnh GIF / WebP / PNG",
            filetypes=[
                ("Animated / Image files", "*.gif *.webp *.png"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self.root.deiconify()
            return path
        return None

    def load_image(self, path: str, apply_actors: bool = True) -> bool:
        try:
            raw_frames, durations = load_animation_frames(path)
        except Exception as exc:
            messagebox.showerror("Lỗi mở ảnh", f"Không thể mở file:\n{path}\n\n{exc}")
            return False

        self.current_path = path
        self.raw_frames = raw_frames
        self.durations = durations
        self.main_cache.clear()
        if apply_actors:
            for actor in self.all_actors():
                actor.frame_index %= max(1, len(raw_frames))
                actor.render_current_frame()
                actor.snap_to_edge()
        return True

    def spawn_clones(self, count: int) -> None:
        available = max(0, MAX_CLONES - len(self.clones))
        to_spawn = min(count, available)
        for _ in range(to_spawn):
            self._clone_counter += 1
            tl = tk.Toplevel(self.root)
            clone = PetActor(self, tl, is_clone=True, clone_idx=self._clone_counter)
            clone.start_loops()
            self.clones.append(clone)

    def clear_clones(self) -> None:
        for c in self.clones:
            c.stop_and_destroy()
        self.clones.clear()

    def ensure_all_topmost(self, force: bool = True, resnap: bool = False) -> None:
        if self._quitting or self.hidden_by_user or self.hidden_for_fullscreen:
            return
        # Don't raise pet over our own interactive dialogs while they are open
        if (
            (self.settings_win and not self.settings_win.closed)
            or (self.stats_win and not self.stats_win.closed)
            or (self.roulette_win and not self.roulette_win.closed)
            or (self.coin_win and not self.coin_win.closed)
        ):
            return
        if resnap:
            self._bounds_cache = None
            self._areas_cache = None
        for actor in self.all_actors():
            if not actor.alive:
                continue
            actor.ensure_topmost(force=force)
            if resnap and not actor.dragging and not actor.throwing:
                actor.snap_to_edge()

    def snap_all(self) -> None:
        for actor in self.all_actors():
            actor.snap_to_edge()
            actor.ensure_topmost(force=True)

    def show_menu(self, event: tk.Event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def choose_new_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Chọn ảnh GIF / WebP / PNG",
            filetypes=[
                ("Animated / Image files", "*.gif *.webp *.png"),
                ("All files", "*.*"),
            ],
        )
        if path and self.load_image(path):
            self.save_config()

    def choose_music_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Chọn file nhạc nền (vd: DELIRIUM.mp3 hoặc .wav)",
            filetypes=[
                ("Audio files", "*.mp3 *.wav *.wma"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        self.music_path = path
        self.music_enabled = True
        self.music_var.set(True)
        if not self.is_audio_suppressed():
            if not self.music_player.play_loop(path, volume=self.bgm_volume):
                messagebox.showwarning("Không phát được nhạc", f"Không thể mở file:\n{path}")
                self.music_enabled = False
                self.music_var.set(False)
        self.save_config()

    def toggle_music(self) -> None:
        want = self.music_var.get()
        if want:
            if not self.music_path or not os.path.isfile(self.music_path):
                self.music_path = sound_fx.find_default_music(self.audio_dir)
            if not self.music_path:
                self.music_enabled = False
                self.music_var.set(False)
                self.choose_music_file()
                return
            if self.is_audio_suppressed():
                self.music_enabled = True
            elif self.music_player.play_loop(self.music_path, volume=self.bgm_volume):
                self.music_enabled = True
            else:
                self.music_enabled = False
                self.music_var.set(False)
        else:
            self.music_enabled = False
            self.music_player.stop()
        self.save_config()

    def set_bgm_volume(self, val: int) -> None:
        self.bgm_volume = max(0, min(100, int(val)))
        self.music_player.set_volume(self.bgm_volume)
        self.save_config()

    def set_voice_volume(self, val: int) -> None:
        self.voice_volume = max(0, min(100, int(val)))
        sound_fx.set_channel_volume("voice", self.voice_volume)
        self.save_config()

    def set_sfx_volume(self, val: int) -> None:
        self.sfx_volume = max(0, min(100, int(val)))
        sound_fx.set_channel_volume("sfx", self.sfx_volume)
        self.save_config()

    def list_bgm_tracks(self) -> List[str]:
        bgm_dir = os.path.join(self.audio_dir, "bgm")
        tracks = sorted(glob.glob(os.path.join(bgm_dir, "*.mp3"))) if os.path.isdir(bgm_dir) else []
        root_tracks = sorted(glob.glob(os.path.join(self.audio_dir, "*.mp3"))) if os.path.isdir(self.audio_dir) else []
        return tracks + root_tracks

    def play_bgm_track(self, path: str) -> bool:
        if not path or not os.path.isfile(path):
            return False
        self.music_path = path
        if self.is_audio_suppressed():
            self.music_player.stop()
            self.music_enabled = True
            self.music_var.set(True)
            self.save_config()
            return True
        if self.music_player.play_loop(path, volume=self.bgm_volume):
            self.music_enabled = True
            self.music_var.set(True)
            self.save_config()
            return True
        self.music_enabled = False
        self.music_var.set(False)
        return False

    def next_bgm(self) -> None:
        tracks = self.list_bgm_tracks()
        if not tracks:
            return
        cur = os.path.normcase(os.path.abspath(self.music_path)) if self.music_path else ""
        norm_list = [os.path.normcase(os.path.abspath(p)) for p in tracks]
        idx = (norm_list.index(cur) + 1) % len(tracks) if cur in norm_list else 0
        self.play_bgm_track(tracks[idx])

    def prev_bgm(self) -> None:
        tracks = self.list_bgm_tracks()
        if not tracks:
            return
        cur = os.path.normcase(os.path.abspath(self.music_path)) if self.music_path else ""
        norm_list = [os.path.normcase(os.path.abspath(p)) for p in tracks]
        idx = (norm_list.index(cur) - 1) % len(tracks) if cur in norm_list else 0
        self.play_bgm_track(tracks[idx])

    def shuffle_bgm(self) -> None:
        tracks = self.list_bgm_tracks()
        if not tracks:
            return
        cur = os.path.normcase(os.path.abspath(self.music_path)) if self.music_path else ""
        pool = [p for p in tracks if os.path.normcase(os.path.abspath(p)) != cur] or tracks
        self.play_bgm_track(random.choice(pool))

    def toggle_headpat(self) -> None:
        self.headpat_enabled = self.headpat_var.get()
        self.save_config()

    def toggle_sleepy_mode(self) -> None:
        self.sleepy_enabled = self.sleepy_var.get()
        if not self.sleepy_enabled and self.is_sleeping:
            self.wake_up_from_sleep()
        self.save_config()

    def toggle_throw_perch(self) -> None:
        self.throw_perch_enabled = self.throw_perch_var.get()
        self.save_config()

    def enter_sleep_mode(self) -> None:
        if self.is_sleeping or not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        self.is_sleeping = True
        if self.sleep_entry is not None:
            self.main_pet.start_reaction("corner", forced_entry=self.sleep_entry)
            self.main_pet.reaction_loops_left = 999999
        if self.quotes_enabled:
            self.main_pet.say_text("Zzz...")

    def wake_up_from_sleep(self) -> None:
        if not self.is_sleeping:
            return
        self.is_sleeping = False
        if hasattr(self, "main_pet") and self.main_pet.alive:
            if self.main_pet.reaction_mode is not None:
                self.main_pet.exit_reaction()
            self.speak_event(self.main_pet, "wakeup", fallback_quote=None)

    def open_coin_toss(self) -> None:
        if self.click_through or not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        if self.is_sleeping:
            self.wake_up_from_sleep()
        if self.coin_win is not None and not self.coin_win.closed:
            try:
                self.coin_win.win.lift()
                return
            except Exception:
                self.coin_win = None

        def _on_close() -> None:
            self.coin_win = None

        self.coin_win = coin_toss.CoinTossWindow(self, on_close=_on_close)

    def ring_bell(self) -> None:
        """Ring the bar bell to wake/summon Femme Soule to the cursor!"""
        if not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        if self.is_sleeping:
            self.is_sleeping = False
        self.play_sfx_event("bell", cooldown=0.0)
        self.trigger_cursor_ambush()

    def toggle_sfx(self) -> None:
        self.sfx_enabled = self.sfx_var.get()
        if self.sfx_enabled:
            self.play_sfx_event("click", cooldown=0.0)
        self.save_config()

    def toggle_multi_monitor(self) -> None:
        self.multi_monitor = self.multi_mon_var.get()
        self.snap_all()
        self.save_config()

    def toggle_corner_confetti(self) -> None:
        self.corner_confetti = self.confetti_var.get()
        self.save_config()

    def toggle_throw_physics(self) -> None:
        self.physics_throw_enabled = self.throw_var.get()
        self.save_config()

    def toggle_auto_hide_fullscreen(self) -> None:
        self.auto_hide_fullscreen = self.autohide_var.get()
        if not self.auto_hide_fullscreen and self.hidden_for_fullscreen:
            self.hidden_for_fullscreen = False
            for actor in self.all_actors():
                try:
                    actor.win.deiconify()
                    actor.ensure_topmost(force=True)
                except Exception:
                    pass
        self.save_config()

    def toggle_click_through(self, notify_tray: bool = False) -> None:
        self.click_through = self.click_through_var.get()
        for actor in self.all_actors():
            actor.apply_click_through(self.click_through)
            if self.click_through and actor.reaction_mode == "hover":
                actor.exit_reaction()
        if self.tray:
            state = "ĐANG XUYÊN CHUỘT" if self.click_through else "Bình thường"
            self.tray.set_tooltip(f"Femme Soule Roomba ({state})")
            if notify_tray:
                msg = (
                    "Đã bật xuyên chuột! Click vào icon khay hệ thống để tắt lại."
                    if self.click_through
                    else "Đã tắt xuyên chuột — bạn có thể hover/click/kéo thả lại."
                )
                self.tray.show_balloon("Femme Soule Roomba", msg)

    def toggle_pause(self, _event: tk.Event | None = None) -> None:
        self.paused = not self.paused

    def toggle_moving(self) -> None:
        self.moving = self.moving_var.get()
        if self.moving:
            self.snap_all()
        self.save_config()

    def set_edge_mode(self, mode: str) -> None:
        self.edge_mode = mode
        self.edge_var.set(mode)
        if mode in VALID_EDGES:
            self.current_edge = mode
        elif mode == "perimeter" and self.current_edge not in VALID_EDGES:
            self.current_edge = "bottom"
        if mode == "perimeter" and self.slide_dir == "bounce":
            self.slide_dir = "cw"
            self.dir_var.set("cw")
        for actor in self.all_actors():
            if mode in VALID_EDGES:
                actor.current_edge = mode
            elif mode == "perimeter" and actor.current_edge not in VALID_EDGES:
                actor.current_edge = "bottom"
            if actor.reaction_mode is not None:
                actor.exit_reaction()
            actor.perch_hwnd = None
            actor.render_current_frame()
            actor.snap_to_edge()
        self.save_config()

    def set_slide_dir(self, dmode: str) -> None:
        self.slide_dir = dmode
        self.dir_var.set(dmode)
        if dmode == "bounce" and self.edge_mode == "perimeter":
            self.edge_mode = self.current_edge
            self.edge_var.set(self.current_edge)
        for actor in self.all_actors():
            actor.render_current_frame()
        self.save_config()

    def toggle_rotate_to_edge(self) -> None:
        self.rotate_to_edge = self.rotate_var.get()
        self.clear_frame_caches()
        for actor in self.all_actors():
            actor.render_current_frame()
            actor.snap_to_edge()
        self.save_config()

    def toggle_flip(self) -> None:
        self.flip_on_reverse = self.flip_var.get()
        for actor in self.all_actors():
            actor.render_current_frame()
        self.save_config()

    def toggle_hover_enabled(self) -> None:
        self.hover_enabled = self.hover_var.get()
        if not self.hover_enabled:
            for actor in self.all_actors():
                if actor.reaction_mode == "hover":
                    actor.exit_reaction()
        self.save_config()

    def toggle_click_enabled(self) -> None:
        self.click_enabled = self.click_var.get()
        if not self.click_enabled:
            for actor in self.all_actors():
                if actor.reaction_mode == "click":
                    actor.exit_reaction()
        self.save_config()

    def toggle_quotes_enabled(self) -> None:
        self.quotes_enabled = self.quotes_var.get()
        if not self.quotes_enabled:
            for actor in self.all_actors():
                actor.close_bubble()
        self.save_config()

    def set_quotes_lang(self, lang: str) -> None:
        self.quotes_lang = lang if lang in ("vi", "en", "jp") else "en"
        self.quotes_lang_var.set(self.quotes_lang)
        self._quote_bags.clear()
        self.save_config()

    def set_ui_lang(self, lang: str) -> None:
        self.ui_lang = lang if lang in ("vi", "en") else "vi"
        self.ui_lang_var.set(self.ui_lang)
        if hasattr(self, "menu"):
            self._populate_context_menu()
        self.save_config()

    def toggle_roulette_on_click(self) -> None:
        self.roulette_on_click = self.roulette_on_click_var.get()
        self.save_config()

    def toggle_drunk_enabled(self) -> None:
        self.drunk_enabled = self.drunk_var.get()
        self.save_config()

    def serve_drink(self, alcohol: bool = True) -> None:
        """Serve Femme alcohol (+25% drunk, Drink A2/B2/C2) or water (-25% drunk, Drink A1/B1/C1)."""
        if not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        if self.is_sleeping:
            self.wake_up_from_sleep()
        pet = self.main_pet
        if alcohol:
            will_waste = self.drunk_enabled and (self.drunk_level + 25) >= 100
            if not will_waste:
                entry = self.pick_random_entry(
                    self.drink_pool("alcohol"), pet.last_click_id, bag_key="drink_alcohol"
                )
                if entry is not None:
                    pet.start_reaction("corner", forced_entry=entry)
                self.speak_event(pet, "drink", fallback_quote="drink_drop")
            self.add_drunk(25, trigger_wasted=True)
        else:
            entry = self.pick_random_entry(
                self.drink_pool("water"), pet.last_click_id, bag_key="drink_water"
            )
            if entry is not None:
                pet.start_reaction("corner", forced_entry=entry)
            self.add_drunk(-25, trigger_wasted=False)
            self.play_sfx_event("short_vocal", cooldown=0.2)
            if self.quotes_enabled:
                msg = (
                    "Ưm~ Nước mát quá, tỉnh hẳn luôn! 💧"
                    if self.quotes_lang == "vi"
                    else (
                        "ん〜、お水おいしい…少し酔いが覚めたかも！💧"
                        if self.quotes_lang == "jp"
                        else "Mmm~ Refreshing water! Feeling a bit more sober now~ 💧"
                    )
                )
                pet.say_text(msg)
        self.save_config()

    def sober_up(self) -> None:
        self.drunk_level = 0
        self._update_drunk_menu_label()
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win._update_status_bars()
        if hasattr(self, "main_pet") and self.main_pet.alive and not self.hidden_by_user:
            pet = self.main_pet
            entry = self.pick_random_entry(
                self.drink_pool("water"), pet.last_click_id, bag_key="drink_water"
            )
            if entry is not None:
                pet.start_reaction("corner", forced_entry=entry)
        self.save_config()

    def toggle_pomodoro(self) -> None:
        self.pomodoro_enabled = self.pomo_enabled_var.get()
        if self.pomodoro_enabled:
            self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
        self._update_pomo_menu_label()
        self.save_config()

    def set_pomodoro_minutes(self, mins: int) -> None:
        self.pomodoro_minutes = max(1, int(mins))
        self.pomo_min_var.set(self.pomodoro_minutes)
        self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
        self._update_pomo_menu_label()
        self.save_config()

    def toggle_idle_enabled(self) -> None:
        self.idle_enabled = self.idle_var.get()
        for actor in self.all_actors():
            if not self.idle_enabled and actor.reaction_mode == "idle":
                actor.exit_reaction()
            elif self.idle_enabled:
                actor._schedule_next_idle()
        self.save_config()

    def set_idle_range(self, key: str, rng: Tuple[float, float]) -> None:
        self.idle_freq = key
        self.idle_freq_var.set(key)
        self.idle_range = rng
        for actor in self.all_actors():
            actor._schedule_next_idle()
        self.save_config()

    def toggle_include_puke(self) -> None:
        self.include_puke = self.puke_var.get()
        self.save_config()

    def toggle_hold_last_frame(self) -> None:
        self.hold_last_frame = self.hold_last_frame_var.get()
        self.save_config()

    def toggle_remove_bg(self) -> None:
        self.remove_bg = self.remove_bg_var.get()
        self.main_cache.clear()
        for actor in self.all_actors():
            actor.render_current_frame()
        self.save_config()

    def set_speed(self, speed: float) -> None:
        self.speed_px_per_tick = float(speed)
        self.save_config()

    def set_size(self, height: int) -> None:
        self.target_height = height
        self.clear_frame_caches()
        for actor in self.all_actors():
            actor.render_current_frame()
            actor.snap_to_edge()
        self.save_config()

    def reset_defaults(self) -> None:
        self.clear_clones()
        self.target_height = 112
        self.speed_px_per_tick = 1
        self.moving = True
        self.paused = False
        self.edge_mode = "bottom"
        self.current_edge = "bottom"
        self.slide_dir = "cw"
        self.rotate_to_edge = True
        self.flip_on_reverse = True
        self.remove_bg = False
        self.hover_enabled = True
        self.click_enabled = True
        self.idle_enabled = True
        self.idle_freq = "medium"
        self.idle_range = IDLE_RANGES[self.idle_freq]
        self.include_puke = False
        self.hold_last_frame = False
        self.multi_monitor = False
        self.sfx_enabled = True
        self.music_enabled = False
        self.music_player.stop()
        self.bgm_volume = 70
        self.voice_volume = 85
        self.sfx_volume = 80
        self.music_player.set_volume(self.bgm_volume)
        self.headpat_enabled = True
        self.sleepy_enabled = True
        self.sleepy_timeout_sec = 180
        self.throw_perch_enabled = True
        self.is_sleeping = False
        self.corner_confetti = True
        self.quotes_enabled = True
        self.quotes_lang = "en"
        self.ui_lang = "vi"
        self.character_mode = "femme"
        self.roulette_on_click = True
        self.drunk_enabled = True
        self.drunk_level = 0
        self.pomodoro_enabled = True
        self.pomodoro_minutes = 25
        self.physics_throw_enabled = True
        self.auto_hide_fullscreen = True
        self.global_hotkeys_enabled = True
        self.context_aware_enabled = True
        self.audio_bounce_enabled = True
        self.audio_mode = "normal"  # "normal" | "pause_on_other_app" | "mute"
        self._other_app_audio_paused = False
        self._other_app_audio_last_seen = 0.0
        self._last_audio_mode_check_at = 0.0
        self.typing_cheer_enabled = True
        self.ambush_enabled = True
        self.time_of_day_enabled = True
        self.clone_party_enabled = True
        self.shadow_enabled = True
        self.throw_trail_enabled = True
        if self.tray:
            self.tray.set_hotkeys_enabled(True)
        self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
        self.click_through = False
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        if self.darling_companion is not None:
            self.darling_companion.stop_and_destroy()
            self.darling_companion = None
            self.darling_comp_var.set(False)
        self._sync_menu_vars()
        self.main_pet.apply_click_through(False)
        self.main_pet.current_edge = "bottom"
        self.main_pet.perch_hwnd = None
        if self.main_pet.reaction_mode is not None:
            self.main_pet.exit_reaction()
        self.clear_frame_caches()
        self.main_pet.render_current_frame()
        self.main_pet.snap_to_edge()
        self.save_config()

    def _finalize_quit(self) -> None:
        self.save_config()
        self.music_player.stop()
        sound_fx.stop_sfx_channels()
        self.audio_meter.close()
        self.key_poller.stop()
        if self.coin_win and not self.coin_win.closed:
            self.coin_win.close()
            self.coin_win = None
        if self.active_drink and not self.active_drink.closed:
            self.active_drink.close()
            self.active_drink = None
        if self.ground_shadow and not self.ground_shadow.closed:
            self.ground_shadow.close()
            self.ground_shadow = None
        if self.sparkle_trail and not self.sparkle_trail.closed:
            self.sparkle_trail.close()
            self.sparkle_trail = None
        if self.stats_win and not self.stats_win.closed:
            self.stats_win.close()
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win.close(resume_pet=False)
        if self.settings_win and not self.settings_win.closed:
            self.settings_win.close()
        if self.darling_companion:
            self.darling_companion.stop_and_destroy()
            self.darling_companion = None
        if self.tray:
            self.tray.stop()
        self.clear_clones()
        if hasattr(self, "main_pet"):
            self.main_pet.stop_and_destroy()
        try:
            self.root.destroy()
        except Exception:
            pass

    def toggle_hide_pet(self, notify_tray: bool = False) -> None:
        self.hidden_by_user = not self.hidden_by_user
        if self.hidden_by_user:
            if self.roulette_win and not self.roulette_win.closed:
                self.roulette_win.close(resume_pet=False)
            if self.ground_shadow and not self.ground_shadow.closed:
                self.ground_shadow.update_for_pet(0, 0, 1, 1, 0, visible=False)
            for actor in self.all_actors():
                actor.close_bubble()
                try:
                    actor.win.withdraw()
                except Exception:
                    pass
            if notify_tray and self.tray:
                self.tray.show_balloon(
                    "Đã ẩn Femme Soule",
                    "Bấm Ctrl+Alt+H hoặc chuột phải icon khay hệ thống để hiện lại.",
                )
        else:
            if not self.hidden_for_fullscreen:
                for actor in self.all_actors():
                    try:
                        actor.win.deiconify()
                        actor.ensure_topmost(force=True)
                    except Exception:
                        pass
            if notify_tray and self.tray:
                self.tray.show_balloon("Femme Soule đã hiện lại", "Sẵn sàng quậy tiếp!")

    def toggle_global_hotkeys(self) -> None:
        self.global_hotkeys_enabled = self.hotkeys_var.get()
        if self.tray:
            self.tray.set_hotkeys_enabled(self.global_hotkeys_enabled)
        self.save_config()

    def toggle_context_aware(self) -> None:
        self.context_aware_enabled = self.context_var.get()
        self.save_config()

    def toggle_audio_bounce(self) -> None:
        self.audio_bounce_enabled = self.audio_bounce_var.get()
        if not self.audio_bounce_enabled:
            self.current_beat_px = 0.0
            self.music_playing_detected = False
            self._audio_active_streak = 0
            for actor in self.all_actors():
                if actor.reaction_mode == "music":
                    actor.exit_reaction()
                actor.place_window()
        self.save_config()

    def _next_typing_milestone(self, current: int) -> int:
        fixed = (50, 100, 200, 350, 500)
        for m in fixed:
            if m > current:
                return m
        return current + 250

    def _celebrate_typing_combo(self, milestone: int) -> None:
        if (
            not hasattr(self, "main_pet")
            or not self.main_pet.alive
            or self.main_pet.dragging
            or self.main_pet.throwing
            or self.is_sleeping
            or self.roulette_win is not None
        ):
            return
        pet = self.main_pet
        cx = pet.x + pet.pet_w / 2.0
        cy = pet.y + pet.pet_h * 0.25
        if self.corner_confetti:
            confetti.ConfettiBurst(self.root, cx, cy, self.get_bounds())
        cheer_entry = (
            self.darling_cheers_entry
            if self.character_mode == "darling" and self.darling_cheers_entry
            else (self.cheers_entry or self.victory_entry)
        )
        if cheer_entry is not None:
            pet.start_reaction("corner", forced_entry=cheer_entry)
        if self.darling_companion and self.darling_companion.alive and self.darling_cheers_entry:
            self.darling_companion.start_reaction("corner", forced_entry=self.darling_cheers_entry)
        self.play_sfx_event("corner", cooldown=1.0)
        if self.quotes_enabled:
            if self.quotes_lang == "vi":
                if milestone <= 50:
                    msg = f"{milestone} phím rồi! Cố lên Darling~ ✦"
                elif milestone <= 100:
                    msg = f"{milestone} combo! Cụng ly cổ vũ nào! 🥃"
                else:
                    msg = f"{milestone} combo!! Gõ cháy máy luôn rồi! 🔥"
            elif self.quotes_lang == "jp":
                if milestone <= 50:
                    msg = f"{milestone}コンボ！その調子だよダーリン〜 ✦"
                elif milestone <= 100:
                    msg = f"{milestone}コンボ！乾杯して応援するね！🥃"
                else:
                    msg = f"{milestone}コンボ！！すごいスピードだよ！🔥"
            else:
                if milestone <= 50:
                    msg = f"{milestone}-key combo! Keep going, Darling~ ✦"
                elif milestone <= 100:
                    msg = f"{milestone} combo! Cheers to that pace! 🥃"
                else:
                    msg = f"{milestone} combo!! You're on fire, Darling! 🔥"
            pet.say_text(msg)

    def toggle_typing_cheer(self) -> None:
        self.typing_cheer_enabled = self.typing_cheer_var.get()
        self.key_poller.set_active(self.typing_cheer_enabled)
        if not self.typing_cheer_enabled:
            self.typing_combo = 0
            self._typing_next_milestone = 50
            self._typing_timestamps.clear()
            self._typing_bounce_px = 0.0
            if hasattr(self, "main_pet") and self.main_pet.alive:
                self.main_pet.place_window()
        self.save_config()

    def toggle_ambush_enabled(self) -> None:
        self.ambush_enabled = self.ambush_var.get()
        if not self.ambush_enabled and hasattr(self, "main_pet"):
            self.main_pet.ambush_state = None
        self.save_config()

    def toggle_tod_enabled(self) -> None:
        self.time_of_day_enabled = self.tod_var.get()
        self.save_config()

    def toggle_clone_party(self) -> None:
        self.clone_party_enabled = self.clone_party_var.get()
        self.save_config()

    def toggle_shadow_enabled(self) -> None:
        self.shadow_enabled = self.shadow_var.get()
        if self.shadow_enabled and (self.ground_shadow is None or self.ground_shadow.closed):
            self.ground_shadow = fx_overlay.GroundShadow(self.root)
        self.update_ground_shadow()
        self.save_config()

    def toggle_throw_trail(self) -> None:
        self.throw_trail_enabled = self.trail_var.get()
        if not self.throw_trail_enabled and hasattr(self, "main_pet"):
            self.main_pet._close_dizzy_halo()
        self.save_config()

    def update_ground_shadow(self) -> None:
        if self.ground_shadow is None or self.ground_shadow.closed:
            return
        if (
            not self.shadow_enabled
            or self.hidden_for_fullscreen
            or self.hidden_by_user
            or not hasattr(self, "main_pet")
            or not self.main_pet.alive
        ):
            self.ground_shadow.update_for_pet(0, 0, 1, 1, 0, visible=False)
            return
        p = self.main_pet
        if p._visual_edge() != "bottom" or self.edge_mode == "dvd":
            self.ground_shadow.update_for_pet(0, 0, 1, 1, 0, visible=False)
            return
        _bl, _bt, _br, bb = self.get_bounds()
        floor_y = float(bb)
        if self.edge_mode == "window_perch" and not p.dragging and not p.throwing:
            floor_y = p.y + p.pet_h
        self.ground_shadow.update_for_pet(p.x, p.y, p.pet_w, p.pet_h, floor_y, visible=True)

    def emit_throw_sparkle(self, cx: float, cy: float) -> None:
        if not self.throw_trail_enabled:
            return
        if self.sparkle_trail is None or self.sparkle_trail.closed:
            self.sparkle_trail = fx_overlay.ThrowSparkleTrail(self.root, self.get_bounds())
        self.sparkle_trail.emit(cx, cy, count=2)

    def drop_drink(self) -> None:
        """Drop a shot glass onto the taskbar so Femme Soule runs over to drink it."""
        if not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        self.paused = False
        self.moving = True
        self.moving_var.set(True)
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win.close(resume_pet=False)
        if self.settings_win and not self.settings_win.closed:
            self.settings_win.close()
        if self.active_drink and not self.active_drink.closed:
            self.active_drink.close()
        self.main_pet.ambush_state = None
        if self.main_pet.reaction_mode is not None:
            self.main_pet.exit_reaction()

        bounds = self.get_bounds()
        bl, bt, br, bb = bounds
        px = self.root.winfo_pointerx()
        py = self.root.winfo_pointery()
        if not (bl <= px <= br and bt <= py <= bb):
            px = bl + (br - bl) // 2
            py = bt + (bb - bt) // 2
        start_y = min(py, bb - 180)
        asset = os.path.join(self.script_dir, "assets", "shot_full.png")
        self.active_drink = drink_drop.DroppedDrink(
            self.root, asset, float(px), float(start_y), bounds
        )
        self.play_sfx_event("drop_drink", cooldown=0.0)

    def trigger_cursor_ambush(self) -> None:
        """Make Femme Soule dash to the mouse cursor and cling affectionately."""
        if not hasattr(self, "main_pet") or not self.main_pet.alive:
            return
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        self.paused = False
        self.moving = True
        self.moving_var.set(True)
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win.close(resume_pet=False)
        if self.main_pet.reaction_mode is not None:
            self.main_pet.exit_reaction()
        self._last_ambush_at = time.monotonic()
        self.main_pet._begin_ambush(duration=3.8)
        self.main_pet.render_current_frame()
        if self.main_pet.move_job:
            try:
                self.main_pet.win.after_cancel(self.main_pet.move_job)
            except Exception:
                pass
        self.main_pet.move_job = self.main_pet.win.after(10, self.main_pet.move_step)

    def open_settings_window(self, tab: str = "movement") -> None:
        if self.settings_win and not self.settings_win.closed:
            try:
                self.settings_win.select_tab(tab, play_sound=False)
                self.settings_win.win.lift()
                self.settings_win.win.attributes("-topmost", True)
                self.settings_win.win.focus_force()
                return
            except Exception:
                self.settings_win = None

        def _on_close() -> None:
            self.settings_win = None

        self.settings_win = settings_ui.SettingsWindow(
            self, on_close=_on_close, initial_tab=tab
        )

    def open_stats_window(self) -> None:
        self.open_settings_window(tab="achievements")

    def record_stat(self, key: str, delta: int = 1) -> None:
        if key not in self.stats:
            return
        self.stats[key] = max(0, int(self.stats[key]) + int(delta))
        newly = stats_ui.check_new_unlocks(self.stats, self.unlocked_achievements)
        if newly:
            self.play_sfx_event("achievement", cooldown=0.0)
            _aid, icon, title = newly[0]
            if self.tray:
                self.tray.show_balloon(
                    "Mở khóa thành tựu mới!",
                    f"{icon} {title}",
                )
            self.save_config()

    def toggle_autostart(self) -> None:
        want = self.autostart_var.get()
        script_path = os.path.abspath(__file__)
        ok = win_utils.set_autostart_enabled(want, script_path)
        if not ok:
            self.autostart_var.set(win_utils.is_autostart_enabled())
            messagebox.showwarning(
                "Không thể cập nhật tự khởi động",
                "Không thể ghi cấu hình tự khởi động Windows (HKCU\\...\\Run).",
            )
        elif self.tray:
            self.tray.show_balloon(
                "Tự khởi động cùng Windows",
                "Đã bật tự chạy khi mở máy." if want else "Đã tắt tự chạy khi mở máy.",
            )

    def toggle_auto_check_updates(self) -> None:
        self.auto_check_updates = bool(self.auto_check_updates_var.get())
        self.save_config()

    def _notify_settings_ui(self, refresh_tab: bool = False) -> None:
        win = self.settings_win
        if not win or win.closed:
            return
        try:
            if hasattr(win, "refresh_update_and_pack_ui"):
                win.refresh_update_and_pack_ui(rebuild=refresh_tab)
        except Exception:
            pass

    def reload_audio_resources(self) -> None:
        """Re-scan audio/ after installing or removing optional audio packs."""
        sound_fx.stop_sfx_channels()
        if self.music_path and not os.path.isfile(self.music_path):
            self.music_player.stop()
            self.music_enabled = False
            self.music_var.set(False)
            self.music_path = None
        self.bonk_wav, self.corner_wav = sound_fx.ensure_sfx_files(self.audio_dir)
        self.audio_bank.fallback_bonk = self.bonk_wav
        self.audio_bank.fallback_corner = self.corner_wav
        self.audio_bank._scan()
        if not self.music_path:
            self.music_path = sound_fx.find_default_music(self.audio_dir)
        self._notify_settings_ui(refresh_tab=True)

    def check_updates_async(self, silent: bool = False) -> None:
        """Fetch latest GitHub Releases for both app update check and audio pack catalog."""
        if self.update_state.get("checking"):
            return
        self.update_state["checking"] = True
        self.update_state["error"] = None
        self._notify_settings_ui()

        def _worker() -> None:
            try:
                releases = updater.fetch_releases(timeout=12.0)
                info = updater.check_app_update(releases=releases)
                packs = updater.resolve_pack_assets(releases=releases)
            except Exception as exc:
                err_msg = str(exc)

                def _on_err() -> None:
                    self.update_state["checking"] = False
                    self.update_state["checked_once"] = True
                    self.update_state["error"] = err_msg
                    self._notify_settings_ui()

                self.root.after(0, _on_err)
                return

            def _on_ok() -> None:
                self.update_state["checking"] = False
                self.update_state["checked_once"] = True
                self.update_state["info"] = info
                self.update_state["error"] = None
                if packs:
                    self.pack_assets = packs
                self._notify_settings_ui(refresh_tab=True)
                if info.has_update and silent and self.tray:
                    en = self.ui_lang == "en"
                    self.tray.show_balloon(
                        "Update Available!" if en else "Có bản cập nhật mới!",
                        (
                            f"Femme Soule {info.latest_version} is ready. Open Settings → System to update."
                            if en
                            else f"Femme Soule {info.latest_version} đã sẵn sàng. Mở Cài đặt → Hệ thống để cập nhật."
                        ),
                    )

            self.root.after(0, _on_ok)

        threading.Thread(target=_worker, daemon=True).start()

    def cancel_app_update(self) -> None:
        ev = self.update_state.get("cancel_event")
        if isinstance(ev, threading.Event):
            ev.set()

    def start_app_update_async(self) -> None:
        """Download and apply an available update (self-swap for .exe, git pull for source)."""
        info = self.update_state.get("info")
        if not isinstance(info, updater.UpdateInfo) or not info.has_update:
            return
        if self.update_state.get("downloading"):
            return

        # 1) Frozen .exe with an .exe asset -> automatic download, swap & restart
        if updater.is_frozen_exe() and info.exe_download_url:
            cancel_ev = threading.Event()
            self.update_state["downloading"] = True
            self.update_state["done"] = 0
            self.update_state["total"] = info.exe_size
            self.update_state["error"] = None
            self.update_state["status_msg"] = "downloading"
            self.update_state["cancel_event"] = cancel_ev
            self._notify_settings_ui(refresh_tab=True)

            def _worker_exe() -> None:
                def _prog(done: int, total: int) -> None:
                    self.update_state["done"] = done
                    self.update_state["total"] = total

                try:
                    staged = updater.download_exe_update(
                        info, progress_cb=_prog, cancel_event=cancel_ev
                    )
                except InterruptedError:
                    def _on_cancel() -> None:
                        self.update_state["downloading"] = False
                        self.update_state["status_msg"] = ""
                        self.update_state["cancel_event"] = None
                        self._notify_settings_ui(refresh_tab=True)

                    self.root.after(0, _on_cancel)
                    return
                except Exception as exc:
                    err = str(exc)

                    def _on_err() -> None:
                        self.update_state["downloading"] = False
                        self.update_state["status_msg"] = ""
                        self.update_state["error"] = err
                        self.update_state["cancel_event"] = None
                        self._notify_settings_ui(refresh_tab=True)

                    self.root.after(0, _on_err)
                    return

                def _on_ready() -> None:
                    self.update_state["status_msg"] = "restarting"
                    self._notify_settings_ui()
                    try:
                        updater.launch_exe_swap_and_restart(staged)
                        self.quit_app(immediate=True)
                    except Exception as exc:
                        self.update_state["downloading"] = False
                        self.update_state["status_msg"] = ""
                        self.update_state["error"] = str(exc)
                        self._notify_settings_ui(refresh_tab=True)

                self.root.after(0, _on_ready)

            threading.Thread(target=_worker_exe, daemon=True).start()
            return

        # 2) Source git checkout -> git pull --ff-only & relaunch
        if updater.can_git_update(self.user_dir):
            self.update_state["downloading"] = True
            self.update_state["error"] = None
            self.update_state["status_msg"] = "git_pull"
            self._notify_settings_ui(refresh_tab=True)

            def _worker_git() -> None:
                ok, msg = updater.run_git_pull_update(self.user_dir)

                def _on_done() -> None:
                    self.update_state["downloading"] = False
                    self.update_state["status_msg"] = ""
                    if ok:
                        updater.relaunch_source_app(self.user_dir)
                        self.quit_app(immediate=True)
                    else:
                        self.update_state["error"] = msg or "git pull failed"
                        self._notify_settings_ui(refresh_tab=True)

                self.root.after(0, _on_done)

            threading.Thread(target=_worker_git, daemon=True).start()
            return

        # 3) Fallback -> open GitHub Releases page in browser
        updater.open_releases_page(info.html_url)

    def cancel_pack_download(self, pack_id: str) -> None:
        st = self.pack_state.get(pack_id)
        if not st:
            return
        ev = st.get("cancel_event")
        if isinstance(ev, threading.Event):
            ev.set()

    def _run_pack_install_sync(self, pack_id: str) -> bool:
        st = self.pack_state[pack_id]
        cancel_ev = threading.Event()
        st["busy"] = True
        st["phase"] = "lookup"
        st["done"] = 0
        st["total"] = 0
        st["error"] = None
        st["cancel_event"] = cancel_ev
        self.root.after(0, lambda: self._notify_settings_ui(refresh_tab=True))

        try:
            asset = self.pack_assets.get(pack_id)
            if asset is None:
                packs = updater.resolve_pack_assets()
                if packs:
                    self.pack_assets.update(packs)
                asset = self.pack_assets.get(pack_id)
            if asset is None:
                raise RuntimeError("Asset not found on GitHub Releases")

            def _phase(phase: str, done: int, total: int) -> None:
                st["phase"] = phase
                st["done"] = done
                st["total"] = total

            updater.download_and_install_pack(
                asset,
                self.user_dir,
                phase_cb=_phase,
                cancel_event=cancel_ev,
            )
            st["busy"] = False
            st["phase"] = "done"
            st["cancel_event"] = None

            def _on_ok() -> None:
                self.reload_audio_resources()
                if self.sfx_enabled and not self.is_audio_suppressed():
                    self.play_sfx_event("achievement", cooldown=0.0)

            self.root.after(0, _on_ok)
            return True
        except InterruptedError:
            st["busy"] = False
            st["phase"] = ""
            st["error"] = None
            st["cancel_event"] = None
            self.root.after(0, lambda: self._notify_settings_ui(refresh_tab=True))
            return False
        except Exception as exc:
            st["busy"] = False
            st["phase"] = ""
            st["error"] = str(exc)
            st["cancel_event"] = None
            self.root.after(0, lambda: self._notify_settings_ui(refresh_tab=True))
            return False

    def install_audio_pack_async(self, pack_id: str) -> None:
        st = self.pack_state.get(pack_id)
        if not st or st.get("busy"):
            return
        threading.Thread(
            target=self._run_pack_install_sync, args=(pack_id,), daemon=True
        ).start()

    def install_all_missing_packs_async(self) -> None:
        if self._pack_queue_busy:
            return
        missing = [
            p.pack_id
            for p in updater.AUDIO_PACKS
            if not updater.get_pack_status(self.audio_dir, p.pack_id).installed
            and not self.pack_state[p.pack_id].get("busy")
        ]
        if not missing:
            return
        self._pack_queue_busy = True

        def _worker() -> None:
            try:
                for pid in missing:
                    if not self._run_pack_install_sync(pid):
                        break
            finally:
                self._pack_queue_busy = False
                self.root.after(0, lambda: self._notify_settings_ui(refresh_tab=True))

        threading.Thread(target=_worker, daemon=True).start()

    def remove_audio_pack(self, pack_id: str) -> None:
        st = self.pack_state.get(pack_id)
        if st and st.get("busy"):
            return
        if pack_id == "bgm" and self.music_enabled:
            self.music_player.stop()
            self.music_enabled = False
            self.music_var.set(False)
        sound_fx.stop_sfx_channels()
        updater.remove_pack(self.audio_dir, pack_id)
        self.reload_audio_resources()
        self.save_config()

    def apply_preset(self, preset_id: str) -> None:
        """Apply a curated 1-click preset configuration."""
        if self.hidden_by_user:
            self.toggle_hide_pet(notify_tray=False)
        self.paused = False
        self.moving = True
        need_reload_frames = False

        if preset_id == "chill":
            self.edge_mode = "bottom"
            self.current_edge = "bottom"
            self.slide_dir = "cw"
            self.speed_px_per_tick = 1
            if self.target_height != 80:
                self.target_height = 80
                need_reload_frames = True
            self.character_mode = "femme"
            self.clear_clones()
            if self.darling_companion is not None:
                self.darling_companion.stop_and_destroy()
                self.darling_companion = None
                self.darling_comp_var.set(False)
        elif preset_id == "dvd_chaos":
            self.edge_mode = "dvd"
            self.speed_px_per_tick = 2
            self.corner_confetti = True
            self.physics_throw_enabled = True
            if len(self.clones) < 3:
                self.spawn_clones(3 - len(self.clones))
        elif preset_id == "study":
            self.edge_mode = "window_perch"
            self.speed_px_per_tick = 0.5
            if self.target_height != 72:
                self.target_height = 72
                need_reload_frames = True
            self.pomodoro_enabled = True
            self.pomodoro_minutes = 25
            self.next_break_at = time.monotonic() + self.pomodoro_minutes * 60.0
            self.clear_clones()
        elif preset_id == "darling_duo":
            self.edge_mode = "perimeter"
            self.current_edge = "bottom"
            self.slide_dir = "cw"
            self.speed_px_per_tick = 1
            if self.target_height != 80:
                self.target_height = 80
                need_reload_frames = True
            self.character_mode = "femme"
            if self.darling_companion is None:
                self.darling_comp_var.set(True)
                self.toggle_darling_companion()
        else:
            return

        if need_reload_frames:
            self.clear_frame_caches()
        for actor in self.all_actors():
            actor.current_edge = self.current_edge
            actor.perch_hwnd = None
            if actor.reaction_mode is not None:
                actor.exit_reaction()
            actor.render_current_frame()
            actor.snap_to_edge()
        self._sync_menu_vars()
        self.save_config()

    def quit_app(self, immediate: bool = False) -> None:
        # Pressing Quit a second time during farewell exits immediately
        if immediate or self._quitting or self.hidden_for_fullscreen or self.hidden_by_user or not hasattr(self, "main_pet") or not self.main_pet.alive:
            if self._quit_job:
                try:
                    self.root.after_cancel(self._quit_job)
                except Exception:
                    pass
                self._quit_job = None
            self._finalize_quit()
            return

        self._quitting = True
        self.paused = False
        if self.roulette_win and not self.roulette_win.closed:
            self.roulette_win.close(resume_pet=False)
        if self.settings_win and not self.settings_win.closed:
            self.settings_win.close()

        # Iconic Quit Menu line from Drunken Goddess Reflux!
        farewell_text = (
            "Am I not enough...?" if self.quotes_lang == "en" else "Em... vẫn chưa đủ sao...?"
        )
        sad_entry = next(
            (e for e in self.hover_catalog if e["id"] == "lib:FemmeSoule_Standby_A08"),
            None,
        ) or self.proposal_entry or self.cheers_entry
        if sad_entry is not None:
            self.main_pet.start_reaction("corner", forced_entry=sad_entry)
            self.main_pet.reaction_loops_left = 999
        self.main_pet.close_bubble()
        if self.quotes_enabled:
            def _anchor():
                p = self.main_pet
                return (p.x, p.y, p.pet_w, p.pet_h, self.get_bounds())
            self.main_pet.active_bubble = speech.SpeechBubble(
                self.root, farewell_text, _anchor
            )
        self._quit_job = self.root.after(1800, self._finalize_quit)

    def run(self) -> None:
        if self.closed:
            return
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self.quit_app()


def main() -> None:
    win_utils.enable_dpi_awareness()
    bundle_dir = get_bundle_dir()
    user_dir = get_user_data_dir()
    img_path = sys.argv[1] if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]) else None
    if not img_path:
        cfg_path = os.path.join(user_dir, CONFIG_NAME)
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    saved = json.load(f).get("image_path")
                if isinstance(saved, str) and os.path.isfile(saved):
                    img_path = saved
            except Exception:
                pass
    if not img_path:
        img_path = find_default_image(bundle_dir)
    app = TaskbarRoombaApp(img_path)
    app.run()


if __name__ == "__main__":
    main()
