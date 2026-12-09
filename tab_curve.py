"""Bell-Curve (Çan Sistemi) calculator and full parameter control tab."""

from __future__ import annotations

import csv
import json
import random
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from bell_curve_canvas import BellCurveCanvas
from grading_engine import CurveResult, compute_raw_score, evaluate_bell_curve
from models import (
    BellCurveConfig,
    DEFAULT_YOK_BANDS,
    PARAM_SPECS,
    PARAM_SPEC_MAP,
    StudentEntry,
    YokLevelBand,
    default_yok_bands_copy,
)
from theme import COLORS, grade_color
from widgets import (
    CardFrame,
    MetricCard,
    ParamRow,
    ScrollableFrame,
    Tooltip,
    make_reset_button,
    style_reset_button,
)


class CurveTab(tk.Frame):
    """Unified Çan Sistemi workspace with live bell curve, student modes, and all parameters."""

    def __init__(
        self,
        parent: tk.Widget,
        config: BellCurveConfig,
        on_send_to_gpa: Callable[[str, float, str], None],
        on_config_sync: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.config_obj = config
        self.on_send_to_gpa = on_send_to_gpa
        self.on_config_sync = on_config_sync

        self._suppress_events = False
        self._param_rows: dict[str, ParamRow] = {}
        self._cutoff_widgets: dict[str, dict[str, tuple[tk.StringVar, tk.Button, float]]] = {}
        self._band_widgets: list[tuple[tk.StringVar, tk.StringVar, tk.Button, YokLevelBand]] = []
        self._gpa_point_widgets: dict[str, tuple[tk.StringVar, tk.Button, float]] = {}

        # Input state
        self.data_mode_var = tk.StringVar(value="manual")   # "manual" or "class_list"
        self.score_mode_var = tk.StringVar(value="direct")  # "direct" or "components"

        self.single_raw_var = tk.StringVar(value="68")
        self.single_final_check_var = tk.StringVar(value="68")
        self.single_midterm_var = tk.StringVar(value="60")
        self.single_final_var = tk.StringVar(value="72")
        self.single_extra_var = tk.StringVar(value="80")
        self.quick_mean_var = tk.StringVar(value=f"{self.config_obj.manual_mean:g}")
        self.quick_std_var = tk.StringVar(value=f"{self.config_obj.manual_std:g}")
        self.quick_n_var = tk.StringVar(value=str(self.config_obj.manual_student_count))

        self.send_course_name_var = tk.StringVar(value="Ders 1")
        self.send_course_credit_var = tk.StringVar(value="4")

        # Class list state
        self.students: list[StudentEntry] = self._generate_sample_students(seed=42)
        self._selected_student_idx: int | None = None
        self._last_result: CurveResult | None = None

        self._build_ui()
        self.refresh_all_controls()
        self.recalculate()

    # ------------------------------------------------------------------ UI Construction
    def _build_ui(self) -> None:
        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=10, pady=8)

        # Left side: Scrollable calculator + curve + results
        left_scroll = ScrollableFrame(paned, bg=COLORS["bg"], padx=2, pady=2)
        paned.add(left_scroll, weight=3)
        self._left_root = left_scroll.inner

        # Right side: Dedicated full parameter controller
        right_panel = tk.Frame(
            paned,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            width=450,
        )
        paned.add(right_panel, weight=2)
        self._right_root = right_panel

        self._build_left_workspace(self._left_root)
        self._build_right_parameters(self._right_root)

    def _build_left_workspace(self, parent: tk.Widget) -> None:
        # 1. Input & Mode Card
        input_card = CardFrame(
            parent,
            title="Hesaplama Modu & Not Girişi",
            subtitle="İster tek öğrenci (ortalama & sapma ile), ister tüm sınıf listesi ile hesaplayın",
        )
        input_card.pack(fill="x", pady=(0, 8))

        mode_row = tk.Frame(input_card.body, bg=COLORS["card"])
        mode_row.pack(fill="x", pady=(0, 8))
        ttk.Radiobutton(
            mode_row,
            text="Tek Öğrenci (Manuel İstatistik)",
            variable=self.data_mode_var,
            value="manual",
            command=self._on_data_mode_switch,
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            mode_row,
            text="Sınıf Listesi (Çoklu Öğrenci)",
            variable=self.data_mode_var,
            value="class_list",
            command=self._on_data_mode_switch,
        ).pack(side="left")

        # Sub-container that switches between manual and class list
        self.manual_input_frame = tk.Frame(input_card.body, bg=COLORS["card"])
        self.class_input_frame = tk.Frame(input_card.body, bg=COLORS["card"])

        self._build_manual_inputs(self.manual_input_frame)
        self._build_class_list_inputs(self.class_input_frame)
        self.manual_input_frame.pack(fill="x")

        # 2. KPI Summary Cards + Send to GPA bar
        kpi_row = tk.Frame(parent, bg=COLORS["bg"])
        kpi_row.pack(fill="x", pady=(0, 8))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="kpi")

        self.kpi_grade = MetricCard(kpi_row, "HARF NOTU", "-", "Katsayı: -")
        self.kpi_grade.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.kpi_scores = MetricCard(kpi_row, "HAM / T / Z SKORU", "-", "T-skoru & Z-skoru")
        self.kpi_scores.grid(row=0, column=1, sticky="nsew", padx=(0, 6))

        self.kpi_stats = MetricCard(kpi_row, "SINIF DÜZEYİ & İSTATİSTİK", "-", "Ortalama & Sapma")
        self.kpi_stats.grid(row=0, column=2, sticky="nsew", padx=(0, 6))

        self.kpi_method = MetricCard(kpi_row, "AKTİF YÖNTEM", "-", "Durum")
        self.kpi_method.grid(row=0, column=3, sticky="nsew")

        # Warning / fallback banner (hidden when empty)
        self.banner_lbl = tk.Label(
            parent,
            text="",
            bg=COLORS["warning_soft"],
            fg="#92400E",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            padx=10,
            pady=5,
            highlightbackground="#FCD34D",
            highlightthickness=1,
        )

        # Quick Send-to-GPA Bar
        self.gpa_bridge = tk.Frame(
            parent,
            bg=COLORS["primary_soft"],
            highlightbackground="#BFDBFE",
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        gpa_bridge = self.gpa_bridge
        gpa_bridge.pack(fill="x", pady=(0, 8))

        tk.Label(
            gpa_bridge,
            text="Çan Sonucunu GPA'ya Aktar:",
            bg=COLORS["primary_soft"],
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=(0, 8))

        tk.Label(gpa_bridge, text="Ders Adı:", bg=COLORS["primary_soft"], fg=COLORS["text"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Entry(gpa_bridge, textvariable=self.send_course_name_var, width=16).pack(side="left", padx=(4, 10))

        tk.Label(gpa_bridge, text="Kredi/AKTS:", bg=COLORS["primary_soft"], fg=COLORS["text"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Spinbox(
            gpa_bridge,
            textvariable=self.send_course_credit_var,
            from_=0.5,
            to=30.0,
            increment=0.5,
            width=6,
        ).pack(side="left", padx=(4, 10))

        ttk.Button(
            gpa_bridge,
            text="GPA Listesine Ekle →",
            style="Primary.TButton",
            command=self._send_current_grade_to_gpa,
        ).pack(side="right")

        # 3. Bell Curve Visualization Card
        chart_card = CardFrame(
            parent,
            title="Çan Eğrisi & Not Bölgeleri",
            subtitle="Grafik üzerinde gezdirerek her puanın anlık T, Z ve harf karşılığını görün",
            pady=8,
        )
        chart_card.pack(fill="x", pady=(0, 8))
        self.bell_canvas = BellCurveCanvas(chart_card.body, height=255)
        self.bell_canvas.pack(fill="x", expand=True)

        # 4. Grade Boundaries & Distribution Table
        bounds_card = CardFrame(
            parent,
            title="Harf Notu Puan Aralıkları & Sınıf Dağılımı",
            subtitle="Aktif parametrelere göre her harf notunun ham not aralığı ve eşik değeri",
            pady=8,
        )
        bounds_card.pack(fill="x", pady=(0, 4))

        cols = ("letter", "coef", "cutoff", "raw_range", "status", "dist")
        self.bounds_tree = ttk.Treeview(bounds_card.body, columns=cols, show="headings", height=9)
        headers = {
            "letter": ("Harf", 60, "center"),
            "coef": ("Katsayı", 65, "center"),
            "cutoff": ("Eşik Değeri", 110, "center"),
            "raw_range": ("Ham Not Aralığı", 155, "center"),
            "status": ("Durum", 90, "center"),
            "dist": ("Dağılım", 100, "center"),
        }
        for col, (text, width, anchor) in headers.items():
            self.bounds_tree.heading(col, text=text)
            self.bounds_tree.column(col, width=width, anchor=anchor)
        self.bounds_tree.pack(fill="x", expand=True)

    def _build_manual_inputs(self, parent: tk.Frame) -> None:
        score_toggle = tk.Frame(parent, bg=COLORS["card"])
        score_toggle.pack(fill="x", pady=(0, 8))
        ttk.Radiobutton(
            score_toggle,
            text="Doğrudan Ham Not (0–100)",
            variable=self.score_mode_var,
            value="direct",
            command=self._on_score_mode_switch,
        ).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(
            score_toggle,
            text="Vize + Final + Ödev Ağırlıklı Hesapla",
            variable=self.score_mode_var,
            value="components",
            command=self._on_score_mode_switch,
        ).pack(side="left")

        # Direct Score Panel
        self.direct_score_panel = tk.Frame(parent, bg=COLORS["card_alt"], padx=10, pady=8)
        self.direct_score_panel.pack(fill="x", pady=(0, 8))

        tk.Label(
            self.direct_score_panel, text="Ham Başarı Notu:", bg=COLORS["card_alt"], font=("Segoe UI", 9, "bold")
        ).grid(row=0, column=0, sticky="w", padx=(0, 6))
        sp_raw = ttk.Spinbox(
            self.direct_score_panel,
            textvariable=self.single_raw_var,
            from_=0,
            to=100,
            increment=0.5,
            width=8,
            command=self.recalculate,
        )
        sp_raw.grid(row=0, column=1, padx=(0, 16))
        self._bind_live_entry(sp_raw, self.recalculate)

        tk.Label(
            self.direct_score_panel,
            text="Final Notu (Baraj kontrolü):",
            bg=COLORS["card_alt"],
            font=("Segoe UI", 8),
            fg=COLORS["text_muted"],
        ).grid(row=0, column=2, sticky="w", padx=(0, 6))
        sp_fc = ttk.Spinbox(
            self.direct_score_panel,
            textvariable=self.single_final_check_var,
            from_=0,
            to=100,
            increment=1,
            width=8,
            command=self.recalculate,
        )
        sp_fc.grid(row=0, column=3)
        self._bind_live_entry(sp_fc, self.recalculate)

        # Component Score Panel
        self.comp_score_panel = tk.Frame(parent, bg=COLORS["card_alt"], padx=10, pady=8)

        fields = [
            ("Vize:", self.single_midterm_var, "w_midterm"),
            ("Final:", self.single_final_var, "w_final"),
            ("Ödev/Quiz:", self.single_extra_var, "w_extra"),
        ]
        self.comp_weight_labels: dict[str, tk.Label] = {}
        for idx, (lbl, var, w_key) in enumerate(fields):
            tk.Label(self.comp_score_panel, text=lbl, bg=COLORS["card_alt"], font=("Segoe UI", 9, "bold")).grid(
                row=0, column=idx * 2, sticky="w", padx=(0, 4)
            )
            sp = ttk.Spinbox(
                self.comp_score_panel,
                textvariable=var,
                from_=0,
                to=100,
                increment=1,
                width=7,
                command=self.recalculate,
            )
            sp.grid(row=0, column=idx * 2 + 1, padx=(0, 12))
            self._bind_live_entry(sp, self.recalculate)

            w_lbl = tk.Label(
                self.comp_score_panel,
                text="",
                bg=COLORS["card_alt"],
                fg=COLORS["text_subtle"],
                font=("Segoe UI", 7),
            )
            w_lbl.grid(row=1, column=idx * 2, columnspan=2, sticky="w")
            self.comp_weight_labels[w_key] = w_lbl

        self.comp_summary_lbl = tk.Label(
            self.comp_score_panel,
            text="",
            bg=COLORS["card_alt"],
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 8, "bold"),
        )
        self.comp_summary_lbl.grid(row=0, column=6, rowspan=2, sticky="w", padx=(6, 0))

        # Quick Class Statistics Bar (synced with manual_* parameters!)
        self.stats_bar = tk.Frame(parent, bg=COLORS["card"], pady=2)
        stats_bar = self.stats_bar
        stats_bar.pack(fill="x")

        quick_defs = [
            ("Sınıf Ort. (μ):", self.quick_mean_var, "manual_mean", 0.0, 100.0, 0.5),
            ("Std. Sapma (σ):", self.quick_std_var, "manual_std", 0.1, 50.0, 0.5),
            ("Mevcut (N):", self.quick_n_var, "manual_student_count", 1, 1000, 1),
        ]
        self.quick_reset_btns: dict[str, tk.Button] = {}
        for col_idx, (lbl, var, key, lo, hi, step) in enumerate(quick_defs):
            box = tk.Frame(stats_bar, bg=COLORS["card"])
            box.pack(side="left", padx=(0, 14))
            tk.Label(box, text=lbl, bg=COLORS["card"], font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 4))
            sp = ttk.Spinbox(
                box,
                textvariable=var,
                from_=lo,
                to=hi,
                increment=step,
                width=7,
                command=lambda k=key, v=var: self._on_quick_stat_edit(k, v),
            )
            sp.pack(side="left")
            self._bind_live_entry(sp, lambda k=key, v=var: self._on_quick_stat_edit(k, v))
            rbtn = make_reset_button(
                box,
                command=lambda k=key: self.reset_single_param(k),
                tooltip_text=f"Varsayılana döndür ({PARAM_SPEC_MAP[key].default})",
            )
            rbtn.pack(side="left", padx=(3, 0))
            self.quick_reset_btns[key] = rbtn

    def _build_class_list_inputs(self, parent: tk.Frame) -> None:
        # Add student + bulk actions toolbar
        bar = tk.Frame(parent, bg=COLORS["card"])
        bar.pack(fill="x", pady=(0, 6))

        self.stu_name_var = tk.StringVar(value="")
        self.stu_mid_var = tk.StringVar(value="60")
        self.stu_extra_var = tk.StringVar(value="")
        self.stu_final_var = tk.StringVar(value="60")
        self.stu_absent_var = tk.BooleanVar(value=False)

        tk.Label(bar, text="Ad/No:", bg=COLORS["card"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Entry(bar, textvariable=self.stu_name_var, width=12).pack(side="left", padx=(3, 6))
        tk.Label(bar, text="Vize:", bg=COLORS["card"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Entry(bar, textvariable=self.stu_mid_var, width=5).pack(side="left", padx=(3, 6))
        tk.Label(bar, text="Ödev:", bg=COLORS["card"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Entry(bar, textvariable=self.stu_extra_var, width=5).pack(side="left", padx=(3, 6))
        tk.Label(bar, text="Final:", bg=COLORS["card"], font=("Segoe UI", 8)).pack(side="left")
        ttk.Entry(bar, textvariable=self.stu_final_var, width=5).pack(side="left", padx=(3, 6))
        ttk.Checkbutton(bar, text="Devamsız", variable=self.stu_absent_var).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="+ Ekle", style="Primary.TButton", command=self._add_student_from_form).pack(side="left")

        self.class_weight_lbl = tk.Label(
            parent,
            text="",
            bg=COLORS["primary_soft"],
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            padx=8,
            pady=3,
        )
        self.class_weight_lbl.pack(fill="x", pady=(0, 6))

        action_bar = tk.Frame(parent, bg=COLORS["card"])
        action_bar.pack(fill="x", pady=(0, 6))
        ttk.Button(action_bar, text="Toplu Not Yapıştır", command=self._open_bulk_paste_dialog).pack(side="left", padx=(0, 5))
        ttk.Button(action_bar, text="Örnek Sınıf (45 Kişi)", command=self._load_sample_class).pack(side="left", padx=(0, 5))
        ttk.Button(action_bar, text="CSV İçe Aktar", command=self._import_students_csv).pack(side="left", padx=(0, 5))
        ttk.Button(action_bar, text="CSV Dışa Aktar", command=self._export_students_csv).pack(side="left", padx=(0, 5))
        ttk.Button(action_bar, text="Seçiliyi Sil", style="Danger.TButton", command=self._delete_selected_student).pack(side="right", padx=(5, 0))
        ttk.Button(action_bar, text="Listeyi Temizle", command=self._clear_students).pack(side="right")

        cols = ("idx", "name", "mid", "extra", "final", "raw", "stats", "z", "t", "pct", "letter", "status", "note")
        tree_wrap = tk.Frame(parent, bg=COLORS["card"])
        tree_wrap.pack(fill="both", expand=True)

        self.class_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=7)
        col_defs = {
            "idx": ("#", 32, "center"),
            "name": ("Öğrenci", 95, "w"),
            "mid": ("Vize", 44, "center"),
            "extra": ("Ödev", 44, "center"),
            "final": ("Final", 44, "center"),
            "raw": ("Ham (HBN)", 66, "center"),
            "stats": ("Çana Dahil", 66, "center"),
            "z": ("Z", 52, "center"),
            "t": ("T", 55, "center"),
            "pct": ("İlk %", 55, "center"),
            "letter": ("Harf", 52, "center"),
            "status": ("Durum", 68, "center"),
            "note": ("Açıklama", 130, "w"),
        }
        for c, (txt, w, anch) in col_defs.items():
            self.class_tree.heading(c, text=txt)
            self.class_tree.column(c, width=w, anchor=anch)

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.class_tree.yview)
        self.class_tree.configure(yscrollcommand=vsb.set)
        self.class_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.class_tree.bind("<<TreeviewSelect>>", self._on_student_select)

    def _build_right_parameters(self, parent: tk.Widget) -> None:
        # Top control header
        top = tk.Frame(parent, bg=COLORS["card"], padx=10, pady=8)
        top.pack(fill="x")

        title_row = tk.Frame(top, bg=COLORS["card"])
        title_row.pack(fill="x")
        tk.Label(
            title_row,
            text="Çan Sistemi Parametreleri",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")

        self.modified_badge = tk.Label(
            title_row,
            text="Varsayılan Değerler",
            bg=COLORS["success_soft"],
            fg=COLORS["success"],
            font=("Segoe UI", 8, "bold"),
            padx=7,
            pady=2,
        )
        self.modified_badge.pack(side="right")

        btn_row = tk.Frame(top, bg=COLORS["card"], pady=6)
        btn_row.pack(fill="x")
        ttk.Button(
            btn_row,
            text="↺ Tüm Parametreleri Varsayılana Döndür",
            style="Primary.TButton",
            command=self.reset_all_parameters,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(btn_row, text="Kaydet", command=self._save_config_json).pack(side="left", padx=(0, 4))
        ttk.Button(btn_row, text="Yükle", command=self._load_config_json).pack(side="left")

        ttk.Separator(parent, orient="horizontal").pack(fill="x")

        # Inner parameter sub-notebook
        self.param_nb = ttk.Notebook(parent)
        self.param_nb.pack(fill="both", expand=True, padx=4, pady=4)

        tab_general = ScrollableFrame(self.param_nb, bg=COLORS["bg"], padx=6, pady=6)
        tab_cutoffs = ScrollableFrame(self.param_nb, bg=COLORS["bg"], padx=6, pady=6)
        tab_bands = ScrollableFrame(self.param_nb, bg=COLORS["bg"], padx=6, pady=6)

        self.param_nb.add(tab_general, text="Temel & Barajlar")
        self.param_nb.add(tab_cutoffs, text="Harf Eşikleri")
        self.param_nb.add(tab_bands, text="Düzey & Katsayı")

        self._build_general_params_subtab(tab_general.inner)
        self._cutoffs_container = tab_cutoffs.inner
        self._bands_container = tab_bands.inner
        self._rebuild_cutoff_tables()
        self._rebuild_bands_and_gpa_tables()

    def _build_general_params_subtab(self, parent: tk.Widget) -> None:
        categories = [
            "Temel & İstatistik",
            "Barajlar & Kurallar",
            "Sınav & Manuel Varsayılanlar",
        ]
        for cat in categories:
            card = CardFrame(parent, title=cat, padx=10, pady=8)
            card.pack(fill="x", pady=(0, 8))

            specs = [s for s in PARAM_SPECS if s.category == cat]
            if card.header_actions is not None:
                ttk.Button(
                    card.header_actions,
                    text="Bölümü Sıfırla ↺",
                    command=lambda c=cat: self.reset_category(c),
                ).pack(side="right")

            for spec in specs:
                row = ParamRow(
                    card.body,
                    spec=spec,
                    initial_value=getattr(self.config_obj, spec.key),
                    on_change=self._on_param_changed,
                    on_reset=self.reset_single_param,
                )
                row.pack(fill="x", pady=1)
                self._param_rows[spec.key] = row

    def _rebuild_cutoff_tables(self) -> None:
        for child in self._cutoffs_container.winfo_children():
            child.destroy()
        self._cutoff_widgets.clear()

        scale = self.config_obj.get_scale()
        tables = [
            ("base_t_cutoffs", "YÖK Taban T-Skoru Eşikleri (Ortanın Üstü)", scale.base_t_cutoffs, 0.0, 100.0, 0.5, "yok_t_score"),
            ("fixed_t_cutoffs", "Sabit T-Skoru Eşikleri", scale.fixed_t_cutoffs, 0.0, 100.0, 0.5, "fixed_t_score"),
            ("z_cutoffs", "Z-Skoru Eşikleri (σ Çarpanı)", scale.z_cutoffs, -4.0, 4.0, 0.1, "z_score"),
            ("percentile_cutoffs", "Yüzdelik Dilim (İlk % Kota)", scale.percentile_cutoffs, 1.0, 100.0, 1.0, "percentile"),
            ("absolute_cutoffs", "Mutlak Değerlendirme Ham Not Eşikleri", scale.absolute_cutoffs, 0.0, 100.0, 1.0, "absolute"),
        ]

        for field_name, title, defaults, lo, hi, step, method_tag in tables:
            is_active = self.config_obj.method == method_tag
            badge_title = f"{title}  [AKTİF]" if is_active else title
            card = CardFrame(
                self._cutoffs_container,
                title=badge_title,
                bg=COLORS["primary_soft"] if is_active else COLORS["card"],
                padx=10,
                pady=8,
            )
            card.pack(fill="x", pady=(0, 8))

            if card.header_actions is not None:
                ttk.Button(
                    card.header_actions,
                    text="Tabloyu Sıfırla ↺",
                    command=lambda fn=field_name: self.reset_cutoff_table(fn),
                ).pack(side="right")

            current_dict: dict[str, float] = getattr(self.config_obj, field_name)
            self._cutoff_widgets[field_name] = {}
            bg = COLORS["primary_soft"] if is_active else COLORS["card"]

            for letter in scale.cutoff_letters:
                default_val = defaults[letter]
                cur_val = current_dict.get(letter, default_val)
                row = tk.Frame(card.body, bg=bg, pady=2)
                row.pack(fill="x")

                fg, pill_bg = grade_color(letter)
                tk.Label(
                    row, text=letter, bg=pill_bg, fg=fg, font=("Segoe UI", 8, "bold"), width=4, pady=1
                ).pack(side="left", padx=(0, 8))

                desc = "İlk %" if field_name == "percentile_cutoffs" else "En az ≥"
                tk.Label(row, text=desc, bg=bg, fg=COLORS["text_muted"], font=("Segoe UI", 8)).pack(side="left")

                var = tk.StringVar(value=f"{cur_val:g}")
                rbtn = make_reset_button(
                    row,
                    command=lambda fn=field_name, l=letter: self.reset_single_cutoff(fn, l),
                    tooltip_text=f"{letter} eşiğini varsayılana döndür ({default_val:g})",
                )
                rbtn.pack(side="right", padx=(4, 0))

                sp = ttk.Spinbox(
                    row,
                    textvariable=var,
                    from_=lo,
                    to=hi,
                    increment=step,
                    width=8,
                    justify="right",
                    command=lambda fn=field_name, l=letter, v=var: self._on_cutoff_edit(fn, l, v),
                )
                sp.pack(side="right")
                self._bind_live_entry(sp, lambda fn=field_name, l=letter, v=var: self._on_cutoff_edit(fn, l, v))

                style_reset_button(rbtn, abs(cur_val - default_val) > 1e-9)
                self._cutoff_widgets[field_name][letter] = (var, rbtn, default_val)

    def _rebuild_bands_and_gpa_tables(self) -> None:
        for child in self._bands_container.winfo_children():
            child.destroy()
        self._band_widgets.clear()
        self._gpa_point_widgets.clear()

        # 1. YÖK Class Level Bands
        band_card = CardFrame(
            self._bands_container,
            title="YÖK Sınıf Düzeyi Bantları",
            subtitle="Sınıf ortalamasına göre T-skoru eşiklerine uygulanacak kayma miktarı",
            padx=10,
            pady=8,
        )
        band_card.pack(fill="x", pady=(0, 8))
        if band_card.header_actions is not None:
            ttk.Button(
                band_card.header_actions,
                text="Bantları Sıfırla ↺",
                command=self.reset_all_yok_bands,
            ).pack(side="right")

        hdr = tk.Frame(band_card.body, bg=COLORS["card"])
        hdr.pack(fill="x", pady=(0, 4))
        tk.Label(hdr, text="Düzey", bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=13, anchor="w").pack(side="left")
        tk.Label(hdr, text="Min Ort. (μ ≥)", bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=11).pack(side="left")
        tk.Label(hdr, text="T Kayması", bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=10).pack(side="left")

        for idx, band in enumerate(self.config_obj.yok_bands):
            default_band = DEFAULT_YOK_BANDS[idx] if idx < len(DEFAULT_YOK_BANDS) else band
            row = tk.Frame(band_card.body, bg=COLORS["card"], pady=2)
            row.pack(fill="x")

            tk.Label(row, text=band.name, bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=13, anchor="w").pack(side="left")
            mean_var = tk.StringVar(value=f"{band.min_mean:g}")
            off_var = tk.StringVar(value=f"{band.t_offset:g}")

            sp_m = ttk.Spinbox(
                row, textvariable=mean_var, from_=0.0, to=100.0, increment=0.5, width=8,
                justify="right", command=lambda i=idx: self._on_band_edit(i),
            )
            sp_m.pack(side="left", padx=(0, 6))
            self._bind_live_entry(sp_m, lambda i=idx: self._on_band_edit(i))

            sp_o = ttk.Spinbox(
                row, textvariable=off_var, from_=-25.0, to=25.0, increment=0.5, width=8,
                justify="right", command=lambda i=idx: self._on_band_edit(i),
            )
            sp_o.pack(side="left", padx=(0, 6))
            self._bind_live_entry(sp_o, lambda i=idx: self._on_band_edit(i))

            rbtn = make_reset_button(
                row,
                command=lambda i=idx: self.reset_single_yok_band(i),
                tooltip_text=f"{default_band.name}: Min Ort={default_band.min_mean:g}, Kayma={default_band.t_offset:+g}",
            )
            rbtn.pack(side="right")
            modified = (
                abs(band.min_mean - default_band.min_mean) > 1e-9
                or abs(band.t_offset - default_band.t_offset) > 1e-9
            )
            style_reset_button(rbtn, modified)
            self._band_widgets.append((mean_var, off_var, rbtn, default_band))

        # 2. Grade Scale Coefficients (4.00)
        scale = self.config_obj.get_scale()
        gpa_card = CardFrame(
            self._bands_container,
            title="Harf Notu Katsayıları (4.00 Skalası)",
            subtitle="Hem Çan sonucu hem GPA sekmesinde geçerli katsayılar",
            padx=10,
            pady=8,
        )
        gpa_card.pack(fill="x", pady=(0, 8))
        if gpa_card.header_actions is not None:
            ttk.Button(
                gpa_card.header_actions,
                text="Katsayıları Sıfırla ↺",
                command=self.reset_all_gpa_points,
            ).pack(side="right")

        for letter in scale.letters:
            def_pt = scale.gpa_points[letter]
            cur_pt = self.config_obj.gpa_points.get(letter, def_pt)
            row = tk.Frame(gpa_card.body, bg=COLORS["card"], pady=2)
            row.pack(fill="x")

            fg, pill_bg = grade_color(letter)
            tk.Label(row, text=letter, bg=pill_bg, fg=fg, font=("Segoe UI", 8, "bold"), width=4).pack(side="left", padx=(0, 8))
            tk.Label(row, text="4'lük Katsayı:", bg=COLORS["card"], fg=COLORS["text_muted"], font=("Segoe UI", 8)).pack(side="left")

            var = tk.StringVar(value=f"{cur_pt:.2f}")
            rbtn = make_reset_button(
                row,
                command=lambda l=letter: self.reset_single_gpa_point(l),
                tooltip_text=f"{letter} katsayısını varsayılana döndür ({def_pt:.2f})",
            )
            rbtn.pack(side="right", padx=(4, 0))

            sp = ttk.Spinbox(
                row, textvariable=var, from_=0.0, to=4.0, increment=0.1, width=8,
                justify="right", command=lambda l=letter, v=var: self._on_gpa_point_edit(l, v),
            )
            sp.pack(side="right")
            self._bind_live_entry(sp, lambda l=letter, v=var: self._on_gpa_point_edit(l, v))
            style_reset_button(rbtn, abs(cur_pt - def_pt) > 1e-9)
            self._gpa_point_widgets[letter] = (var, rbtn, def_pt)

    # ------------------------------------------------------------------ Helpers & Events
    def _bind_live_entry(self, widget: tk.Widget, callback: Callable[[], None]) -> None:
        widget.bind("<Return>", lambda _e: callback())
        widget.bind("<FocusOut>", lambda _e: callback())
        widget.bind("<KeyRelease>", lambda _e: callback())

    def _safe_float(self, var: tk.StringVar, fallback: float) -> float:
        try:
            return float(var.get().strip().replace(",", "."))
        except ValueError:
            return fallback

    def _on_data_mode_switch(self) -> None:
        if self.data_mode_var.get() == "manual":
            self.class_input_frame.pack_forget()
            self.manual_input_frame.pack(fill="x")
        else:
            self.manual_input_frame.pack_forget()
            self.class_input_frame.pack(fill="both", expand=True)
        self.recalculate()

    def _on_score_mode_switch(self) -> None:
        if self.score_mode_var.get() == "direct":
            self.comp_score_panel.pack_forget()
            self.direct_score_panel.pack(fill="x", pady=(0, 8), before=self.stats_bar)
        else:
            self.direct_score_panel.pack_forget()
            self.comp_score_panel.pack(fill="x", pady=(0, 8), before=self.stats_bar)
        self.recalculate()

    def _on_quick_stat_edit(self, key: str, var: tk.StringVar) -> None:
        if self._suppress_events:
            return
        spec = PARAM_SPEC_MAP[key]
        try:
            raw = float(var.get().strip().replace(",", "."))
        except ValueError:
            return
        val: Any = int(raw) if spec.kind == "int" else raw
        val = max(spec.min_val, min(spec.max_val, val))
        if spec.kind == "int":
            val = int(val)
        setattr(self.config_obj, key, val)
        if key in self._param_rows:
            self._param_rows[key].set_value(val)
        self._update_quick_stat_indicators()
        self._update_modified_badge()
        self.recalculate()

    def _on_param_changed(self, key: str, value: Any) -> None:
        if self._suppress_events:
            return
        setattr(self.config_obj, key, value)
        if key == "grade_scale":
            self.config_obj.sync_scale_defaults(preserve_existing=False)
            self._rebuild_cutoff_tables()
            self._rebuild_bands_and_gpa_tables()
            self.on_config_sync()
        elif key == "method":
            self._rebuild_cutoff_tables()
        elif key in ("manual_mean", "manual_std", "manual_student_count"):
            self._sync_quick_stat_vars()

        self._update_modified_badge()
        self.recalculate()

    def _on_cutoff_edit(self, field_name: str, letter: str, var: tk.StringVar) -> None:
        try:
            val = float(var.get().strip().replace(",", "."))
        except ValueError:
            return
        target_dict: dict[str, float] = getattr(self.config_obj, field_name)
        target_dict[letter] = val
        _, rbtn, def_val = self._cutoff_widgets[field_name][letter]
        style_reset_button(rbtn, abs(val - def_val) > 1e-9)
        self._update_modified_badge()
        self.recalculate()

    def _on_band_edit(self, idx: int) -> None:
        mean_var, off_var, rbtn, def_band = self._band_widgets[idx]
        try:
            m = float(mean_var.get().strip().replace(",", "."))
            o = float(off_var.get().strip().replace(",", "."))
        except ValueError:
            return
        self.config_obj.yok_bands[idx].min_mean = max(0.0, min(100.0, m))
        self.config_obj.yok_bands[idx].t_offset = max(-30.0, min(30.0, o))
        modified = abs(m - def_band.min_mean) > 1e-9 or abs(o - def_band.t_offset) > 1e-9
        style_reset_button(rbtn, modified)
        self._update_modified_badge()
        self.recalculate()

    def _on_gpa_point_edit(self, letter: str, var: tk.StringVar) -> None:
        try:
            val = float(var.get().strip().replace(",", "."))
        except ValueError:
            return
        val = max(0.0, min(4.0, val))
        self.config_obj.gpa_points[letter] = val
        _, rbtn, def_pt = self._gpa_point_widgets[letter]
        style_reset_button(rbtn, abs(val - def_pt) > 1e-9)
        self._update_modified_badge()
        self.on_config_sync()
        self.recalculate()

    # ------------------------------------------------------------------ Resets
    def reset_single_param(self, key: str) -> None:
        val = self.config_obj.reset_scalar(key)
        if key in self._param_rows:
            self._param_rows[key].set_value(val)
        if key == "grade_scale":
            self._rebuild_cutoff_tables()
            self._rebuild_bands_and_gpa_tables()
            self.on_config_sync()
        elif key == "method":
            self._rebuild_cutoff_tables()
        elif key in ("manual_mean", "manual_std", "manual_student_count"):
            self._sync_quick_stat_vars()
        self._update_modified_badge()
        self.recalculate()

    def reset_category(self, category: str) -> None:
        for spec in PARAM_SPECS:
            if spec.category == category:
                self.config_obj.reset_scalar(spec.key)
                if spec.key in self._param_rows:
                    self._param_rows[spec.key].set_value(spec.default)
        if category == "Temel & İstatistik":
            self._rebuild_cutoff_tables()
            self._rebuild_bands_and_gpa_tables()
            self.on_config_sync()
        if category == "Sınav & Manuel Varsayılanlar":
            self._sync_quick_stat_vars()
        self._update_modified_badge()
        self.recalculate()

    def reset_single_cutoff(self, field_name: str, letter: str) -> None:
        var, rbtn, def_val = self._cutoff_widgets[field_name][letter]
        getattr(self.config_obj, field_name)[letter] = def_val
        var.set(f"{def_val:g}")
        style_reset_button(rbtn, False)
        self._update_modified_badge()
        self.recalculate()

    def reset_cutoff_table(self, field_name: str) -> None:
        for letter, (var, rbtn, def_val) in self._cutoff_widgets[field_name].items():
            getattr(self.config_obj, field_name)[letter] = def_val
            var.set(f"{def_val:g}")
            style_reset_button(rbtn, False)
        self._update_modified_badge()
        self.recalculate()

    def reset_single_yok_band(self, idx: int) -> None:
        mean_var, off_var, rbtn, def_band = self._band_widgets[idx]
        self.config_obj.yok_bands[idx].min_mean = def_band.min_mean
        self.config_obj.yok_bands[idx].t_offset = def_band.t_offset
        mean_var.set(f"{def_band.min_mean:g}")
        off_var.set(f"{def_band.t_offset:g}")
        style_reset_button(rbtn, False)
        self._update_modified_badge()
        self.recalculate()

    def reset_all_yok_bands(self) -> None:
        self.config_obj.yok_bands = default_yok_bands_copy()
        self._rebuild_bands_and_gpa_tables()
        self._update_modified_badge()
        self.recalculate()

    def reset_single_gpa_point(self, letter: str) -> None:
        var, rbtn, def_pt = self._gpa_point_widgets[letter]
        self.config_obj.gpa_points[letter] = def_pt
        var.set(f"{def_pt:.2f}")
        style_reset_button(rbtn, False)
        self._update_modified_badge()
        self.on_config_sync()
        self.recalculate()

    def reset_all_gpa_points(self) -> None:
        self.config_obj.gpa_points = dict(self.config_obj.get_scale().gpa_points)
        self._rebuild_bands_and_gpa_tables()
        self._update_modified_badge()
        self.on_config_sync()
        self.recalculate()

    def reset_all_parameters(self) -> None:
        self.config_obj.reset_all()
        self.refresh_all_controls()
        self.on_config_sync()
        self.recalculate()

    def refresh_all_controls(self) -> None:
        self._suppress_events = True
        try:
            for key, row in self._param_rows.items():
                row.set_value(getattr(self.config_obj, key))
            self._sync_quick_stat_vars()
            self._rebuild_cutoff_tables()
            self._rebuild_bands_and_gpa_tables()
            self._update_modified_badge()
        finally:
            self._suppress_events = False

    def _sync_quick_stat_vars(self) -> None:
        self._suppress_events = True
        try:
            self.quick_mean_var.set(f"{self.config_obj.manual_mean:g}")
            self.quick_std_var.set(f"{self.config_obj.manual_std:g}")
            self.quick_n_var.set(str(self.config_obj.manual_student_count))
            self._update_quick_stat_indicators()
        finally:
            self._suppress_events = False

    def _update_quick_stat_indicators(self) -> None:
        for key, btn in self.quick_reset_btns.items():
            cur = getattr(self.config_obj, key)
            default = PARAM_SPEC_MAP[key].default
            modified = abs(float(cur) - float(default)) > 1e-9
            style_reset_button(btn, modified)

    def _count_modified_parameters(self) -> int:
        count = 0
        for spec in PARAM_SPECS:
            cur = getattr(self.config_obj, spec.key)
            if spec.kind == "float":
                if abs(float(cur) - float(spec.default)) > 1e-9:
                    count += 1
            elif cur != spec.default:
                count += 1

        scale = self.config_obj.get_scale()
        for fn, defs in (
            ("base_t_cutoffs", scale.base_t_cutoffs),
            ("fixed_t_cutoffs", scale.fixed_t_cutoffs),
            ("z_cutoffs", scale.z_cutoffs),
            ("percentile_cutoffs", scale.percentile_cutoffs),
            ("absolute_cutoffs", scale.absolute_cutoffs),
        ):
            cur_d = getattr(self.config_obj, fn)
            for l in scale.cutoff_letters:
                if abs(cur_d.get(l, defs[l]) - defs[l]) > 1e-9:
                    count += 1

        for idx, b in enumerate(self.config_obj.yok_bands):
            db = DEFAULT_YOK_BANDS[idx]
            if abs(b.min_mean - db.min_mean) > 1e-9 or abs(b.t_offset - db.t_offset) > 1e-9:
                count += 1

        for l in scale.letters:
            if abs(self.config_obj.gpa_points.get(l, scale.gpa_points[l]) - scale.gpa_points[l]) > 1e-9:
                count += 1

        return count

    def _update_modified_badge(self) -> None:
        n = self._count_modified_parameters()
        if n == 0:
            self.modified_badge.configure(
                text="Varsayılan Değerler",
                bg=COLORS["success_soft"],
                fg=COLORS["success"],
            )
        else:
            self.modified_badge.configure(
                text=f"{n} Parametre Özelleştirildi",
                bg=COLORS["warning_soft"],
                fg=COLORS["warning"],
            )

    # ------------------------------------------------------------------ Calculation & Display
    def recalculate(self) -> None:
        use_manual = self.data_mode_var.get() == "manual"
        self._update_component_weight_labels()

        if use_manual:
            if self.score_mode_var.get() == "direct":
                raw = max(0.0, min(100.0, self._safe_float(self.single_raw_var, 68.0)))
                f_val_str = self.single_final_check_var.get().strip()
                f_score = max(0.0, min(100.0, float(f_val_str.replace(",", ".")))) if f_val_str else None
            else:
                m = max(0.0, min(100.0, self._safe_float(self.single_midterm_var, 60.0)))
                f = max(0.0, min(100.0, self._safe_float(self.single_final_var, 72.0)))
                ex = max(0.0, min(100.0, self._safe_float(self.single_extra_var, 80.0)))
                raw, w_sum = compute_raw_score(
                    m, f, ex,
                    self.config_obj.w_midterm,
                    self.config_obj.w_final,
                    self.config_obj.w_extra,
                    self.config_obj.rounding_mode,
                )
                f_score = f
                w_note = f"HBN: {raw:.2f}" if abs(w_sum - 100.0) < 1e-6 else f"HBN: {raw:.2f} (Top %{w_sum:g} norm.)"
                self.comp_summary_lbl.configure(text=w_note)

            students_input = [StudentEntry(name="Öğrenci", raw_score=raw, final_score=f_score)]
        else:
            students_input = self._resolved_students()

        result = evaluate_bell_curve(self.config_obj, students_input, use_manual_stats=use_manual)
        self._last_result = result

        # Update KPI cards
        if use_manual and result.students:
            st = result.students[0]
            fg, bg = grade_color(st.letter)
            self.kpi_grade.set(
                st.letter,
                subtext=f"Katsayı: {st.gpa_point:.2f}  •  {st.status}",
                color=fg,
                bg=bg,
            )
            t_str = f"{st.t_score:.2f}" if st.t_score is not None else "-"
            z_str = f"{st.z_score:+.2f}" if st.z_score is not None else "-"
            pct_str = f"İlk %{st.percentile_top:.1f}" if st.percentile_top is not None else "-"
            self.kpi_scores.set(
                f"{st.raw_score:.2f}",
                subtext=f"T: {t_str}  |  Z: {z_str}  |  {pct_str}",
                color=COLORS["primary_dark"],
            )
            highlight_score: float | None = st.raw_score
            highlight_label = f"{st.raw_score:.1f} → {st.letter} (T={t_str})"
        else:
            # Class list summary or selected student
            sel = self._get_selected_graded_student(result)
            if sel is not None:
                fg, bg = grade_color(sel.letter)
                self.kpi_grade.set(
                    sel.letter,
                    subtext=f"{sel.name} • Katsayı: {sel.gpa_point:.2f}",
                    color=fg,
                    bg=bg,
                )
                t_str = f"{sel.t_score:.2f}" if sel.t_score is not None else "-"
                z_str = f"{sel.z_score:+.2f}" if sel.z_score is not None else "-"
                self.kpi_scores.set(
                    f"{sel.raw_score:.2f}",
                    subtext=f"T: {t_str}  |  Z: {z_str}  |  {sel.status}",
                    color=COLORS["primary_dark"],
                )
                highlight_score = sel.raw_score
                highlight_label = f"{sel.name}: {sel.raw_score:.1f} → {sel.letter}"
            else:
                self.kpi_grade.set(
                    f"{result.n_eligible}/{result.n_total}",
                    subtext="Çana Katılan / Toplam Öğrenci",
                    color=COLORS["text"],
                    bg=COLORS["card"],
                )
                pass_cnt = sum(
                    cnt for l, cnt in result.letter_counts.items()
                    if l not in self.config_obj.get_scale().failing_letters
                )
                pass_pct = (pass_cnt / max(1, result.n_total)) * 100.0 if result.n_total else 0.0
                self.kpi_scores.set(
                    f"%{pass_pct:.1f}",
                    subtext=f"Başarı Oranı ({pass_cnt}/{result.n_total} geçti)",
                    color=COLORS["success"],
                )
                highlight_score = None
                highlight_label = ""

        offset_txt = f" (Kayma: {result.t_offset:+g})" if result.effective_method == "yok_t_score" else ""
        self.kpi_stats.set(
            result.class_level_name,
            subtext=f"μ={result.mean:.2f} | σ={result.std_effective:.2f} | N={result.n_eligible}",
            color=COLORS["text"],
        )
        self.kpi_method.set(
            result.effective_method_label.split(" ")[0] + offset_txt,
            subtext=result.effective_method_label,
            color=COLORS["accent"],
        )

        # Banner warnings
        warnings: list[str] = []
        if result.fallback_reason:
            warnings.append(result.fallback_reason)
        if result.std_floor_applied:
            warnings.append(f"Ham σ ({result.std_raw:.2f}) alt sınırın altında → σ={result.std_effective:.2f} kullanıldı")
        if use_manual and result.students and result.students[0].note:
            warnings.append(result.students[0].note)

        if warnings:
            self.banner_lbl.configure(text="⚠  " + "   •   ".join(warnings))
            if not self.banner_lbl.winfo_ismapped():
                self.banner_lbl.pack(fill="x", pady=(0, 8), before=self.gpa_bridge)
        else:
            if self.banner_lbl.winfo_ismapped():
                self.banner_lbl.pack_forget()

        # Bell Curve Canvas
        hist = [s.raw_score for s in result.students if not s.absent] if not use_manual else []
        self.bell_canvas.set_data(
            result=result,
            config=self.config_obj,
            highlight_score=highlight_score,
            highlight_label=highlight_label,
            histogram_scores=hist,
        )

        # Boundaries Tree
        self.bounds_tree.delete(*self.bounds_tree.get_children())
        scale = self.config_obj.get_scale()
        for b in result.boundaries:
            lo_str = "0.00" if b.min_raw is None else f"{max(0.0, b.min_raw):.2f}"
            hi_str = "100.00" if b.max_raw is None else f"{min(100.0, b.max_raw):.2f}"
            if b.min_raw is not None and b.min_raw > 100.0:
                range_str = f">{100.0:.0f} (Teorik: {b.min_raw:.1f})"
            elif b.max_raw is not None and b.max_raw <= 0.0:
                range_str = f"<0 (Teorik: {b.max_raw:.1f})"
            else:
                range_str = f"{lo_str} – {hi_str}"

            status = "Geçti" if b.letter in scale.passing_letters else (
                "Koşullu" if b.letter in scale.conditional_letters else "Kaldı"
            )
            dist_str = f"{b.count} (%{b.percent:.1f})" if not use_manual else "-"
            self.bounds_tree.insert(
                "",
                "end",
                values=(b.letter, f"{b.gpa_point:.2f}", b.metric_label, range_str, status, dist_str),
            )

        # Class list Tree
        if not use_manual:
            self._populate_class_tree(result)

    def _update_component_weight_labels(self) -> None:
        self.comp_weight_labels["w_midterm"].configure(text=f"Ağırlık: %{self.config_obj.w_midterm:g}")
        self.comp_weight_labels["w_final"].configure(text=f"Ağırlık: %{self.config_obj.w_final:g}")
        self.comp_weight_labels["w_extra"].configure(text=f"Ağırlık: %{self.config_obj.w_extra:g}")
        if hasattr(self, "class_weight_lbl"):
            c = self.config_obj
            total = c.w_midterm + c.w_final + c.w_extra
            norm = "" if abs(total - 100.0) < 1e-6 else f"  (toplam %{total:g} → normalize edilir)"
            self.class_weight_lbl.configure(
                text=(
                    f"Ham not = Vize %{c.w_midterm:g} + Ödev %{c.w_extra:g} + Final %{c.w_final:g}{norm}   "
                    "•   Ağırlıklar: sağ panel › Temel & Barajlar › Sınav & Manuel Varsayılanlar"
                )
            )

    def _get_selected_graded_student(self, result: CurveResult):
        if self._selected_student_idx is not None and 0 <= self._selected_student_idx < len(result.students):
            return result.students[self._selected_student_idx]
        return None

    def _populate_class_tree(self, result: CurveResult) -> None:
        prev_sel = self._selected_student_idx
        self._populating_tree = True
        self.class_tree.delete(*self.class_tree.get_children())
        for idx, st in enumerate(result.students):
            src = self.students[idx] if idx < len(self.students) else None
            mid_txt = f"{src.midterm:g}" if src is not None and src.midterm is not None else "-"
            ext_txt = f"{src.extra:g}" if src is not None and src.extra is not None else "-"
            self.class_tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    idx + 1,
                    st.name,
                    mid_txt,
                    ext_txt,
                    f"{st.final_score:.1f}" if st.final_score is not None else "-",
                    f"{st.raw_score:.2f}",
                    "Evet" if st.included_in_stats else "Hayır",
                    f"{st.z_score:+.2f}" if st.z_score is not None else "-",
                    f"{st.t_score:.2f}" if st.t_score is not None else "-",
                    f"%{st.percentile_top:.1f}" if st.percentile_top is not None else "-",
                    st.letter,
                    st.status,
                    st.note,
                ),
            )
        try:
            if prev_sel is not None and 0 <= prev_sel < len(result.students):
                self.class_tree.selection_set(str(prev_sel))
                self.class_tree.see(str(prev_sel))
        finally:
            self._populating_tree = False

    def _on_student_select(self, _event: tk.Event) -> None:
        # Ignore selection events caused by programmatic table refresh (prevents recursion/freeze)
        if getattr(self, "_populating_tree", False):
            return
        sel = self.class_tree.selection()
        new_idx = int(sel[0]) if sel else None
        if new_idx == self._selected_student_idx:
            return
        self._selected_student_idx = new_idx
        if self._last_result is not None and self.data_mode_var.get() == "class_list":
            self.recalculate()

    # ------------------------------------------------------------------ Class List Operations
    def _resolved_students(self) -> list[StudentEntry]:
        """Return students with raw_score computed from Vize/Ödev/Final using the current weights."""
        cfg = self.config_obj
        resolved: list[StudentEntry] = []
        for s in self.students:
            if s.uses_components:
                raw, _ = compute_raw_score(
                    s.midterm or 0.0,
                    s.final_score or 0.0,
                    s.extra or 0.0,
                    cfg.w_midterm,
                    cfg.w_final,
                    cfg.w_extra,
                    cfg.rounding_mode,
                )
            else:
                raw = s.raw_score
            resolved.append(
                StudentEntry(
                    name=s.name,
                    raw_score=raw,
                    final_score=s.final_score,
                    absent=s.absent,
                    midterm=s.midterm,
                    extra=s.extra,
                )
            )
        return resolved

    @staticmethod
    def _to_num(token: str) -> float | None:
        try:
            return max(0.0, min(100.0, float(token.strip().replace(",", "."))))
        except ValueError:
            return None

    def _parse_tokens(self, tokens: list[str], default_name: str) -> StudentEntry | None:
        """Trailing numbers: 1 -> ham not, 2 -> vize+final, 3 -> vize+ödev+final. Rest is the name."""
        tokens = [t.strip() for t in tokens if t.strip() != ""]
        nums: list[float] = []
        while tokens:
            val = self._to_num(tokens[-1])
            if val is None:
                break
            nums.insert(0, val)
            tokens.pop()
        if not nums:
            return None
        name = " ".join(tokens) or default_name
        nums = nums[-3:]
        if len(nums) == 1:
            return StudentEntry(name=name, raw_score=nums[0])
        if len(nums) == 2:
            return StudentEntry(name=name, raw_score=0.0, final_score=nums[1], midterm=nums[0], extra=0.0)
        return StudentEntry(name=name, raw_score=0.0, final_score=nums[2], midterm=nums[0], extra=nums[1])

    def _generate_sample_students(self, seed: int | None = None) -> list[StudentEntry]:
        rng = random.Random(seed)
        sample: list[StudentEntry] = []
        for i in range(1, 46):
            ability = rng.gauss(56.0, 15.0)
            mid = max(0.0, min(100.0, ability + rng.gauss(0.0, 8.0)))
            fin = max(0.0, min(100.0, ability + rng.gauss(2.0, 9.0)))
            ext = max(0.0, min(100.0, ability + rng.gauss(10.0, 12.0)))
            sample.append(
                StudentEntry(
                    name=f"Öğrenci {i:02d}",
                    raw_score=0.0,
                    final_score=round(fin, 1),
                    midterm=round(mid, 1),
                    extra=round(ext, 1),
                )
            )
        return sample

    def _load_sample_class(self) -> None:
        self.students = self._generate_sample_students()
        self._selected_student_idx = None
        self.recalculate()

    def _add_student_from_form(self) -> None:
        mid = self._to_num(self.stu_mid_var.get())
        fin = self._to_num(self.stu_final_var.get())
        ext_txt = self.stu_extra_var.get().strip()
        ext = self._to_num(ext_txt) if ext_txt else 0.0
        absent = self.stu_absent_var.get()
        if not absent and (mid is None or fin is None or ext is None):
            messagebox.showwarning(
                "Geçersiz Not",
                "Vize ve Final 0-100 arasında sayı olmalıdır (Ödev boş bırakılırsa 0 sayılır).",
            )
            return

        name = self.stu_name_var.get().strip() or f"Öğrenci {len(self.students) + 1:02d}"
        self.students.append(
            StudentEntry(
                name=name,
                raw_score=0.0,
                final_score=fin,
                absent=absent,
                midterm=mid if mid is not None else 0.0,
                extra=ext if ext is not None else 0.0,
            )
        )
        self.stu_name_var.set("")
        self._selected_student_idx = len(self.students) - 1
        self.recalculate()

    def _delete_selected_student(self) -> None:
        sel = self.class_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.students):
            self.students.pop(idx)
            self._selected_student_idx = None
            self.recalculate()

    def _clear_students(self) -> None:
        self.students.clear()
        self._selected_student_idx = None
        self.recalculate()

    def _open_bulk_paste_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Toplu Not Yapıştır")
        dlg.geometry("500x420")
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg.configure(bg=COLORS["card"], padx=14, pady=12)

        tk.Label(
            dlg,
            text=(
                "Her satıra bir öğrenci yazın (ayıracı: ; veya Tab veya boşluk). Sondaki sayılar:\n"
                "• 3 sayı:  Ad; Vize; Ödev; Final      örn: Zeynep; 60; 85; 45\n"
                "• 2 sayı:  Ad; Vize; Final (Ödev = 0)   örn: Ahmet; 55; 74\n"
                "• 1 sayı:  Ad; Ham not (doğrudan)      örn: Ayşe; 68.5\n"
                "Ad yoksa otomatik verilir. Ağırlıklar parametrelerden seçilir."
            ),
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            justify="left",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(0, 8))

        txt = tk.Text(dlg, height=13, font=("Consolas", 9), relief="solid", bd=1)
        txt.pack(fill="both", expand=True, pady=(0, 8))

        replace_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(dlg, text="Mevcut listeyi değiştir (işaretli değilse ekler)", variable=replace_var).pack(anchor="w")

        btns = tk.Frame(dlg, bg=COLORS["card"], pady=6)
        btns.pack(fill="x")

        def apply_paste() -> None:
            raw_text = txt.get("1.0", "end").strip()
            if not raw_text:
                dlg.destroy()
                return
            parsed: list[StudentEntry] = []
            base_idx = 1 if replace_var.get() else len(self.students) + 1
            for line in raw_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if ";" in line:
                    tokens = line.split(";")
                elif "\t" in line:
                    tokens = line.split("\t")
                else:
                    tokens = line.split()
                entry = self._parse_tokens(tokens, f"Öğrenci {base_idx + len(parsed):02d}")
                if entry is not None:
                    parsed.append(entry)

            if not parsed:
                messagebox.showwarning("Ayrıştırma Hatası", "Geçerli sayısal not bulunamadı.", parent=dlg)
                return
            if replace_var.get():
                self.students = parsed
            else:
                self.students.extend(parsed)
            self._selected_student_idx = None
            self.recalculate()
            dlg.destroy()

        ttk.Button(btns, text="İptal", command=dlg.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btns, text="Uygula", style="Primary.TButton", command=apply_paste).pack(side="right")

    def _parse_csv_rows(self, rows: list[list[str]]) -> list[StudentEntry]:
        """Parse CSV rows, supporting both header-mapped tables and simple trailing-number rows."""
        non_empty = [r for r in rows if any(c.strip() for c in r)]
        if not non_empty:
            return []

        first_lower = [c.strip().lower() for c in non_empty[0]]
        header_keywords = ("ad", "öğrenci", "ogrenci", "isim", "vize", "final", "ödev", "odev", "ham", "hbn")
        has_header = any(any(k in col for k in header_keywords) for col in first_lower)

        if has_header:
            def find_col(*patterns: str) -> int | None:
                for pat in patterns:
                    for idx, col in enumerate(first_lower):
                        if pat in col:
                            return idx
                return None

            idx_name = find_col("ad-soyad", "ad", "öğrenci", "ogrenci", "isim", "name")
            idx_mid = find_col("1. vize", "vize")
            idx_ext = find_col("2. vize", "ödev", "odev", "quiz", "proje")
            idx_fin = find_col("final")
            idx_raw = find_col("ham not", "hbn", "ham")

            imported: list[StudentEntry] = []
            for row in non_empty[1:]:
                def cell(idx: int | None) -> float | None:
                    if idx is None or idx >= len(row):
                        return None
                    return self._to_num(row[idx])

                name = row[idx_name].strip() if idx_name is not None and idx_name < len(row) and row[idx_name].strip() else f"Öğrenci {len(imported) + 1:02d}"
                mid = cell(idx_mid)
                ext = cell(idx_ext)
                fin = cell(idx_fin)
                raw = cell(idx_raw)

                if mid is not None or fin is not None:
                    imported.append(StudentEntry(
                        name=name,
                        raw_score=raw if raw is not None else 0.0,
                        final_score=fin,
                        midterm=mid if mid is not None else 0.0,
                        extra=ext if ext is not None else 0.0,
                    ))
                elif raw is not None:
                    imported.append(StudentEntry(name=name, raw_score=raw))
            return imported

        imported = []
        for row in non_empty:
            entry = self._parse_tokens(row, f"Öğrenci {len(imported) + 1:02d}")
            if entry is not None:
                imported.append(entry)
        return imported

    def _import_students_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="Sınıf Listesi CSV Seç",
            filetypes=[("CSV Dosyası", "*.csv"), ("Metin Dosyası", "*.txt"), ("Tüm Dosyalar", "*.*")],
        )
        if not path:
            return
        with open(path, "r", encoding="utf-8-sig") as f:
            sample = f.read(2048)
            f.seek(0)
            delim = ";" if sample.count(";") > sample.count(",") else ","
            rows = list(csv.reader(f, delimiter=delim))
        imported = self._parse_csv_rows(rows)
        if not imported:
            messagebox.showwarning("İçe Aktarma", "CSV dosyasında geçerli öğrenci notu bulunamadı.\nBiçim: Ad; Vize; Ödev; Final")
            return
        self.students = imported
        self._selected_student_idx = None
        self.recalculate()

    def _export_students_csv(self) -> None:
        if self._last_result is None or not self._last_result.students:
            messagebox.showinfo("Dışa Aktar", "Dışa aktarılacak öğrenci yok.")
            return
        path = filedialog.asksaveasfilename(
            title="Sonuçları CSV Olarak Kaydet",
            defaultextension=".csv",
            filetypes=[("CSV Dosyası", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Öğrenci", "Vize", "Ödev", "Final", "Ham Not (HBN)", "Çana Dahil", "Z-Skoru", "T-Skoru", "İlk %", "Harf Notu", "Katsayı", "Durum", "Açıklama"])
            for idx, st in enumerate(self._last_result.students):
                src = self.students[idx] if idx < len(self.students) else None
                writer.writerow([
                    st.name,
                    f"{src.midterm:g}" if src is not None and src.midterm is not None else "",
                    f"{src.extra:g}" if src is not None and src.extra is not None else "",
                    f"{st.final_score:g}" if st.final_score is not None else "",
                    f"{st.raw_score:.2f}",
                    "Evet" if st.included_in_stats else "Hayır",
                    f"{st.z_score:.3f}" if st.z_score is not None else "",
                    f"{st.t_score:.2f}" if st.t_score is not None else "",
                    f"{st.percentile_top:.2f}" if st.percentile_top is not None else "",
                    st.letter,
                    f"{st.gpa_point:.2f}",
                    st.status,
                    st.note,
                ])
        messagebox.showinfo("Başarılı", "Sınıf sonuçları CSV olarak kaydedildi.")

    # ------------------------------------------------------------------ Bridge & JSON Profile
    def _send_current_grade_to_gpa(self) -> None:
        if self._last_result is None or not self._last_result.students:
            messagebox.showinfo("Bilgi", "Önce bir öğrenci notu hesaplayın.")
            return
        if self.data_mode_var.get() == "manual":
            target = self._last_result.students[0]
        else:
            target = self._get_selected_graded_student(self._last_result)
            if target is None:
                messagebox.showinfo("Seçim Gerekli", "Sınıf listesi modunda GPA'ya aktarmak için tablodan bir öğrenci seçin.")
                return
        try:
            credits = max(0.5, float(self.send_course_credit_var.get().strip().replace(",", ".")))
        except ValueError:
            credits = 4.0
        name = self.send_course_name_var.get().strip() or "Çan Dersi"
        self.on_send_to_gpa(name, credits, target.letter)

    def _save_config_json(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Çan Parametre Profilini Kaydet",
            defaultextension=".json",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if not path:
            return
        payload = {
            "scalars": {spec.key: getattr(self.config_obj, spec.key) for spec in PARAM_SPECS},
            "yok_bands": [
                {"name": b.name, "min_mean": b.min_mean, "t_offset": b.t_offset}
                for b in self.config_obj.yok_bands
            ],
            "base_t_cutoffs": self.config_obj.base_t_cutoffs,
            "fixed_t_cutoffs": self.config_obj.fixed_t_cutoffs,
            "z_cutoffs": self.config_obj.z_cutoffs,
            "percentile_cutoffs": self.config_obj.percentile_cutoffs,
            "absolute_cutoffs": self.config_obj.absolute_cutoffs,
            "gpa_points": self.config_obj.gpa_points,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("Kaydedildi", "Çan parametreleri başarıyla kaydedildi.")

    def _load_config_json(self) -> None:
        path = filedialog.askopenfilename(
            title="Çan Parametre Profili Yükle",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            scalars = payload.get("scalars", {})
            for spec in PARAM_SPECS:
                if spec.key in scalars:
                    setattr(self.config_obj, spec.key, scalars[spec.key])
            self.config_obj.sync_scale_defaults(preserve_existing=False)
            if "yok_bands" in payload:
                self.config_obj.yok_bands = [
                    YokLevelBand(b["name"], float(b["min_mean"]), float(b["t_offset"]))
                    for b in payload["yok_bands"]
                ]
            for fn in ("base_t_cutoffs", "fixed_t_cutoffs", "z_cutoffs", "percentile_cutoffs", "absolute_cutoffs", "gpa_points"):
                if isinstance(payload.get(fn), dict):
                    getattr(self.config_obj, fn).update({k: float(v) for k, v in payload[fn].items()})
        except Exception as exc:
            messagebox.showerror("Yükleme Hatası", f"Profil okunamadı:\n{exc}")
            return

        self.refresh_all_controls()
        self.on_config_sync()
        self.recalculate()
