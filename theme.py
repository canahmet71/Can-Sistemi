"""Visual palette, grade colors, and ttk styling helpers."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

COLORS = {
    "bg": "#F1F5F9",           # Main window slate-100 background
    "card": "#FFFFFF",         # Card surface
    "card_alt": "#F8FAFC",     # Subtle secondary surface
    "border": "#CBD5E1",       # Slate-300 border
    "border_light": "#E2E8F0", # Slate-200 border
    "text": "#0F172A",         # Slate-900 primary text
    "text_muted": "#475569",   # Slate-600 muted text
    "text_subtle": "#64748B",  # Slate-500 subtle text
    "primary": "#2563EB",      # Blue-600 accent
    "primary_dark": "#1D4ED8", # Blue-700 hover
    "primary_soft": "#EFF6FF", # Blue-50 tint
    "accent": "#0EA5E9",       # Sky-500
    "success": "#059669",      # Emerald-600
    "success_soft": "#ECFDF5", # Emerald-50
    "warning": "#D97706",      # Amber-600
    "warning_soft": "#FFFBEB", # Amber-50
    "danger": "#DC2626",       # Red-600
    "danger_soft": "#FEF2F2",  # Red-50
    "header_bg": "#0F172A",    # Dark slate header bar
    "header_fg": "#F8FAFC",
    "header_muted": "#94A3B8",
}

GRADE_COLORS: dict[str, tuple[str, str]] = {
    # (foreground/accent, soft background fill for canvas bands & badges)
    "AA": ("#047857", "#D1FAE5"),
    "A":  ("#047857", "#D1FAE5"),
    "A-": ("#059669", "#DCFCE7"),
    "BA": ("#0D9488", "#CCFBF1"),
    "B+": ("#0D9488", "#CCFBF1"),
    "BB": ("#0284C7", "#E0F2FE"),
    "B":  ("#0284C7", "#E0F2FE"),
    "B-": ("#2563EB", "#DBEAFE"),
    "CB": ("#4F46E5", "#E0E7FF"),
    "C+": ("#4F46E5", "#E0E7FF"),
    "CC": ("#7C3AED", "#EDE9FE"),
    "C":  ("#7C3AED", "#EDE9FE"),
    "C-": ("#9333EA", "#F3E8FF"),
    "DC": ("#D97706", "#FEF3C7"),
    "D+": ("#D97706", "#FEF3C7"),
    "DD": ("#EA580C", "#FFEDD5"),
    "D":  ("#EA580C", "#FFEDD5"),
    "FD": ("#E11D48", "#FFE4E6"),
    "FF": ("#DC2626", "#FEE2E2"),
    "F":  ("#DC2626", "#FEE2E2"),
}


def grade_color(letter: str) -> tuple[str, str]:
    return GRADE_COLORS.get(letter, ("#334155", "#E2E8F0"))


def configure_styles(root: tk.Tk) -> None:
    style = ttk.Style(root)
    available = style.theme_names()
    if "clam" in available:
        style.theme_use("clam")

    default_font = ("Segoe UI", 9)
    bold_font = ("Segoe UI", 9, "bold")
    heading_font = ("Segoe UI", 10, "bold")

    root.configure(bg=COLORS["bg"])

    style.configure(".", font=default_font, background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"])
    style.configure("AltCard.TFrame", background=COLORS["card_alt"])

    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("Muted.TLabel", background=COLORS["card"], foreground=COLORS["text_muted"])
    style.configure("Subtle.TLabel", background=COLORS["card"], foreground=COLORS["text_subtle"], font=("Segoe UI", 8))
    style.configure("SectionTitle.TLabel", background=COLORS["card"], foreground=COLORS["text"], font=heading_font)

    style.configure(
        "TLabelframe",
        background=COLORS["card"],
        bordercolor=COLORS["border"],
        relief="solid",
        borderwidth=1,
    )
    style.configure(
        "TLabelframe.Label",
        background=COLORS["card"],
        foreground=COLORS["primary_dark"],
        font=bold_font,
    )

    style.configure(
        "TButton",
        font=default_font,
        padding=(10, 5),
        background="#E2E8F0",
        foreground=COLORS["text"],
        borderwidth=1,
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", "#CBD5E1"), ("pressed", "#94A3B8")],
    )

    style.configure(
        "Primary.TButton",
        font=bold_font,
        padding=(12, 6),
        background=COLORS["primary"],
        foreground="#FFFFFF",
        borderwidth=0,
    )
    style.map(
        "Primary.TButton",
        background=[("active", COLORS["primary_dark"]), ("pressed", "#1E40AF")],
        foreground=[("disabled", "#CBD5E1")],
    )

    style.configure(
        "Success.TButton",
        font=bold_font,
        padding=(12, 6),
        background=COLORS["success"],
        foreground="#FFFFFF",
        borderwidth=0,
    )
    style.map(
        "Success.TButton",
        background=[("active", "#047857")],
    )

    style.configure(
        "Danger.TButton",
        font=default_font,
        padding=(10, 5),
        background="#FEE2E2",
        foreground=COLORS["danger"],
        borderwidth=0,
    )
    style.map(
        "Danger.TButton",
        background=[("active", "#FECACA")],
    )

    style.configure("TCheckbutton", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("TRadiobutton", background=COLORS["card"], foreground=COLORS["text"])

    style.configure(
        "TNotebook",
        background=COLORS["bg"],
        borderwidth=0,
    )
    style.configure(
        "TNotebook.Tab",
        padding=(12, 6),
        font=bold_font,
        background="#E2E8F0",
        foreground=COLORS["text_muted"],
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", COLORS["card"]), ("active", "#F1F5F9")],
        foreground=[("selected", COLORS["primary_dark"])],
    )

    style.configure(
        "Treeview",
        background=COLORS["card"],
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        rowheight=26,
        bordercolor=COLORS["border_light"],
        font=default_font,
    )
    style.configure(
        "Treeview.Heading",
        background="#F1F5F9",
        foreground=COLORS["text"],
        font=bold_font,
        relief="flat",
        padding=(6, 5),
    )
    style.map(
        "Treeview",
        background=[("selected", "#DBEAFE")],
        foreground=[("selected", COLORS["text"])],
    )
