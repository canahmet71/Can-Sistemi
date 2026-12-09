"""Pure mathematical calculation engine for Bell-Curve (Çan Sistemi) and GPA/AGNO."""

from __future__ import annotations

import math
from dataclasses import dataclass

from models import (
    BellCurveConfig,
    GpaCourse,
    GradeScalePreset,
    METHOD_LABELS,
    StudentEntry,
    YokLevelBand,
)


@dataclass
class GradeBoundary:
    letter: str
    min_raw: float | None
    max_raw: float | None
    min_metric: float | None  # T-score, Z-score, percentile, or raw threshold
    metric_label: str
    gpa_point: float
    count: int = 0
    percent: float = 0.0


@dataclass
class GradedStudent:
    name: str
    raw_score: float
    final_score: float | None
    absent: bool
    included_in_stats: bool
    z_score: float | None
    t_score: float | None
    percentile_top: float | None  # 0% = best, 100% = worst
    letter: str
    gpa_point: float
    status: str  # "Geçti", "Koşullu", "Kaldı", "Devamsız"
    note: str = ""


@dataclass
class CurveResult:
    mean: float
    std_raw: float
    std_effective: float
    std_floor_applied: bool
    n_total: int
    n_eligible: int
    n_excluded: int
    effective_method: str
    effective_method_label: str
    fallback_reason: str
    class_level_name: str
    t_offset: float
    metric_unit: str
    boundaries: list[GradeBoundary]
    students: list[GradedStudent]
    letter_counts: dict[str, int]


@dataclass
class GpaResult:
    term_credits: float
    term_points: float
    term_gpa: float
    cumulative_credits: float
    cumulative_points: float
    cumulative_gpa: float
    exempt_credits: float
    retake_count: int
    academic_standing: str


def academic_round(value: float, mode: str) -> float:
    """Apply configured academic rounding (half-up for integers)."""
    if mode == "none":
        return value
    if mode == "round_2":
        return math.floor(value * 100.0 + 0.5 + 1e-12) / 100.0
    if mode == "round_int":
        return float(math.floor(value + 0.5 + 1e-12))
    if mode == "ceil":
        return float(math.ceil(value - 1e-12))
    return value


def compute_raw_score(
    midterm: float,
    final: float,
    extra: float,
    w_midterm: float,
    w_final: float,
    w_extra: float,
    rounding_mode: str = "round_2",
) -> tuple[float, float]:
    """Compute weighted raw score and return (raw_score, weight_sum)."""
    w_sum = max(0.0, w_midterm) + max(0.0, w_final) + max(0.0, w_extra)
    if w_sum <= 0:
        return 0.0, 0.0
    weighted = (
        midterm * max(0.0, w_midterm)
        + final * max(0.0, w_final)
        + extra * max(0.0, w_extra)
    ) / w_sum
    return academic_round(weighted, rounding_mode), w_sum


def norm_pdf(x: float, mean: float, std: float) -> float:
    if std <= 0:
        return 0.0
    z = (x - mean) / std
    return math.exp(-0.5 * z * z) / (std * math.sqrt(2.0 * math.pi))


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_inv_cdf(p: float) -> float:
    """Invert standard normal CDF on (0, 1) via binary search."""
    if p <= 0.0:
        return -8.0
    if p >= 1.0:
        return 8.0
    lo, hi = -8.0, 8.0
    for _ in range(56):
        mid = 0.5 * (lo + hi)
        if norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def find_yok_band(mean: float, bands: list[YokLevelBand]) -> YokLevelBand:
    """Select matching YÖK class-level band ordered from highest min_mean to lowest."""
    ordered = sorted(bands, key=lambda b: b.min_mean, reverse=True)
    for band in ordered:
        if mean >= band.min_mean:
            return band
    return ordered[-1]


def _grade_status(letter: str, scale: GradeScalePreset, absent: bool = False) -> str:
    if absent:
        return "Devamsız"
    if letter in scale.passing_letters:
        return "Geçti"
    if letter in scale.conditional_letters:
        return "Koşullu"
    return "Kaldı"


def _grade_from_descending_cutoffs(
    value: float,
    cutoffs: dict[str, float],
    scale: GradeScalePreset,
) -> str:
    for letter in scale.cutoff_letters:
        if value >= cutoffs[letter] - 1e-9:
            return letter
    return scale.lowest_letter


