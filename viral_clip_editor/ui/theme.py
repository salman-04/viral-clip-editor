"""Central place for colours and fonts. Colours are (light, dark) tuples."""

from __future__ import annotations

import customtkinter as ctk


class C:
    BG = ("#eceef4", "#0d0f13")
    PANEL = ("#ffffff", "#15181f")
    CARD = ("#f3f4f9", "#1b1f28")
    CARD_HOVER = ("#e6e9f2", "#252a37")
    GHOST = ("#e3e6ef", "#232836")
    BORDER = ("#d3d8e4", "#2a3040")
    ACCENT = ("#6d4aff", "#7c5cff")
    ACCENT_HOVER = ("#5a3be0", "#6a49f0")
    SUCCESS = ("#16a34a", "#22c55e")
    SUCCESS_HOVER = ("#13873e", "#16a34a")
    DANGER = ("#dc2626", "#ef4444")
    DANGER_HOVER = ("#b91c1c", "#dc2626")
    WARN = ("#d97706", "#f59e0b")
    TEXT = ("#1b1e27", "#e7e9ef")
    MUTED = ("#6b7285", "#8b93a7")
    SELECT = ("#d9d1ff", "#2e2655")


_fonts: dict = {}


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    key = (size, weight)
    if key not in _fonts:
        _fonts[key] = ctk.CTkFont(family="Segoe UI", size=size, weight=weight)
    return _fonts[key]


def init_theme(mode: str = "dark") -> None:
    ctk.set_appearance_mode(mode if mode in ("dark", "light", "system") else "dark")
    ctk.set_default_color_theme("blue")
