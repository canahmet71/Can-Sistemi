"""Reusable Tkinter UI components: cards, tooltips, scrollable frames, and parameter controls."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from models import ParamSpec
from theme import COLORS


class Tooltip:
    """Hover tooltip for any widget."""

    def __init__(self, widget: tk.Widget, text: str | Callable[[], str], wraplength: int = 320) -> None:
        self.widget = widget
        self.text = text
        self.wraplength = wraplength
        self._tip_window: tk.Toplevel | None = None
        self._after_id: str | None = None

        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._on_leave, add="+")

    def _on_enter(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        self._after_id = self.widget.after(350, self._show)

    def _on_leave(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        self._hide()

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _show(self) -> None:
        if self._tip_window is not None:
            return
        content = self.text() if callable(self.text) else self.text
        if not content:
            return
        x = self.widget.winfo_rootx() + 14
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tw.attributes("-topmost", True)
        frame = tk.Frame(tw, bg="#0F172A", bd=1, relief="solid")
        frame.pack()
        lbl = tk.Label(
            frame,
            text=content,
            justify="left",
            wraplength=self.wraplength,
            bg="#0F172A",
            fg="#F8FAFC",
            font=("Segoe UI", 8),
            padx=9,
            pady=6,
        )
        lbl.pack()
        self._tip_window = tw

    def _hide(self) -> None:
        if self._tip_window is not None:
            try:
                self._tip_window.destroy()
            except tk.TclError:
                pass
            self._tip_window = None


class ScrollableFrame(tk.Frame):
    """Vertically scrollable container supporting mouse-wheel scrolling across all child widgets."""

    def __init__(self, parent: tk.Widget, bg: str = COLORS["bg"], padx: int = 0, pady: int = 0) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg, padx=padx, pady=pady)

        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.vbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self._ensure_wheel_dispatcher()

    def _ensure_wheel_dispatcher(self) -> None:
        top = self.winfo_toplevel()
        if not getattr(top, "_sf_wheel_bound", False):
            top.bind("<MouseWheel>", ScrollableFrame._dispatch_mousewheel, add="+")
            setattr(top, "_sf_wheel_bound", True)

    @staticmethod
    def _dispatch_mousewheel(event: tk.Event) -> None:
        try:
            hovered = event.widget.winfo_containing(event.x_root, event.y_root)
        except Exception:
            hovered = event.widget
        cur: tk.Misc | None = hovered
        while cur is not None:
            if isinstance(cur, (ttk.Treeview, tk.Text, tk.Listbox)):
                return
            if isinstance(cur, ScrollableFrame):
                if cur.winfo_ismapped():
                    cur._scroll_by_wheel(event)
                return
            cur = getattr(cur, "master", None)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._win_id, width=event.width)

    def _scroll_by_wheel(self, event: tk.Event) -> None:
        bbox = self.canvas.bbox("all")
        if not bbox or bbox[3] <= self.canvas.winfo_height():
            return
        delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta, "units")


class CardFrame(tk.Frame):
    """Styled white card with subtle 1px border and optional header bar."""

    def __init__(
        self,
        parent: tk.Widget,
        title: str = "",
        subtitle: str = "",
        bg: str = COLORS["card"],
        padx: int = 12,
        pady: int = 10,
    ) -> None:
        super().__init__(
            parent,
            bg=bg,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            bd=0,
        )
        self.body = tk.Frame(self, bg=bg, padx=padx, pady=pady)
        self.body.pack(fill="both", expand=True)

        self.header_frame: tk.Frame | None = None
        self.header_actions: tk.Frame | None = None

        if title:
            self.header_frame = tk.Frame(self.body, bg=bg)
            self.header_frame.pack(fill="x", pady=(0, 8))

            left = tk.Frame(self.header_frame, bg=bg)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(
                left,
                text=title,
                bg=bg,
                fg=COLORS["text"],
                font=("Segoe UI", 10, "bold"),
                anchor="w",
            ).pack(anchor="w")
            if subtitle:
                tk.Label(
                    left,
                    text=subtitle,
                    bg=bg,
                    fg=COLORS["text_subtle"],
                    font=("Segoe UI", 8),
                    anchor="w",
                ).pack(anchor="w")

            self.header_actions = tk.Frame(self.header_frame, bg=bg)
            self.header_actions.pack(side="right", anchor="ne")


class MetricCard(tk.Frame):
    """Compact KPI tile with label, big value, and helper subtext."""

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        initial_value: str = "-",
        subtext: str = "",
        accent_color: str = COLORS["primary"],
        bg: str = COLORS["card"],
    ) -> None:
        super().__init__(
            parent,
            bg=bg,
            highlightbackground=COLORS["border_light"],
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        self.title_lbl = tk.Label(
            self, text=title, bg=bg, fg=COLORS["text_subtle"], font=("Segoe UI", 8, "bold"), anchor="w"
        )
        self.title_lbl.pack(fill="x")

        self.value_lbl = tk.Label(
            self, text=initial_value, bg=bg, fg=accent_color, font=("Segoe UI", 16, "bold"), anchor="w"
        )
        self.value_lbl.pack(fill="x", pady=(2, 0))

        self.sub_lbl = tk.Label(
            self, text=subtext, bg=bg, fg=COLORS["text_muted"], font=("Segoe UI", 8), anchor="w"
        )
        self.sub_lbl.pack(fill="x")

    def set(self, value: str, subtext: str | None = None, color: str | None = None, bg: str | None = None) -> None:
        if bg is not None:
            self.configure(bg=bg)
            self.title_lbl.configure(bg=bg)
            self.value_lbl.configure(bg=bg)
            self.sub_lbl.configure(bg=bg)
        self.value_lbl.configure(text=value)
        if color is not None:
            self.value_lbl.configure(fg=color)
        if subtext is not None:
            self.sub_lbl.configure(text=subtext)


def make_reset_button(
    parent: tk.Widget,
    command: Callable[[], None],
    tooltip_text: str,
) -> tk.Button:
    """Create a compact single-parameter reset button (`↺`)."""
    btn = tk.Button(
        parent,
        text="↺",
        command=command,
        font=("Segoe UI", 9, "bold"),
        width=2,
        bd=0,
        relief="flat",
        cursor="hand2",
        bg="#F1F5F9",
        fg=COLORS["text_subtle"],
        activebackground="#DBEAFE",
        activeforeground=COLORS["primary_dark"],
        padx=2,
        pady=1,
    )
    Tooltip(btn, tooltip_text)
    return btn


def style_reset_button(btn: tk.Button, is_modified: bool) -> None:
    if is_modified:
        btn.configure(bg="#FEF3C7", fg="#B45309", activebackground="#FDE68A")
    else:
        btn.configure(bg="#F1F5F9", fg=COLORS["text_subtle"], activebackground="#DBEAFE")


class ParamRow(tk.Frame):
    """Single controllable parameter row with label, tooltip, editor widget, and individual reset."""

    def __init__(
        self,
        parent: tk.Widget,
        spec: ParamSpec,
        initial_value: Any,
        on_change: Callable[[str, Any], None],
        on_reset: Callable[[str], None],
        bg: str = COLORS["card"],
    ) -> None:
        super().__init__(parent, bg=bg, pady=3)
        self.spec = spec
        self._on_change = on_change
        self._on_reset = on_reset
        self._suppress = False

        # Left: Label + ? icon
        left = tk.Frame(self, bg=bg)
        left.pack(side="left", fill="x", expand=True, padx=(0, 6))

        label_text = spec.label + (f" ({spec.unit})" if spec.unit else "")
        self.lbl = tk.Label(
            left,
            text=label_text,
            bg=bg,
            fg=COLORS["text"],
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=205,
            justify="left",
        )
        self.lbl.pack(side="left", fill="x")

        info = tk.Label(
            left,
            text="?",
            bg="#E2E8F0",
            fg=COLORS["text_muted"],
            font=("Segoe UI", 7, "bold"),
            width=2,
            cursor="question_arrow",
        )
        info.pack(side="left", padx=(4, 0))
        default_str = self._format_default()
        Tooltip(info, f"{spec.tooltip}\n\nVarsayılan değer: {default_str}")

        # Right: Control + Reset button
        right = tk.Frame(self, bg=bg)
        right.pack(side="right")

        self.reset_btn = make_reset_button(
            right,
            command=self._handle_reset,
            tooltip_text=f"Varsayılana döndür ({default_str})",
        )
        self.reset_btn.pack(side="right", padx=(4, 0))

        self.var: tk.Variable
        if spec.kind == "bool":
            self.var = tk.BooleanVar(value=bool(initial_value))
            ctrl = ttk.Checkbutton(right, variable=self.var, command=self._emit)
            ctrl.pack(side="right")
        elif spec.kind == "choice":
            self._choice_keys = list(spec.choices.keys())
            self._choice_labels = [spec.choices[k] for k in self._choice_keys]
            label_init = spec.choices.get(initial_value, self._choice_labels[0])
            self.var = tk.StringVar(value=label_init)
            ctrl = ttk.Combobox(
                right,
                textvariable=self.var,
                values=self._choice_labels,
                state="readonly",
                width=22,
            )
            ctrl.pack(side="right")
            ctrl.bind("<<ComboboxSelected>>", lambda _e: self._emit())
        else:
            self.var = tk.StringVar(value=self._format_num(initial_value))
            ctrl = ttk.Spinbox(
                right,
                textvariable=self.var,
                from_=spec.min_val,
                to=spec.max_val,
                increment=spec.step,
                width=10,
                justify="right",
                command=self._emit,
            )
            ctrl.pack(side="right")
            ctrl.bind("<Return>", lambda _e: self._emit())
            ctrl.bind("<FocusOut>", lambda _e: self._emit())
            ctrl.bind("<KeyRelease>", lambda _e: self._emit_if_valid())

        self.update_modified_indicator(initial_value)

    def _format_num(self, val: Any) -> str:
        if self.spec.kind == "int":
            return str(int(val))
        fval = float(val)
        return f"{fval:g}"

    def _format_default(self) -> str:
        if self.spec.kind == "bool":
            return "Açık" if self.spec.default else "Kapalı"
        if self.spec.kind == "choice":
            return self.spec.choices.get(self.spec.default, str(self.spec.default))
        unit = f" {self.spec.unit}" if self.spec.unit else ""
        return f"{self._format_num(self.spec.default)}{unit}"

    def _parse_value(self) -> Any:
        if self.spec.kind == "bool":
            return bool(self.var.get())
        if self.spec.kind == "choice":
            lbl = self.var.get()
            for k, v in self.spec.choices.items():
                if v == lbl:
                    return k
            return self.spec.default
        raw = str(self.var.get()).strip().replace(",", ".")
        if not raw:
            raise ValueError("empty")
        val = int(float(raw)) if self.spec.kind == "int" else float(raw)
        val = max(self.spec.min_val, min(self.spec.max_val, val))
        if self.spec.kind == "int":
            val = int(val)
        return val

    def _emit_if_valid(self) -> None:
        if self._suppress:
            return
        try:
            val = self._parse_value()
        except ValueError:
            return
        self.update_modified_indicator(val)
        self._on_change(self.spec.key, val)

    def _emit(self) -> None:
        if self._suppress:
            return
        try:
            val = self._parse_value()
        except ValueError:
            return
        self.set_value(val)
        self._on_change(self.spec.key, val)

    def _handle_reset(self) -> None:
        self._on_reset(self.spec.key)

    def set_value(self, value: Any) -> None:
        self._suppress = True
        try:
            if self.spec.kind == "bool":
                self.var.set(bool(value))
            elif self.spec.kind == "choice":
                self.var.set(self.spec.choices.get(value, self._choice_labels[0]))
            else:
                self.var.set(self._format_num(value))
            self.update_modified_indicator(value)
        finally:
            self._suppress = False

    def update_modified_indicator(self, current_value: Any) -> None:
        if self.spec.kind in ("float",):
            modified = abs(float(current_value) - float(self.spec.default)) > 1e-9
        else:
            modified = current_value != self.spec.default
        style_reset_button(self.reset_btn, modified)
        self.lbl.configure(
            fg=COLORS["primary_dark"] if modified else COLORS["text"],
            font=("Segoe UI", 8, "bold") if modified else ("Segoe UI", 8),
        )