def _grade_from_percentile_top(
    top_pct: float,
    cutoffs: dict[str, float],
    scale: GradeScalePreset,
) -> str:
    for letter in scale.cutoff_letters:
        if top_pct <= cutoffs[letter] + 1e-9:
            return letter
    return scale.lowest_letter


def _better_letter(a: str, b: str, scale: GradeScalePreset) -> str:
    return a if scale.letters.index(a) <= scale.letters.index(b) else b


def _apply_post_curve_rules(
    letter: str,
    raw_score: float,
    scale: GradeScalePreset,
    config: BellCurveConfig,
    existing_note: str,
) -> tuple[str, str]:
    notes = [existing_note] if existing_note else []

    if config.never_worse_than_absolute:
        abs_letter = _grade_from_descending_cutoffs(raw_score, config.absolute_cutoffs, scale)
        upgraded = _better_letter(letter, abs_letter, scale)
        if upgraded != letter:
            letter = upgraded
            notes.append("Mutlak koruma uygulandı")

    if config.direct_aa_enabled and raw_score >= config.direct_aa_threshold - 1e-9:
        top_letter = scale.letters[0]
        if letter != top_letter:
            letter = top_letter
            notes.append(f"Doğrudan {top_letter} (≥ {config.direct_aa_threshold:g})")

    if config.passing_raw_floor > 0 and raw_score < config.passing_raw_floor - 1e-9:
        if letter not in scale.failing_letters:
            letter = scale.lowest_letter
            notes.append(f"Geçme tabanı altı (< {config.passing_raw_floor:g})")

    return letter, "; ".join(notes)


def predict_letter_for_score(
    raw_score: float,
    result: CurveResult,
    config: BellCurveConfig,
) -> str:
    """Predict letter grade for a hypothetical raw score under an evaluated CurveResult."""
    scale = config.get_scale()
    if config.hbn_min_limit > 0 and raw_score < config.hbn_min_limit - 1e-9:
        return scale.lowest_letter

    letter = scale.lowest_letter
    for b in result.boundaries:
        lo = -999.0 if b.min_raw is None else b.min_raw
        if raw_score >= lo - 1e-9:
            letter = b.letter
            break

    letter, _ = _apply_post_curve_rules(
        letter=letter,
        raw_score=raw_score,
        scale=scale,
        config=config,
        existing_note="",
    )
    return letter


def _compute_theoretical_boundaries(
    effective_method: str,
    mean: float,
    std_eff: float,
    config: BellCurveConfig,
    scale: GradeScalePreset,
    t_offset: float,
) -> tuple[list[GradeBoundary], dict[str, float], str]:
    """Compute raw-score and metric cutoffs for every letter grade."""
    cutoffs_metric: dict[str, float] = {}
    raw_cutoffs: dict[str, float] = {}

    if effective_method == "yok_t_score":
        metric_unit = "T-Skoru"
        for letter in scale.cutoff_letters:
            t_cut = config.base_t_cutoffs[letter] + t_offset
            cutoffs_metric[letter] = t_cut
            raw_cutoffs[letter] = mean + ((t_cut - config.t_mean) / config.t_scale) * std_eff
    elif effective_method == "fixed_t_score":
        metric_unit = "T-Skoru"
        for letter in scale.cutoff_letters:
            t_cut = config.fixed_t_cutoffs[letter]
            cutoffs_metric[letter] = t_cut
            raw_cutoffs[letter] = mean + ((t_cut - config.t_mean) / config.t_scale) * std_eff
    elif effective_method == "z_score":
        metric_unit = "Z-Skoru"
        for letter in scale.cutoff_letters:
            z_cut = config.z_cutoffs[letter]
            cutoffs_metric[letter] = z_cut
            raw_cutoffs[letter] = mean + z_cut * std_eff
    elif effective_method == "percentile":
        metric_unit = "İlk %"
        for letter in scale.cutoff_letters:
            top_pct = max(0.01, min(99.99, config.percentile_cutoffs[letter]))
            cutoffs_metric[letter] = config.percentile_cutoffs[letter]
            z_cut = norm_inv_cdf(1.0 - top_pct / 100.0)
            raw_cutoffs[letter] = mean + z_cut * std_eff
    else:  # absolute
        metric_unit = "Ham Not"
        for letter in scale.cutoff_letters:
            abs_cut = config.absolute_cutoffs[letter]
            cutoffs_metric[letter] = abs_cut
            raw_cutoffs[letter] = abs_cut

    boundaries: list[GradeBoundary] = []
    prev_raw: float | None = 100.0
    for letter in scale.letters:
        point = config.gpa_points.get(letter, 0.0)
        if letter == scale.lowest_letter:
            boundaries.append(
                GradeBoundary(
                    letter=letter,
                    min_raw=0.0,
                    max_raw=prev_raw,
                    min_metric=None,
                    metric_label="Altı",
                    gpa_point=point,
                )
            )
        else:
            r_cut = raw_cutoffs[letter]
            m_cut = cutoffs_metric[letter]
            label_prefix = "İlk %" if effective_method == "percentile" else "≥ "
            metric_str = (
                f"İlk %{m_cut:g}"
                if effective_method == "percentile"
                else f"{label_prefix}{m_cut:.2f}"
            )
            boundaries.append(
                GradeBoundary(
                    letter=letter,
                    min_raw=r_cut,
                    max_raw=prev_raw,
                    min_metric=m_cut,
                    metric_label=metric_str,
                    gpa_point=point,
                )
            )
            prev_raw = r_cut

    return boundaries, cutoffs_metric, metric_unit


