"""Right column - 'Batch' tab."""

from __future__ import annotations

import copy
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from ..core.batch import (CANCELLED, DONE, FAILED, PENDING, RUNNING, SKIPPED, BatchItem,
                          BatchRunner, make_items)
from ..core.exporter import ExportOptions
from ..core.presets import load_preset
from ..utils import open_path
from .theme import C, font
from .widgets import danger_button, muted_label, secondary_button, success_button

STATUS_STYLE = {
    PENDING: ("○", C.MUTED), RUNNING: ("◐", C.ACCENT), DONE: ("✔", C.SUCCESS),
    FAILED: ("✖", C.DANGER), SKIPPED: ("↷", C.WARN), CANCELLED: ("■", C.WARN),
}


class BatchPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.state, self.ctrl, self.settings = app, app.editor, app.controller, app.settings
        self.bridge = app.bridge
        self.folder: Optional[Path] = None
        self.out_dir: Optional[Path] = None
        self.preset_path: Optional[str] = None
        self.runner: Optional[BatchRunner] = None
        self.items: list[BatchItem] = []
        self._rows: list[dict] = []
        self._build()

    # ---------------------------------------------------------------- UI
    def _build(self):
        ctk.CTkLabel(self, text="Batch process", font=font(14, "bold")).pack(anchor="w", pady=(2, 4))

        card = ctk.CTkFrame(self, fg_color=C.CARD, corner_radius=10)
        card.pack(fill="x")
        r1 = ctk.CTkFrame(card, fg_color="transparent")
        r1.pack(fill="x", padx=10, pady=(10, 0))
        secondary_button(r1, "1. Clips folder…", self.choose_folder).pack(side="left")
        self.folder_label = muted_label(r1, "(none)", wraplength=210)
        self.folder_label.pack(side="left", padx=8)

        ctk.CTkLabel(card, text="2. Styling source", font=font(12), text_color=C.MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        self.source = ctk.CTkSegmentedButton(card, values=["Preset file", "Current layers"],
                                             selected_color=C.ACCENT, selected_hover_color=C.ACCENT_HOVER)
        self.source.set("Current layers")
        self.source.pack(fill="x", padx=10, pady=4)
        r2 = ctk.CTkFrame(card, fg_color="transparent")
        r2.pack(fill="x", padx=10)
        secondary_button(r2, "Choose preset…", self.choose_preset).pack(side="left")
        self.preset_label = muted_label(r2, "(none)", wraplength=210)
        self.preset_label.pack(side="left", padx=8)

        ctk.CTkLabel(card, text="3. Options", font=font(12), text_color=C.MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        self.ai_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(card, text="Generate a hook for every clip with AI", variable=self.ai_var,
                        font=font(12), fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER).pack(anchor="w", padx=12, pady=2)
        self.skip_var = ctk.BooleanVar(value=bool(self.settings.get("export.skip_existing", False)))
        ctk.CTkCheckBox(card, text="Skip clips that are already processed", variable=self.skip_var,
                        font=font(12), fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER).pack(anchor="w", padx=12, pady=2)
        r3 = ctk.CTkFrame(card, fg_color="transparent")
        r3.pack(fill="x", padx=10, pady=(4, 10))
        secondary_button(r3, "Output folder…", self.choose_output, width=110).pack(side="left")
        self.out_label = muted_label(r3, "(<folder>/processed)", wraplength=200)
        self.out_label.pack(side="left", padx=8)

        self.list_frame = ctk.CTkScrollableFrame(self, fg_color=C.CARD, corner_radius=10, height=150)
        self.list_frame.pack(fill="both", expand=True, pady=8)
        muted_label(self.list_frame, "Choose a folder to list its clips.").pack(padx=8, pady=8)

        brow = ctk.CTkFrame(self, fg_color="transparent")
        brow.pack(fill="x")
        brow.grid_columnconfigure(0, weight=1)
        self.start_btn = success_button(brow, "▶  Batch Process", self.start, height=36)
        self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.cancel_btn = danger_button(brow, "Cancel", self.cancel, height=36, width=70, state="disabled")
        self.cancel_btn.grid(row=0, column=1)
        secondary_button(brow, "Open output", self.open_output, height=36, width=100).grid(row=0, column=2, padx=(4, 0))

        self.progress = ctk.CTkProgressBar(self, progress_color=C.ACCENT)
        self.progress.set(0)
        self.progress.pack(fill="x", pady=(8, 2))
        self.progress_label = muted_label(self, "Idle")
        self.progress_label.pack(fill="x")
        self.log_box = ctk.CTkTextbox(self, height=110, wrap="word", font=font(11))
        self.log_box.pack(fill="x", pady=(4, 0))
        self.log_box.configure(state="disabled")

    # ----------------------------------------------------------- choices
    def set_preset_path(self, path: str):
        self.preset_path = path
        self.preset_label.configure(text=Path(path).name)
        self.source.set("Preset file")

    def choose_preset(self):
        path = filedialog.askopenfilename(parent=self.app, title="Choose preset",
                                          initialdir=str(self.ctrl.presets_dir()),
                                          filetypes=[("Preset JSON", "*.json"), ("All files", "*.*")])
        if path:
            self.set_preset_path(path)

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.app, title="Folder with clips (+ matching .srt)",
                                       initialdir=self.ctrl.last_dir())
        if not path:
            return
        self.ctrl.remember_dir(path)
        self.folder = Path(path)
        self.out_dir = self.folder / str(self.settings.get("export.output_dir_name", "processed"))
        self.folder_label.configure(text=str(self.folder))
        self.out_label.configure(text=str(self.out_dir))
        self.scan()

    def choose_output(self):
        path = filedialog.askdirectory(parent=self.app, title="Output folder",
                                       initialdir=str(self.folder or self.ctrl.last_dir()))
        if path:
            self.out_dir = Path(path)
            self.out_label.configure(text=str(self.out_dir))

    def open_output(self):
        if self.out_dir and self.out_dir.exists():
            open_path(self.out_dir)
        else:
            messagebox.showinfo("Output", "The output folder does not exist yet.", parent=self.app)

    def scan(self):
        suffix = str(self.settings.get("export.suffix", "_styled"))
        self.items = make_items(self.folder, suffix) if self.folder else []
        self._render_items()
        with_srt = sum(1 for i in self.items if i.srt)
        self.progress_label.configure(text=f"{len(self.items)} clip(s) found, {with_srt} with a matching .srt")

    def _render_items(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self._rows = []
        if not self.items:
            muted_label(self.list_frame, "No video files found in that folder.").pack(padx=8, pady=8)
            return
        for item in self.items:
            row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
            row.pack(fill="x", pady=1)
            glyph = ctk.CTkLabel(row, text="○", width=22, font=font(13, "bold"), text_color=C.MUTED)
            glyph.pack(side="left")
            name = ctk.CTkLabel(row, text=item.video.name, anchor="w", font=font(11))
            name.pack(side="left", fill="x", expand=True)
            note = ctk.CTkLabel(row, text="" if item.srt else "no .srt", font=font(10),
                                text_color=C.WARN, anchor="e")
            note.pack(side="right", padx=4)
            self._rows.append({"glyph": glyph, "note": note})

    # ------------------------------------------------------------- run
    def start(self):
        if self.runner is not None:
            return
        if not self.folder or not self.items:
            messagebox.showinfo("Batch", "Choose a folder that contains video clips first.", parent=self.app)
            return
        if self.source.get() == "Preset file":
            if not self.preset_path:
                messagebox.showinfo("Batch", "Choose a preset file (or switch to 'Current layers').", parent=self.app)
                return
            try:
                preset = load_preset(self.preset_path)
            except Exception as exc:
                messagebox.showerror("Preset error", f"Cannot read preset:\n{exc}", parent=self.app)
                return
            layers, reframe = preset.layers, preset.reframe
        else:
            layers, reframe = copy.deepcopy(self.state.layers), self.state.reframe
        if not layers:
            messagebox.showinfo("Batch", "There are no layers to apply.", parent=self.app)
            return

        for item in self.items:
            item.status, item.message = PENDING, ""
        self._render_items()
        suffix = str(self.settings.get("export.suffix", "_styled"))
        self.progress.set(0)
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

        b = self.bridge
        self.runner = BatchRunner(
            self.items, self.out_dir or (self.folder / "processed"), layers, reframe,
            ExportOptions.from_settings(self.settings), self.ctrl.hooks,
            use_ai=bool(self.ai_var.get()), skip_existing=bool(self.skip_var.get()), suffix=suffix,
            on_log=lambda m: b.call(self._on_log, m),
            on_item=lambda i, it: b.call(self._on_item, i),
            on_progress=lambda f, t: b.call(self._on_progress, f, t),
            on_finished=lambda s: b.call(self._on_finished, s))
        self.start_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.runner.start()

    def cancel(self):
        if self.runner:
            self.runner.cancel()
            self._on_log("Cancelling…")

    def _on_log(self, line: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line + "\n")
        try:
            self.log_box.see("end")
        except Exception:
            pass
        self.log_box.configure(state="disabled")

    def _on_item(self, idx: int):
        if idx >= len(self._rows) or idx >= len(self.items):
            return
        item = self.items[idx]
        glyph, color = STATUS_STYLE.get(item.status, STATUS_STYLE[PENDING])
        self._rows[idx]["glyph"].configure(text=glyph, text_color=color)
        if item.message:
            self._rows[idx]["note"].configure(text=item.message[:28], text_color=color)

    def _on_progress(self, frac: float, text: str):
        self.progress.set(max(0.0, min(1.0, frac)))
        self.progress_label.configure(text=text)

    def _on_finished(self, summary: dict):
        self.runner = None
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        cancelled = summary.get("cancelled")
        if not cancelled:
            self.progress.set(1.0)
        self.progress_label.configure(
            text=f"Finished - {summary['ok']} ok, {summary['failed']} failed, {summary['skipped']} skipped"
                 + (" (cancelled)" if cancelled else ""))
        self.app.set_status("Batch finished.")
        if messagebox.askyesno("Batch finished",
                               f"Succeeded: {summary['ok']}\nFailed: {summary['failed']}\n"
                               f"Skipped: {summary['skipped']}\n\nOpen the output folder?\n{summary['out_dir']}",
                               parent=self.app):
            open_path(summary["out_dir"])
