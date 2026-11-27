"""Left column: clip loading, subtitles, reframe mode and the 'add layer' buttons."""

from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from ..utils import fmt_duration
from .theme import C, font
from .widgets import Tooltip, muted_label, primary_button, secondary_button


class ClipPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=C.CARD, corner_radius=10)
        self.state, self.ctrl = app.editor, app.controller

        ctk.CTkLabel(self, text="Clip", font=font(14, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=10)
        row.grid_columnconfigure((0, 1), weight=1)
        primary_button(row, "Open Clip", self.ctrl.open_clip).grid(row=0, column=0, sticky="ew", padx=2)
        self.remove_btn = secondary_button(row, "Remove clip", self.ctrl.close_clip)
        self.remove_btn.grid(row=0, column=1, sticky="ew", padx=2)
        Tooltip(self.remove_btn, "Unload the clip (layers are kept)")

        self.clip_label = ctk.CTkLabel(self, text="No clip loaded", anchor="w", justify="left",
                                       wraplength=260, font=font(12))
        self.clip_label.pack(fill="x", padx=12, pady=(8, 0))

        srow = ctk.CTkFrame(self, fg_color="transparent")
        srow.pack(fill="x", padx=10, pady=(8, 0))
        srow.grid_columnconfigure((0, 1), weight=1)
        secondary_button(srow, "Load SRT", self.ctrl.open_srt).grid(row=0, column=0, sticky="ew", padx=2)
        self.remove_srt_btn = secondary_button(srow, "Remove SRT", self.ctrl.close_srt)
        self.remove_srt_btn.grid(row=0, column=1, sticky="ew", padx=2)
        self.srt_label = muted_label(self, "No subtitles loaded", wraplength=260)
        self.srt_label.pack(fill="x", padx=12, pady=(4, 0))

        rrow = ctk.CTkFrame(self, fg_color="transparent")
        rrow.pack(fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(rrow, text="Reframe", font=font(12), text_color=C.MUTED, width=70,
                     anchor="w").pack(side="left")
        self.reframe_menu = ctk.CTkOptionMenu(
            rrow, values=["Auto", "Always", "Never"], width=110, fg_color=C.GHOST,
            button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT,
            command=lambda v: self.state.set_reframe(v.lower()))
        self.reframe_menu.set("Auto")
        self.reframe_menu.pack(side="left")
        muted_label(self, "Auto = blurred-background reframe only for\nnon-vertical sources.",
                    wraplength=260).pack(fill="x", padx=12, pady=(2, 10))

        self.state.subscribe("clip", self._refresh)
        self.state.subscribe("reframe", self._refresh)
        self._refresh()

    def _refresh(self, _evt=None):
        st = self.state
        if st.video_path and st.info:
            self.clip_label.configure(
                text=f"{Path(st.video_path).name}\n{st.info.width}×{st.info.height}  ·  "
                     f"{fmt_duration(st.info.duration)} ({st.info.duration:.1f}s)  ·  "
                     f"{st.info.fps:.0f} fps")
        else:
            self.clip_label.configure(text="No clip loaded")
        if st.cues:
            name = Path(st.srt_path).name if st.srt_path else "subtitles"
            self.srt_label.configure(text=f"{name}  ({len(st.cues)} cues)", text_color=C.SUCCESS)
        elif st.video_path:
            self.srt_label.configure(text="No matching .srt found - use Load SRT", text_color=C.WARN)
        else:
            self.srt_label.configure(text="No subtitles loaded", text_color=C.MUTED)
        self.remove_btn.configure(state="normal" if st.video_path else "disabled")
        self.remove_srt_btn.configure(state="normal" if st.cues else "disabled")
        self.reframe_menu.set(st.reframe.capitalize())


class AddLayerPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=C.CARD, corner_radius=10)
        ctrl = app.controller
        ctk.CTkLabel(self, text="Add layer", font=font(14, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=10, pady=(0, 10))
        grid.grid_columnconfigure((0, 1), weight=1)
        items = [
            ("Logo", lambda: ctrl.add_image("logo"), "PNG with transparency"),
            ("Hook text", lambda: ctrl.add_text_layer("hook"), "Headline at the top - AI generated"),
            ("Subtitles", lambda: ctrl.add_text_layer("subtitle"), "Rendered from the SRT"),
            ("Text", lambda: ctrl.add_text_layer("text"), "Any custom text (CTA, handle...)"),
            ("Sticker / image", lambda: ctrl.add_image("sticker"), "Any PNG / JPG"),
        ]
        for i, (label, cmd, tip) in enumerate(items):
            b = secondary_button(grid, "+  " + label, cmd)
            b.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
            Tooltip(b, tip)
