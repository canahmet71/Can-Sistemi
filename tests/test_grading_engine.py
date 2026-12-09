"""Unit and GUI smoke tests for the Bell-Curve and GPA calculator."""

from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from grading_engine import (
    academic_round,
    calculate_gpa,
    calculate_required_gpa,
    compute_raw_score,
    evaluate_bell_curve,
    predict_letter_for_score,
)
from models import BellCurveConfig, GpaCourse, PARAM_SPECS, StudentEntry


class TestGradingEngine(unittest.TestCase):
    def test_academic_round_half_up(self) -> None:
        self.assertEqual(academic_round(64.5, "round_int"), 65.0)
        self.assertEqual(academic_round(64.49, "round_int"), 64.0)
        self.assertEqual(academic_round(64.125, "round_2"), 64.13)
        self.assertEqual(academic_round(64.01, "ceil"), 65.0)
        self.assertAlmostEqual(academic_round(64.1234, "none"), 64.1234)

    def test_compute_raw_score_weighted(self) -> None:
        raw, w_sum = compute_raw_score(50.0, 80.0, 90.0, 40.0, 60.0, 0.0, "round_2")
        self.assertEqual(w_sum, 100.0)
        self.assertEqual(raw, 68.0)

        # Normalized when weights do not sum to 100
        raw2, w_sum2 = compute_raw_score(60.0, 80.0, 0.0, 20.0, 20.0, 0.0, "round_2")
        self.assertEqual(w_sum2, 40.0)
        self.assertEqual(raw2, 70.0)

    def test_yok_t_score_manual_stats_and_levels(self) -> None:
        cfg = BellCurveConfig()
        cfg.manual_mean = 55.0  # Ortanın Üstü -> t_offset = 0, AA=65, BA=60, BB=55, CB=50
        cfg.manual_std = 10.0
        # Raw 70 -> Z = +1.5 -> T = 65 -> AA
        res = evaluate_bell_curve(cfg, [StudentEntry("Ali", 70.0, 70.0)], use_manual_stats=True)
        self.assertEqual(res.class_level_name, "Ortanın Üstü")
        self.assertEqual(res.t_offset, 0.0)
        self.assertEqual(res.students[0].letter, "AA")
        self.assertAlmostEqual(res.students[0].t_score or 0.0, 65.0, places=4)

        # Lower class mean 40 -> Kötü -> t_offset = +6 -> AA=71, CB=56
        cfg.manual_mean = 40.0
        cfg.manual_std = 10.0
        # Raw 40 -> T = 50 -> CC=51, DC=46 -> DC!
        res2 = evaluate_bell_curve(cfg, [StudentEntry("Ali", 40.0, 40.0)], use_manual_stats=True)
        self.assertEqual(res2.class_level_name, "Kötü")
        self.assertEqual(res2.t_offset, 6.0)
        self.assertEqual(res2.students[0].letter, "DC")

    def test_bdal_and_final_baraj_exclusions(self) -> None:
        cfg = BellCurveConfig()
        cfg.hbn_min_limit = 20.0
        cfg.final_min_limit = 40.0
        cfg.min_students = 3
        students = [
            StudentEntry("LowHBN", 10.0, 50.0),    # Excluded by BDAL
            StudentEntry("LowFin", 55.0, 35.0),    # Excluded by Final baraj
            StudentEntry("S1", 50.0, 50.0),
            StudentEntry("S2", 60.0, 60.0),
            StudentEntry("S3", 70.0, 70.0),
        ]
        res = evaluate_bell_curve(cfg, students, use_manual_stats=False)
        self.assertEqual(res.n_total, 5)
        self.assertEqual(res.n_eligible, 3)
        self.assertEqual(res.n_excluded, 2)
        self.assertAlmostEqual(res.mean, 60.0, places=4)
        self.assertAlmostEqual(res.std_raw, 10.0, places=4)
        self.assertEqual(res.students[0].letter, "FF")
        self.assertEqual(res.students[1].letter, "FF")

    def test_min_students_and_high_mean_fallbacks(self) -> None:
        cfg = BellCurveConfig()
        cfg.min_students = 10
        cfg.manual_student_count = 6
        res = evaluate_bell_curve(cfg, [StudentEntry("A", 86.0, 86.0)], use_manual_stats=True)
        self.assertEqual(res.effective_method, "absolute")
        self.assertEqual(res.students[0].letter, "BA")

        cfg.manual_student_count = 30
        cfg.manual_mean = 82.0
        cfg.high_mean_absolute_cutoff = 80.0
        res2 = evaluate_bell_curve(cfg, [StudentEntry("A", 91.0, 91.0)], use_manual_stats=True)
        self.assertEqual(res2.effective_method, "absolute")
        self.assertEqual(res2.students[0].letter, "AA")

    def test_percentile_ties_and_post_curve_rules(self) -> None:
        cfg = BellCurveConfig()
        cfg.method = "percentile"
        cfg.min_students = 2
        cfg.hbn_min_limit = 0.0
        cfg.final_min_limit = 0.0
        # 10 students; top two tied at 90 -> avg_idx = 0.5 -> (1.0/10)*100 = 10% -> both AA
        students = [StudentEntry(f"S{i}", sc) for i, sc in enumerate([90, 90, 78, 70, 65, 60, 55, 50, 40, 30])]
        res = evaluate_bell_curve(cfg, students, use_manual_stats=False)
        self.assertEqual(res.students[0].letter, "AA")
        self.assertEqual(res.students[1].letter, "AA")

        # Post-curve: never_worse_than_absolute & passing_raw_floor & direct_aa
        cfg2 = BellCurveConfig()
        cfg2.manual_mean = 75.0
        cfg2.manual_std = 5.0
        cfg2.never_worse_than_absolute = True
        # Raw 90 has Z=+3 -> AA anyway; test raw 85 when mean is 78 -> Z=+1.4, T=64 (Mükemmel AA=59 -> AA),
        # try fixed_t_score with AA=75 so curve gives BA/BB while absolute 85 gives BA
        cfg2.method = "fixed_t_score"
        cfg2.fixed_t_cutoffs["AA"] = 80.0
        cfg2.fixed_t_cutoffs["BA"] = 70.0
        cfg2.fixed_t_cutoffs["BB"] = 60.0
        res3 = evaluate_bell_curve(cfg2, [StudentEntry("S", 85.0, 85.0)], use_manual_stats=True)
        # T = 50 + 10*(85-75)/5 = 70 -> BA, absolute 85 -> BA; if std=10, T=60 -> BB, abs=BA -> upgraded to BA!
        cfg2.manual_std = 10.0
        res4 = evaluate_bell_curve(cfg2, [StudentEntry("S", 85.0, 85.0)], use_manual_stats=True)
        self.assertEqual(res4.students[0].letter, "BA")
        self.assertEqual(predict_letter_for_score(85.0, res4, cfg2), "BA")

        cfg2.passing_raw_floor = 45.0
        cfg2.manual_mean = 25.0
        cfg2.manual_std = 5.0
        res5 = evaluate_bell_curve(cfg2, [StudentEntry("Low", 40.0, 40.0)], use_manual_stats=True)
        self.assertEqual(res5.students[0].letter, "FF")

    def test_param_reset_to_defaults(self) -> None:
        cfg = BellCurveConfig()
        for spec in PARAM_SPECS:
            if spec.kind == "float":
                setattr(cfg, spec.key, spec.min_val)
            elif spec.kind == "int":
                setattr(cfg, spec.key, int(spec.max_val))
            elif spec.kind == "bool":
                setattr(cfg, spec.key, not spec.default)
        cfg.yok_bands[0].t_offset = -20.0
        cfg.base_t_cutoffs["AA"] = 99.0
        cfg.reset_all()

        for spec in PARAM_SPECS:
            self.assertEqual(getattr(cfg, spec.key), spec.default)
        self.assertEqual(cfg.yok_bands[0].t_offset, -6.0)
        self.assertEqual(cfg.base_t_cutoffs["AA"], 65.0)

    def test_gpa_retakes_exempt_and_target(self) -> None:
        courses = [
            GpaCourse("Math", 4.0, "AA", 4.0),
            GpaCourse("Phys", 4.0, "BB", 3.0),
            GpaCourse("Gym", 2.0, "MU", 0.0, exempt=True),
        ]
        res = calculate_gpa(courses)
        self.assertAlmostEqual(res.term_credits, 8.0)
        self.assertAlmostEqual(res.term_gpa, 3.5)
        self.assertAlmostEqual(res.exempt_credits, 2.0)

        # Cumulative with retake: prev 20 credits at 2.50 = 50 pts.
        # Repeat a 4-credit course from FF (0.0) to AA (4.0): +16 pts, credits remain 20 + 4 (new Math) = 24
        courses2 = [
            GpaCourse("NewCourse", 4.0, "BB", 3.0),                          # +4 cr, +12 pts
            GpaCourse("Retake", 4.0, "AA", 4.0, old_letter="FF", old_points=0.0),  # +0 cr, +16 pts
        ]
        res2 = calculate_gpa(courses2, prev_credits=20.0, prev_gpa=2.50)
        self.assertAlmostEqual(res2.term_credits, 8.0)
        self.assertAlmostEqual(res2.term_gpa, 3.5)
        self.assertAlmostEqual(res2.cumulative_credits, 24.0)
        self.assertAlmostEqual(res2.cumulative_points, 50.0 + 12.0 + 16.0)
        self.assertAlmostEqual(res2.cumulative_gpa, 78.0 / 24.0)

        req = calculate_required_gpa(current_credits=30.0, current_gpa=2.5, target_gpa=3.0, upcoming_credits=30.0)
        self.assertAlmostEqual(req or 0.0, 3.5)


