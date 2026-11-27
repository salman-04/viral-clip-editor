"""Top toolbar."""

from __future__ import annotations

import customtkinter as ctk

from .theme import C, font
from .widgets import Tooltip, ghost_button, primary_button, success_button


class Toolbar(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=C.PANEL, corner_radius=0, height=54)
        ctrl, st = app.controller, app.editor

        ctk.CTkLabel(self, text="●", text_color=C.ACCENT, font=font(20, "bold")).pack(side="left", padx=(16, 4))
        ctk.CTkLabel(self, text="Viral Clip Editor", font=font(16, "bold")).pack(side="left", padx=(0, 14))

        def add(text, cmd, tip, width=84):
            b = ghost_button(self, text, cmd, width=width)
            b.pack(side="left", padx=1, pady=9)
            Tooltip(b, tip)
            return b

        add("Open Clip", ctrl.open_clip, "Open a clip (Ctrl+O)")
        add("Save Preset", ctrl.save_preset, "Save the layout as a reusable preset (Ctrl+S)", 92)
        add("Load Preset", ctrl.load_preset, "Load a preset into the editor", 92)
        ctk.CTkFrame(self, width=1, height=24, fg_color=C.BORDER).pack(side="left", padx=8)
        add("↶ Undo", st.undo, "Undo (Ctrl+Z)", 70)
        add("↷ Redo", st.redo, "Redo (Ctrl+Y)", 70)

        about = ghost_button(self, "About", app.show_about, width=60)
        about.pack(side="right", padx=(0, 10), pady=9)
        settings = ghost_button(self, "⚙ Settings", app.open_settings, width=92)
        settings.pack(side="right", padx=1, pady=9)
        Tooltip(settings, "AI provider / local model, export quality, appearance")
        export = primary_button(self, "Export Full Clip", ctrl.export_full, width=130)
        export.pack(side="right", padx=6, pady=9)
        Tooltip(export, "Render the whole clip with all layers (same duration as the source) - Ctrl+E")
        preview = success_button(self, "▶ Preview 10 s", ctrl.preview, width=120)
        preview.pack(side="right", padx=2, pady=9)
        Tooltip(preview, "Render the first 10 seconds and play it - Ctrl+P")
