"""Mini lifetime stats & achievements tracker + compact dark popup UI."""

from __future__ import annotations

import tkinter as tk
from typing import Dict, List, Tuple

DEFAULT_STATS: Dict[str, int] = {
    "clicks": 0,
    "throws": 0,
    "shakes": 0,
    "dvd_corners": 0,
    "pomo_done": 0,
    "roulette_wins": 0,
    "drinks_served": 0,
}

# (id, icon, title_vi, desc_vi, stat_key, target)
ACHIEVEMENTS: List[Tuple[str, str, str, str, str, int]] = [
    ("first_toss", "🚀", "Cú Ném Đầu Tiên", "Quăng Femme Soule lần đầu", "throws", 1),
    ("orbital_yeet", "☄️", "Phóng Lên Quỹ Đạo", "Quăng pet 25 lần", "throws", 25),
    ("shake_bake", "🌀", "Lắc Tới Bến", "Lắc chóng mặt cho nôn lần đầu", "shakes", 1),
    ("spin_cycle", "🤮", "Máy Giặt Địa Ngục", "Lắc cho nôn 10 lần", "shakes", 10),
    ("corner_snipe", "✨", "Đập Góc Hoàn Hảo", "Đập góc màn hình ở chế độ DVD", "dvd_corners", 1),
    ("shot_survivor", "🥃", "Sống Sót Qua Ly Rượu", "Thắng Shot Roulette 3 lần", "roulette_wins", 3),
    ("goddess_reflux", "👑", "Nữ Thần Trào Ngược", "Thắng Shot Roulette 10 lần", "roulette_wins", 10),
    ("focused_mortal", "⏱️", "Phàm Nhân Chăm Chỉ", "Hoàn thành 1 phiên Pomodoro", "pomo_done", 1),
    ("lightweight", "🍻", "Tửu Lượng Khởi Động", "Mời rượu hoặc tăng say 5 lần", "drinks_served", 5),
    ("bottoms_up", "🔥", "Cạn Ly Địa Ngục", "Mời rượu hoặc tăng say 25 lần", "drinks_served", 25),
    ("poke_master", "👆", "Thích Chọc Ghẹo", "Click chọc Femme Soule 50 lần", "clicks", 50),
]


def normalize_stats(raw: object) -> Dict[str, int]:
    out = dict(DEFAULT_STATS)
    if isinstance(raw, dict):
        for k in out:
            v = raw.get(k, 0)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = max(0, int(v))
    return out


def check_new_unlocks(
    stats: Dict[str, int], unlocked: List[str]
) -> List[Tuple[str, str, str]]:
    """Return newly unlocked [(id, icon, title_vi)] and append their IDs to unlocked."""
    have = set(unlocked)
    newly: List[Tuple[str, str, str]] = []
    for aid, icon, title, _desc, key, target in ACHIEVEMENTS:
        if aid not in have and stats.get(key, 0) >= target:
            unlocked.append(aid)
            have.add(aid)
            newly.append((aid, icon, title))
    return newly