class TestGuiSmoke(unittest.TestCase):
    def test_app_views_resets_and_bridge(self) -> None:
        from app import CanSistemiApp

        app = CanSistemiApp()
        try:
            app.update()
            # Switch through all 3 views
            app._set_view("gpa")
            app.update()
            app._set_view("split")
            app.update()
            app._set_view("curve")
            app.update()

            # Switch to components mode & class list mode
            app.curve_tab.score_mode_var.set("components")
            app.curve_tab._on_score_mode_switch()
            app.curve_tab.data_mode_var.set("class_list")
            app.curve_tab._on_data_mode_switch()
            app.update()

            # Switch scale & reset all parameters
            app.curve_tab._on_param_changed("grade_scale", "intl_11")
            app.update()
            app.curve_tab.reset_all_parameters()
            app.update()
            self.assertEqual(app.config_obj.grade_scale, "tr_9")

            # Send course from Curve tab to GPA tab
            before_count = len(app.gpa_tab.courses)
            app.curve_tab.data_mode_var.set("manual")
            app.curve_tab._on_data_mode_switch()
            app.curve_tab._send_current_grade_to_gpa()
            app.update()
            self.assertEqual(len(app.gpa_tab.courses), before_count + 1)
        finally:
            app.destroy()


class TestClassListComponents(unittest.TestCase):
    def test_class_list_components(self) -> None:
        from app import CanSistemiApp

        app = CanSistemiApp()
        try:
            tab = app.curve_tab
            cfg = app.config_obj
            cfg.w_midterm, cfg.w_extra, cfg.w_final = 30.0, 20.0, 50.0
            tab.data_mode_var.set("class_list")
            tab._on_data_mode_switch()
            tab.students = [tab._parse_tokens(["Ali", "60", "80", "70"], "x"),
                            tab._parse_tokens(["Veli", "50", "70"], "y"),
                            tab._parse_tokens(["Ayse", "68,5"], "z")]
            tab.recalculate()
            app.update()
            res = tab._last_result
            self.assertAlmostEqual(res.students[0].raw_score, 0.3 * 60 + 0.2 * 80 + 0.5 * 70)
            self.assertAlmostEqual(res.students[1].raw_score, 0.3 * 50 + 0.5 * 70 + 0.0)
            self.assertAlmostEqual(res.students[2].raw_score, 68.5)
            # weights change -> raw recomputed live
            cfg.w_extra, cfg.w_midterm, cfg.w_final = 0.0, 40.0, 60.0
            tab.recalculate()
            self.assertAlmostEqual(tab._last_result.students[0].raw_score, 0.4 * 60 + 0.6 * 70)
        finally:
            app.destroy()


