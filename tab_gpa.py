"""GPA / YANO / AGNO calculator tab with retakes, scale synchronization, and target GPA planner."""

from __future__ import annotations

import csv
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from grading_engine import calculate_gpa, calculate_required_gpa
from models import BellCurveConfig, GpaCourse, GRADE_SCALES
from theme import COLORS, grade_color
from widgets import CardFrame, MetricCard, ScrollableFrame, make_reset_button, style_reset_button


class GpaTab(tk.Frame):
    """Term GPA (YANO), Cumulative GPA (AGNO), retake replacement, and target GPA planner."""

    def __init__(
        self,
        parent: tk.Widget,
        config: BellCurveConfig,
        on_scale_changed_from_gpa: Callable[[], None],
        on_gpa_updated: Callable[[float, float], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.config_obj = config
        self.on_scale_changed_from_gpa = on_scale_changed_from_gpa
        self.on_gpa_updated = on_gpa_updated

        self._suppress = False
        self.courses: list[GpaCourse] = [
            GpaCourse("MAT101 Matematik I", 5.0, "BA", 3.5),
            GpaCourse("FIZ101 Fizik I", 4.0, "BB", 3.0),
            GpaCourse("BIL101 Programlama", 5.0, "AA", 4.0),
            GpaCourse("TUR101 Türk Dili", 2.0, "CB", 2.5),
        ]
        self._selected_idx: int | None = None

        # Vars
        self.prev_credits_var = tk.StringVar(value="0")
        self.prev_gpa_var = tk.StringVar(value="0.00")

        self.course_name_var = tk.StringVar(value="")
        self.course_credit_var = tk.StringVar(value="4")
        self.course_letter_var = tk.StringVar(value="AA")
        self.course_old_letter_var = tk.StringVar(value="Yok")

        self.scale_choice_var = tk.StringVar(value=self.config_obj.get_scale().name)
        self._gpa_point_widgets: dict[str, tuple[tk.StringVar, tk.Button, float]] = {}

        self.target_gpa_var = tk.StringVar(value="3.00")
        self.target_credits_var = tk.StringVar(value="30")
        self.target_base_mode_var = tk.StringVar(value="with_table")

        self._build_ui()
        self.sync_with_config()
        self.recalculate()

    # ------------------------------------------------------------------ UI Construction
    def _build_ui(self) -> None:
        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=10, pady=8)

        left_scroll = ScrollableFrame(paned, bg=COLORS["bg"], padx=2, pady=2)
        paned.add(left_scroll, weight=3)

        right_scroll = ScrollableFrame(paned, bg=COLORS["bg"], padx=2, pady=2)
        paned.add(right_scroll, weight=2)

        self._build_left(left_scroll.inner)
        self._build_right(right_scroll.inner)

    def _build_left(self, parent: tk.Widget) -> None:
        # 1. KPI Summary
        kpi_row = tk.Frame(parent, bg=COLORS["bg"])
        kpi_row.pack(fill="x", pady=(0, 8))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1, uniform="gkpi")

        self.kpi_term = MetricCard(kpi_row, "DÖNEM GPA (YANO)", "0.00", "Bu dönem")
        self.kpi_term.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.kpi_cum = MetricCard(kpi_row, "GENEL GPA (AGNO)", "0.00", "Toplam kümülatif")
        self.kpi_cum.grid(row=0, column=1, sticky="nsew", padx=(0, 6))

        self.kpi_standing = MetricCard(kpi_row, "AKADEMİK DURUM", "-", "Onur / Uyarı durumu")
        self.kpi_standing.grid(row=0, column=2, sticky="nsew", padx=(0, 6))

        self.kpi_extra = MetricCard(kpi_row, "KREDİ & TEKRAR", "-", "Toplam katkı puanı")
        self.kpi_extra.grid(row=0, column=3, sticky="nsew")

        # 2. Previous Cumulative Info Card
        prev_card = CardFrame(
            parent,
            title="Önceki Dönem Bilgileri (Opsiyonel Kümülatif AGNO)",
            subtitle="Sadece bu dönemi hesaplamak için 0 bırakın; genel AGNO için mevcut bilgilerinizi girin",
        )
        prev_card.pack(fill="x", pady=(0, 8))

        p_row = tk.Frame(prev_card.body, bg=COLORS["card"])
        p_row.pack(fill="x")

        tk.Label(p_row, text="Önceki Toplam Kredi:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).pack(side="left")
        sp_pc = ttk.Spinbox(
            p_row, textvariable=self.prev_credits_var, from_=0.0, to=400.0, increment=1.0, width=8,
            command=self.recalculate,
        )
        sp_pc.pack(side="left", padx=(6, 4))
        self._bind_live(sp_pc, self.recalculate)
        self.prev_cr_reset_btn = make_reset_button(
            p_row,
            command=lambda: self._reset_var(self.prev_credits_var, "0"),
            tooltip_text="Varsayılana döndür (0)",
        )
        self.prev_cr_reset_btn.pack(side="left", padx=(0, 16))

        tk.Label(p_row, text="Önceki AGNO:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).pack(side="left")
        sp_pg = ttk.Spinbox(
            p_row, textvariable=self.prev_gpa_var, from_=0.0, to=4.0, increment=0.05, width=8,
            command=self.recalculate,
        )
        sp_pg.pack(side="left", padx=(6, 4))
        self._bind_live(sp_pg, self.recalculate)
        self.prev_gpa_reset_btn = make_reset_button(
            p_row,
            command=lambda: self._reset_var(self.prev_gpa_var, "0.00"),
            tooltip_text="Varsayılana döndür (0.00)",
        )
        self.prev_gpa_reset_btn.pack(side="left")

        # 3. Course Add/Edit Card
        form_card = CardFrame(
            parent,
            title="Ders Ekle / Düzenle",
            subtitle="Alttan veya yükseltme için tekrarladığınız derslerde 'Eski Not' seçebilirsiniz",
        )
        form_card.pack(fill="x", pady=(0, 8))

        f_grid = tk.Frame(form_card.body, bg=COLORS["card"])
        f_grid.pack(fill="x")

        tk.Label(f_grid, text="Ders Adı / Kodu:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).grid(row=0, column=0, sticky="w")
        ent_name = ttk.Entry(f_grid, textvariable=self.course_name_var, width=20)
        ent_name.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 0))
        ent_name.bind("<Return>", lambda _e: self._add_course())

        tk.Label(f_grid, text="Kredi/AKTS:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).grid(row=0, column=1, sticky="w")
        ttk.Spinbox(
            f_grid, textvariable=self.course_credit_var, from_=0.5, to=30.0, increment=0.5, width=7
        ).grid(row=1, column=1, sticky="w", padx=(0, 8), pady=(2, 0))

        tk.Label(f_grid, text="Harf Notu:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).grid(row=0, column=2, sticky="w")
        self.letter_combo = ttk.Combobox(f_grid, textvariable=self.course_letter_var, state="readonly", width=11)
        self.letter_combo.grid(row=1, column=2, sticky="w", padx=(0, 8), pady=(2, 0))

        tk.Label(f_grid, text="Tekrar (Eski Not):", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).grid(row=0, column=3, sticky="w")
        self.old_letter_combo = ttk.Combobox(f_grid, textvariable=self.course_old_letter_var, state="readonly", width=9)
        self.old_letter_combo.grid(row=1, column=3, sticky="w", padx=(0, 10), pady=(2, 0))

        btn_box = tk.Frame(f_grid, bg=COLORS["card"])
        btn_box.grid(row=1, column=4, sticky="e")
        ttk.Button(btn_box, text="+ Ekle", style="Primary.TButton", command=self._add_course).pack(side="left", padx=(0, 4))
        ttk.Button(btn_box, text="Güncelle", command=self._update_selected_course).pack(side="left", padx=(0, 4))
        ttk.Button(btn_box, text="Temizle", command=self._clear_form).pack(side="left")

        f_grid.columnconfigure(0, weight=1)

        # 4. Courses Table
        list_card = CardFrame(
            parent,
            title="Dönem Ders Listesi",
            subtitle="Düzenlemek için satıra çift tıklayın; tekrar dersleri kümülatif AGNO'da eski notu günceller",
        )
        list_card.pack(fill="both", expand=True)

        toolbar = tk.Frame(list_card.body, bg=COLORS["card"])
        toolbar.pack(fill="x", pady=(0, 6))
        ttk.Button(toolbar, text="Örnek Dönem Yükle", command=self._load_sample_courses).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="JSON Kaydet", command=self._save_courses_json).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="JSON Yükle", command=self._load_courses_json).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="CSV Dışa Aktar", command=self._export_courses_csv).pack(side="left")
        ttk.Button(toolbar, text="Seçiliyi Sil", style="Danger.TButton", command=self._delete_selected_course).pack(side="right", padx=(5, 0))
        ttk.Button(toolbar, text="Tümünü Temizle", command=self._clear_all_courses).pack(side="right")

        cols = ("idx", "name", "credits", "letter", "points", "contrib", "retake", "status")
        tree_wrap = tk.Frame(list_card.body, bg=COLORS["card"])
        tree_wrap.pack(fill="both", expand=True)

        self.course_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=11)
        col_defs = {
            "idx": ("#", 34, "center"),
            "name": ("Ders Adı / Kodu", 160, "w"),
            "credits": ("Kredi", 60, "center"),
            "letter": ("Harf", 72, "center"),
            "points": ("Katsayı", 68, "center"),
            "contrib": ("Katkı Puanı", 84, "center"),
            "retake": ("Tekrar (Eski)", 95, "center"),
            "status": ("Durum", 85, "center"),
        }
        for c, (txt, w, anch) in col_defs.items():
            self.course_tree.heading(c, text=txt)
            self.course_tree.column(c, width=w, anchor=anch)

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.course_tree.yview)
        self.course_tree.configure(yscrollcommand=vsb.set)
        self.course_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.course_tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.course_tree.bind("<Double-1>", self._on_tree_double_click)

    def _build_right(self, parent: tk.Widget) -> None:
        # 1. Scale & Coefficients Card
        scale_card = CardFrame(
            parent,
            title="Not Ölçeği & Katsayılar",
            subtitle="Çan sekmesi ile ortak senkronize çalışır; her katsayı varsayılana dönebilir",
        )
        scale_card.pack(fill="x", pady=(0, 8))

        if scale_card.header_actions is not None:
            ttk.Button(
                scale_card.header_actions,
                text="Katsayıları Sıfırla ↺",
                command=self._reset_all_gpa_points,
            ).pack(side="right")

        sel_row = tk.Frame(scale_card.body, bg=COLORS["card"], pady=2)
        sel_row.pack(fill="x", pady=(0, 6))
        tk.Label(sel_row, text="Ölçek:", bg=COLORS["card"], font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 6))
        scale_cb = ttk.Combobox(
            sel_row,
            textvariable=self.scale_choice_var,
            values=[s.name for s in GRADE_SCALES.values()],
            state="readonly",
            width=30,
        )
        scale_cb.pack(side="left", fill="x", expand=True)
        scale_cb.bind("<<ComboboxSelected>>", self._on_scale_selected)

        self.gpa_points_box = tk.Frame(scale_card.body, bg=COLORS["card"])
        self.gpa_points_box.pack(fill="x")

        # 2. Target GPA Planner Card
        target_card = CardFrame(
            parent,
            title="Hedef GPA (AGNO) Planlayıcı",
            subtitle="İstediğiniz ortalamaya ulaşmak için gelecek dönemlerde kaç yapmalısınız?",
        )
        target_card.pack(fill="x", pady=(0, 8))

        row1 = tk.Frame(target_card.body, bg=COLORS["card"], pady=3)
        row1.pack(fill="x")
        tk.Label(row1, text="Hedef AGNO:", bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=18, anchor="w").pack(side="left")
        rbtn_tg = make_reset_button(
            row1,
            command=lambda: self._reset_var(self.target_gpa_var, "3.00"),
            tooltip_text="Varsayılana döndür (3.00)",
        )
        rbtn_tg.pack(side="right", padx=(4, 0))
        self.target_gpa_reset_btn = rbtn_tg
        sp_tg = ttk.Spinbox(
            row1, textvariable=self.target_gpa_var, from_=0.0, to=4.0, increment=0.05, width=8,
            justify="right", command=self.recalculate,
        )
        sp_tg.pack(side="right")
        self._bind_live(sp_tg, self.recalculate)

        row2 = tk.Frame(target_card.body, bg=COLORS["card"], pady=3)
        row2.pack(fill="x")
        tk.Label(row2, text="Alınacak Kredi:", bg=COLORS["card"], font=("Segoe UI", 8, "bold"), width=18, anchor="w").pack(side="left")
        rbtn_tc = make_reset_button(
            row2,
            command=lambda: self._reset_var(self.target_credits_var, "30"),
            tooltip_text="Varsayılana döndür (30)",
        )
        rbtn_tc.pack(side="right", padx=(4, 0))
        self.target_cr_reset_btn = rbtn_tc
        sp_tc = ttk.Spinbox(
            row2, textvariable=self.target_credits_var, from_=1.0, to=240.0, increment=1.0, width=8,
            justify="right", command=self.recalculate,
        )
        sp_tc.pack(side="right")
        self._bind_live(sp_tc, self.recalculate)

        base_row = tk.Frame(target_card.body, bg=COLORS["card"], pady=4)
        base_row.pack(fill="x")
        ttk.Radiobutton(
            base_row,
            text="Tablodaki dersler dahil mevcut AGNO",
            variable=self.target_base_mode_var,
            value="with_table",
            command=self.recalculate,
        ).pack(anchor="w")
        ttk.Radiobutton(
            base_row,
            text="Sadece önceki dönem AGNO'su baz al",
            variable=self.target_base_mode_var,
            value="prev_only",
            command=self.recalculate,
        ).pack(anchor="w")

        self.target_result_lbl = tk.Label(
            target_card.body,
            text="",
            bg=COLORS["primary_soft"],
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 9, "bold"),
            wraplength=340,
            justify="left",
            padx=10,
            pady=8,
            highlightbackground="#BFDBFE",
            highlightthickness=1,
        )
        self.target_result_lbl.pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------------ Sync & Helpers
    def _bind_live(self, widget: tk.Widget, cb: Callable[[], None]) -> None:
        widget.bind("<Return>", lambda _e: cb())
        widget.bind("<FocusOut>", lambda _e: cb())
        widget.bind("<KeyRelease>", lambda _e: cb())

    def _safe_float(self, var: tk.StringVar, fallback: float) -> float:
        try:
            return float(var.get().strip().replace(",", "."))
        except ValueError:
            return fallback

    def _reset_var(self, var: tk.StringVar, default_val: str) -> None:
        var.set(default_val)
        self.recalculate()

    def sync_with_config(self) -> None:
        """Refresh scale combo, grade dropdowns, and GPA coefficient rows from shared config."""
        self._suppress = True
        try:
            scale = self.config_obj.get_scale()
            self.scale_choice_var.set(scale.name)

            letter_values = list(scale.letters) + ["MU (Muaf)"]
            self.letter_combo.configure(values=letter_values)
            if self.course_letter_var.get() not in letter_values:
                self.course_letter_var.set(scale.letters[0])

            old_values = ["Yok"] + list(scale.letters)
            self.old_letter_combo.configure(values=old_values)
            if self.course_old_letter_var.get() not in old_values:
                self.course_old_letter_var.set("Yok")

            # Rebuild GPA point editor rows
            for child in self.gpa_points_box.winfo_children():
                child.destroy()
            self._gpa_point_widgets.clear()

            for letter in scale.letters:
                def_pt = scale.gpa_points[letter]
                cur_pt = self.config_obj.gpa_points.get(letter, def_pt)
                row = tk.Frame(self.gpa_points_box, bg=COLORS["card"], pady=2)
                row.pack(fill="x")

                fg, pill_bg = grade_color(letter)
                tk.Label(row, text=letter, bg=pill_bg, fg=fg, font=("Segoe UI", 8, "bold"), width=4).pack(side="left", padx=(0, 8))
                tk.Label(row, text="Katsayı:", bg=COLORS["card"], fg=COLORS["text_muted"], font=("Segoe UI", 8)).pack(side="left")

                var = tk.StringVar(value=f"{cur_pt:.2f}")
                rbtn = make_reset_button(
                    row,
                    command=lambda l=letter: self._reset_single_gpa_point(l),
                    tooltip_text=f"{letter} katsayısını varsayılana döndür ({def_pt:.2f})",
                )
                rbtn.pack(side="right", padx=(4, 0))

                sp = ttk.Spinbox(
                    row, textvariable=var, from_=0.0, to=4.0, increment=0.1, width=8,
                    justify="right", command=lambda l=letter, v=var: self._on_gpa_point_edit(l, v),
                )
                sp.pack(side="right")
                self._bind_live(sp, lambda l=letter, v=var: self._on_gpa_point_edit(l, v))
                style_reset_button(rbtn, abs(cur_pt - def_pt) > 1e-9)
                self._gpa_point_widgets[letter] = (var, rbtn, def_pt)

            # Update existing courses' points where applicable
            for c in self.courses:
                if not c.exempt and c.letter in self.config_obj.gpa_points:
                    c.points = self.config_obj.gpa_points[c.letter]
                if c.old_letter != "Yok" and c.old_letter in self.config_obj.gpa_points:
                    c.old_points = self.config_obj.gpa_points[c.old_letter]
        finally:
            self._suppress = False
        self.recalculate()

    def _on_scale_selected(self, _event: tk.Event) -> None:
        if self._suppress:
            return
        chosen_name = self.scale_choice_var.get()
        for key, sc in GRADE_SCALES.items():
            if sc.name == chosen_name:
                self.config_obj.grade_scale = key
                self.config_obj.sync_scale_defaults(preserve_existing=False)
                break
        self.sync_with_config()
        self.on_scale_changed_from_gpa()

    def _on_gpa_point_edit(self, letter: str, var: tk.StringVar) -> None:
        if self._suppress:
            return
        try:
            val = float(var.get().strip().replace(",", "."))
        except ValueError:
            return
        val = max(0.0, min(4.0, val))
        self.config_obj.gpa_points[letter] = val
        _, rbtn, def_pt = self._gpa_point_widgets[letter]
        style_reset_button(rbtn, abs(val - def_pt) > 1e-9)
        for c in self.courses:
            if not c.exempt and c.letter == letter:
                c.points = val
            if c.old_letter == letter:
                c.old_points = val
        self.on_scale_changed_from_gpa()
        self.recalculate()

    def _reset_single_gpa_point(self, letter: str) -> None:
        var, rbtn, def_pt = self._gpa_point_widgets[letter]
        self.config_obj.gpa_points[letter] = def_pt
        var.set(f"{def_pt:.2f}")
        style_reset_button(rbtn, False)
        self.sync_with_config()
        self.on_scale_changed_from_gpa()

    def _reset_all_gpa_points(self) -> None:
        self.config_obj.gpa_points = dict(self.config_obj.get_scale().gpa_points)
        self.sync_with_config()
        self.on_scale_changed_from_gpa()

    # ------------------------------------------------------------------ Public Bridge Method
    def add_external_course(self, name: str, credits: float, letter: str) -> None:
        """Receive a course graded by the Bell-Curve tab."""
        scale = self.config_obj.get_scale()
        if letter not in self.config_obj.gpa_points:
            letter = scale.lowest_letter
        pts = self.config_obj.gpa_points.get(letter, 0.0)
        self.courses.append(GpaCourse(name=name, credits=credits, letter=letter, points=pts))
        self.recalculate()

    # ------------------------------------------------------------------ Course CRUD
    def _build_course_from_form(self) -> GpaCourse | None:
        name = self.course_name_var.get().strip() or f"Ders {len(self.courses) + 1}"
        try:
            credits = float(self.course_credit_var.get().strip().replace(",", "."))
        except ValueError:
            messagebox.showwarning("Geçersiz Kredi", "Lütfen geçerli bir kredi/AKTS değeri girin.")
            return None
        if credits <= 0:
            messagebox.showwarning("Geçersiz Kredi", "Kredi 0'dan büyük olmalıdır.")
            return None

        letter_sel = self.course_letter_var.get()
        exempt = letter_sel.startswith("MU")
        letter = "MU" if exempt else letter_sel
        points = 0.0 if exempt else self.config_obj.gpa_points.get(letter, 0.0)

        old_letter = self.course_old_letter_var.get()
        old_points = None if old_letter == "Yok" else self.config_obj.gpa_points.get(old_letter, 0.0)
        return GpaCourse(
            name=name,
            credits=credits,
            letter=letter,
            points=points,
            old_letter=old_letter,
            old_points=old_points,
            exempt=exempt,
        )

    def _add_course(self) -> None:
        course = self._build_course_from_form()
        if course is None:
            return
        self.courses.append(course)
        self.course_name_var.set("")
        self.course_old_letter_var.set("Yok")
        self._selected_idx = len(self.courses) - 1
        self.recalculate()

    def _update_selected_course(self) -> None:
        if self._selected_idx is None or not (0 <= self._selected_idx < len(self.courses)):
            messagebox.showinfo("Bilgi", "Güncellemek için listeden bir ders seçin.")
            return
        course = self._build_course_from_form()
        if course is None:
            return
        self.courses[self._selected_idx] = course
        self.recalculate()

    def _delete_selected_course(self) -> None:
        sel = self.course_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.courses):
            self.courses.pop(idx)
            self._selected_idx = None
            self.recalculate()

    def _clear_all_courses(self) -> None:
        self.courses.clear()
        self._selected_idx = None
        self.recalculate()

    def _clear_form(self) -> None:
        self.course_name_var.set("")
        self.course_credit_var.set("4")
        self.course_old_letter_var.set("Yok")
        self._selected_idx = None

    def _on_tree_select(self, _event: tk.Event) -> None:
        if getattr(self, "_populating", False):
            return
        sel = self.course_tree.selection()
        self._selected_idx = int(sel[0]) if sel else None

    def _on_tree_double_click(self, _event: tk.Event) -> None:
        sel = self.course_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.courses):
            c = self.courses[idx]
            self._selected_idx = idx
            self.course_name_var.set(c.name)
            self.course_credit_var.set(f"{c.credits:g}")
            self.course_letter_var.set("MU (Muaf)" if c.exempt else c.letter)
            self.course_old_letter_var.set(c.old_letter)

    def _load_sample_courses(self) -> None:
        scale = self.config_obj.get_scale()
        l = scale.letters
        pick = lambda idx: l[min(idx, len(l) - 1)]
        samples = [
            ("MAT201 Diferansiyel Denklemler", 4.0, pick(1)),
            ("BIL202 Veri Yapıları", 5.0, pick(0)),
            ("EEM204 Devre Analizi", 4.0, pick(2)),
            ("IST201 Olasılık ve İstatistik", 3.0, pick(3)),
            ("ENG201 Akademik İngilizce", 3.0, pick(0)),
        ]
        self.courses = [
            GpaCourse(name, cr, lt, self.config_obj.gpa_points.get(lt, 0.0))
            for name, cr, lt in samples
        ]
        self._selected_idx = None
        self.recalculate()

    def _save_courses_json(self) -> None:
        path = filedialog.asksaveasfilename(
            title="GPA Ders Listesini Kaydet",
            defaultextension=".json",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if not path:
            return
        payload = {
            "prev_credits": self._safe_float(self.prev_credits_var, 0.0),
            "prev_gpa": self._safe_float(self.prev_gpa_var, 0.0),
            "courses": [
                {
                    "name": c.name,
                    "credits": c.credits,
                    "letter": c.letter,
                    "old_letter": c.old_letter,
                    "exempt": c.exempt,
                }
                for c in self.courses
            ],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("Kaydedildi", "Ders listesi JSON olarak kaydedildi.")

    def _load_courses_json(self) -> None:
        path = filedialog.askopenfilename(
            title="GPA Ders Listesi Yükle",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            self.prev_credits_var.set(f"{float(payload.get('prev_credits', 0.0)):g}")
            self.prev_gpa_var.set(f"{float(payload.get('prev_gpa', 0.0)):.2f}")
            loaded: list[GpaCourse] = []
            for item in payload.get("courses", []):
                lt = item["letter"]
                ex = bool(item.get("exempt", False))
                old_lt = item.get("old_letter", "Yok")
                loaded.append(
                    GpaCourse(
                        name=item["name"],
                        credits=float(item["credits"]),
                        letter=lt,
                        points=0.0 if ex else self.config_obj.gpa_points.get(lt, 0.0),
                        old_letter=old_lt,
                        old_points=None if old_lt == "Yok" else self.config_obj.gpa_points.get(old_lt, 0.0),
                        exempt=ex,
                    )
                )
            self.courses = loaded
            self._selected_idx = None
        except Exception as exc:
            messagebox.showerror("Yükleme Hatası", f"Dosya okunamadı:\n{exc}")
            return
        self.recalculate()

    def _export_courses_csv(self) -> None:
        if not self.courses:
            messagebox.showinfo("Bilgi", "Dışa aktarılacak ders yok.")
            return
        path = filedialog.asksaveasfilename(
            title="GPA Tablosunu CSV Olarak Kaydet",
            defaultextension=".csv",
            filetypes=[("CSV Dosyası", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Ders", "Kredi", "Harf Notu", "Katsayı", "Katkı Puanı", "Tekrar Eski Not"])
            for c in self.courses:
                pts = 0.0 if c.exempt else self.config_obj.gpa_points.get(c.letter, c.points)
                writer.writerow([
                    c.name,
                    f"{c.credits:g}",
                    c.letter,
                    "Muaf" if c.exempt else f"{pts:.2f}",
                    "-" if c.exempt else f"{c.credits * pts:.2f}",
                    c.old_letter,
                ])
        messagebox.showinfo("Başarılı", "Ders tablosu CSV olarak kaydedildi.")

    # ------------------------------------------------------------------ Recalculate
    def recalculate(self) -> None:
        prev_c = max(0.0, self._safe_float(self.prev_credits_var, 0.0))
        prev_g = max(0.0, min(4.0, self._safe_float(self.prev_gpa_var, 0.0)))

        style_reset_button(self.prev_cr_reset_btn, abs(prev_c) > 1e-9)
        style_reset_button(self.prev_gpa_reset_btn, abs(prev_g) > 1e-9)

        res = calculate_gpa(
            self.courses,
            prev_credits=prev_c,
            prev_gpa=prev_g,
            gpa_points=self.config_obj.gpa_points,
        )

        # KPI Updates
        self.kpi_term.set(
            f"{res.term_gpa:.2f}",
            subtext=f"{res.term_credits:g} kredi • {res.term_points:.2f} puan",
            color=COLORS["primary_dark"],
        )

        cum_color = (
            COLORS["success"] if res.cumulative_gpa >= 3.0 else
            (COLORS["primary_dark"] if res.cumulative_gpa >= 2.0 else COLORS["danger"])
        )
        self.kpi_cum.set(
            f"{res.cumulative_gpa:.2f}",
            subtext=f"Toplam {res.cumulative_credits:g} kredi",
            color=cum_color,
        )

        standing_bg = COLORS["card"]
        if res.cumulative_credits > 0:
            if res.cumulative_gpa >= 3.50:
                standing_bg = COLORS["success_soft"]
            elif res.cumulative_gpa >= 3.00:
                standing_bg = COLORS["primary_soft"]
            elif res.cumulative_gpa < 2.00:
                standing_bg = COLORS["danger_soft"]

        self.kpi_standing.set(
            res.academic_standing.split(" ")[0] if res.cumulative_credits > 0 else "-",
            subtext=res.academic_standing,
            color=cum_color if res.cumulative_credits > 0 else COLORS["text_muted"],
            bg=standing_bg,
        )

        self.kpi_extra.set(
            f"{res.cumulative_points:.1f} puan",
            subtext=f"Tekrar: {res.retake_count} ders • Muaf: {res.exempt_credits:g} kr",
            color=COLORS["text"],
        )

        # Populate Course Tree
        prev_sel = self._selected_idx
        self._populating = True
        self.course_tree.delete(*self.course_tree.get_children())
        scale = self.config_obj.get_scale()
        for idx, c in enumerate(self.courses):
            if c.exempt:
                pts_str = "-"
                contrib_str = "Muaf"
                status = "Muaf"
            else:
                pts = self.config_obj.gpa_points.get(c.letter, c.points)
                pts_str = f"{pts:.2f}"
                contrib_str = f"{c.credits * pts:.2f}"
                if c.letter in scale.passing_letters:
                    status = "Geçti"
                elif c.letter in scale.conditional_letters:
                    status = "Koşullu"
                else:
                    status = "Kaldı"
            self.course_tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    idx + 1,
                    c.name,
                    f"{c.credits:g}",
                    c.letter,
                    pts_str,
                    contrib_str,
                    c.old_letter,
                    status,
                ),
            )
        if prev_sel is not None and 0 <= prev_sel < len(self.courses):
            self.course_tree.selection_set(str(prev_sel))
        self._populating = False

        # Target GPA planner
        tg = max(0.0, min(4.0, self._safe_float(self.target_gpa_var, 3.0)))
        tc = max(1.0, self._safe_float(self.target_credits_var, 30.0))
        style_reset_button(self.target_gpa_reset_btn, abs(tg - 3.0) > 1e-9)
        style_reset_button(self.target_cr_reset_btn, abs(tc - 30.0) > 1e-9)

        if self.target_base_mode_var.get() == "with_table":
            base_c, base_g = res.cumulative_credits, res.cumulative_gpa
        else:
            base_c, base_g = prev_c, prev_g

        req = calculate_required_gpa(base_c, base_g, tg, tc)
        if req is None:
            self.target_result_lbl.configure(text="Kalan kredi 0'dan büyük olmalıdır.")
        elif req <= 0.0:
            self.target_result_lbl.configure(
                text=f"Tebrikler! Mevcut ortalamanız ({base_g:.2f}) ile kalan {tc:g} kredide 0.00 üstü bile hedef ({tg:.2f}) için yeterli.",
                bg=COLORS["success_soft"],
                fg=COLORS["success"],
                highlightbackground="#6EE7B7",
            )
        elif req > 4.0:
            max_possible = (base_c * base_g + tc * 4.0) / (base_c + tc)
            self.target_result_lbl.configure(
                text=(
                    f"Hedef {tg:.2f} için {req:.2f} ortalama gerekir (> 4.00).\n"
                    f"Kalan {tc:g} kredide tüm derslerden 4.00 alırsanız AGNO en fazla {max_possible:.2f} olur."
                ),
                bg=COLORS["danger_soft"],
                fg=COLORS["danger"],
                highlightbackground="#FCA5A5",
            )
        else:
            self.target_result_lbl.configure(
                text=f"Hedef {tg:.2f} AGNO için kalan {tc:g} kredide en az {req:.2f} dönem ortalaması yapmalısınız.",
                bg=COLORS["primary_soft"],
                fg=COLORS["primary_dark"],
                highlightbackground="#BFDBFE",
            )

        self.on_gpa_updated(res.term_gpa, res.cumulative_gpa)
