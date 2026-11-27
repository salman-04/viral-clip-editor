"""Left column: properties of the selected layer (rebuilt per layer type)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from ..core.fonts import AVAILABLE_FONTS
from ..core.images import image_aspect
from ..core.layers import STYLE_PRESETS, TYPE_LABELS, is_image
from .theme import C, font
from .widgets import ColorField, LabeledSlider, Section, danger_button, muted_label, primary_button, secondary_button


def _to_int(v) -> int:
    return int(round(float(v)))


def _to_f1(v) -> float:
    return round(float(v), 1)


class PropertiesPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.state, self.ctrl = app, app.editor, app.controller
        self._updaters: list = []
        self._pending = None
        self.holder = ctk.CTkFrame(self, fg_color="transparent")
        self.holder.pack(fill="x")
        for ev in ("selection", "layers", "clip"):
            self.state.subscribe(ev, self._schedule)
        self.state.subscribe("layer_changed", self._refresh)
        self._rebuild()

    # ---------------------------------------------------------- lifecycle
    def _schedule(self, _evt=None):
        # Deferred: never destroy a widget inside its own click callback.
        if self._pending is None:
            self._pending = self.after(80, self._rebuild)

    def _refresh(self, _evt=None):
        L = self.state.current
        if L is None:
            return
        for fn in self._updaters:
            try:
                fn(L)
            except tk.TclError:
                pass

    def _rebuild(self):
        self._pending = None
        for w in self.holder.winfo_children():
            w.destroy()
        self._updaters = []
        L = self.state.current
        if L is None:
            card = ctk.CTkFrame(self.holder, fg_color=C.CARD, corner_radius=10)
            card.pack(fill="x")
            ctk.CTkLabel(card, text="Layer properties", font=font(14, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
            muted_label(card, "Select a layer on the canvas or in the Layers\ntab to edit it. Click empty canvas to deselect.",
                        wraplength=260).pack(fill="x", padx=12, pady=(0, 12))
            return

        kind = L["type"]
        head = ctk.CTkFrame(self.holder, fg_color=C.CARD, corner_radius=10)
        head.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(head, text=f"{TYPE_LABELS.get(kind, kind)} layer",
                     font=font(14, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        row = ctk.CTkFrame(head, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 10))
        secondary_button(row, "Center H", lambda: self.ctrl.center_layer("h"), width=78).pack(side="left", padx=2)
        secondary_button(row, "Center V", lambda: self.ctrl.center_layer("v"), width=78).pack(side="left", padx=2)
        danger_button(row, "Delete", lambda: self.state.remove_layer(), width=70).pack(side="right", padx=2)

        if is_image(L):
            self._build_image(L)
        else:
            self._build_text(L)
        self._refresh()

    # ----------------------------------------------------------- builders
    def _section(self, title: str, collapsed: bool = False):
        sec = Section(self.holder, title, collapsed)
        sec.pack(fill="x", pady=4)
        return sec.body

    def _build_image(self, L: dict):
        body = self._section("Transform")
        self._slider(body, "X", "x", -100, 400)
        self._slider(body, "Y", "y", -100, 600)
        self._slider(body, "Width", "width", 10, 300)
        self._slider(body, "Rotation", "rotation", -180, 180, fmt="{:.0f}°")
        self._timing_section()

    def _build_text(self, L: dict):
        kind = L["type"]
        # quick styles
        qs = ctk.CTkFrame(self.holder, fg_color="transparent")
        qs.pack(fill="x", pady=(0, 2))
        ctk.CTkLabel(qs, text="Quick style", font=font(12), text_color=C.MUTED, width=80, anchor="w").pack(side="left", padx=4)
        menu = ctk.CTkOptionMenu(qs, values=["Choose..."] + list(STYLE_PRESETS), width=170,
                                 fg_color=C.GHOST, button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER,
                                 text_color=C.TEXT)
        menu.configure(command=lambda v, m=menu: self._apply_style(v, m))
        menu.set("Choose...")
        menu.pack(side="left")

        body = self._section("Content")
        if kind in ("hook", "text"):
            box = ctk.CTkTextbox(body, height=64, wrap="word", font=font(12))
            box.pack(fill="x", pady=2)
            box.bind("<KeyRelease>", lambda _e, b=box: self._on_text(b))

            def upd_text(L, b=box):
                cur = b.get("1.0", "end-1c")
                if cur != L.get("text", ""):
                    b.delete("1.0", "end")
                    b.insert("1.0", L.get("text", ""))
            self._updaters.append(upd_text)
        if kind == "hook":
            primary_button(body, "✨  Generate with AI", lambda: self.ctrl.generate_hook(self.state.current)).pack(fill="x", pady=2)
            muted_label(body, "Uses the provider chosen in Settings (local model or API).",
                        wraplength=250).pack(fill="x")
        if kind == "subtitle":
            muted_label(body, "Text comes from the SRT and follows the playhead.\n(X, Y = centre of the text)",
                        wraplength=250).pack(fill="x", pady=(0, 4))
            self._slider(body, "Words / line", "words_per_chunk", 0, 8,
                         fmt=lambda v: "Off" if v < 1 else f"{int(round(v))}")
            muted_label(body, "Split long subtitles into short punchy chunks.",
                        wraplength=250).pack(fill="x")

        pos = self._section("Position & box")
        self._slider(pos, "X", "x", -100, 400)
        self._slider(pos, "Y", "y", -100, 600)
        self._slider(pos, "Box width", "max_width", 60, 270)
        if kind != "subtitle":
            self._option(pos, "Align", "align", ["left", "center", "right"])

        fnt = self._section("Font")
        values = list(AVAILABLE_FONTS)
        cur_font = self.state.current.get("font", "") if self.state.current else ""
        if cur_font and cur_font not in values:
            values.append(cur_font)
        self._option(fnt, "Family", "font", values)
        frow = ctk.CTkFrame(fnt, fg_color="transparent")
        frow.pack(fill="x", pady=2)
        lbl = muted_label(frow, "Custom font: none", width=130)
        lbl.pack(side="left")
        secondary_button(frow, "Browse", self._browse_font, width=64, height=26).pack(side="right", padx=2)
        secondary_button(frow, "Clear", lambda: self.state.update(self.state.selected, font_file=""),
                         width=50, height=26).pack(side="right", padx=2)
        self._updaters.append(
            lambda L, l=lbl: l.configure(text="Custom font: " + (Path(L.get("font_file", "")).name or "none")))
        self._slider(fnt, "Size", "size", 8, 90)
        self._slider(fnt, "Line spacing", "line_spacing", 0, 50, fmt="{:.0f}%")
        crow = ctk.CTkFrame(fnt, fg_color="transparent")
        crow.pack(fill="x", pady=2)
        self._check(crow, "Bold", "bold")
        self._check(crow, "Italic", "italic")
        self._check(crow, "CAPS", "uppercase")

        col = self._section("Color & outline")
        self._color(col, "Text color", "color")
        self._slider(col, "Outline", "stroke", 0, 8)
        self._color(col, "Outline color", "stroke_color")
        self._slider(col, "Shadow", "shadow", 0, 8)
        self._color(col, "Shadow color", "shadow_color")

        bg = self._section("Background box", collapsed=True)
        brow = ctk.CTkFrame(bg, fg_color="transparent")
        brow.pack(fill="x", pady=2)
        sw = ctk.CTkSwitch(brow, text="Enable box", font=font(12), progress_color=C.ACCENT,
                           command=lambda: self._on_value("bg_enabled", bool(sw.get())))
        sw.pack(side="left")
        self._updaters.append(lambda L, s=sw: s.select() if L.get("bg_enabled") else s.deselect())
        self._color(bg, "Box color", "bg_color")
        self._slider(bg, "Box opacity", "bg_opacity", 0, 100, fmt="{:.0f}%")
        self._slider(bg, "Padding", "bg_padding", 0, 30)
        self._slider(bg, "Corner radius", "bg_radius", 0, 30)

        self._timing_section()

    def _timing_section(self):
        body = self._section("Opacity & timing", collapsed=True)
        self._slider(body, "Opacity", "opacity", 0, 100, fmt="{:.0f}%")
        dur = self.state.duration or 60.0
        steps = max(1, int(dur * 10))
        self._slider(body, "Show from", "start", 0, dur, fmt="{:.1f}s", steps=steps, cast=_to_f1)
        self._slider(body, "Hide at", "end", 0, dur, fmt=lambda v: "end" if v < 0.05 else f"{v:.1f}s",
                     steps=steps, cast=_to_f1)
        muted_label(body, "'Hide at' = end means visible until the clip ends.",
                    wraplength=250).pack(fill="x")

    # ------------------------------------------------------------ widgets
    def _slider(self, parent, label, key, lo, hi, fmt="{:.0f}", steps=None, cast=_to_int):
        s = LabeledSlider(parent, label, lo, hi, fmt=fmt, steps=steps,
                          command=lambda v, k=key, c=cast: self._on_value(k, c(v)))
        s.pack(fill="x", pady=1)
        self._updaters.append(lambda L, k=key, s=s, d=lo: s.set(float(L.get(k, d) or 0)))

    def _check(self, parent, label, key):
        cb = ctk.CTkCheckBox(parent, text=label, width=70, font=font(12), fg_color=C.ACCENT,
                             hover_color=C.ACCENT_HOVER,
                             command=lambda: self._on_value(key, bool(cb.get())))
        cb.pack(side="left", padx=(0, 10))
        self._updaters.append(lambda L, k=key, c=cb: c.select() if L.get(k) else c.deselect())

    def _option(self, parent, label, key, values):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=label, width=92, anchor="w", font=font(12), text_color=C.MUTED).pack(side="left")
        m = ctk.CTkOptionMenu(row, values=values, width=150, fg_color=C.GHOST,
                              button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER,
                              text_color=C.TEXT, command=lambda v, k=key: self._on_value(k, v))
        m.pack(side="left")
        self._updaters.append(lambda L, k=key, m=m: m.set(str(L.get(k, values[0]))))

    def _color(self, parent, label, key):
        field = ColorField(parent, label, "#FFFFFF", lambda k=key: self._pick(k))
        field.pack(fill="x", pady=2)
        self._updaters.append(lambda L, k=key, f=field: f.set(L.get(k, "#FFFFFF")))

    # ----------------------------------------------------------- handlers
    def _on_value(self, key, value):
        L = self.state.current
        idx = self.state.selected
        if L is None:
            return
        if key == "width" and is_image(L):
            h = max(1, int(round(value * image_aspect(L.get("file_path", "")))))
            self.state.update(idx, tag="width", width=value, height=h)
        else:
            self.state.update(idx, tag=key, **{key: value})

    def _on_text(self, box):
        self.state.update(self.state.selected, tag="text", text=box.get("1.0", "end-1c"))

    def _pick(self, key):
        L = self.state.current
        if L is None:
            return
        color = self.ctrl.pick_color(L.get(key, "#ffffff"))
        if color:
            self.state.update(self.state.selected, tag=None, **{key: color})

    def _apply_style(self, name, menu):
        menu.set("Choose...")
        style = STYLE_PRESETS.get(name)
        if style:
            self.state.update(self.state.selected, tag=None, **style)

    def _browse_font(self):
        path = filedialog.askopenfilename(parent=self.app, title="Choose a font file",
                                          filetypes=[("Fonts", "*.ttf *.otf"), ("All files", "*.*")])
        if path:
            self.state.update(self.state.selected, tag=None, font_file=path)