class TestAddStudent(unittest.TestCase):
    def test_add_student_no_freeze(self) -> None:
        from app import CanSistemiApp

        app = CanSistemiApp()
        try:
            tab = app.curve_tab
            tab.data_mode_var.set("class_list")
            tab._on_data_mode_switch()
            app.update()
            n = len(tab.students)
            tab.stu_name_var.set("Yeni")
            tab.stu_mid_var.set("70")
            tab.stu_final_var.set("80")
            for _ in range(3):
                tab._add_student_from_form()
                app.update()
            self.assertEqual(len(tab.students), n + 3)
            self.assertEqual(tab.class_tree.selection(), (str(n + 2),))
        finally:
            app.destroy()


class TestCsvHeaderImport(unittest.TestCase):
    def test_header_csv_import(self) -> None:
        from app import CanSistemiApp

        app = CanSistemiApp()
        try:
            rows = [
                ["AD-SOYAD", "1. Vize", "2. Vize", "Final", "Ham Not (HBN)", "Çana Dahil", "Z-Skoru", "T-Skoru", "İlk %", "Harf Notu", "Katsayı", "Durum", "Açıklama"],
                ["Emirhan Korkmaz", "97", "58", "20", "50.70", "Hayır", "-1.218", "37.82", "88.84", "FF", "0.00", "Kaldı", "Final barajı altı (< 35)"],
                ["Ferhat Aktaş", "88", "40", "63", "65.90", "Evet", "0.252", "52.52", "41.46", "CB", "2.50", "Geçti", ""],
            ]
            imported = app.curve_tab._parse_csv_rows(rows)
            self.assertEqual(len(imported), 2)
            self.assertEqual(imported[0].name, "Emirhan Korkmaz")
            self.assertEqual(imported[0].midterm, 97.0)
            self.assertEqual(imported[0].extra, 58.0)
            self.assertEqual(imported[0].final_score, 20.0)
            self.assertEqual(imported[1].name, "Ferhat Aktaş")
            self.assertEqual(imported[1].final_score, 63.0)
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
