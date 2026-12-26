"""PUKEY GODDESS: SHOT TRICK gothic-bar styled Settings window for Femme Soule Roomba Pet."""

from __future__ import annotations

import ctypes
import glob
import os
import tkinter as tk
from typing import Callable, List, Tuple

from PIL import Image, ImageTk

import sound_fx
import stats_ui
import win_utils

# Gothic Bar / Femme Soule UI Palette
BG_OUTER = "#0B0910"
BG_PANEL = "#13101B"
BG_SIDEBAR = "#0F0C16"
BG_ROW = "#1B1626"
BG_ROW_ALT = "#221C30"
BG_BTN = "#261F36"
BG_BTN_HOVER = "#352A4A"
BORDER_GOTHIC = "#4A3B5C"
BORDER_BRIGHT = "#F06292"
ACCENT = "#E94D88"
ACCENT_DARK = "#8E2851"
ACCENT_HOVER = "#FF6FA5"
TEXT_MAIN = "#F5EFF8"
TEXT_SUB = "#A79AB8"
TEXT_GOLD = "#F5C469"
OFF_BG = "#191423"
OFF_FG = "#7E7290"


def _apply_dark_titlebar(win: tk.Toplevel) -> None:
    """Enable Windows 10/11 dark mode titlebar via DWM."""
    try:
        hwnd = win_utils.get_tk_hwnd(win)
        if not hwnd:
            return
        val = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), attr, ctypes.byref(val), ctypes.sizeof(val)
            )
    except Exception:
        pass