class StatsWindow:
    """Compact dark-themed Stats & Achievements popup."""

    def __init__(self, app) -> None:
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Femme Soule — Thành tựu & Thống kê")
        self.win.configure(bg="#18141e")
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.closed = False

        stats = app.stats
        unlocked = set(app.unlocked_achievements)
        total_ach = len(ACHIEVEMENTS)
        done_ach = sum(1 for a in ACHIEVEMENTS if a[0] in unlocked)

        # Header
        hdr = tk.Frame(self.win, bg="#241b2f", padx=16, pady=12)
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text="🏆  Thành tựu & Thống kê",
            font=("Segoe UI", 12, "bold"),
            fg="#ff7eb6",
            bg="#241b2f",
        ).pack(anchor="w")
        tk.Label(
            hdr,
            text=f"Đã mở khóa {done_ach}/{total_ach} huy hiệu  •  Kỷ lục Shot Roulette: {app.roulette_best} chuỗi",
            font=("Segoe UI", 9),
            fg="#cfc4dc",
            bg="#241b2f",
        ).pack(anchor="w", pady=(2, 0))

        # Stats summary grid
        grid = tk.Frame(self.win, bg="#18141e", padx=14, pady=10)
        grid.pack(fill="x")
        stat_cards = [
            ("Quăng bay", stats.get("throws", 0)),
            ("Lắc nôn", stats.get("shakes", 0)),
            ("Thắng Roulette", stats.get("roulette_wins", 0)),
            ("Đập góc DVD", stats.get("dvd_corners", 0)),
            ("Pomodoro", stats.get("pomo_done", 0)),
            ("Chọc / Click", stats.get("clicks", 0)),
        ]
        for idx, (lbl, val) in enumerate(stat_cards):
            r, c = divmod(idx, 3)
            card = tk.Frame(grid, bg="#221c2b", padx=10, pady=6, highlightthickness=1, highlightbackground="#362c45")
            card.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
            grid.columnconfigure(c, weight=1)
            tk.Label(card, text=str(val), font=("Segoe UI", 13, "bold"), fg="#ffe082", bg="#221c2b").pack()
            tk.Label(card, text=lbl, font=("Segoe UI", 8), fg="#b9adc9", bg="#221c2b").pack()

        # Achievements list
        list_wrap = tk.Frame(self.win, bg="#18141e", padx=14, pady=(0, 10))
        list_wrap.pack(fill="both", expand=True)

        for aid, icon, title, desc, key, target in ACHIEVEMENTS:
            is_done = aid in unlocked
            cur = min(target, stats.get(key, 0))
            bg = "#251e30" if is_done else "#1c1824"
            fg_title = "#f5ecff" if is_done else "#7e748d"
            fg_desc = "#b8abc9" if is_done else "#625a6e"
            row = tk.Frame(list_wrap, bg=bg, padx=10, pady=5)
            row.pack(fill="x", pady=2)

            tk.Label(
                row,
                text=icon if is_done else "🔒",
                font=("Segoe UI Emoji", 12),
                bg=bg,
                fg=fg_title,
                width=2,
            ).pack(side="left")

            mid = tk.Frame(row, bg=bg)
            mid.pack(side="left", fill="x", expand=True, padx=(6, 8))
            tk.Label(mid, text=title, font=("Segoe UI", 9, "bold"), fg=fg_title, bg=bg, anchor="w").pack(fill="x")
            tk.Label(mid, text=desc, font=("Segoe UI", 8), fg=fg_desc, bg=bg, anchor="w").pack(fill="x")

            badge_txt = "✓ Xong" if is_done else f"{cur}/{target}"
            badge_fg = "#7ef29a" if is_done else "#8c7fa0"
            tk.Label(row, text=badge_txt, font=("Segoe UI", 8, "bold"), fg=badge_fg, bg=bg).pack(side="right")

        # Footer close button
        foot = tk.Frame(self.win, bg="#18141e", padx=14, pady=(0, 12))
        foot.pack(fill="x")
        tk.Button(
            foot,
            text="Đóng",
            command=self.close,
            font=("Segoe UI", 9, "bold"),
            bg="#3b2a4d",
            fg="#ffffff",
            activebackground="#513a69",
            activeforeground="#ffffff",
            relief="flat",
            padx=18,
            pady=4,
            cursor="hand2",
        ).pack(side="right")

        self.win.update_idletasks()
        w = self.win.winfo_reqwidth()
        h = self.win.winfo_reqheight()
        bl, bt, br, bb = app.get_bounds()
        x = bl + max(0, (br - bl - w) // 2)
        y = bt + max(0, (bb - bt - h) // 2)
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except Exception:
            pass
        if getattr(self.app, "stats_win", None) is self:
            self.app.stats_win = None
