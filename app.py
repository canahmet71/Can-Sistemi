"""Main unified application window hosting Çan Sistemi and GPA/AGNO calculators."""

from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import ttk

from models import BellCurveConfig
from tab_curve import CurveTab
from tab_gpa import GpaTab
from theme import COLORS, configure_styles


def _enable_windows_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class CanSistemiApp(tk.Tk):
    """Single-window desktop app for relative grading (Çan Sistemi) and GPA/AGNO."""

    def __init__(self) -> None:
        _enable_windows_dpi_awareness()
        super().__init__()

        self.title("Çan Sistemi Harf Notu & GPA Hesaplayıcı")
        self._set_initial_geometry()
        self.minsize(980, 640)

        configure_styles(self)
        self.config_obj = BellCurveConfig()
        self._current_view = "curve"
        self._toast_after_id: str | None = None

        self._build_header()
        self._build_workspace()
        self._build_statusbar()

        self._set_view("curve")

    def _set_initial_geometry(self) -> None:
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(1420, max(1040, int(sw * 0.88)))
        h = min(880, max(680, int(sh * 0.86)))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 16)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=COLORS["header_bg"], padx=16, pady=10)
        header.pack(fill="x")

        # Title
        title_box = tk.Frame(header, bg=COLORS["header_bg"])
        title_box.pack(side="left")
        tk.Label(
            title_box,
            text="Çan Sistemi & GPA Hesaplayıcı",
            bg=COLORS["header_bg"],
            fg=COLORS["header_fg"],
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="Tüm bağıl değerlendirme parametreleri varsayılana sıfırlanabilir • Aynı pencerede GPA / AGNO",
            bg=COLORS["header_bg"],
            fg=COLORS["header_muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w")

        # Live GPA summary pill on far right
        self.gpa_pill = tk.Button(
            header,
            text="YANO: 0.00  |  AGNO: 0.00",
            command=lambda: self._set_view("gpa"),
            bg="#1E293B",
            fg="#38BDF8",
            activebackground="#334155",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
        )
        self.gpa_pill.pack(side="right", padx=(10, 0))

        # Segmented Navigation Buttons
        nav = tk.Frame(header, bg="#1E293B", padx=4, pady=4)
        nav.pack(side="right")

        self._nav_buttons: dict[str, tk.Button] = {}
        nav_items = [
            ("curve", "📊  Çan Sistemi & Parametreler"),
            ("gpa", "🎓  GPA / AGNO Hesaplayıcı"),
            ("split", "⇄  Yan Yana Görünüm"),
        ]
        for view_key, label in nav_items:
            btn = tk.Button(
                nav,
                text=label,
                command=lambda k=view_key: self._set_view(k),
                font=("Segoe UI", 9, "bold"),
                bd=0,
                padx=12,
                pady=5,
                cursor="hand2",
            )
            btn.pack(side="left", padx=2)
            self._nav_buttons[view_key] = btn

    def _build_workspace(self) -> None:
        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.pack(fill="both", expand=True)

        self.gpa_tab = GpaTab(
            self.paned,
            config=self.config_obj,
            on_scale_changed_from_gpa=self._on_gpa_scale_changed,
            on_gpa_updated=self._on_gpa_updated,
        )
        self.curve_tab = CurveTab(
            self.paned,
            config=self.config_obj,
            on_send_to_gpa=self._on_send_to_gpa,
            on_config_sync=self._on_curve_config_sync,
        )
        # Ensure GPA pill initializes with sample courses
        self.gpa_tab.recalculate()

    def _build_statusbar(self) -> None:
        bar = tk.Frame(self, bg="#E2E8F0", padx=12, pady=4)
        bar.pack(fill="x", side="bottom")
        self.status_lbl = tk.Label(
            bar,
            text="Hazır • Her parametrenin yanındaki '↺' butonu o parametreyi varsayılan değerine döndürür.",
            bg="#E2E8F0",
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.status_lbl.pack(side="left", fill="x", expand=True)

    def _set_view(self, view_key: str) -> None:
        self._current_view = view_key
        for k, btn in self._nav_buttons.items():
            if k == view_key:
                btn.configure(bg=COLORS["primary"], fg="#FFFFFF", activebackground=COLORS["primary_dark"])
            else:
                btn.configure(bg="#1E293B", fg="#CBD5E1", activebackground="#334155", activeforeground="#FFFFFF")

        for child in (self.curve_tab, self.gpa_tab):
            if str(child) in self.paned.panes():
                self.paned.forget(child)

        if view_key == "curve":
            self.paned.add(self.curve_tab, weight=1)
        elif view_key == "gpa":
            self.paned.add(self.gpa_tab, weight=1)
        else:
            self.paned.add(self.curve_tab, weight=3)
            self.paned.add(self.gpa_tab, weight=2)

    def _on_curve_config_sync(self) -> None:
        self.gpa_tab.sync_with_config()

    def _on_gpa_scale_changed(self) -> None:
        self.curve_tab.refresh_all_controls()
        self.curve_tab.recalculate()

    def _on_gpa_updated(self, term_gpa: float, cum_gpa: float) -> None:
        self.gpa_pill.configure(text=f"YANO: {term_gpa:.2f}  |  AGNO: {cum_gpa:.2f}")

    def _on_send_to_gpa(self, name: str, credits: float, letter: str) -> None:
        self.gpa_tab.add_external_course(name, credits, letter)
        self._show_status(f"✓ '{name}' ({credits:g} kredi, {letter}) GPA listesine eklendi.")

    def _show_status(self, message: str) -> None:
        if self._toast_after_id is not None:
            try:
                self.after_cancel(self._toast_after_id)
            except tk.TclError:
                pass
        self.status_lbl.configure(text=message, fg=COLORS["success"], font=("Segoe UI", 8, "bold"))
        self._toast_after_id = self.after(
            4500,
            lambda: self.status_lbl.configure(
                text="Hazır • Her parametrenin yanındaki '↺' butonu o parametreyi varsayılan değerine döndürür.",
                fg=COLORS["text_muted"],
                font=("Segoe UI", 8),
            ),
        )


def run() -> None:
    app = CanSistemiApp()
    app.mainloop()