class SettingsWindow:
    """Tabbed gothic-bar Settings window inspired by PUKEY GODDESS: SHOT TRICK."""

    TABS: List[Tuple[str, str]] = [
        ("movement", "✦  Di chuyển"),
        ("character", "✦  Nhân vật & Vui"),
        ("interact", "✦  Tương tác"),
        ("audio", "✦  Âm thanh & Nhạc"),
        ("achievements", "✦  Thành tựu"),
        ("system", "✦  Hệ thống"),
    ]

    def __init__(
        self, app, on_close: Callable[[], None] | None = None, initial_tab: str = "movement"
    ) -> None:
        self.app = app
        self.on_close_cb = on_close
        self.closed = False
        self.active_tab = initial_tab
        self._tab_buttons: dict[str, tk.Button] = {}
        self._thumb_photo: ImageTk.PhotoImage | None = None
        self._refresh_job: str | None = None

        self.win = tk.Toplevel(app.root)
        self.win.title("PUKEY GODDESS // Cài đặt Femme Soule")
        self.win.configure(bg=BG_OUTER)
        self.win.attributes("-topmost", True)
        self.win.resizable(True, True)
        self.win.minsize(740, 540)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", lambda _e: self.close())

        ico = os.path.join(app.script_dir, "tray.ico")
        if os.path.isfile(ico):
            try:
                self.win.iconbitmap(ico)
            except Exception:
                pass

        # Center on primary work area
        w, h = 820, 620
        bl, bt, br, bb = win_utils.get_primary_work_area()
        x = bl + max(20, (br - bl - w) // 2)
        y = bt + max(20, (bb - bt - h) // 2)
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        _apply_dark_titlebar(self.win)

        # Outer gothic double-border container
        outer = tk.Frame(
            self.win,
            bg=BG_PANEL,
            highlightthickness=2,
            highlightbackground=BORDER_GOTHIC,
        )
        outer.pack(fill="both", expand=True, padx=8, pady=8)

        self._build_header(outer)

        # Middle split: Left Sidebar + Right Scrollable Content
        body = tk.Frame(outer, bg=BG_PANEL)
        body.pack(fill="both", expand=True, padx=10, pady=(6, 6))

        self.sidebar = tk.Frame(
            body,
            bg=BG_SIDEBAR,
            width=184,
            highlightthickness=1,
            highlightbackground=BORDER_GOTHIC,
        )
        self.sidebar.pack(side="left", fill="y", padx=(0, 10))
        self.sidebar.pack_propagate(False)
        self._build_sidebar()

        content_shell = tk.Frame(
            body,
            bg=BG_PANEL,
            highlightthickness=1,
            highlightbackground=BORDER_GOTHIC,
        )
        content_shell.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(
            content_shell, bg=BG_PANEL, bd=0, highlightthickness=0
        )
        self.scrollbar = tk.Scrollbar(
            content_shell, orient="vertical", command=self.canvas.yview
        )
        self.inner = tk.Frame(self.canvas, bg=BG_PANEL)
        self.inner_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self.inner_id, width=e.width),
        )
        self.win.bind("<MouseWheel>", self._on_mousewheel)

        self._build_footer(outer)
        self.select_tab(self.active_tab, play_sound=False)
        self._schedule_status_refresh()

    # --- UI Sound Helpers ---
    def _play_ui_click(self, important: bool = False) -> None:
        if not self.app.sfx_enabled:
            return
        fn = "ClickButton_Important.wav" if important else "ClickButton.wav"
        p = os.path.join(self.app.audio_dir, "se", fn)
        if os.path.isfile(p):
            sound_fx.play_sfx(p, volume=self.app.sfx_volume, channel="sfx")

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self.closed:
            return
        try:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    # --- Header / Sidebar / Footer ---
    def _build_header(self, parent: tk.Frame) -> None:
        hdr = tk.Frame(parent, bg=BG_OUTER, padx=14, pady=10)
        hdr.pack(fill="x")

        # Femme Soule portrait badge
        thumb_path = os.path.join(self.app.script_dir, "TYPEC_01_pet.webp")
        if os.path.isfile(thumb_path):
            try:
                im = Image.open(thumb_path).convert("RGBA")
                im.thumbnail((54, 46), Image.Resampling.LANCZOS)
                self._thumb_photo = ImageTk.PhotoImage(im)
                tk.Label(hdr, image=self._thumb_photo, bg=BG_OUTER, bd=0).pack(
                    side="left", padx=(0, 12)
                )
            except Exception:
                pass

        title_col = tk.Frame(hdr, bg=BG_OUTER)
        title_col.pack(side="left", fill="y")
        tk.Label(
            title_col,
            text="✦  SETTING  //  FEMME SOULE  ✦",
            font=("Georgia", 13, "bold"),
            bg=BG_OUTER,
            fg=TEXT_MAIN,
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="PUKEY GODDESS: SHOT TRICK  —  Desktop Pet Control",
            font=("Segoe UI", 8),
            bg=BG_OUTER,
            fg=TEXT_SUB,
        ).pack(anchor="w")

        # 1-click Presets bar on right side of header
        preset_col = tk.Frame(hdr, bg=BG_OUTER)
        preset_col.pack(side="right")
        tk.Label(
            preset_col,
            text="PRESET NHANH",
            font=("Segoe UI", 7, "bold"),
            bg=BG_OUTER,
            fg=TEXT_GOLD,
        ).pack(anchor="e", pady=(0, 3))
        p_row = tk.Frame(preset_col, bg=BG_OUTER)
        p_row.pack(anchor="e")
        for lbl, pid in [
            ("Chill", "chill"),
            ("DVD Chaos", "dvd_chaos"),
            ("Study", "study"),
            ("Darling Duo", "darling_duo"),
        ]:
            b = tk.Button(
                p_row,
                text=lbl,
                font=("Segoe UI", 8, "bold"),
                bg=BG_BTN,
                fg=TEXT_MAIN,
                activebackground=ACCENT,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=8,
                pady=3,
                cursor="hand2",
                command=lambda p=pid: self._apply_preset(p),
            )
            b.pack(side="left", padx=2)

        # Pink-crimson gothic divider line
        tk.Frame(parent, bg=BORDER_BRIGHT, height=2).pack(fill="x")

    def _build_sidebar(self) -> None:
        tk.Label(
            self.sidebar,
            text="━━  DANH MỤC  ━━",
            font=("Segoe UI", 8, "bold"),
            bg=BG_SIDEBAR,
            fg=TEXT_GOLD,
            pady=6,
        ).pack(fill="x")

        for key, label in self.TABS:
            btn = tk.Button(
                self.sidebar,
                text=label,
                anchor="w",
                font=("Segoe UI", 9, "bold"),
                bg=BG_SIDEBAR,
                fg=TEXT_SUB,
                activebackground=BG_ROW_ALT,
                activeforeground=TEXT_MAIN,
                relief="flat",
                bd=0,
                padx=12,
                pady=6,
                cursor="hand2",
                command=lambda k=key: self.select_tab(k),
            )
            btn.pack(fill="x", padx=6, pady=1)
            self._tab_buttons[key] = btn

        # Quick action buttons at bottom of sidebar
        tk.Frame(self.sidebar, bg=BORDER_GOTHIC, height=1).pack(
            fill="x", padx=10, pady=6, side="bottom"
        )
        for text, cmd in [
            ("🥃  Shot Roulette", lambda: (self._play_ui_click(), self.app.open_shot_roulette())),
            ("🪙  Tung đồng xu", lambda: (self._play_ui_click(), self.app.open_coin_toss())),
            ("🔔  Rung chuông gọi", lambda: (self._play_ui_click(), self.app.ring_bell())),
            ("🍸  Thả ly rượu", lambda: (self._play_ui_click(), self.app.drop_drink())),
        ]:
            tk.Button(
                self.sidebar,
                text=text,
                anchor="w",
                font=("Segoe UI", 9),
                bg=BG_ROW,
                fg=TEXT_MAIN,
                activebackground=ACCENT,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                command=cmd,
            ).pack(side="bottom", fill="x", padx=8, pady=1)

    def _build_footer(self, parent: tk.Frame) -> None:
        tk.Frame(parent, bg=BORDER_GOTHIC, height=1).pack(fill="x")
        foot = tk.Frame(parent, bg=BG_OUTER, padx=12, pady=8)
        foot.pack(fill="x")

        self.status_lbl = tk.Label(
            foot,
            text="",
            font=("Segoe UI", 8),
            bg=BG_OUTER,
            fg=TEXT_SUB,
        )
        self.status_lbl.pack(side="left")

        for txt, bg, cmd in [
            ("Đóng", ACCENT, self.close),
            ("Mặc định", BG_BTN, self._reset_defaults),
            ("Đưa về cạnh", BG_BTN, lambda: (self._play_ui_click(), self.app.snap_all())),
        ]:
            tk.Button(
                foot,
                text=txt,
                font=("Segoe UI", 9, "bold"),
                bg=bg,
                fg=TEXT_MAIN,
                activebackground=ACCENT_HOVER,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=12,
                pady=4,
                cursor="hand2",
                command=cmd,
            ).pack(side="right", padx=4)

    def _schedule_status_refresh(self) -> None:
        if self.closed:
            return
        try:
            pomo_txt = "Tắt"
            if self.app.pomodoro_enabled:
                import time
                rem = max(0, int(round(self.app.next_break_at - time.monotonic())))
                mm, ss = divmod(rem, 60)
                pomo_txt = f"{mm:02d}:{ss:02d}"
            txt = (
                f"Độ say: {self.app.drunk_level}%   •   "
                f"Pomodoro: {pomo_txt}   •   "
                f"Clone: {len(self.app.clones)}"
            )
            self.status_lbl.configure(text=txt)
            self._refresh_job = self.win.after(1000, self._schedule_status_refresh)
        except Exception:
            pass

    def _apply_preset(self, pid: str) -> None:
        self._play_ui_click(important=True)
        self.app.apply_preset(pid)
        self.select_tab(self.active_tab, play_sound=False)

    def _reset_defaults(self) -> None:
        self._play_ui_click(important=True)
        self.app.reset_defaults()
        self.select_tab(self.active_tab, play_sound=False)

    # --- Reusable Gothic Widgets ---
    def _section_title(self, text: str) -> None:
        f = tk.Frame(self.inner, bg=BG_PANEL)
        f.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(
            f,
            text=f"✦  {text.upper()}",
            font=("Georgia", 10, "bold"),
            bg=BG_PANEL,
            fg=TEXT_GOLD,
        ).pack(side="left")
        tk.Frame(f, bg=BORDER_GOTHIC, height=1).pack(
            side="left", fill="x", expand=True, padx=(10, 0), pady=2
        )

    def _bind_wrap(self, container: tk.Widget, labels: List[tk.Label]) -> None:
        def _on_cfg(event: tk.Event) -> None:
            wrap = max(120, event.width - 4)
            for lbl in labels:
                if int(lbl.cget("wraplength") or 0) != wrap:
                    lbl.configure(wraplength=wrap)
        container.bind("<Configure>", _on_cfg)

    def _toggle_row(
        self,
        title: str,
        subtitle: str,
        getter: Callable[[], bool],
        on_toggle: Callable[[bool], None],
    ) -> None:
        row = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground="#2C233B",
        )
        row.pack(fill="x", padx=14, pady=3)

        # Reserve toggle button space FIRST so long subtitles never push it off-screen
        btn = tk.Button(
            row,
            width=7,
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            bd=0,
            pady=4,
            cursor="hand2",
        )

        def _paint() -> None:
            val = bool(getter())
            btn.configure(
                text="ON" if val else "OFF",
                bg=ACCENT if val else OFF_BG,
                fg="#FFFFFF" if val else OFF_FG,
                activebackground=ACCENT_HOVER if val else BG_BTN_HOVER,
                activeforeground="#FFFFFF",
            )

        def _click() -> None:
            self._play_ui_click()
            on_toggle(not bool(getter()))
            _paint()

        btn.configure(command=_click)
        btn.pack(side="right", padx=(10, 0))
        _paint()

        left = tk.Frame(row, bg=BG_ROW)
        left.pack(side="left", fill="x", expand=True)
        labels: List[tk.Label] = []
        title_lbl = tk.Label(
            left, text=title, font=("Segoe UI", 9, "bold"), bg=BG_ROW, fg=TEXT_MAIN,
            justify="left", anchor="w", wraplength=380,
        )
        title_lbl.pack(anchor="w", fill="x")
        labels.append(title_lbl)
        if subtitle:
            sub_lbl = tk.Label(
                left, text=subtitle, font=("Segoe UI", 8), bg=BG_ROW, fg=TEXT_SUB,
                justify="left", anchor="w", wraplength=380,
            )
            sub_lbl.pack(anchor="w", fill="x")
            labels.append(sub_lbl)
        self._bind_wrap(left, labels)

    def _choice_row(
        self,
        title: str,
        subtitle: str,
        options: List[Tuple[str, object]],
        getter: Callable[[], object],
        on_select: Callable[[object], None],
        per_row: int = 4,
    ) -> None:
        row = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground="#2C233B",
        )
        row.pack(fill="x", padx=14, pady=3)

        tk.Label(
            row, text=title, font=("Segoe UI", 9, "bold"), bg=BG_ROW, fg=TEXT_MAIN
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                row, text=subtitle, font=("Segoe UI", 8), bg=BG_ROW, fg=TEXT_SUB
            ).pack(anchor="w", pady=(0, 5))

        grid = tk.Frame(row, bg=BG_ROW)
        grid.pack(fill="x", pady=(4, 0))
        btns: List[Tuple[object, tk.Button]] = []

        def _paint() -> None:
            cur = getter()
            for v, b in btns:
                active = v == cur
                b.configure(
                    bg=ACCENT if active else BG_BTN,
                    fg="#FFFFFF" if active else TEXT_SUB,
                    activebackground=ACCENT_HOVER if active else BG_BTN_HOVER,
                    activeforeground="#FFFFFF",
                )

        def _pick(v: object) -> None:
            self._play_ui_click()
            on_select(v)
            _paint()

        for i, (lbl, val) in enumerate(options):
            b = tk.Button(
                grid,
                text=lbl,
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                bd=0,
                padx=10,
                pady=5,
                cursor="hand2",
                command=lambda v=val: _pick(v),
            )
            b.grid(row=i // per_row, column=i % per_row, sticky="ew", padx=2, pady=2)
            grid.columnconfigure(i % per_row, weight=1)
            btns.append((val, b))
        _paint()

    def _slider_row(
        self,
        title: str,
        subtitle: str,
        getter: Callable[[], int],
        on_change: Callable[[int], None],
    ) -> None:
        row = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground="#2C233B",
        )
        row.pack(fill="x", padx=14, pady=3)

        top = tk.Frame(row, bg=BG_ROW)
        top.pack(fill="x")
        val_lbl = tk.Label(
            top,
            text=f"{int(getter())}%",
            font=("Georgia", 10, "bold"),
            bg=BG_ROW,
            fg=TEXT_GOLD,
            width=5,
            anchor="e",
        )
        val_lbl.pack(side="right")

        left = tk.Frame(top, bg=BG_ROW)
        left.pack(side="left", fill="x", expand=True)
        labels: List[tk.Label] = []
        title_lbl = tk.Label(
            left, text=title, font=("Segoe UI", 9, "bold"), bg=BG_ROW, fg=TEXT_MAIN,
            justify="left", anchor="w", wraplength=380,
        )
        title_lbl.pack(anchor="w", fill="x")
        labels.append(title_lbl)
        if subtitle:
            sub_lbl = tk.Label(
                left, text=subtitle, font=("Segoe UI", 8), bg=BG_ROW, fg=TEXT_SUB,
                justify="left", anchor="w", wraplength=380,
            )
            sub_lbl.pack(anchor="w", fill="x")
            labels.append(sub_lbl)
        self._bind_wrap(left, labels)

        def _on_move(raw_val: str) -> None:
            v = max(0, min(100, int(float(raw_val))))
            val_lbl.configure(text=f"{v}%")
            on_change(v)

        scale = tk.Scale(
            row,
            from_=0,
            to=100,
            orient="horizontal",
            showvalue=False,
            bg=BG_ROW,
            fg=TEXT_MAIN,
            troughcolor=OFF_BG,
            activebackground=ACCENT_HOVER,
            highlightthickness=0,
            bd=0,
            sliderlength=18,
            command=_on_move,
        )
        scale.set(int(getter()))
        scale.pack(fill="x", pady=(4, 0))

    def _action_row(
        self,
        title: str,
        subtitle: str,
        buttons: List[Tuple[str, Callable[[], None]]],
    ) -> None:
        row = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground="#2C233B",
        )
        row.pack(fill="x", padx=14, pady=3)

        right = tk.Frame(row, bg=BG_ROW)
        right.pack(side="right", padx=(10, 0))
        for lbl, fn in buttons:
            tk.Button(
                right,
                text=lbl,
                font=("Segoe UI", 8, "bold"),
                bg=BG_BTN,
                fg=TEXT_MAIN,
                activebackground=ACCENT,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=5,
                cursor="hand2",
                command=lambda f=fn: (self._play_ui_click(), f()),
            ).pack(side="left", padx=2)

        left = tk.Frame(row, bg=BG_ROW)
        left.pack(side="left", fill="x", expand=True)
        labels: List[tk.Label] = []
        title_lbl = tk.Label(
            left, text=title, font=("Segoe UI", 9, "bold"), bg=BG_ROW, fg=TEXT_MAIN,
            justify="left", anchor="w", wraplength=320,
        )
        title_lbl.pack(anchor="w", fill="x")
        labels.append(title_lbl)
        if subtitle:
            sub_lbl = tk.Label(
                left, text=subtitle, font=("Segoe UI", 8), bg=BG_ROW, fg=TEXT_SUB,
                justify="left", anchor="w", wraplength=320,
            )
            sub_lbl.pack(anchor="w", fill="x")
            labels.append(sub_lbl)
        self._bind_wrap(left, labels)

    # --- Tab Switching & Content Builders ---
    def select_tab(self, tab_key: str, play_sound: bool = True) -> None:
        if play_sound:
            self._play_ui_click()
        self.active_tab = tab_key
        for k, b in self._tab_buttons.items():
            if k == tab_key:
                b.configure(bg=ACCENT, fg="#FFFFFF")
            else:
                b.configure(bg=BG_SIDEBAR, fg=TEXT_SUB)

        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0.0)

        if tab_key == "movement":
            self._render_movement_tab()
        elif tab_key == "character":
            self._render_character_tab()
        elif tab_key == "interact":
            self._render_interact_tab()
        elif tab_key == "audio":
            self._render_audio_tab()
        elif tab_key == "achievements":
            self._render_achievements_tab()
        elif tab_key == "system":
            self._render_system_tab()

    def _set_var_and_call(self, var, val, fn: Callable[[], None]) -> None:
        var.set(val)
        fn()

    def _render_movement_tab(self) -> None:
        app = self.app
        self._section_title("Chế độ di chuyển")
        self._toggle_row(
            "Chạy tự động",
            "Tắt để giữ Femme đứng yên tại chỗ",
            lambda: app.moving,
            lambda v: self._set_var_and_call(app.moving_var, v, app.toggle_moving),
        )
        self._choice_row(
            "Vùng di chuyển",
            "Chọn cạnh màn hình, đậu trên cửa sổ hoặc bay tự do",
            [
                ("Dưới (Taskbar)", "bottom"),
                ("Trên", "top"),
                ("Trái", "left"),
                ("Phải", "right"),
                ("Vòng 4 cạnh", "perimeter"),
                ("Đậu cửa sổ", "window_perch"),
                ("Nảy kiểu DVD", "dvd"),
                ("Theo trỏ chuột", "follow_mouse"),
            ],
            lambda: app.edge_mode,
            lambda m: app.set_edge_mode(str(m)),
            per_row=4,
        )
        self._choice_row(
            "Hướng trượt",
            "Hướng di chuyển dọc theo cạnh màn hình",
            [
                ("Phải → Trái (KĐH)", "cw"),
                ("Trái → Phải (Ngược)", "ccw"),
                ("Bật qua lại 2 đầu", "bounce"),
            ],
            lambda: app.slide_dir,
            lambda d: app.set_slide_dir(str(d)),
            per_row=3,
        )

        self._section_title("Tốc độ & Kích thước")
        self._choice_row(
            "Tốc độ trượt",
            "",
            [("Chậm (0.5)", 0.5), ("Vừa (1)", 1), ("Nhanh (2)", 2), ("Siêu nhanh (4)", 4)],
            lambda: app.speed_px_per_tick,
            lambda s: app.set_speed(float(s)),
            per_row=4,
        )
        self._choice_row(
            "Kích thước nhân vật",
            "",
            [
                ("Nhỏ (80px)", 80),
                ("Gốc (112px)", 112),
                ("Vừa (140px)", 140),
                ("Lớn (200px)", 200),
                ("Rất lớn (260px)", 260),
            ],
            lambda: app.target_height,
            lambda h: app.set_size(int(h)),
            per_row=5,
        )

        self._section_title("Hiển thị & Đa màn hình")
        mon_cnt = win_utils.get_monitor_count()
        self._toggle_row(
            f"Đa màn hình — trượt xuyên màn ({mon_cnt} màn)",
            "Tắt nếu bạn chỉ muốn Femme chạy trên màn hình chính",
            lambda: app.multi_monitor,
            lambda v: self._set_var_and_call(app.multi_mon_var, v, app.toggle_multi_monitor),
        )
        self._toggle_row(
            "Xoay nhân vật theo cạnh màn hình",
            "Tự xoay người khi bò lên cạnh trái, phải hoặc trên",
            lambda: app.rotate_to_edge,
            lambda v: self._set_var_and_call(app.rotate_var, v, app.toggle_rotate_to_edge),
        )
        self._toggle_row(
            "Lật hướng khi đổi chiều",
            "Lật mặt nhân vật theo hướng di chuyển",
            lambda: app.flip_on_reverse,
            lambda v: self._set_var_and_call(app.flip_var, v, app.toggle_flip),
        )

    def _render_character_tab(self) -> None:
        app = self.app
        self._section_title("Nhân vật")
        self._choice_row(
            "Nhân vật chính",
            "Đổi giữa Femme Soule và Darling",
            [
                ("Femme Soule", "femme"),
                (f"Darling ({len(app.darling_catalog)} clip)", "darling"),
            ],
            lambda: app.character_mode,
            lambda m: app.set_character_mode(str(m)),
            per_row=2,
        )
        self._toggle_row(
            "Gọi Darling đi cùng Femme!",
            "Triệu hồi Darling chạy theo sau và cụng ly cùng Femme",
            lambda: bool(app.darling_companion and app.darling_companion.alive),
            lambda v: self._set_var_and_call(app.darling_comp_var, v, app.toggle_darling_companion),
        )
        self._action_row(
            "Ảnh nhân vật tùy chỉnh",
            "Chọn ảnh GIF / WebP / PNG bất kỳ trên máy",
            [("Chọn ảnh...", app.choose_new_image)],
        )

        self._section_title("Quân đoàn bản sao (Clones)")
        self._action_row(
            f"Bản sao hiện tại: {len(app.clones)} con",
            "Đẻ thêm bản sao để mở tiệc trên desktop",
            [
                ("+1", lambda: (app.spawn_clones(1), self.select_tab("character", False))),
                ("+5", lambda: (app.spawn_clones(5), self.select_tab("character", False))),
                ("+10", lambda: (app.spawn_clones(10), self.select_tab("character", False))),
                ("Xóa hết", lambda: (app.clear_clones(), self.select_tab("character", False))),
            ],
        )
        self._toggle_row(
            "Clone Party (chạm nhau tự cụng ly)",
            "Các bản sao đi ngang nhau sẽ cụng ly và nhảy lên vui vẻ",
            lambda: app.clone_party_enabled,
            lambda v: self._set_var_and_call(app.clone_party_var, v, app.toggle_clone_party),
        )

        self._section_title("Độ say (Drunk Meter)")
        self._toggle_row(
            f"Hiệu ứng say rượu (Hiện tại: {app.drunk_level}%)",
            "Femme sẽ rung mạnh như ngồi trên máy hút bụi khi say và nôn khi đạt 100%",
            lambda: app.drunk_enabled,
            lambda v: self._set_var_and_call(app.drunk_var, v, app.toggle_drunk_enabled),
        )
        self._action_row(
            "Điều chỉnh độ say nhanh",
            "",
            [
                ("Mời rượu (+25%)", lambda: (app.serve_drink(alcohol=True), self.select_tab("character", False))),
                ("Uống nước (-25%)", lambda: (app.serve_drink(alcohol=False), self.select_tab("character", False))),
                ("Giải rượu (0%)", lambda: (app.sober_up(), self.select_tab("character", False))),
            ],
        )

        self._section_title("Nhắc nghỉ (Pomodoro mini)")
        self._toggle_row(
            "Bật nhắc nghỉ ngơi định kỳ",
            "Femme sẽ cụng ly và nhắc bạn nghỉ mắt theo chu kỳ",
            lambda: app.pomodoro_enabled,
            lambda v: self._set_var_and_call(app.pomo_enabled_var, v, app.toggle_pomodoro),
        )
        self._choice_row(
            "Chu kỳ nhắc nghỉ",
            "",
            [("1p (Test)", 1), ("15p", 15), ("25p", 25), ("45p", 45), ("60p", 60)],
            lambda: app.pomodoro_minutes,
            lambda m: app.set_pomodoro_minutes(int(m)),
            per_row=5,
        )
        self._action_row(
            "Thử nhắc nghỉ",
            "",
            [("Nhắc nghỉ ngay!", app.trigger_break_reminder)],
        )

    def _render_interact_tab(self) -> None:
        app = self.app
        self._section_title("Phản ứng & Lời thoại")
        self._toggle_row(
            f"Phản ứng khi di chuột vào ({len(app.hover_catalog)} clip)",
            "Chuyển sang animation ngẫu nhiên khi trỏ chuột lên Femme",
            lambda: app.hover_enabled,
            lambda v: self._set_var_and_call(app.hover_var, v, app.toggle_hover_enabled),
        )
        self._toggle_row(
            f"Phản ứng khi click ({len(app.click_catalog)} clip)",
            "Chạy animation và phát giọng nói khi click vào Femme",
            lambda: app.click_enabled,
            lambda v: self._set_var_and_call(app.click_var, v, app.toggle_click_enabled),
        )
        self._toggle_row(
            "Hiện khung thoại khi tương tác",
            "Bong bóng lời thoại kiểu truyện tranh bám theo Femme",
            lambda: app.quotes_enabled,
            lambda v: self._set_var_and_call(app.quotes_var, v, app.toggle_quotes_enabled),
        )
        self._choice_row(
            "Ngôn ngữ lời thoại (khớp 1:1 với Voice gốc)",
            "Tiếng Anh & Tiếng Nhật hiển thị đúng 100% câu thoại game theo file voice đang phát",
            [("English (khớp Voice)", "en"), ("日本語 (khớp Voice)", "jp"), ("Tiếng Việt", "vi")],
            lambda: app.quotes_lang,
            lambda c: app.set_quotes_lang(str(c)),
            per_row=3,
        )
        self._toggle_row(
            "Tự hiện Shot Roulette (2 ly) khi hover/click",
            "Thỉnh thoảng rủ bạn chơi trò đoán ly rượu",
            lambda: app.roulette_on_click,
            lambda v: self._set_var_and_call(app.roulette_on_click_var, v, app.toggle_roulette_on_click),
        )
        self._toggle_row(
            f"Bao gồm nhóm clip Puke ({len(app.puke_catalog)} clip)",
            "Cho phép random ra các clip nôn trong lúc chơi bình thường",
            lambda: app.include_puke,
            lambda v: self._set_var_and_call(app.puke_var, v, app.toggle_include_puke),
        )
        self._toggle_row(
            "Dừng ở frame cuối thay vì lặp lại clip",
            "Phát 1 lần rồi giữ frame cuối phần thời gian còn lại (hover, click, idle, DVD, lắc)",
            lambda: app.hold_last_frame,
            lambda v: self._set_var_and_call(app.hold_last_frame_var, v, app.toggle_hold_last_frame),
        )

        self._section_title("Hành vi tự động & Vật lý")
        self._toggle_row(
            "Tự dừng làm trò ngẫu nhiên (Idle)",
            "",
            lambda: app.idle_enabled,
            lambda v: self._set_var_and_call(app.idle_var, v, app.toggle_idle_enabled),
        )
        self._choice_row(
            "Tần suất tự làm trò",
            "",
            [("Hay nghịch (4–9s)", "often"), ("Vừa (8–18s)", "medium"), ("Ít thôi (20–40s)", "rare")],
            lambda: app.idle_freq,
            lambda k: app.set_idle_range(str(k), {"often": (4.0, 9.0), "medium": (8.0, 18.0), "rare": (20.0, 40.0)}[str(k)]),
            per_row=3,
        )
        self._toggle_row(
            "Ném có quán tính & lắc chóng mặt",
            "Giữ chuột quăng Femme hoặc lắc mạnh cho chóng mặt rồi nôn",
            lambda: app.physics_throw_enabled,
            lambda v: self._set_var_and_call(app.throw_var, v, app.toggle_throw_physics),
        )
        self._toggle_row(
            "Ném đậu lên nóc cửa sổ đang mở",
            "Khi ném Femme rơi trúng mép trên cửa sổ, cô ấy sẽ tự đáp lên đó",
            lambda: app.throw_perch_enabled,
            lambda v: self._set_var_and_call(app.throw_perch_var, v, app.toggle_throw_perch),
        )
        self._toggle_row(
            "Vỗ đầu (Headpat) thả tim",
            "Rê chuột qua lại trên đầu Femme để thả tim bay và cười khúc khích",
            lambda: app.headpat_enabled,
            lambda v: self._set_var_and_call(app.headpat_var, v, app.toggle_headpat),
        )
        self._toggle_row(
            "Chế độ ngủ gật khi AFK (3 phút)",
            "Tự nhắm mắt & hiện Zzz khi bạn không đụng chuột/phím",
            lambda: app.sleepy_enabled,
            lambda v: self._set_var_and_call(app.sleepy_var, v, app.toggle_sleepy_mode),
        )
        self._action_row(
            "Thử chế độ ngủ gật",
            "",
            [("Ngủ gật ngay", app.enter_sleep_mode), ("Đánh thức", app.wake_up_from_sleep)],
        )
        self._toggle_row(
            "Phản ứng theo app đang mở (Code/Nhạc/Chat/Game)",
            "Femme bình luận khi bạn chuyển sang VS Code, Spotify, Discord...",
            lambda: app.context_aware_enabled,
            lambda v: self._set_var_and_call(app.context_var, v, app.toggle_context_aware),
        )
        self._toggle_row(
            "Đổi clip theo cường độ nhạc đang phát",
            "Tự nhảy theo âm lượng nhạc Windows (WASAPI)",
            lambda: app.audio_bounce_enabled,
            lambda v: self._set_var_and_call(app.audio_bounce_var, v, app.toggle_audio_bounce),
        )
        self._toggle_row(
            "Combo gõ phím cổ vũ (Typing Cheer)",
            "Nhảy nhịp nhẹ theo tốc độ gõ và cụng ly + tung pháo giấy khi đạt mốc combo (50, 100, 200...)",
            lambda: app.typing_cheer_enabled,
            lambda v: self._set_var_and_call(app.typing_cheer_var, v, app.toggle_typing_cheer),
        )
        self._toggle_row(
            "Thỉnh thoảng rình bắt trỏ chuột",
            "Femme bất ngờ chạy tới ôm con trỏ chuột của bạn",
            lambda: app.ambush_enabled,
            lambda v: self._set_var_and_call(app.ambush_var, v, app.toggle_ambush_enabled),
        )
        self._toggle_row(
            "Chào theo giờ & nhắc ngủ đêm khuya",
            "",
            lambda: app.time_of_day_enabled,
            lambda v: self._set_var_and_call(app.tod_var, v, app.toggle_tod_enabled),
        )

        self._section_title("Hiệu ứng hình ảnh")
        self._toggle_row(
            "Pháo giấy & Cheers khi đập góc DVD",
            "",
            lambda: app.corner_confetti,
            lambda v: self._set_var_and_call(app.confetti_var, v, app.toggle_corner_confetti),
        )
        self._toggle_row(
            "Đổ bóng mềm dưới chân",
            "",
            lambda: app.shadow_enabled,
            lambda v: self._set_var_and_call(app.shadow_var, v, app.toggle_shadow_enabled),
        )
        self._toggle_row(
            "Vệt sáng khi quăng & sao xoay khi lắc",
            "",
            lambda: app.throw_trail_enabled,
            lambda v: self._set_var_and_call(app.trail_var, v, app.toggle_throw_trail),
        )

    def _render_audio_tab(self) -> None:
        app = self.app
        self._section_title("Âm thanh & Giọng nói")
        self._toggle_row(
            "Hiệu ứng âm thanh & Voice gốc của Femme Soule",
            "Phát giọng nói và SFX gốc từ game khi click, ném, uống, nôn...",
            lambda: app.sfx_enabled,
            lambda v: self._set_var_and_call(app.sfx_var, v, app.toggle_sfx),
        )
        self._toggle_row(
            "Phát nhạc nền (BGM loop)",
            f"Đang chọn: {os.path.basename(app.music_path) if app.music_path else 'Mặc định (bgm010.mp3)'}",
            lambda: app.music_enabled,
            lambda v: self._set_var_and_call(app.music_var, v, app.toggle_music),
        )
        self._action_row(
            "Chọn file nhạc nền bên ngoài",
            "Hỗ trợ .mp3, .wav, .wma",
            [("Duyệt file...", lambda: (app.choose_music_file(), self.select_tab("audio", False)))],
        )

        self._section_title("Âm lượng độc lập (0% – 100%)")
        self._slider_row(
            "Âm lượng Voice (Giọng nói)",
            "Chỉnh riêng giọng nói của Femme Soule",
            lambda: app.voice_volume,
            lambda v: app.set_voice_volume(v),
        )
        self._slider_row(
            "Âm lượng SFX (Hiệu ứng)",
            "Chỉnh riêng tiếng va chạm, ly rượu, chuông, nút bấm...",
            lambda: app.sfx_volume,
            lambda v: app.set_sfx_volume(v),
        )
        self._slider_row(
            "Âm lượng BGM (Nhạc nền)",
            "Áp dụng trực tiếp khi nhạc nền đang phát",
            lambda: app.bgm_volume,
            lambda v: app.set_bgm_volume(v),
        )

        # Built-in extracted BGM Jukebox!
        bgms = app.list_bgm_tracks()
        if bgms:
            self._section_title(f"Jukebox nhạc nền gốc ({len(bgms)} bài)")
            ctrl = tk.Frame(
                self.inner,
                bg=BG_ROW,
                padx=10,
                pady=8,
                highlightthickness=1,
                highlightbackground=BORDER_GOTHIC,
            )
            ctrl.pack(fill="x", padx=14, pady=(2, 4))
            cur_name = os.path.splitext(os.path.basename(app.music_path))[0] if app.music_path else "—"
            tk.Label(
                ctrl,
                text=("♪ Đang phát: " if app.music_enabled else "Đã chọn: ") + cur_name,
                font=("Segoe UI", 9, "bold"),
                bg=BG_ROW,
                fg=TEXT_GOLD if app.music_enabled else TEXT_SUB,
            ).pack(side="left", padx=(2, 8))

            def _juke(fn: Callable[[], None]) -> None:
                self._play_ui_click()
                fn()
                self.select_tab("audio", play_sound=False)

            for lbl, fn in [
                ("🔀 Ngẫu nhiên", app.shuffle_bgm),
                ("⏭ Tiếp", app.next_bgm),
                ("⏸ Dừng" if app.music_enabled else "▶ Phát", lambda: self._set_var_and_call(app.music_var, not app.music_enabled, app.toggle_music)),
                ("⏮ Trước", app.prev_bgm),
            ]:
                tk.Button(
                    ctrl,
                    text=lbl,
                    font=("Segoe UI", 8, "bold"),
                    bg=ACCENT if ("Dừng" in lbl or "Phát" in lbl) else BG_BTN,
                    fg="#FFFFFF" if ("Dừng" in lbl or "Phát" in lbl) else TEXT_MAIN,
                    activebackground=ACCENT_HOVER,
                    activeforeground="#FFFFFF",
                    relief="flat",
                    bd=0,
                    padx=8,
                    pady=4,
                    cursor="hand2",
                    command=lambda f=fn: _juke(f),
                ).pack(side="right", padx=2)

            grid_wrap = tk.Frame(
                self.inner,
                bg=BG_ROW,
                padx=10,
                pady=8,
                highlightthickness=1,
                highlightbackground="#2C233B",
            )
            grid_wrap.pack(fill="x", padx=14, pady=3)
            cur_norm = os.path.normcase(os.path.abspath(app.music_path)) if app.music_path else ""

            def _play_track(path: str) -> None:
                self._play_ui_click()
                app.play_bgm_track(path)
                self.select_tab("audio", play_sound=False)

            for i, p in enumerate(bgms):
                name = os.path.splitext(os.path.basename(p))[0]
                is_cur = app.music_enabled and (os.path.normcase(os.path.abspath(p)) == cur_norm)
                b = tk.Button(
                    grid_wrap,
                    text=("♪ " + name) if is_cur else name,
                    font=("Segoe UI", 8, "bold" if is_cur else "normal"),
                    bg=ACCENT if is_cur else BG_BTN,
                    fg="#FFFFFF" if is_cur else TEXT_MAIN,
                    activebackground=ACCENT_HOVER,
                    activeforeground="#FFFFFF",
                    relief="flat",
                    bd=0,
                    padx=6,
                    pady=4,
                    cursor="hand2",
                    command=lambda path=p: _play_track(path),
                )
                b.grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
                grid_wrap.columnconfigure(i % 4, weight=1)

    def _render_achievements_tab(self) -> None:
        app = self.app
        stats = app.stats
        unlocked = set(app.unlocked_achievements)
        total_ach = len(stats_ui.ACHIEVEMENTS)
        done_ach = sum(1 for a in stats_ui.ACHIEVEMENTS if a[0] in unlocked)

        self._section_title(f"Thống kê trọn đời  ({done_ach}/{total_ach} huy hiệu)")
        grid = tk.Frame(self.inner, bg=BG_PANEL)
        grid.pack(fill="x", padx=14, pady=(2, 6))
        stat_cards = [
            ("Quăng bay", stats.get("throws", 0)),
            ("Lắc nôn", stats.get("shakes", 0)),
            ("Thắng Roulette", stats.get("roulette_wins", 0)),
            ("Kỷ lục chuỗi", app.roulette_best),
            ("Đập góc DVD", stats.get("dvd_corners", 0)),
            ("Pomodoro", stats.get("pomo_done", 0)),
            ("Mời rượu", stats.get("drinks_served", 0)),
            ("Chọc / Click", stats.get("clicks", 0)),
        ]
        for idx, (lbl, val) in enumerate(stat_cards):
            r, c = divmod(idx, 4)
            card = tk.Frame(
                grid,
                bg=BG_ROW,
                padx=8,
                pady=8,
                highlightthickness=1,
                highlightbackground=BORDER_GOTHIC,
            )
            card.grid(row=r, column=c, padx=3, pady=3, sticky="nsew")
            grid.columnconfigure(c, weight=1)
            tk.Label(
                card, text=str(val), font=("Georgia", 13, "bold"), fg=TEXT_GOLD, bg=BG_ROW
            ).pack()
            tk.Label(
                card, text=lbl, font=("Segoe UI", 8), fg=TEXT_SUB, bg=BG_ROW
            ).pack()

        self._section_title("Danh sách thành tựu")
        for aid, icon, title, desc, key, target in stats_ui.ACHIEVEMENTS:
            is_done = aid in unlocked
            cur = min(target, stats.get(key, 0))
            row_bg = "#241930" if is_done else BG_ROW
            border = BORDER_BRIGHT if is_done else "#2C233B"
            row = tk.Frame(
                self.inner,
                bg=row_bg,
                padx=12,
                pady=7,
                highlightthickness=1,
                highlightbackground=border,
            )
            row.pack(fill="x", padx=14, pady=2)

            tk.Label(
                row,
                text=icon if is_done else "🔒",
                font=("Segoe UI Emoji", 12),
                bg=row_bg,
                fg=TEXT_GOLD if is_done else OFF_FG,
                width=3,
            ).pack(side="left")

            mid = tk.Frame(row, bg=row_bg)
            mid.pack(side="left", fill="x", expand=True, padx=(4, 8))
            tk.Label(
                mid,
                text=title,
                font=("Segoe UI", 9, "bold"),
                bg=row_bg,
                fg=TEXT_MAIN if is_done else TEXT_SUB,
            ).pack(anchor="w")
            tk.Label(
                mid,
                text=desc,
                font=("Segoe UI", 8),
                bg=row_bg,
                fg=TEXT_SUB if is_done else OFF_FG,
            ).pack(anchor="w")

            badge_txt = "✦ ĐÃ MỞ" if is_done else f"{cur}/{target}"
            tk.Label(
                row,
                text=badge_txt,
                font=("Segoe UI", 8, "bold"),
                bg=ACCENT if is_done else OFF_BG,
                fg="#FFFFFF" if is_done else OFF_FG,
                padx=8,
                pady=3,
            ).pack(side="right")

    def _render_system_tab(self) -> None:
        app = self.app
        self._section_title("Hệ thống & Tiện ích")
        self._toggle_row(
            "Xuyên chuột (Click-through)",
            "Click chuột xuyên qua Femme (tắt bằng Ctrl+Alt+R hoặc icon Tray)",
            lambda: app.click_through,
            lambda v: self._set_var_and_call(
                app.click_through_var, v, lambda: app.toggle_click_through(notify_tray=True)
            ),
        )
        self._toggle_row(
            "Tự ẩn khi xem full màn hình / chơi game",
            "Tự động ẩn Femme khi có ứng dụng fullscreen",
            lambda: app.auto_hide_fullscreen,
            lambda v: self._set_var_and_call(app.autohide_var, v, app.toggle_auto_hide_fullscreen),
        )
        self._toggle_row(
            "Phím tắt toàn cục",
            "Ctrl+Alt+R (xuyên chuột) • Ctrl+Alt+H (ẩn/hiện) • Ctrl+Alt+P (dừng) • Ctrl+Alt+D (thả ly)",
            lambda: app.global_hotkeys_enabled,
            lambda v: self._set_var_and_call(app.hotkeys_var, v, app.toggle_global_hotkeys),
        )
        self._toggle_row(
            "Tự khởi động cùng Windows",
            "Tự mở Femme Soule mỗi khi đăng nhập Windows",
            lambda: win_utils.is_autostart_enabled(),
            lambda v: self._set_var_and_call(app.autostart_var, v, app.toggle_autostart),
        )
        self._toggle_row(
            "Tự xóa nền ảnh (lọc màu theo góc ảnh)",
            "Chỉ bật khi bạn tự chọn ảnh PNG/GIF chưa tách nền",
            lambda: app.remove_bg,
            lambda v: self._set_var_and_call(app.remove_bg_var, v, app.toggle_remove_bg),
        )

        self._section_title("Dữ liệu & Khôi phục")
        self._action_row(
            "Khôi phục cài đặt mặc định",
            "Đặt lại toàn bộ tùy chọn về cấu hình ban đầu",
            [("Khôi phục mặc định", self._reset_defaults)],
        )

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._refresh_job:
            try:
                self.win.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_close_cb:
            self.on_close_cb()