def _compute_empirical_top_percentiles(
    students: list[tuple[int, float]],
) -> dict[int, float]:
    """Return average-rank top percentile (0..100) per original index, preserving ties."""
    n = len(students)
    if n == 0:
        return {}
    ordered = sorted(students, key=lambda item: item[1], reverse=True)
    result: dict[int, float] = {}
    i = 0
    while i < n:
        j = i
        score = ordered[i][1]
        while j + 1 < n and abs(ordered[j + 1][1] - score) < 1e-9:
            j += 1
        avg_idx = 0.5 * (i + j)
        top_pct = ((avg_idx + 0.5) / n) * 100.0
        for k in range(i, j + 1):
            result[ordered[k][0]] = top_pct
        i = j + 1
    return result


def evaluate_bell_curve(
    config: BellCurveConfig,
    students: list[StudentEntry],
    use_manual_stats: bool = False,
) -> CurveResult:
    """Evaluate bell-curve grading for manual statistics or a full student list."""
    scale = config.get_scale()

    # Pre-round raw scores according to config
    processed: list[tuple[StudentEntry, float, bool, str]] = []
    eligible_scores: list[float] = []
    eligible_indices: list[tuple[int, float]] = []

    for idx, stu in enumerate(students):
        raw = academic_round(stu.raw_score, config.rounding_mode)
        raw = max(0.0, min(100.0, raw))
        excluded_reason = ""
        included = True

        if stu.absent:
            included = False
            excluded_reason = "Devamsız / Girmedi"
        elif config.final_min_limit > 0 and stu.final_score is not None and stu.final_score < config.final_min_limit - 1e-9:
            excluded_reason = f"Final barajı altı (< {config.final_min_limit:g})"
            if not config.include_final_fail_in_stats:
                included = False
        elif config.hbn_min_limit > 0 and raw < config.hbn_min_limit - 1e-9:
            included = False
            excluded_reason = f"Alt limit (BDAL) altı (< {config.hbn_min_limit:g})"

        processed.append((stu, raw, included, excluded_reason))
        if included and not stu.absent:
            eligible_scores.append(raw)
            eligible_indices.append((idx, raw))

    n_total = len(students)
    if use_manual_stats:
        mean = float(config.manual_mean)
        std_raw = float(config.manual_std)
        n_eligible = int(config.manual_student_count)
        n_excluded = 0
    else:
        n_eligible = len(eligible_scores)
        n_excluded = n_total - n_eligible
        if n_eligible > 0:
            mean = sum(eligible_scores) / n_eligible
            denom = n_eligible - config.ddof
            if denom > 0:
                var = sum((x - mean) ** 2 for x in eligible_scores) / denom
                std_raw = math.sqrt(var)
            else:
                std_raw = 0.0
        else:
            mean = float(config.manual_mean)
            std_raw = 0.0

    std_floor_applied = std_raw < config.min_std
    std_effective = max(std_raw, config.min_std, 1e-6)

    # Determine effective method (checking min_students & high_mean_absolute_cutoff)
    effective_method = config.method
    fallback_reason = ""

    if config.method != "absolute":
        if not use_manual_stats and n_eligible == 0:
            effective_method = "absolute"
            fallback_reason = "İstatistiğe katılan öğrenci yok → Mutlak Değerlendirme"
        elif config.min_students > 0 and n_eligible < config.min_students:
            effective_method = "absolute"
            fallback_reason = (
                f"Katılan öğrenci ({n_eligible}) < Min. Sınır ({config.min_students}) → Mutlak Değerlendirme"
            )
        elif (
            config.method == "yok_t_score"
            and config.high_mean_absolute_cutoff > 0
            and mean >= config.high_mean_absolute_cutoff - 1e-9
        ):
            effective_method = "absolute"
            fallback_reason = (
                f"Sınıf ortalaması ({mean:.2f}) ≥ {config.high_mean_absolute_cutoff:g} (Üstün Başarı) → Mutlak Değerlendirme"
            )

    class_level_name = "-"
    t_offset = 0.0
    if effective_method == "yok_t_score":
        band = find_yok_band(mean, config.yok_bands)
        class_level_name = band.name
        t_offset = band.t_offset
    elif effective_method == "absolute" and config.high_mean_absolute_cutoff > 0 and mean >= config.high_mean_absolute_cutoff - 1e-9:
        class_level_name = "Üstün Başarı (Mutlak)"

    boundaries, cutoffs_metric, metric_unit = _compute_theoretical_boundaries(
        effective_method=effective_method,
        mean=mean,
        std_eff=std_effective,
        config=config,
        scale=scale,
        t_offset=t_offset,
    )

    empirical_pcts = (
        {}
        if use_manual_stats
        else _compute_empirical_top_percentiles(eligible_indices)
    )

    graded_students: list[GradedStudent] = []
    letter_counts: dict[str, int] = {letter: 0 for letter in scale.letters}

    for idx, (stu, raw, included, excluded_reason) in enumerate(processed):
        if stu.absent:
            letter = scale.lowest_letter
            graded_students.append(
                GradedStudent(
                    name=stu.name,
                    raw_score=raw,
                    final_score=stu.final_score,
                    absent=True,
                    included_in_stats=False,
                    z_score=None,
                    t_score=None,
                    percentile_top=None,
                    letter=letter,
                    gpa_point=config.gpa_points.get(letter, 0.0),
                    status="Devamsız",
                    note=excluded_reason,
                )
            )
            letter_counts[letter] = letter_counts.get(letter, 0) + 1
            continue

        z_val = (raw - mean) / std_effective
        t_val_raw = config.t_mean + config.t_scale * z_val
        t_val = academic_round(t_val_raw, config.rounding_mode) if config.round_t_score else t_val_raw

        if idx in empirical_pcts:
            top_pct: float | None = empirical_pcts[idx]
        else:
            top_pct = (1.0 - norm_cdf(z_val)) * 100.0

        # Check mandatory fail bars first
        forced_fail = False
        if config.final_min_limit > 0 and stu.final_score is not None and stu.final_score < config.final_min_limit - 1e-9:
            forced_fail = True
        elif config.hbn_min_limit > 0 and raw < config.hbn_min_limit - 1e-9:
            forced_fail = True

        if forced_fail:
            letter = scale.lowest_letter
            note = excluded_reason
        else:
            if effective_method in ("yok_t_score", "fixed_t_score"):
                letter = _grade_from_descending_cutoffs(t_val, cutoffs_metric, scale)
            elif effective_method == "z_score":
                letter = _grade_from_descending_cutoffs(z_val, cutoffs_metric, scale)
            elif effective_method == "percentile":
                letter = _grade_from_percentile_top(top_pct, cutoffs_metric, scale)
            else:
                letter = _grade_from_descending_cutoffs(raw, cutoffs_metric, scale)

            letter, note = _apply_post_curve_rules(
                letter=letter,
                raw_score=raw,
                scale=scale,
                config=config,
                existing_note=excluded_reason,
            )

        letter_counts[letter] = letter_counts.get(letter, 0) + 1
        graded_students.append(
            GradedStudent(
                name=stu.name,
                raw_score=raw,
                final_score=stu.final_score,
                absent=False,
                included_in_stats=included,
                z_score=z_val,
                t_score=t_val,
                percentile_top=top_pct,
                letter=letter,
                gpa_point=config.gpa_points.get(letter, 0.0),
                status=_grade_status(letter, scale),
                note=note,
            )
        )

    total_graded = max(1, len(graded_students))
    for boundary in boundaries:
        cnt = letter_counts.get(boundary.letter, 0)
        boundary.count = cnt
        boundary.percent = (cnt / total_graded) * 100.0 if graded_students else 0.0

    return CurveResult(
        mean=mean,
        std_raw=std_raw,
        std_effective=std_effective,
        std_floor_applied=std_floor_applied,
        n_total=n_total,
        n_eligible=n_eligible,
        n_excluded=n_excluded,
        effective_method=effective_method,
        effective_method_label=METHOD_LABELS.get(effective_method, effective_method),
        fallback_reason=fallback_reason,
        class_level_name=class_level_name,
        t_offset=t_offset,
        metric_unit=metric_unit,
        boundaries=boundaries,
        students=graded_students,
        letter_counts=letter_counts,
    )


