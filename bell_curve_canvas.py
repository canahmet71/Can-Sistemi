"""Interactive Tkinter Canvas visualizing the bell curve, grade bands, histogram, and score marker."""

from __future__ import annotations

import tkinter as tk

from grading_engine import CurveResult, norm_pdf, predict_letter_for_score
from models import BellCurveConfig
from theme import COLORS, grade_color


class BellCurveCanvas(tk.Canvas):
    """Responsive bell-curve distribution plot with grade zones and hover readout."""

    def __init__(self, parent: tk.Widget, height: int = 270) -> None:
        super().__init__(
            parent,
            height=height,
            bg=COLORS["card"],
            highlightthickness=1,
            highlightbackground=COLORS["border_light"],
            bd=0,
        )
        self._result: CurveResult | None = None
        self._config: BellCurveConfig | None = None
        self._highlight_score: float | None = None
        self._highlight_label: str = ""
        self._histogram_scores: list[float] = []

        self._pad_l = 42
        self._pad_r = 20
        self._pad_t = 38
        self._pad_b = 34

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Motion>", self._on_mouse_move)
        self.bind("<Leave>", lambda _e: self.delete("hover"))

    def set_data(
        self,
        result: CurveResult,
        config: BellCurveConfig,
        highlight_score: float | None = None,
        highlight_label: str = "",
        histogram_scores: list[float] | None = None,
    ) -> None:
        self._result = result
        self._config = config
        self._highlight_score = highlight_score
        self._highlight_label = highlight_label
        self._histogram_scores = histogram_scores or []
        self._redraw()

    def _plot_bounds(self) -> tuple[int, int, int, int]:
        w = max(320, self.winfo_width())
        h = max(200, self.winfo_height())
        return self._pad_l, self._pad_t, w - self._pad_r, h - self._pad_b

    def _x_to_px(self, score: float, x0: int, x1: int) -> float:
        clamped = max(0.0, min(100.0, score))
        return x0 + (clamped / 100.0) * (x1 - x0)

    def _px_to_x(self, px: float, x0: int, x1: int) -> float:
        if x1 <= x0:
            return 0.0
        return max(0.0, min(100.0, ((px - x0) / (x1 - x0)) * 100.0))

    def _redraw(self) -> None:
        self.delete("all")
        if self._result is None or self._config is None:
            return

        res = self._result
        cfg = self._config
        x0, y0, x1, y1 = self._plot_bounds()
        plot_w = x1 - x0
        plot_h = y1 - y0
        if plot_w <= 20 or plot_h <= 20:
            return

        mean = res.mean
        std = max(1e-3, res.std_effective)

        # Sample PDF across 0..100
        xs = [i * 0.5 for i in range(201)]
        ys = [norm_pdf(x, mean, std) for x in xs]
        peak_pdf = max(ys) if ys else 1e-6
        peak_pdf = max(peak_pdf, 1e-9)

        # Optional histogram density normalization
        bins = [0] * 20  # 5-point bins: 0-5, 5-10, ..., 95-100
        if self._histogram_scores:
            for sc in self._histogram_scores:
                b_idx = min(19, max(0, int(sc // 5)))
                bins[b_idx] += 1
        max_bin = max(bins) if any(bins) else 1

        def y_to_px(pdf_val: float) -> float:
            return y1 - (pdf_val / (peak_pdf * 1.12)) * plot_h

        # Draw shaded grade zones under the bell curve
        for boundary in res.boundaries:
            lo = 0.0 if boundary.min_raw is None else boundary.min_raw
            hi = 100.0 if boundary.max_raw is None else boundary.max_raw
            lo_c = max(0.0, min(100.0, lo))
            hi_c = max(0.0, min(100.0, hi))
            if hi_c <= lo_c + 1e-4:
                continue

            _, fill_color = grade_color(boundary.letter)
            zone_xs = [lo_c] + [x for x in xs if lo_c < x < hi_c] + [hi_c]
            poly_pts: list[float] = [self._x_to_px(lo_c, x0, x1), float(y1)]
            for zx in zone_xs:
                poly_pts.append(self._x_to_px(zx, x0, x1))
                poly_pts.append(y_to_px(norm_pdf(zx, mean, std)))
            poly_pts.extend([self._x_to_px(hi_c, x0, x1), float(y1)])
            if len(poly_pts) >= 6:
                self.create_polygon(poly_pts, fill=fill_color, outline="")

        # Draw BDAL exclusion zone tint if enabled
        if cfg.hbn_min_limit > 0:
            bdal_x = self._x_to_px(cfg.hbn_min_limit, x0, x1)
            self.create_rectangle(
                x0, y0, bdal_x, y1,
                fill="#FEE2E2",
                stipple="gray25",
                outline="",
            )
            self.create_line(bdal_x, y0 + 12, bdal_x, y1, fill=COLORS["danger"], dash=(3, 3), width=1)
            self.create_text(
                bdal_x + 3, y0 + 14,
                text=f"BDAL {cfg.hbn_min_limit:g}",
                anchor="nw",
                fill=COLORS["danger"],
                font=("Segoe UI", 7, "bold"),
            )

        # Draw subtle histogram bars in Class List mode
        if self._histogram_scores:
            for b_idx, count in enumerate(bins):
                if count == 0:
                    continue
                bx0 = self._x_to_px(b_idx * 5.0, x0, x1) + 1
                bx1 = self._x_to_px((b_idx + 1) * 5.0, x0, x1) - 1
                bar_h = (count / max_bin) * (plot_h * 0.72)
                self.create_rectangle(
                    bx0, y1 - bar_h, bx1, y1,
                    fill="",
                    outline="#64748B",
                    width=1,
                )

        # Draw boundary vertical ticks & grade labels without crowding
        last_lbl_px = -999.0
        for boundary in res.boundaries:
            lo = 0.0 if boundary.min_raw is None else boundary.min_raw
            hi = 100.0 if boundary.max_raw is None else boundary.max_raw
            lo_c = max(0.0, min(100.0, lo))
            hi_c = max(0.0, min(100.0, hi))

            if boundary.min_raw is not None and 0.0 < boundary.min_raw < 100.0:
                bx = self._x_to_px(boundary.min_raw, x0, x1)
                fg, _ = grade_color(boundary.letter)
                self.create_line(bx, y0 + 16, bx, y1, fill="#94A3B8", dash=(2, 3), width=1)

            if hi_c > lo_c + 1.5:
                mid_x = self._x_to_px(0.5 * (lo_c + hi_c), x0, x1)
                if mid_x - last_lbl_px >= 24:
                    fg, _ = grade_color(boundary.letter)
                    self.create_text(
                        mid_x, y1 - 12,
                        text=boundary.letter,
                        fill=fg,
                        font=("Segoe UI", 8, "bold"),
                    )
                    last_lbl_px = mid_x

        # Draw bell curve line
        curve_pts: list[float] = []
        for x, y in zip(xs, ys):
            curve_pts.append(self._x_to_px(x, x0, x1))
            curve_pts.append(y_to_px(y))
        self.create_line(curve_pts, fill="#0F172A", width=2.2, smooth=True)

        # Draw axes and gridlines
        self.create_line(x0, y1, x1, y1, fill="#475569", width=1.2)
        self.create_line(x0, y0, x0, y1, fill="#CBD5E1", width=1)

        for tick in range(0, 101, 10):
            tx = self._x_to_px(float(tick), x0, x1)
            self.create_line(tx, y1, tx, y1 + 4, fill="#475569")
            self.create_text(tx, y1 + 14, text=str(tick), fill=COLORS["text_muted"], font=("Segoe UI", 8))

        # Mean marker
        mx = self._x_to_px(mean, x0, x1)
        self.create_line(mx, y0 + 4, mx, y1, fill="#475569", dash=(5, 3), width=1.4)
        mean_anchor = "sw" if mx < x0 + 65 else ("se" if mx > x1 - 65 else "s")
        self.create_text(
            mx, y0 - 6,
            text=f"μ = {mean:.2f} (σ = {res.std_effective:.2f})",
            fill="#334155",
            font=("Segoe UI", 8, "bold"),
            anchor=mean_anchor,
        )

        # Highlight student score marker
        if self._highlight_score is not None:
            sx = self._x_to_px(self._highlight_score, x0, x1)
            sy = y_to_px(norm_pdf(self._highlight_score, mean, std))
            self.create_line(sx, y0 + 2, sx, y1, fill=COLORS["primary"], width=2.2)
            self.create_oval(
                sx - 5, sy - 5, sx + 5, sy + 5,
                fill=COLORS["primary"], outline="#FFFFFF", width=1.8,
            )
            tag_text = self._highlight_label or f"Not: {self._highlight_score:.2f}"
            anchor = "w" if sx < (x0 + x1) * 0.65 else "e"
            tx_offset = 6 if anchor == "w" else -6
            self.create_text(
                sx + tx_offset, y0 + 10,
                text=tag_text,
                anchor=anchor,
                fill=COLORS["primary_dark"],
                font=("Segoe UI", 8, "bold"),
            )

        # Chart title in top-left
        self.create_text(
            x0, 12,
            text=f"Çan Dağılımı • {res.effective_method_label}",
            anchor="w",
            fill=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
        )

    def _on_mouse_move(self, event: tk.Event) -> None:
        self.delete("hover")
        if self._result is None or self._config is None:
            return
        x0, y0, x1, y1 = self._plot_bounds()
        if not (x0 <= event.x <= x1 and y0 <= event.y <= y1):
            return

        score = self._px_to_x(float(event.x), x0, x1)
        res = self._result
        cfg = self._config
        z_val = (score - res.mean) / max(1e-6, res.std_effective)
        t_val = cfg.t_mean + cfg.t_scale * z_val

        # Determine grade at hovered score
        if cfg.hbn_min_limit > 0 and score < cfg.hbn_min_limit:
            letter = f"{cfg.get_scale().lowest_letter} (BDAL)"
        else:
            letter = predict_letter_for_score(score, res, cfg)

        self.create_line(event.x, y0, event.x, y1, fill="#94A3B8", dash=(2, 2), tags="hover")
        self.create_text(
            x1 - 4, 12,
            text=f"Puan: {score:.1f}  |  T: {t_val:.1f}  |  Z: {z_val:+.2f}  |  Harf: {letter}",
            anchor="e",
            fill=COLORS["primary_dark"],
            font=("Segoe UI", 8, "bold"),
            tags="hover",
        )
