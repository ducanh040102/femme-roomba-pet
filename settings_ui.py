"""PUKEY GODDESS: SHOT TRICK gothic-bar styled Settings window for Femme Soule Roomba Pet."""

from __future__ import annotations

import ctypes
import glob
import os
import tkinter as tk
from tkinter import messagebox
from typing import Callable, List, Tuple

from PIL import Image, ImageTk

import sound_fx
import stats_ui
import updater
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

    TABS: List[Tuple[str, str, str]] = [
        ("movement", "✦  Di chuyển", "✦  Movement"),
        ("character", "✦  Nhân vật & Vui", "✦  Character & Fun"),
        ("interact", "✦  Tương tác", "✦  Interactions"),
        ("audio", "✦  Âm thanh & Nhạc", "✦  Audio & Music"),
        ("achievements", "✦  Thành tựu", "✦  Achievements"),
        ("system", "✦  Hệ thống", "✦  System"),
    ]

    def _t(self, vi: str, en: str) -> str:
        return en if getattr(self.app, "ui_lang", "vi") == "en" else vi

    def _set_ui_lang(self, lang: str) -> None:
        self._play_ui_click()
        if hasattr(self.app, "set_ui_lang"):
            self.app.set_ui_lang(lang)
        self._rebuild_all()

    def _rebuild_all(self) -> None:
        if self.closed:
            return
        self.win.title(self._t("PUKEY GODDESS // Cài đặt Femme Soule", "PUKEY GODDESS // Femme Soule Settings"))
        for w in self.outer.winfo_children():
            w.destroy()
        self._tab_buttons.clear()
        self._build_chrome()
        self.select_tab(self.active_tab, play_sound=False)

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
        self._pack_ui_refs: dict[str, dict] = {}
        self._update_ui_refs: dict = {}
        self._hdr_update_btn: tk.Button | None = None

        self.win = tk.Toplevel(app.root)
        self.win.title(self._t("PUKEY GODDESS // Cài đặt Femme Soule", "PUKEY GODDESS // Femme Soule Settings"))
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
        self.outer = tk.Frame(
            self.win,
            bg=BG_PANEL,
            highlightthickness=2,
            highlightbackground=BORDER_GOTHIC,
        )
        self.outer.pack(fill="both", expand=True, padx=8, pady=8)

        self._build_chrome()
        self.win.bind("<MouseWheel>", self._on_mousewheel)
        self.select_tab(self.active_tab, play_sound=False)
        self._schedule_status_refresh()

    def _build_chrome(self) -> None:
        outer = self.outer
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
        self._build_footer(outer)

    # --- UI Sound Helpers ---
    def _play_ui_click(self, important: bool = False) -> None:
        if not self.app.sfx_enabled or self.app.is_audio_suppressed():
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
            text=f"PUKEY GODDESS: SHOT TRICK  —  Desktop Pet Control  •  v{updater.APP_VERSION}",
            font=("Segoe UI", 8),
            bg=BG_OUTER,
            fg=TEXT_SUB,
        ).pack(anchor="w")

        # 1-click Presets + UI Language switcher on right side of header
        preset_col = tk.Frame(hdr, bg=BG_OUTER)
        preset_col.pack(side="right")
        top_r = tk.Frame(preset_col, bg=BG_OUTER)
        top_r.pack(anchor="e", pady=(0, 3))
        upd_info = self.app.update_state.get("info") if hasattr(self.app, "update_state") else None
        if isinstance(upd_info, updater.UpdateInfo) and upd_info.has_update:
            self._hdr_update_btn = tk.Button(
                top_r,
                text=self._t(f"⬆ Có bản {upd_info.latest_version}", f"⬆ Update {upd_info.latest_version}"),
                font=("Segoe UI", 7, "bold"),
                bg=TEXT_GOLD,
                fg=BG_OUTER,
                activebackground="#FFD88A",
                activeforeground=BG_OUTER,
                relief="flat",
                bd=0,
                padx=7,
                pady=1,
                cursor="hand2",
                command=lambda: self.select_tab("system"),
            )
            self._hdr_update_btn.pack(side="left", padx=(0, 8))
        else:
            self._hdr_update_btn = None
        tk.Label(
            top_r,
            text=self._t("PRESET NHANH", "QUICK PRESETS"),
            font=("Segoe UI", 7, "bold"),
            bg=BG_OUTER,
            fg=TEXT_GOLD,
        ).pack(side="left", padx=(0, 8))
        cur_lang = getattr(self.app, "ui_lang", "vi")
        for code, lbl in [("vi", "VI"), ("en", "EN")]:
            active = cur_lang == code
            tk.Button(
                top_r,
                text=lbl,
                font=("Segoe UI", 7, "bold"),
                bg=ACCENT if active else BG_BTN,
                fg="#FFFFFF" if active else TEXT_SUB,
                activebackground=ACCENT_HOVER,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=6,
                pady=1,
                cursor="hand2",
                command=lambda c=code: self._set_ui_lang(c),
            ).pack(side="left", padx=1)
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
            text=self._t("━━  DANH MỤC  ━━", "━━  CATEGORIES  ━━"),
            font=("Segoe UI", 8, "bold"),
            bg=BG_SIDEBAR,
            fg=TEXT_GOLD,
            pady=6,
        ).pack(fill="x")

        for key, label_vi, label_en in self.TABS:
            btn = tk.Button(
                self.sidebar,
                text=self._t(label_vi, label_en),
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
            (self._t("🪙  Tung đồng xu", "🪙  Coin Toss"), lambda: (self._play_ui_click(), self.app.open_coin_toss())),
            (self._t("🔔  Rung chuông gọi", "🔔  Ring Bell"), lambda: (self._play_ui_click(), self.app.ring_bell())),
            (self._t("🍸  Thả ly rượu", "🍸  Drop Drink"), lambda: (self._play_ui_click(), self.app.drop_drink())),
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
            (self._t("Đóng", "Close"), ACCENT, self.close),
            (self._t("Mặc định", "Defaults"), BG_BTN, self._reset_defaults),
            (self._t("Đưa về cạnh", "Snap to Edge"), BG_BTN, lambda: (self._play_ui_click(), self.app.snap_all())),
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
            pomo_txt = self._t("Tắt", "Off")
            if self.app.pomodoro_enabled:
                import time
                rem = max(0, int(round(self.app.next_break_at - time.monotonic())))
                mm, ss = divmod(rem, 60)
                pomo_txt = f"{mm:02d}:{ss:02d}"
            txt = (
                f"{self._t('Độ say', 'Drunk')}: {self.app.drunk_level}%   •   "
                f"Pomodoro: {pomo_txt}   •   "
                f"{self._t('Clone', 'Clones')}: {len(self.app.clones)}"
            )
            self.status_lbl.configure(text=txt)
            any_busy = self._refresh_progress_widgets()
            interval = 250 if any_busy else 1000
            self._refresh_job = self.win.after(interval, self._schedule_status_refresh)
        except Exception:
            pass

    def _refresh_progress_widgets(self) -> bool:
        """Update live download/extract progress bars without rebuilding the tab."""
        t = self._t
        any_busy = False

        # Pack download progress bars (Audio tab)
        if hasattr(self.app, "pack_state"):
            for pid, st in self.app.pack_state.items():
                if st.get("busy"):
                    any_busy = True
                refs = self._pack_ui_refs.get(pid)
                if not refs:
                    continue
                lbl = refs.get("prog_lbl")
                bar = refs.get("prog_bar")
                if not lbl or not bar:
                    continue
                phase = st.get("phase") or ""
                done = int(st.get("done") or 0)
                total = int(st.get("total") or 0)
                frac = 0.0
                if phase == "lookup":
                    msg = t("Đang kết nối GitHub Releases...", "Connecting to GitHub Releases...")
                elif phase == "download":
                    if total > 0:
                        frac = max(0.0, min(1.0, done / total))
                        msg = t(
                            f"Đang tải: {updater.format_size(done)} / {updater.format_size(total)} ({int(frac * 100)}%)",
                            f"Downloading: {updater.format_size(done)} / {updater.format_size(total)} ({int(frac * 100)}%)",
                        )
                    else:
                        msg = t(
                            f"Đang tải: {updater.format_size(done)}...",
                            f"Downloading: {updater.format_size(done)}...",
                        )
                elif phase == "extract":
                    if total > 0:
                        frac = max(0.0, min(1.0, done / total))
                        msg = t(
                            f"Đang giải nén: {done}/{total} file ({int(frac * 100)}%)",
                            f"Extracting: {done}/{total} files ({int(frac * 100)}%)",
                        )
                    else:
                        msg = t("Đang giải nén...", "Extracting...")
                else:
                    msg = ""
                try:
                    lbl.configure(text=msg)
                    bar.place(relx=0.0, rely=0.0, relheight=1.0, relwidth=max(0.02 if st.get("busy") else 0.0, frac))
                except Exception:
                    pass

        # App update download progress (System tab)
        ust = getattr(self.app, "update_state", None)
        if isinstance(ust, dict) and ust.get("downloading"):
            any_busy = True
            lbl = self._update_ui_refs.get("prog_lbl")
            bar = self._update_ui_refs.get("prog_bar")
            if lbl and bar:
                status_msg = ust.get("status_msg") or ""
                done = int(ust.get("done") or 0)
                total = int(ust.get("total") or 0)
                frac = 0.0
                if status_msg == "git_pull":
                    msg = t("Đang kéo bản mới bằng git pull...", "Pulling latest changes via git pull...")
                    frac = 0.5
                elif status_msg == "restarting":
                    msg = t("Đang khởi động lại với phiên bản mới...", "Restarting into new version...")
                    frac = 1.0
                elif total > 0:
                    frac = max(0.0, min(1.0, done / total))
                    msg = t(
                        f"Đang tải bản cập nhật: {updater.format_size(done)} / {updater.format_size(total)} ({int(frac * 100)}%)",
                        f"Downloading update: {updater.format_size(done)} / {updater.format_size(total)} ({int(frac * 100)}%)",
                    )
                else:
                    msg = t(
                        f"Đang tải bản cập nhật: {updater.format_size(done)}...",
                        f"Downloading update: {updater.format_size(done)}...",
                    )
                try:
                    lbl.configure(text=msg)
                    bar.place(relx=0.0, rely=0.0, relheight=1.0, relwidth=max(0.02, frac))
                except Exception:
                    pass
        return any_busy

    def refresh_update_and_pack_ui(self, rebuild: bool = False) -> None:
        if self.closed:
            return
        try:
            upd_info = self.app.update_state.get("info") if hasattr(self.app, "update_state") else None
            has_upd = isinstance(upd_info, updater.UpdateInfo) and upd_info.has_update
            if has_upd and self._hdr_update_btn is None:
                self._rebuild_all()
                return
            if rebuild and self.active_tab in ("audio", "system"):
                y_pos = self.canvas.yview()[0]
                self.select_tab(self.active_tab, play_sound=False, keep_scroll=y_pos)
            else:
                self._refresh_progress_widgets()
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
    def select_tab(
        self, tab_key: str, play_sound: bool = True, keep_scroll: float | None = None
    ) -> None:
        if play_sound:
            self._play_ui_click()
        self.active_tab = tab_key
        self._pack_ui_refs.clear()
        self._update_ui_refs.clear()
        for k, b in self._tab_buttons.items():
            if k == tab_key:
                b.configure(bg=ACCENT, fg="#FFFFFF")
            else:
                b.configure(bg=BG_SIDEBAR, fg=TEXT_SUB)

        for w in self.inner.winfo_children():
            w.destroy()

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

        if keep_scroll is not None:
            self.win.after_idle(lambda: self.canvas.yview_moveto(keep_scroll))
        else:
            self.canvas.yview_moveto(0.0)

    def _set_var_and_call(self, var, val, fn: Callable[[], None]) -> None:
        var.set(val)
        fn()

    def _render_movement_tab(self) -> None:
        app = self.app
        t = self._t
        self._section_title(t("Chế độ di chuyển", "Movement Mode"))
        self._toggle_row(
            t("Chạy tự động", "Auto Move"),
            t("Tắt để giữ Femme đứng yên tại chỗ", "Turn off to keep Femme stationary"),
            lambda: app.moving,
            lambda v: self._set_var_and_call(app.moving_var, v, app.toggle_moving),
        )
        self._choice_row(
            t("Vùng di chuyển", "Movement Area"),
            t("Chọn cạnh màn hình, đậu trên cửa sổ hoặc bay tự do", "Choose a screen edge, window perch, or free-roam mode"),
            [
                (t("Dưới (Taskbar)", "Bottom (Taskbar)"), "bottom"),
                (t("Trên", "Top"), "top"),
                (t("Trái", "Left"), "left"),
                (t("Phải", "Right"), "right"),
                (t("Vòng 4 cạnh", "4-Edge Loop"), "perimeter"),
                (t("Đậu cửa sổ", "Window Perch"), "window_perch"),
                (t("Nảy kiểu DVD", "DVD Bounce"), "dvd"),
                (t("Theo trỏ chuột", "Follow Mouse"), "follow_mouse"),
            ],
            lambda: app.edge_mode,
            lambda m: app.set_edge_mode(str(m)),
            per_row=4,
        )
        self._choice_row(
            t("Hướng trượt", "Slide Direction"),
            t("Hướng di chuyển dọc theo cạnh màn hình", "Direction of movement along the screen edge"),
            [
                (t("Phải → Trái (KĐH)", "Right → Left (CW)"), "cw"),
                (t("Trái → Phải (Ngược)", "Left → Right (CCW)"), "ccw"),
                (t("Bật qua lại 2 đầu", "Bounce Back & Forth"), "bounce"),
            ],
            lambda: app.slide_dir,
            lambda d: app.set_slide_dir(str(d)),
            per_row=3,
        )

        self._section_title(t("Tốc độ & Kích thước", "Speed & Size"))
        self._choice_row(
            t("Tốc độ trượt", "Slide Speed"),
            "",
            [
                (t("Chậm (0.5)", "Slow (0.5)"), 0.5),
                (t("Vừa (1)", "Normal (1)"), 1),
                (t("Nhanh (2)", "Fast (2)"), 2),
                (t("Siêu nhanh (4)", "Turbo (4)"), 4),
            ],
            lambda: app.speed_px_per_tick,
            lambda s: app.set_speed(float(s)),
            per_row=4,
        )
        self._choice_row(
            t("Kích thước nhân vật", "Character Size"),
            "",
            [
                (t("Nhỏ (80px)", "Small (80px)"), 80),
                (t("Gốc (112px)", "Default (112px)"), 112),
                (t("Vừa (140px)", "Medium (140px)"), 140),
                (t("Lớn (200px)", "Large (200px)"), 200),
                (t("Rất lớn (260px)", "XL (260px)"), 260),
            ],
            lambda: app.target_height,
            lambda h: app.set_size(int(h)),
            per_row=5,
        )

        self._section_title(t("Hiển thị & Đa màn hình", "Display & Multi-Monitor"))
        mon_cnt = win_utils.get_monitor_count()
        self._toggle_row(
            t(f"Đa màn hình — trượt xuyên màn ({mon_cnt} màn)", f"Multi-monitor — slide across screens ({mon_cnt} monitors)"),
            t("Tắt nếu bạn chỉ muốn Femme chạy trên màn hình chính", "Turn off to keep Femme on your primary monitor"),
            lambda: app.multi_monitor,
            lambda v: self._set_var_and_call(app.multi_mon_var, v, app.toggle_multi_monitor),
        )
        self._toggle_row(
            t("Xoay nhân vật theo cạnh màn hình", "Rotate Character to Screen Edge"),
            t("Tự xoay người khi bò lên cạnh trái, phải hoặc trên", "Automatically rotate when crawling along left, right, or top edges"),
            lambda: app.rotate_to_edge,
            lambda v: self._set_var_and_call(app.rotate_var, v, app.toggle_rotate_to_edge),
        )
        self._toggle_row(
            t("Lật hướng khi đổi chiều", "Flip Sprite on Reverse"),
            t("Lật mặt nhân vật theo hướng di chuyển", "Mirror character to face the direction of movement"),
            lambda: app.flip_on_reverse,
            lambda v: self._set_var_and_call(app.flip_var, v, app.toggle_flip),
        )

    def _render_character_tab(self) -> None:
        app = self.app
        t = self._t
        self._section_title(t("Nhân vật", "Character"))
        self._choice_row(
            t("Nhân vật chính", "Main Character"),
            t("Đổi giữa Femme Soule và Darling", "Switch between Femme Soule and Darling"),
            [
                ("Femme Soule", "femme"),
                (t(f"Darling ({len(app.darling_catalog)} clip)", f"Darling ({len(app.darling_catalog)} clips)"), "darling"),
            ],
            lambda: app.character_mode,
            lambda m: app.set_character_mode(str(m)),
            per_row=2,
        )
        self._toggle_row(
            t("Gọi Darling đi cùng Femme!", "Summon Darling Companion"),
            t("Triệu hồi Darling chạy theo sau và cụng ly cùng Femme", "Have Darling follow Femme and clink glasses together"),
            lambda: bool(app.darling_companion and app.darling_companion.alive),
            lambda v: self._set_var_and_call(app.darling_comp_var, v, app.toggle_darling_companion),
        )
        self._action_row(
            t("Ảnh nhân vật tùy chỉnh", "Custom Character Image"),
            t("Chọn ảnh GIF / WebP / PNG bất kỳ trên máy", "Pick any GIF / WebP / PNG sprite from your PC"),
            [(t("Chọn ảnh...", "Browse..."), app.choose_new_image)],
        )

        self._section_title(t("Quân đoàn bản sao (Clones)", "Clone Army"))
        self._action_row(
            t(f"Bản sao hiện tại: {len(app.clones)} con", f"Active Clones: {len(app.clones)}"),
            t("Đẻ thêm bản sao để mở tiệc trên desktop", "Spawn extra clones for a desktop party"),
            [
                ("+1", lambda: (app.spawn_clones(1), self.select_tab("character", False))),
                ("+5", lambda: (app.spawn_clones(5), self.select_tab("character", False))),
                ("+10", lambda: (app.spawn_clones(10), self.select_tab("character", False))),
                (t("Xóa hết", "Clear All"), lambda: (app.clear_clones(), self.select_tab("character", False))),
            ],
        )
        self._toggle_row(
            t("Clone Party (chạm nhau tự cụng ly)", "Clone Party (Auto Cheers on Meet)"),
            t("Các bản sao đi ngang nhau sẽ cụng ly và nhảy lên vui vẻ", "Clones clink glasses and cheer whenever they cross paths"),
            lambda: app.clone_party_enabled,
            lambda v: self._set_var_and_call(app.clone_party_var, v, app.toggle_clone_party),
        )

        self._section_title(t("Độ say (Drunk Meter)", "Drunk Meter"))
        self._toggle_row(
            t(f"Hiệu ứng say rượu (Hiện tại: {app.drunk_level}%)", f"Drunk Effects (Current: {app.drunk_level}%)"),
            t("Femme sẽ rung mạnh như ngồi trên máy hút bụi khi say và nôn khi đạt 100%", "Femme vibrates like sitting on a vacuum when tipsy and pukes at 100%"),
            lambda: app.drunk_enabled,
            lambda v: self._set_var_and_call(app.drunk_var, v, app.toggle_drunk_enabled),
        )
        self._action_row(
            t("Điều chỉnh độ say nhanh", "Quick Drunk Controls"),
            "",
            [
                (t("Mời rượu (+25%)", "Liquor (+25%)"), lambda: (app.serve_drink(alcohol=True), self.select_tab("character", False))),
                (t("Uống nước (-25%)", "Water (-25%)"), lambda: (app.serve_drink(alcohol=False), self.select_tab("character", False))),
                (t("Giải rượu (0%)", "Sober Up (0%)"), lambda: (app.sober_up(), self.select_tab("character", False))),
            ],
        )

        self._section_title(t("Nhắc nghỉ (Pomodoro mini)", "Break Reminder (Mini Pomodoro)"))
        self._toggle_row(
            t("Bật nhắc nghỉ ngơi định kỳ", "Enable Periodic Break Reminders"),
            t("Femme sẽ cụng ly và nhắc bạn nghỉ mắt theo chu kỳ", "Femme cheers and reminds you to rest your eyes on a timer"),
            lambda: app.pomodoro_enabled,
            lambda v: self._set_var_and_call(app.pomo_enabled_var, v, app.toggle_pomodoro),
        )
        self._choice_row(
            t("Chu kỳ nhắc nghỉ", "Reminder Interval"),
            "",
            [
                (t("1p (Test)", "1m (Test)"), 1),
                (t("15p", "15m"), 15),
                (t("25p", "25m"), 25),
                (t("45p", "45m"), 45),
                (t("60p", "60m"), 60),
            ],
            lambda: app.pomodoro_minutes,
            lambda m: app.set_pomodoro_minutes(int(m)),
            per_row=5,
        )
        self._action_row(
            t("Thử nhắc nghỉ", "Test Break Reminder"),
            "",
            [(t("Nhắc nghỉ ngay!", "Remind Now!"), app.trigger_break_reminder)],
        )

    def _render_interact_tab(self) -> None:
        app = self.app
        t = self._t
        self._section_title(t("Phản ứng & Lời thoại", "Reactions & Dialogue"))
        self._toggle_row(
            t(f"Phản ứng khi di chuột vào ({len(app.hover_catalog)} clip)", f"Hover Reactions ({len(app.hover_catalog)} clips)"),
            t("Chuyển sang animation ngẫu nhiên khi trỏ chuột lên Femme", "Play a random animation when hovering over Femme"),
            lambda: app.hover_enabled,
            lambda v: self._set_var_and_call(app.hover_var, v, app.toggle_hover_enabled),
        )
        self._toggle_row(
            t(f"Phản ứng khi click ({len(app.click_catalog)} clip)", f"Click Reactions ({len(app.click_catalog)} clips)"),
            t("Chạy animation và phát giọng nói khi click vào Femme", "Play animation and voice line when clicking Femme"),
            lambda: app.click_enabled,
            lambda v: self._set_var_and_call(app.click_var, v, app.toggle_click_enabled),
        )
        self._toggle_row(
            t("Hiện khung thoại khi tương tác", "Show Speech Bubbles"),
            t("Bong bóng lời thoại kiểu truyện tranh bám theo Femme", "Comic-style dialogue bubble following Femme"),
            lambda: app.quotes_enabled,
            lambda v: self._set_var_and_call(app.quotes_var, v, app.toggle_quotes_enabled),
        )
        self._choice_row(
            t("Ngôn ngữ lời thoại (khớp 1:1 với Voice gốc)", "Dialogue Language (Synced with Voice)"),
            t("Tiếng Anh & Tiếng Nhật hiển thị đúng 100% câu thoại game theo file voice đang phát", "English & Japanese match the original game voice lines 1:1"),
            [
                (t("English (khớp Voice)", "English (Voice Sync)"), "en"),
                (t("日本語 (khớp Voice)", "日本語 (Voice Sync)"), "jp"),
                ("Tiếng Việt", "vi"),
            ],
            lambda: app.quotes_lang,
            lambda c: app.set_quotes_lang(str(c)),
            per_row=3,
        )
        self._toggle_row(
            t("Tự hiện Shot Roulette (2 ly) khi hover/click", "Auto-Trigger Shot Roulette on Hover/Click"),
            t("Thỉnh thoảng rủ bạn chơi trò đoán ly rượu", "Occasionally invites you to a 2-glass mystery shot game"),
            lambda: app.roulette_on_click,
            lambda v: self._set_var_and_call(app.roulette_on_click_var, v, app.toggle_roulette_on_click),
        )
        self._toggle_row(
            t(f"Bao gồm nhóm clip Puke ({len(app.puke_catalog)} clip)", f"Include Puke Clips ({len(app.puke_catalog)} clips)"),
            t("Cho phép random ra các clip nôn trong lúc chơi bình thường", "Allow puke clips in normal hover/click/idle rotations"),
            lambda: app.include_puke,
            lambda v: self._set_var_and_call(app.puke_var, v, app.toggle_include_puke),
        )
        self._toggle_row(
            t("Dừng ở frame cuối thay vì lặp lại clip", "Hold Last Frame Instead of Looping"),
            t("Phát 1 lần rồi giữ frame cuối phần thời gian còn lại (hover, click, idle, DVD, lắc)", "Play each clip once and hold the final frame for the remaining time"),
            lambda: app.hold_last_frame,
            lambda v: self._set_var_and_call(app.hold_last_frame_var, v, app.toggle_hold_last_frame),
        )

        self._section_title(t("Hành vi tự động & Vật lý", "Behaviors & Physics"))
        self._toggle_row(
            t("Tự dừng làm trò ngẫu nhiên (Idle)", "Random Idle Animations"),
            "",
            lambda: app.idle_enabled,
            lambda v: self._set_var_and_call(app.idle_var, v, app.toggle_idle_enabled),
        )
        self._choice_row(
            t("Tần suất tự làm trò", "Idle Frequency"),
            "",
            [
                (t("Hay nghịch (4–9s)", "Often (4–9s)"), "often"),
                (t("Vừa (8–18s)", "Medium (8–18s)"), "medium"),
                (t("Ít thôi (20–40s)", "Rare (20–40s)"), "rare"),
            ],
            lambda: app.idle_freq,
            lambda k: app.set_idle_range(str(k), {"often": (4.0, 9.0), "medium": (8.0, 18.0), "rare": (20.0, 40.0)}[str(k)]),
            per_row=3,
        )
        self._toggle_row(
            t("Ném có quán tính & lắc chóng mặt", "Throw Physics & Shake-to-Dizzy"),
            t("Giữ chuột quăng Femme hoặc lắc mạnh cho chóng mặt rồi nôn", "Drag and flick to throw Femme, or shake until dizzy"),
            lambda: app.physics_throw_enabled,
            lambda v: self._set_var_and_call(app.throw_var, v, app.toggle_throw_physics),
        )
        self._toggle_row(
            t("Ném đậu lên nóc cửa sổ đang mở", "Throw-to-Perch on Open Windows"),
            t("Khi ném Femme rơi trúng mép trên cửa sổ, cô ấy sẽ tự đáp lên đó", "Femme lands cleanly on window titlebars when thrown onto them"),
            lambda: app.throw_perch_enabled,
            lambda v: self._set_var_and_call(app.throw_perch_var, v, app.toggle_throw_perch),
        )
        self._toggle_row(
            t("Vỗ đầu (Headpat) thả tim", "Headpat Hearts"),
            t("Rê chuột qua lại trên đầu Femme để thả tim bay và cười khúc khích", "Rub your cursor over Femme's head to spawn hearts and giggles"),
            lambda: app.headpat_enabled,
            lambda v: self._set_var_and_call(app.headpat_var, v, app.toggle_headpat),
        )
        self._toggle_row(
            t("Chế độ ngủ gật khi AFK (3 phút)", "AFK Sleepy Mode (3 min)"),
            t("Tự nhắm mắt & hiện Zzz khi bạn không đụng chuột/phím", "Closes her eyes and shows Zzz when you are away"),
            lambda: app.sleepy_enabled,
            lambda v: self._set_var_and_call(app.sleepy_var, v, app.toggle_sleepy_mode),
        )
        self._action_row(
            t("Thử chế độ ngủ gật", "Test Sleepy Mode"),
            "",
            [
                (t("Ngủ gật ngay", "Sleep Now"), app.enter_sleep_mode),
                (t("Đánh thức", "Wake Up"), app.wake_up_from_sleep),
            ],
        )
        self._toggle_row(
            t("Phản ứng theo app đang mở (Code/Nhạc/Chat/Game)", "App-Aware Reactions (Code/Music/Chat/Game)"),
            t("Femme bình luận khi bạn chuyển sang VS Code, Spotify, Discord...", "Femme comments as you switch between coding, music, video, chat, or games"),
            lambda: app.context_aware_enabled,
            lambda v: self._set_var_and_call(app.context_var, v, app.toggle_context_aware),
        )
        self._toggle_row(
            t("Đổi clip theo cường độ nhạc đang phát", "Dance to Playing Music"),
            t("Tự nhảy theo âm lượng nhạc đang phát trên máy", "Automatically switches dance clips based on your music volume"),
            lambda: app.audio_bounce_enabled,
            lambda v: self._set_var_and_call(app.audio_bounce_var, v, app.toggle_audio_bounce),
        )
        self._toggle_row(
            t("Combo gõ phím cổ vũ (Typing Cheer)", "Typing Cheer Combo"),
            t("Nhảy nhịp nhẹ theo tốc độ gõ và cụng ly + tung pháo giấy khi đạt mốc combo (50, 100, 200...)", "Bounces to your typing cadence and celebrates with confetti & cheers at milestones"),
            lambda: app.typing_cheer_enabled,
            lambda v: self._set_var_and_call(app.typing_cheer_var, v, app.toggle_typing_cheer),
        )
        self._toggle_row(
            t("Thỉnh thoảng rình bắt trỏ chuột", "Occasional Cursor Ambush"),
            t("Femme bất ngờ chạy tới bắt và kéo trộm con trỏ chuột của bạn", "Femme dashes over to grab and playfully haul your cursor away"),
            lambda: app.ambush_enabled,
            lambda v: self._set_var_and_call(app.ambush_var, v, app.toggle_ambush_enabled),
        )
        self._toggle_row(
            t("Chào theo giờ & nhắc ngủ đêm khuya", "Time-of-Day Greetings & Late-Night Reminder"),
            "",
            lambda: app.time_of_day_enabled,
            lambda v: self._set_var_and_call(app.tod_var, v, app.toggle_tod_enabled),
        )

        self._section_title(t("Hiệu ứng hình ảnh", "Visual Effects"))
        self._toggle_row(
            t("Pháo giấy & Cheers khi đập góc DVD", "Confetti & Cheers on DVD Corner Hit"),
            "",
            lambda: app.corner_confetti,
            lambda v: self._set_var_and_call(app.confetti_var, v, app.toggle_corner_confetti),
        )
        self._toggle_row(
            t("Đổ bóng mềm dưới chân", "Soft Ground Shadow"),
            "",
            lambda: app.shadow_enabled,
            lambda v: self._set_var_and_call(app.shadow_var, v, app.toggle_shadow_enabled),
        )
        self._toggle_row(
            t("Vệt sáng khi quăng & sao xoay khi lắc", "Throw Sparkle Trail & Dizzy Stars"),
            "",
            lambda: app.throw_trail_enabled,
            lambda v: self._set_var_and_call(app.trail_var, v, app.toggle_throw_trail),
        )

    def _render_audio_tab(self) -> None:
        app = self.app
        t = self._t
        self._section_title(t("Chế độ phát âm thanh", "Audio Playback Mode"))
        self._choice_row(
            t("Chế độ âm thanh nhanh", "Quick Audio Mode"),
            t(
                "Chọn bình thường, tự dừng khi YouTube/nhạc/game khác đang phát, hoặc tắt tiếng hoàn toàn",
                "Choose normal playback, auto-pause when another app plays audio, or mute all",
            ),
            [
                (t("🔊 Bình thường", "🔊 Normal"), "normal"),
                (t("⏸ Dừng khi app khác phát", "⏸ Pause on Other App"), "pause_on_other_app"),
                (t("🔇 Tắt tiếng (Mute)", "🔇 Mute All"), "mute"),
            ],
            lambda: app.audio_mode,
            lambda v: app.set_audio_mode(str(v)),
            per_row=3,
        )
        self._section_title(t("Âm thanh & Giọng nói", "Audio & Voice"))
        self._toggle_row(
            t("Hiệu ứng âm thanh & Voice gốc của Femme Soule", "Sound Effects & Femme Soule Voice"),
            t("Phát giọng nói và SFX gốc từ game khi click, ném, uống, nôn...", "Play original voice lines and SFX on click, throw, drink, puke..."),
            lambda: app.sfx_enabled,
            lambda v: self._set_var_and_call(app.sfx_var, v, app.toggle_sfx),
        )
        self._toggle_row(
            t("Phát nhạc nền (BGM loop)", "Background Music (BGM Loop)"),
            t(
                f"Đang chọn: {os.path.basename(app.music_path) if app.music_path else 'Mặc định (bgm010.mp3)'}",
                f"Selected: {os.path.basename(app.music_path) if app.music_path else 'Default (bgm010.mp3)'}",
            ),
            lambda: app.music_enabled,
            lambda v: self._set_var_and_call(app.music_var, v, app.toggle_music),
        )
        self._action_row(
            t("Chọn file nhạc nền bên ngoài", "Choose External BGM File"),
            t("Hỗ trợ .mp3, .wav, .wma", "Supports .mp3, .wav, .wma"),
            [(t("Duyệt file...", "Browse..."), lambda: (app.choose_music_file(), self.select_tab("audio", False)))],
        )

        self._section_title(t("Âm lượng độc lập (0% – 100%)", "Independent Volume (0% – 100%)"))
        self._slider_row(
            t("Âm lượng Voice (Giọng nói)", "Voice Volume"),
            t("Chỉnh riêng giọng nói của Femme Soule", "Adjust Femme Soule's voice volume"),
            lambda: app.voice_volume,
            lambda v: app.set_voice_volume(v),
        )
        self._slider_row(
            t("Âm lượng SFX (Hiệu ứng)", "SFX Volume"),
            t("Chỉnh riêng tiếng va chạm, ly rượu, chuông, nút bấm...", "Adjust bonks, glasses, bell, and UI button sounds"),
            lambda: app.sfx_volume,
            lambda v: app.set_sfx_volume(v),
        )
        self._slider_row(
            t("Âm lượng BGM (Nhạc nền)", "BGM Volume"),
            t("Áp dụng trực tiếp khi nhạc nền đang phát", "Applies live while background music is playing"),
            lambda: app.bgm_volume,
            lambda v: app.set_bgm_volume(v),
        )

        self._render_audio_packs_section()

        # Built-in extracted BGM Jukebox!
        bgms = app.list_bgm_tracks()
        if bgms:
            self._section_title(t(f"Jukebox nhạc nền gốc ({len(bgms)} bài)", f"Built-in BGM Jukebox ({len(bgms)} tracks)"))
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
                text=(t("♪ Đang phát: ", "♪ Playing: ") if app.music_enabled else t("Đã chọn: ", "Selected: ")) + cur_name,
                font=("Segoe UI", 9, "bold"),
                bg=BG_ROW,
                fg=TEXT_GOLD if app.music_enabled else TEXT_SUB,
            ).pack(side="left", padx=(2, 8))

            def _juke(fn: Callable[[], None]) -> None:
                self._play_ui_click()
                fn()
                self.select_tab("audio", play_sound=False)

            play_lbl = t("⏸ Dừng", "⏸ Stop") if app.music_enabled else t("▶ Phát", "▶ Play")
            for lbl, fn, is_play in [
                (t("🔀 Ngẫu nhiên", "🔀 Shuffle"), app.shuffle_bgm, False),
                (t("⏭ Tiếp", "⏭ Next"), app.next_bgm, False),
                (play_lbl, lambda: self._set_var_and_call(app.music_var, not app.music_enabled, app.toggle_music), True),
                (t("⏮ Trước", "⏮ Prev"), app.prev_bgm, False),
            ]:
                tk.Button(
                    ctrl,
                    text=lbl,
                    font=("Segoe UI", 8, "bold"),
                    bg=ACCENT if is_play else BG_BTN,
                    fg="#FFFFFF" if is_play else TEXT_MAIN,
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

    def _render_audio_packs_section(self) -> None:
        app = self.app
        t = self._t
        statuses = updater.get_all_pack_statuses(app.audio_dir)
        installed_cnt = sum(1 for s in statuses.values() if s.installed)
        total_cnt = len(updater.AUDIO_PACKS)
        any_busy = any(app.pack_state[p.pack_id].get("busy") for p in updater.AUDIO_PACKS)

        self._section_title(
            t(
                f"Gói tài nguyên âm thanh ({installed_cnt}/{total_cnt} đã cài)",
                f"Audio Resource Packs ({installed_cnt}/{total_cnt} installed)",
            )
        )

        # Summary / Install All bar
        hdr_bar = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground=BORDER_GOTHIC,
        )
        hdr_bar.pack(fill="x", padx=14, pady=(2, 4))

        tk.Label(
            hdr_bar,
            text=t(
                "Tải trực tiếp từ GitHub Releases và tự động giải nén vào thư mục audio/ (dùng được cho cả .exe và source).",
                "Downloads from GitHub Releases and extracts into audio/ automatically (works for both .exe and source).",
            ),
            font=("Segoe UI", 8),
            bg=BG_ROW,
            fg=TEXT_SUB,
            justify="left",
            anchor="w",
            wraplength=360,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        if installed_cnt < total_cnt:
            all_btn = tk.Button(
                hdr_bar,
                text=t("⬇ Tải tất cả", "⬇ Install All"),
                font=("Segoe UI", 8, "bold"),
                bg=OFF_BG if (any_busy or app._pack_queue_busy) else ACCENT,
                fg=OFF_FG if (any_busy or app._pack_queue_busy) else "#FFFFFF",
                activebackground=ACCENT_HOVER,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                state="disabled" if (any_busy or app._pack_queue_busy) else "normal",
                command=lambda: (self._play_ui_click(important=True), app.install_all_missing_packs_async()),
            )
            all_btn.pack(side="right", padx=(4, 0))

        def _confirm_remove(pid: str, title: str) -> None:
            self._play_ui_click()
            ok = messagebox.askyesno(
                t("Gỡ gói âm thanh", "Remove Audio Pack"),
                t(
                    f"Bạn có chắc muốn xóa toàn bộ file của «{title}» để giải phóng dung lượng?",
                    f"Remove all files from «{title}» to free disk space?",
                ),
                parent=self.win,
            )
            if ok:
                app.remove_audio_pack(pid)

        for spec in updater.AUDIO_PACKS:
            pid = spec.pack_id
            loc = statuses[pid]
            st = app.pack_state[pid]
            remote = app.pack_assets.get(pid)
            busy = bool(st.get("busy"))
            err = st.get("error")

            title = t(spec.title_vi, spec.title_en)
            desc = t(spec.desc_vi, spec.desc_en)
            size_str = updater.format_size(remote.size) if (remote and remote.size > 0) else f"~{spec.approx_mb:.1f} MB"

            card = tk.Frame(
                self.inner,
                bg=BG_ROW,
                padx=12,
                pady=8,
                highlightthickness=1,
                highlightbackground=BORDER_BRIGHT if (busy or loc.installed) else "#2C233B",
            )
            card.pack(fill="x", padx=14, pady=3)

            top = tk.Frame(card, bg=BG_ROW)
            top.pack(fill="x")

            btn_box = tk.Frame(top, bg=BG_ROW)
            btn_box.pack(side="right", padx=(10, 0))

            if busy:
                tk.Button(
                    btn_box,
                    text=t("✕ Hủy", "✕ Cancel"),
                    font=("Segoe UI", 8, "bold"),
                    bg=BG_BTN,
                    fg=TEXT_MAIN,
                    activebackground="#7A223B",
                    activeforeground="#FFFFFF",
                    relief="flat",
                    bd=0,
                    padx=10,
                    pady=4,
                    cursor="hand2",
                    command=lambda p=pid: (self._play_ui_click(), app.cancel_pack_download(p)),
                ).pack(side="right")
            else:
                if loc.installed:
                    tk.Button(
                        btn_box,
                        text=t("Gỡ", "Remove"),
                        font=("Segoe UI", 8),
                        bg=OFF_BG,
                        fg=TEXT_SUB,
                        activebackground="#6E2238",
                        activeforeground="#FFFFFF",
                        relief="flat",
                        bd=0,
                        padx=8,
                        pady=4,
                        cursor="hand2",
                        command=lambda p=pid, nm=title: _confirm_remove(p, nm),
                    ).pack(side="right", padx=(4, 0))
                    tk.Button(
                        btn_box,
                        text=t("↻ Cài lại", "↻ Reinstall"),
                        font=("Segoe UI", 8, "bold"),
                        bg=BG_BTN,
                        fg=TEXT_MAIN,
                        activebackground=ACCENT,
                        activeforeground="#FFFFFF",
                        relief="flat",
                        bd=0,
                        padx=10,
                        pady=4,
                        cursor="hand2",
                        command=lambda p=pid: (self._play_ui_click(), app.install_audio_pack_async(p)),
                    ).pack(side="right")
                else:
                    tk.Button(
                        btn_box,
                        text=t(f"⬇ Tải & Cài ({size_str})", f"⬇ Install ({size_str})"),
                        font=("Segoe UI", 8, "bold"),
                        bg=ACCENT,
                        fg="#FFFFFF",
                        activebackground=ACCENT_HOVER,
                        activeforeground="#FFFFFF",
                        relief="flat",
                        bd=0,
                        padx=10,
                        pady=4,
                        cursor="hand2",
                        command=lambda p=pid: (self._play_ui_click(important=True), app.install_audio_pack_async(p)),
                    ).pack(side="right")

            info_col = tk.Frame(top, bg=BG_ROW)
            info_col.pack(side="left", fill="x", expand=True)

            title_row = tk.Frame(info_col, bg=BG_ROW)
            title_row.pack(fill="x")
            tk.Label(
                title_row,
                text=title,
                font=("Segoe UI", 9, "bold"),
                bg=BG_ROW,
                fg=TEXT_MAIN,
                anchor="w",
            ).pack(side="left")

            if loc.installed:
                badge_txt = t(
                    f"✓ Đã cài ({loc.file_count} file • {updater.format_size(loc.total_bytes)})",
                    f"✓ Installed ({loc.file_count} files • {updater.format_size(loc.total_bytes)})",
                )
                badge_fg = TEXT_GOLD
            else:
                badge_txt = t("Chưa cài", "Not installed")
                badge_fg = OFF_FG
            tk.Label(
                title_row,
                text="  •  " + badge_txt,
                font=("Segoe UI", 8, "bold" if loc.installed else "normal"),
                bg=BG_ROW,
                fg=badge_fg,
            ).pack(side="left")

            tk.Label(
                info_col,
                text=desc,
                font=("Segoe UI", 8),
                bg=BG_ROW,
                fg=TEXT_SUB,
                justify="left",
                anchor="w",
                wraplength=390,
            ).pack(anchor="w", fill="x", pady=(2, 0))

            if busy:
                prog_wrap = tk.Frame(card, bg=BG_ROW)
                prog_wrap.pack(fill="x", pady=(6, 0))
                track = tk.Frame(prog_wrap, bg=OFF_BG, height=8)
                track.pack(fill="x")
                track.pack_propagate(False)
                bar = tk.Frame(track, bg=ACCENT)
                bar.place(relx=0.0, rely=0.0, relheight=1.0, relwidth=0.02)
                prog_lbl = tk.Label(
                    prog_wrap,
                    text=t("Đang chuẩn bị...", "Preparing..."),
                    font=("Segoe UI", 8),
                    bg=BG_ROW,
                    fg=TEXT_GOLD,
                    anchor="w",
                )
                prog_lbl.pack(anchor="w", pady=(3, 0))
                self._pack_ui_refs[pid] = {"prog_lbl": prog_lbl, "prog_bar": bar}
            elif err:
                tk.Label(
                    card,
                    text=t(f"Lỗi tải gói: {err}", f"Download error: {err}"),
                    font=("Segoe UI", 8),
                    bg=BG_ROW,
                    fg="#FF8A80",
                    justify="left",
                    anchor="w",
                    wraplength=500,
                ).pack(anchor="w", fill="x", pady=(4, 0))

        self._refresh_progress_widgets()

    def _render_achievements_tab(self) -> None:
        app = self.app
        t = self._t
        stats = app.stats
        unlocked = set(app.unlocked_achievements)
        total_ach = len(stats_ui.ACHIEVEMENTS)
        done_ach = sum(1 for a in stats_ui.ACHIEVEMENTS if a[0] in unlocked)

        self._section_title(t(f"Thống kê trọn đời  ({done_ach}/{total_ach} huy hiệu)", f"Lifetime Stats  ({done_ach}/{total_ach} badges)"))
        grid = tk.Frame(self.inner, bg=BG_PANEL)
        grid.pack(fill="x", padx=14, pady=(2, 6))
        stat_cards = [
            (t("Quăng bay", "Throws"), stats.get("throws", 0)),
            (t("Lắc nôn", "Shakes"), stats.get("shakes", 0)),
            (t("Thắng Roulette", "Roulette Wins"), stats.get("roulette_wins", 0)),
            (t("Kỷ lục chuỗi", "Best Streak"), app.roulette_best),
            (t("Đập góc DVD", "DVD Corners"), stats.get("dvd_corners", 0)),
            ("Pomodoro", stats.get("pomo_done", 0)),
            (t("Mời rượu", "Drinks Served"), stats.get("drinks_served", 0)),
            (t("Chọc / Click", "Clicks"), stats.get("clicks", 0)),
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

        self._section_title(t("Danh sách thành tựu", "Achievements"))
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

            badge_txt = t("✦ ĐÃ MỞ", "✦ UNLOCKED") if is_done else f"{cur}/{target}"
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
        t = self._t
        self._section_title(t("Ngôn ngữ giao diện", "Interface Language"))
        self._choice_row(
            t("Ngôn ngữ bảng Cài đặt & Menu nhanh", "Settings & Quick Menu Language"),
            t("Chuyển đổi trực tiếp giữa Tiếng Việt và Tiếng Anh", "Switch live between Vietnamese and English"),
            [("Tiếng Việt", "vi"), ("English", "en")],
            lambda: getattr(app, "ui_lang", "vi"),
            lambda lang: self._set_ui_lang(str(lang)),
            per_row=2,
        )

        self._section_title(t("Hệ thống & Tiện ích", "System & Utilities"))
        self._toggle_row(
            t("Xuyên chuột (Click-through)", "Click-Through (Ghost Mode)"),
            t("Click chuột xuyên qua Femme (tắt bằng Ctrl+Alt+R hoặc icon Tray)", "Clicks pass right through Femme (toggle with Ctrl+Alt+R or Tray icon)"),
            lambda: app.click_through,
            lambda v: self._set_var_and_call(
                app.click_through_var, v, lambda: app.toggle_click_through(notify_tray=True)
            ),
        )
        self._toggle_row(
            t("Tự ẩn khi xem full màn hình / chơi game", "Auto-Hide for Fullscreen Apps & Games"),
            t("Tự động ẩn Femme khi có ứng dụng fullscreen", "Automatically hides Femme during fullscreen videos or games"),
            lambda: app.auto_hide_fullscreen,
            lambda v: self._set_var_and_call(app.autohide_var, v, app.toggle_auto_hide_fullscreen),
        )
        self._toggle_row(
            t("Phím tắt toàn cục", "Global Hotkeys"),
            t(
                "Ctrl+Alt+R (xuyên chuột) • Ctrl+Alt+H (ẩn/hiện) • Ctrl+Alt+P (dừng) • Ctrl+Alt+D (thả ly)",
                "Ctrl+Alt+R (click-through) • Ctrl+Alt+H (hide/show) • Ctrl+Alt+P (pause) • Ctrl+Alt+D (drop shot)",
            ),
            lambda: app.global_hotkeys_enabled,
            lambda v: self._set_var_and_call(app.hotkeys_var, v, app.toggle_global_hotkeys),
        )
        self._toggle_row(
            t("Tự khởi động cùng Windows", "Start with Windows"),
            t("Tự mở Femme Soule mỗi khi đăng nhập Windows", "Launch Femme Soule automatically when signing into Windows"),
            lambda: win_utils.is_autostart_enabled(),
            lambda v: self._set_var_and_call(app.autostart_var, v, app.toggle_autostart),
        )
        self._toggle_row(
            t("Tự xóa nền ảnh (lọc màu theo góc ảnh)", "Auto-Remove Sprite Background"),
            t("Chỉ bật khi bạn tự chọn ảnh PNG/GIF chưa tách nền", "Enable only for custom PNG/GIF sprites with solid backgrounds"),
            lambda: app.remove_bg,
            lambda v: self._set_var_and_call(app.remove_bg_var, v, app.toggle_remove_bg),
        )

        self._section_title(t("Cập nhật phần mềm", "Software Updates"))
        self._toggle_row(
            t("Tự động kiểm tra cập nhật khi mở app", "Auto-Check for Updates on Startup"),
            t("Kiểm tra bản phát hành mới trên GitHub Releases khi khởi động", "Check GitHub Releases automatically when Femme Soule starts"),
            lambda: app.auto_check_updates,
            lambda v: self._set_var_and_call(app.auto_check_updates_var, v, app.toggle_auto_check_updates),
        )
        self._render_update_card()

        self._section_title(t("Dữ liệu & Khôi phục", "Data & Reset"))
        self._action_row(
            t("Khôi phục cài đặt mặc định", "Reset to Default Settings"),
            t("Đặt lại toàn bộ tùy chọn về cấu hình ban đầu", "Restore all options back to their initial defaults"),
            [(t("Khôi phục mặc định", "Reset Defaults"), self._reset_defaults)],
        )

    def _render_update_card(self) -> None:
        app = self.app
        t = self._t
        ust = app.update_state
        info = ust.get("info")
        has_upd = isinstance(info, updater.UpdateInfo) and info.has_update
        checking = bool(ust.get("checking"))
        downloading = bool(ust.get("downloading"))
        err = ust.get("error")

        card = tk.Frame(
            self.inner,
            bg=BG_ROW,
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=BORDER_BRIGHT if has_upd else "#2C233B",
        )
        card.pack(fill="x", padx=14, pady=3)

        mode_str = (
            t("Bản .exe (tự tải & cập nhật)", ".exe build (auto-update supported)")
            if updater.is_frozen_exe()
            else (
                t("Bản source Git (tự git pull)", "Git source (auto git pull)")
                if updater.can_git_update(app.user_dir)
                else t("Bản source", "Source build")
            )
        )

        top = tk.Frame(card, bg=BG_ROW)
        top.pack(fill="x")
        tk.Label(
            top,
            text=t(f"Phiên bản hiện tại: v{updater.APP_VERSION}", f"Current Version: v{updater.APP_VERSION}"),
            font=("Segoe UI", 9, "bold"),
            bg=BG_ROW,
            fg=TEXT_MAIN,
        ).pack(side="left")
        tk.Label(
            top,
            text=f"  •  {mode_str}",
            font=("Segoe UI", 8),
            bg=BG_ROW,
            fg=TEXT_SUB,
        ).pack(side="left")

        if checking:
            status_txt = t("Đang kiểm tra bản cập nhật trên GitHub...", "Checking GitHub Releases for updates...")
            status_fg = TEXT_GOLD
        elif has_upd:
            rel_title = info.release_name or info.latest_version
            status_txt = t(
                f"✦ Có bản cập nhật mới: {info.latest_version} — {rel_title}",
                f"✦ New update available: {info.latest_version} — {rel_title}",
            )
            status_fg = TEXT_GOLD
        elif ust.get("checked_once") and not err:
            status_txt = t(
                f"✓ Bạn đang dùng phiên bản mới nhất (v{updater.APP_VERSION}).",
                f"✓ You are up to date (v{updater.APP_VERSION}).",
            )
            status_fg = "#A5D6A7"
        else:
            status_txt = t(
                "Bấm «Kiểm tra cập nhật» để xem có phiên bản mới trên GitHub Releases không.",
                "Click «Check for Updates» to check GitHub Releases.",
            )
            status_fg = TEXT_SUB

        tk.Label(
            card,
            text=status_txt,
            font=("Segoe UI", 8, "bold" if has_upd else "normal"),
            bg=BG_ROW,
            fg=status_fg,
            justify="left",
            anchor="w",
            wraplength=500,
        ).pack(anchor="w", fill="x", pady=(4, 0))

        if has_upd and info.release_notes:
            notes_preview = "\n".join(info.release_notes.splitlines()[:4]).strip()
            if len(notes_preview) > 260:
                notes_preview = notes_preview[:257] + "..."
            tk.Label(
                card,
                text=notes_preview,
                font=("Segoe UI", 8),
                bg=BG_ROW_ALT,
                fg=TEXT_SUB,
                justify="left",
                anchor="w",
                padx=8,
                pady=6,
                wraplength=490,
            ).pack(fill="x", pady=(6, 0))

        if downloading:
            prog_wrap = tk.Frame(card, bg=BG_ROW)
            prog_wrap.pack(fill="x", pady=(8, 0))
            track = tk.Frame(prog_wrap, bg=OFF_BG, height=8)
            track.pack(fill="x")
            track.pack_propagate(False)
            bar = tk.Frame(track, bg=ACCENT)
            bar.place(relx=0.0, rely=0.0, relheight=1.0, relwidth=0.05)
            prog_lbl = tk.Label(
                prog_wrap,
                text=t("Đang chuẩn bị cập nhật...", "Preparing update..."),
                font=("Segoe UI", 8),
                bg=BG_ROW,
                fg=TEXT_GOLD,
                anchor="w",
            )
            prog_lbl.pack(anchor="w", pady=(3, 0))
            self._update_ui_refs = {"prog_lbl": prog_lbl, "prog_bar": bar}

        if err:
            tk.Label(
                card,
                text=t(f"Lỗi: {err}", f"Error: {err}"),
                font=("Segoe UI", 8),
                bg=BG_ROW,
                fg="#FF8A80",
                justify="left",
                anchor="w",
                wraplength=500,
            ).pack(anchor="w", fill="x", pady=(4, 0))

        btn_row = tk.Frame(card, bg=BG_ROW)
        btn_row.pack(fill="x", pady=(8, 0))

        if downloading:
            tk.Button(
                btn_row,
                text=t("✕ Hủy cập nhật", "✕ Cancel Update"),
                font=("Segoe UI", 8, "bold"),
                bg=BG_BTN,
                fg=TEXT_MAIN,
                activebackground="#7A223B",
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                command=lambda: (self._play_ui_click(), app.cancel_app_update()),
            ).pack(side="left")
        else:
            tk.Button(
                btn_row,
                text=t("🔄 Kiểm tra cập nhật", "🔄 Check for Updates"),
                font=("Segoe UI", 8, "bold"),
                bg=OFF_BG if checking else BG_BTN,
                fg=OFF_FG if checking else TEXT_MAIN,
                activebackground=ACCENT,
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                state="disabled" if checking else "normal",
                command=lambda: (self._play_ui_click(), app.check_updates_async(silent=False)),
            ).pack(side="left", padx=(0, 6))

            if has_upd:
                can_auto = (updater.is_frozen_exe() and bool(info.exe_download_url)) or updater.can_git_update(app.user_dir)
                upd_lbl = (
                    t("⬆ Cập nhật & Khởi động lại", "⬆ Update & Restart")
                    if can_auto
                    else t("🌐 Mở trang tải bản mới", "🌐 Open Download Page")
                )
                tk.Button(
                    btn_row,
                    text=upd_lbl,
                    font=("Segoe UI", 8, "bold"),
                    bg=ACCENT,
                    fg="#FFFFFF",
                    activebackground=ACCENT_HOVER,
                    activeforeground="#FFFFFF",
                    relief="flat",
                    bd=0,
                    padx=12,
                    pady=4,
                    cursor="hand2",
                    command=lambda: (self._play_ui_click(important=True), app.start_app_update_async()),
                ).pack(side="left", padx=(0, 6))

            rel_url = info.html_url if isinstance(info, updater.UpdateInfo) else updater.RELEASES_PAGE_URL
            tk.Button(
                btn_row,
                text=t("🌐 GitHub Releases", "🌐 GitHub Releases"),
                font=("Segoe UI", 8),
                bg=BG_BTN,
                fg=TEXT_SUB,
                activebackground=BG_BTN_HOVER,
                activeforeground=TEXT_MAIN,
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                command=lambda u=rel_url: (self._play_ui_click(), updater.open_releases_page(u)),
            ).pack(side="right")

        self._refresh_progress_widgets()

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