def academic_standing_label(gpa: float, credits: float) -> str:
    if credits <= 0:
        return "Ders Girilmedi"
    if gpa >= 3.50:
        return "Yüksek Onur Öğrencisi"
    if gpa >= 3.00:
        return "Onur Öğrencisi"
    if gpa >= 2.00:
        return "Başarılı / Normal"
    return "Akademik Uyarı / Sınamalı Riski"


def calculate_gpa(
    courses: list[GpaCourse],
    prev_credits: float = 0.0,
    prev_gpa: float = 0.0,
    gpa_points: dict[str, float] | None = None,
) -> GpaResult:
    """Compute term YANO and cumulative AGNO, supporting retakes and exempt courses."""
    term_credits = 0.0
    term_points = 0.0
    exempt_credits = 0.0
    retake_count = 0

    prev_c = max(0.0, float(prev_credits))
    prev_g = max(0.0, float(prev_gpa))
    cum_credits = prev_c
    cum_points = prev_c * prev_g

    for c in courses:
        cr = max(0.0, float(c.credits))
        if cr <= 0:
            continue
        if c.exempt:
            exempt_credits += cr
            continue

        pts = gpa_points.get(c.letter, c.points) if gpa_points else c.points
        term_credits += cr
        term_points += cr * pts

        if c.old_letter and c.old_letter != "Yok":
            retake_count += 1
            old_pts = (
                gpa_points.get(c.old_letter, c.old_points if c.old_points is not None else 0.0)
                if gpa_points
                else (c.old_points if c.old_points is not None else 0.0)
            )
            if prev_c > 0:
                # Old grade is already inside previous credits; replace only quality-point delta
                cum_points += cr * (pts - old_pts)
            else:
                # No previous credits supplied; count current retake as active grade
                cum_credits += cr
                cum_points += cr * pts
        else:
            cum_credits += cr
            cum_points += cr * pts

    term_gpa = (term_points / term_credits) if term_credits > 0 else 0.0
    cum_gpa = (cum_points / cum_credits) if cum_credits > 0 else 0.0
    cum_gpa = max(0.0, cum_gpa)

    return GpaResult(
        term_credits=term_credits,
        term_points=term_points,
        term_gpa=term_gpa,
        cumulative_credits=cum_credits,
        cumulative_points=cum_points,
        cumulative_gpa=cum_gpa,
        exempt_credits=exempt_credits,
        retake_count=retake_count,
        academic_standing=academic_standing_label(cum_gpa, cum_credits),
    )


def calculate_required_gpa(
    current_credits: float,
    current_gpa: float,
    target_gpa: float,
    upcoming_credits: float,
) -> float | None:
    """Return GPA needed over upcoming_credits to reach target_gpa."""
    if upcoming_credits <= 0:
        return None
    cur_c = max(0.0, current_credits)
    cur_g = max(0.0, current_gpa)
    needed_total = target_gpa * (cur_c + upcoming_credits)
    return (needed_total - cur_c * cur_g) / upcoming_credits
