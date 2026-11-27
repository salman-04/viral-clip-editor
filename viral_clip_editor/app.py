"""Main application window: composes the panels.

NOTE: the editor state lives in `self.editor` (not `self.state`) because the Tk
root window already has a `state()` method that customtkinter calls internally.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from . import __app_name__, __version__
from .ai.factory import describe_provider
from .controller import EditorController
from .core.ffmpeg_tools import tools_present
from .logging_setup import get_logger, setup_logging
from .settings import Settings
from .state import EditorState
from .tasks import UiBridge
from .ui.batch_panel import BatchPanel
from .ui.clip_panel import AddLayerPanel, ClipPanel
from .ui.layers_panel import LayersPanel
from .ui.preview_panel import PreviewPanel
from .ui.properties_panel import PropertiesPanel
from .ui.settings_dialog import AboutDialog, SettingsDialog
from .ui.theme import C, font, init_theme
from .ui.toolbar import Toolbar

log = get_logger("app")


class ViralClipEditorApp(ctk.CTk):
    def __init__(self):
        self.settings = Settings()
        init_theme(str(self.settings.get("appearance", "dark")))
        super().__init__()
        self.title(f"{__app_name__}  {__version__}")
        self.configure(fg_color=C.BG)
        try:
            scaling = self._get_window_scaling()
        except Exception:
            scaling = 1.0
        w = min(1400, int(self.winfo_screenwidth() / scaling) - 40)
        h = min(820, int(self.winfo_screenheight() / scaling) - 90)
        self.geometry(f"{w}x{h}+10+10")
        self.minsize(1100, 620)

        self.bridge = UiBridge(self)
        self.editor = EditorState(self.settings)
        self.controller = EditorController(self)
        self._build()
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_status()
        self.after(400, self._startup_checks)

    # ------------------------------------------------------------------ UI
    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        Toolbar(self, self).grid(row=0, column=0, sticky="ew")

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=1, column=0, sticky="nsew", padx=10, pady=(8, 4))
        main.grid_columnconfigure(0, weight=0, minsize=330)
        main.grid_columnconfigure(1, weight=1)
        main.grid_columnconfigure(2, weight=0, minsize=390)
        main.grid_rowconfigure(0, weight=1)

        left = ctk.CTkScrollableFrame(main, width=300, fg_color=C.PANEL, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ClipPanel(left, self).pack(fill="x", pady=(0, 8))
        AddLayerPanel(left, self).pack(fill="x", pady=(0, 8))
        PropertiesPanel(left, self).pack(fill="x")

        self.preview_panel = PreviewPanel(main, self)
        self.preview_panel.grid(row=0, column=1, sticky="ns", padx=4)

        tabs = ctk.CTkTabview(main, width=380, fg_color=C.PANEL, corner_radius=12,
                              segmented_button_selected_color=C.ACCENT,
                              segmented_button_selected_hover_color=C.ACCENT_HOVER)
        tabs.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        self.layers_panel = LayersPanel(tabs.add("Layers"), self)
        self.layers_panel.pack(fill="both", expand=True)
        self.batch_panel = BatchPanel(tabs.add("Batch"), self)
        self.batch_panel.pack(fill="both", expand=True)
        self.side_tabs = tabs

        bar = ctk.CTkFrame(self, fg_color=C.PANEL, corner_radius=0, height=28)
        bar.grid(row=2, column=0, sticky="ew")
        self.status_label = ctk.CTkLabel(bar, text="Ready.", anchor="w", font=font(11))
        self.status_label.pack(side="left", padx=12)
        self.ai_label = ctk.CTkLabel(bar, text="", anchor="e", font=font(11), text_color=C.MUTED)
        self.ai_label.pack(side="right", padx=12)

    def _bind_shortcuts(self):
        def guard(fn):
            def handler(_e=None):
                try:
                    w = self.focus_get()
                except (KeyError, tk.TclError):
                    w = None
                if isinstance(w, (tk.Entry, tk.Text)):
                    return None
                fn()
                return "break"
            return handler

        ed, c = self.editor, self.controller
        for seq, fn in (("<Control-z>", ed.undo), ("<Control-y>", ed.redo),
                        ("<Control-Z>", ed.redo), ("<Delete>", lambda: ed.remove_layer()),
                        ("<Control-d>", lambda: ed.duplicate_layer()),
                        ("<Control-o>", c.open_clip), ("<Control-s>", c.save_preset),
                        ("<Control-p>", c.preview), ("<Control-e>", c.export_full)):
            self.bind_all(seq, guard(fn))

    # ------------------------------------------------------------- actions
    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def refresh_status(self) -> None:
        self.ai_label.configure(text=f"AI: {describe_provider(self.settings)}")

    def open_settings(self) -> None:
        SettingsDialog(self, self.settings, self.bridge, on_saved=self._settings_saved)

    def _settings_saved(self) -> None:
        self.refresh_status()
        self.set_status("Settings saved.")

    def show_about(self) -> None:
        AboutDialog(self)

    def _startup_checks(self) -> None:
        if not tools_present():
            messagebox.showerror(
                "FFmpeg not found",
                "FFmpeg / ffprobe was not found on PATH.\n\nInstall FFmpeg, open a NEW terminal and check "
                "that  ffmpeg -version  works. Previews and exports need it.", parent=self)

    def on_close(self) -> None:
        try:
            self.settings.save()
            self.controller.shutdown()
            self.bridge.stop()
        finally:
            self.destroy()


def run() -> None:
    setup_logging()
    log.info("Starting %s %s", __app_name__, __version__)
    app = ViralClipEditorApp()
    app.mainloop()
