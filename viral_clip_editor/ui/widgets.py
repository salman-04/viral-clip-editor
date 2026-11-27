"""Reusable, consistently styled widgets."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

import customtkinter as ctk

from ..utils import contrast_color, safe_color
from .theme import C, font


def _btn(parent, text, command, fg, hover, text_color="#ffffff", height=32, **kw):
    return ctk.CTkButton(parent, text=text, command=command, fg_color=fg, hover_color=hover,
                         text_color=text_color, height=height, corner_radius=8,
                         font=font(12, "bold"), **kw)


def primary_button(parent, text, command=None, **kw):
    return _btn(parent, text, command, C.ACCENT, C.ACCENT_HOVER, **kw)


def success_button(parent, text, command=None, **kw):
    return _btn(parent, text, command, C.SUCCESS, C.SUCCESS_HOVER, **kw)


def danger_button(parent, text, command=None, **kw):
    return _btn(parent, text, command, C.DANGER, C.DANGER_HOVER, **kw)


def secondary_button(parent, text, command=None, **kw):
    return _btn(parent, text, command, C.GHOST, C.CARD_HOVER, text_color=C.TEXT, **kw)


def ghost_button(parent, text, command=None, **kw):
    return _btn(parent, text, command, "transparent", C.CARD_HOVER, text_color=C.TEXT, **kw)


def muted_label(parent, text="", **kw):
    return ctk.CTkLabel(parent, text=text, text_color=C.MUTED, font=font(11),
                        anchor="w", justify="left", **kw)


class Tooltip:
    """Small hover tooltip."""

    def __init__(self, widget, text: str, delay: int = 600):
        self.widget, self.text, self.delay = widget, text, delay
        self._job: Optional[str] = None
        self._tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _e=None):
        self._leave()
        self._job = self.widget.after(self.delay, self._show)

    def _show(self):
        try:
            x = self.widget.winfo_rootx() + 10
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self._tip = tk.Toplevel(self.widget)
            self._tip.wm_overrideredirect(True)
            self._tip.wm_geometry(f"+{x}+{y}")
            tk.Label(self._tip, text=self.text, bg="#2b2f3a", fg="#ffffff", padx=8, pady=4,
                     font=("Segoe UI", 9), relief="flat").pack()
        except tk.TclError:
            self._tip = None

    def _leave(self, _e=None):
        if self._job:
            try:
                self.widget.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


class Section(ctk.CTkFrame):
    """Collapsible card. Put content into `.body`."""

    def __init__(self, master, title: str, collapsed: bool = False):
        super().__init__(master, fg_color=C.CARD, corner_radius=10)
        self._title = title
        self._open = not collapsed
        self.header = ctk.CTkButton(self, text="", anchor="w", fg_color="transparent",
                                    hover_color=C.CARD_HOVER, text_color=C.TEXT,
                                    font=font(13, "bold"), height=30, command=self.toggle)
        self.header.pack(fill="x", padx=4, pady=(4, 0))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self._apply()

    def _apply(self):
        self.header.configure(text=("▾  " if self._open else "▸  ") + self._title)
        if self._open:
            self.body.pack(fill="x", padx=10, pady=(0, 8))
        else:
            self.body.pack_forget()

    def toggle(self):
        self._open = not self._open
        self._apply()


class LabeledSlider(ctk.CTkFrame):
    def __init__(self, master, text: str, from_: float, to: float,
                 command: Optional[Callable[[float], None]] = None, fmt="{:.0f}",
                 steps: Optional[int] = None, label_width: int = 92):
        super().__init__(master, fg_color="transparent")
        self.fmt, self.lo, self.hi, self._command = fmt, from_, max(to, from_ + 0.1), command
        ctk.CTkLabel(self, text=text, width=label_width, anchor="w", font=font(12),
                     text_color=C.MUTED).pack(side="left")
        self.value_label = ctk.CTkLabel(self, text="", width=48, anchor="e", font=font(12))
        self.value_label.pack(side="right")
        if steps is None:
            steps = max(1, int(round(self.hi - self.lo)))
        self.slider = ctk.CTkSlider(self, from_=self.lo, to=self.hi, number_of_steps=steps,
                                    command=self._on, height=16, button_color=C.ACCENT,
                                    button_hover_color=C.ACCENT_HOVER, progress_color=C.ACCENT)
        self.slider.pack(side="left", fill="x", expand=True, padx=6)

    def _fmt(self, v: float) -> str:
        return self.fmt(v) if callable(self.fmt) else self.fmt.format(v)

    def _on(self, v):
        self.value_label.configure(text=self._fmt(v))
        if self._command:
            self._command(v)

    def set(self, v: float) -> None:
        v = min(max(float(v), self.lo), self.hi)
        self.slider.set(v)
        self.value_label.configure(text=self._fmt(v))


class ColorField(ctk.CTkFrame):
    def __init__(self, master, text: str, color: str, command: Callable[[], None],
                 label_width: int = 92):
        super().__init__(master, fg_color="transparent")
        ctk.CTkLabel(self, text=text, width=label_width, anchor="w", font=font(12),
                     text_color=C.MUTED).pack(side="left")
        self.button = ctk.CTkButton(self, text="", width=104, height=26, corner_radius=6,
                                    hover=False, border_width=1, border_color=C.BORDER,
                                    font=font(11, "bold"), command=command)
        self.button.pack(side="left")
        self.set(color)

    def set(self, color: str) -> None:
        color = safe_color(color)
        self.button.configure(fg_color=color, hover_color=color,
                            text_color=contrast_color(color), text=color.upper())
