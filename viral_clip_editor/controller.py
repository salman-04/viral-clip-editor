"""User actions: connects UI events to core logic (file dialogs, rendering, AI)."""

from __future__ import annotations

import copy
import shutil
import tempfile
import time
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox
from typing import Optional

from .ai.hooks import HookGenerator
from .config import CANVAS_H, CANVAS_W, IMAGE_EXTS, PRESETS_DIR, VIDEO_EXTS
from .core.exporter import ExportOptions, RenderReport, render_clip
from .core.ffmpeg_tools import CancelToken, Cancelled, extract_frame, probe_video
from .core.layers import SINGLE_TYPES, new_image_layer, new_text_layer
from .core.presets import load_preset, save_preset
from .core.render import layer_box
from .core.srt import parse_srt
from .logging_setup import get_logger
from .utils import open_path

log = get_logger("controller")


class EditorController:
    def __init__(self, app):
        self.app = app
        self.state = app.editor
        self.settings = app.settings
        self.bridge = app.bridge
        self.hooks = HookGenerator(self.settings)
        self.tmp = Path(tempfile.mkdtemp(prefix="vce_"))
        self.frame_cache: dict = {}
        self._frame_job = None
        self.render_busy = False
        self.render_token: Optional[CancelToken] = None

    # ------------------------------------------------------------ helpers
    def last_dir(self) -> str:
        d = str(self.settings.get("last_dir", "") or "")
        return d if d and Path(d).exists() else str(Path.home())

    def remember_dir(self, path) -> None:
        p = Path(path)
        self.settings.set("last_dir", str(p if p.is_dir() else p.parent))

    def presets_dir(self) -> Path:
        PRESETS_DIR.mkdir(parents=True, exist_ok=True)
        return PRESETS_DIR

    def pick_color(self, initial: str) -> Optional[str]:
        try:
            res = colorchooser.askcolor(color=initial, parent=self.app, title="Pick a color")
        except Exception:
            res = colorchooser.askcolor(parent=self.app, title="Pick a color")
        return res[1] if res and res[1] else None

    def shutdown(self) -> None:
        if self.render_token:
            self.render_token.cancel()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----------------------------------------------------------- clip / srt
    def open_clip(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTS))
        path = filedialog.askopenfilename(
            parent=self.app, title="Select a clip", initialdir=self.last_dir(),
            filetypes=[("Video files", exts), ("All files", "*.*")])
        if path:
            self.load_clip(path)

    def load_clip(self, path: str) -> None:
        self.remember_dir(path)
        try:
            info = probe_video(path)
        except FileNotFoundError:
            messagebox.showerror("FFmpeg missing", "ffmpeg / ffprobe was not found on PATH.", parent=self.app)
            return
        if not info.valid:
            messagebox.showerror("Invalid video", "Could not read this video file.", parent=self.app)
            return
        frame = extract_frame(path, 0.0, str(self.tmp / "frame.png"))
        if frame is None:
            messagebox.showerror("Frame error", "FFmpeg could not extract the first frame.", parent=self.app)
            return
        self.frame_cache = {0.0: frame}
        srt = Path(path).with_suffix(".srt")
        cues = parse_srt(srt) if srt.exists() else []
        self.state.set_clip(path, info, frame, cues, str(srt) if srt.exists() else None)
        self.app.set_status(f"Loaded {Path(path).name}" + ("" if cues else "  (no matching .srt found)"))
        self.auto_hook()

    def close_clip(self) -> None:
        if not self.state.has_clip:
            return
        self.state.clear_clip()
        self.frame_cache.clear()
        self.app.set_status("Clip removed (layers kept).")

    def open_srt(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.app, title="Select subtitles", initialdir=self.last_dir(),
            filetypes=[("SubRip subtitles", "*.srt"), ("All files", "*.*")])
        if not path:
            return
        cues = parse_srt(path)
        if not cues:
            messagebox.showwarning("Empty SRT", "No subtitle cues could be read from that file.", parent=self.app)
            return
        self.state.set_cues(cues, path)
        self.app.set_status(f"Loaded {len(cues)} subtitle cues.")
        self.auto_hook()

    def close_srt(self) -> None:
        self.state.set_cues([], None)
        self.app.set_status("Subtitles removed.")

    # --------------------------------------------------------- playhead
    def seek(self, t: float) -> None:
        self.state.set_playhead(t)
        self.request_frame(t)

    def step(self, seconds: float) -> None:
        if self.state.has_clip:
            self.seek(max(0.0, min(self.state.duration, self.state.playhead + seconds)))

    def jump_cue(self, direction: int) -> None:
        starts = [c.start for c in self.state.cues]
        if not starts:
            return
        t = self.state.playhead
        if direction > 0:
            nxt = [s for s in starts if s > t + 0.05]
            target = nxt[0] if nxt else starts[-1]
        else:
            prev = [s for s in starts if s < t - 0.05]
            target = prev[-1] if prev else starts[0]
        self.seek(target + 0.05)

    def request_frame(self, t: float) -> None:
        if not self.state.video_path:
            return
        if self._frame_job:
            self.app.after_cancel(self._frame_job)
        self._frame_job = self.app.after(250, lambda: self._load_frame(t))

    def _load_frame(self, t: float) -> None:
        self._frame_job = None
        path = self.state.video_path
        if not path:
            return
        key = round(t, 1)
        frame = self.frame_cache.get(key)
        if frame is None:
            safe_t = min(t, max(0.0, self.state.duration - 0.15))
            frame = extract_frame(path, safe_t, str(self.tmp / "frame.png"))
            if frame is not None:
                if len(self.frame_cache) > 40:
                    self.frame_cache.clear()
                self.frame_cache[key] = frame
        if frame is not None:
            self.state.set_frame(frame)

    # ------------------------------------------------------------ layers
    def add_image(self, kind: str) -> None:
        patterns = " ".join(IMAGE_EXTS)
        path = filedialog.askopenfilename(
            parent=self.app, title=f"Select {'logo' if kind == 'logo' else 'sticker'} image",
            initialdir=self.last_dir(), filetypes=[("Images", patterns), ("All files", "*.*")])
        if not path:
            return
        self.remember_dir(path)
        try:
            layer = new_image_layer(kind, path)
        except Exception as exc:
            messagebox.showerror("Image error", f"Cannot open this image:\n{exc}", parent=self.app)
            return
        self.state.add_layer(layer)

    def add_text_layer(self, kind: str) -> None:
        if kind in SINGLE_TYPES:
            existing = self.state.find_layer(kind)
            if existing is not None:
                self.state.select(existing)
                self.app.set_status(f"Only one {kind} layer is allowed - selected the existing one.")
                return
        layer = new_text_layer(kind)
        self.state.add_layer(layer)
        if kind == "hook" and self.state.cues:
            self.generate_hook(layer, silent=True)

    def center_layer(self, axis: str) -> None:
        L = self.state.current
        if L is None:
            return
        box = layer_box(L)
        if not box:
            return
        bx, by, bw, bh = box
        if axis == "h":
            self.state.update(self.state.selected, tag="center",
                              x=int(round(L["x"] + (CANVAS_W / 2 - (bx + bw / 2)))))
        else:
            self.state.update(self.state.selected, tag="center",
                              y=int(round(L["y"] + (CANVAS_H / 2 - (by + bh / 2)))))

    # ------------------------------------------------------------- hooks
    def auto_hook(self) -> None:
        for L in list(self.state.layers):
            if L.get("type") == "hook":
                self.generate_hook(L, silent=True)

    def generate_hook(self, layer: Optional[dict] = None, silent: bool = False) -> None:
        if layer is None:
            idx = self.state.find_layer("hook")
            layer = self.state.layers[idx] if idx is not None else None
        if layer is None:
            return
        if not self.state.cues:
            if not silent:
                messagebox.showinfo("No subtitles",
                                    "Load a clip with an .srt first - the hook is generated from "
                                    "the subtitles.", parent=self.app)
            return
        cues = list(self.state.cues)
        self.app.set_status("Generating hook…")

        def done(result, err):
            if err is not None:
                self.app.set_status(f"Hook generation failed: {err}")
                return
            idx = next((i for i, l in enumerate(self.state.layers) if l is layer), None)
            if idx is None:
                return
            self.state.update(idx, tag="ai-hook", text=result.text)
            note = f"{result.source}" + (f" - {result.note}" if result.note else "")
            self.app.set_status(f"Hook: \"{result.text}\"  [{note}]")

        self.bridge.run_bg(lambda: self.hooks.generate(cues), done, name="hook")

    # ---------------------------------------------------------- presets
    def save_preset(self) -> None:
        if not self.state.layers:
            messagebox.showinfo("Nothing to save", "Add at least one layer first.", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            parent=self.app, title="Save preset", defaultextension=".json",
            initialdir=str(self.presets_dir()), initialfile="preset.json",
            filetypes=[("Preset JSON", "*.json")])
        if not path:
            return
        try:
            save_preset(path, self.state.layers, self.state.reframe)
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc), parent=self.app)
            return
        self.app.batch_panel.set_preset_path(path)
        self.app.set_status(f"Preset saved: {Path(path).name}")

    def load_preset(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.app, title="Load preset", initialdir=str(self.presets_dir()),
            filetypes=[("Preset JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            preset = load_preset(path)
        except Exception as exc:
            messagebox.showerror("Preset error", f"Cannot read preset:\n{exc}", parent=self.app)
            return
        self.state.replace_layers(preset.layers, preset.reframe)
        self.app.batch_panel.set_preset_path(path)
        missing = [Path(L["file_path"]).name for L in preset.layers
                   if L["type"] in ("logo", "sticker") and not Path(L.get("file_path", "")).exists()]
        self.app.set_status(f"Preset loaded: {Path(path).name}"
                            + (f"  ·  {len(missing)} image(s) missing: {', '.join(missing)}" if missing else ""))
        self.auto_hook()

    # ---------------------------------------------------------- rendering
    def preview(self) -> None:
        out = self.tmp / f"preview_{int(time.time())}.mp4"
        self._start_render(out, max_t=10, label="Rendering 10 s preview", auto_open=True)

    def export_full(self) -> None:
        if not self.state.video_path:
            messagebox.showinfo("No clip", "Open a clip first.", parent=self.app)
            return
        src = Path(self.state.video_path)
        suffix = str(self.settings.get("export.suffix", "_styled"))
        out_dir = src.parent / str(self.settings.get("export.output_dir_name", "processed"))
        out_dir.mkdir(parents=True, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self.app, title="Export styled clip", defaultextension=".mp4",
            initialdir=str(out_dir), initialfile=f"{src.stem}{suffix}.mp4",
            filetypes=[("MP4 video", "*.mp4")])
        if path:
            self._start_render(Path(path), max_t=None, label="Exporting clip", auto_open=False)

    def cancel_render(self) -> None:
        if self.render_token:
            self.render_token.cancel()

    def _start_render(self, out: Path, max_t: Optional[float], label: str, auto_open: bool) -> None:
        st = self.state
        if self.render_busy:
            self.app.set_status("A render is already running.")
            return
        if not st.video_path or not st.info:
            messagebox.showinfo("No clip", "Open a clip first.", parent=self.app)
            return
        layers, cues = copy.deepcopy(st.layers), list(st.cues)
        video, mode, info = st.video_path, st.reframe, st.info
        opts = ExportOptions.from_settings(self.settings)
        if max_t:
            opts = opts.for_preview()
        token = CancelToken()
        self.render_token, self.render_busy = token, True
        panel = self.app.preview_panel
        panel.show_render_progress(f"{label}…")
        self.app.set_status(f"{label}…")

        def prog(frac: float) -> None:
            self.bridge.call(panel.update_render_progress, frac, f"{label}… {int(frac * 100)}%")

        def work() -> RenderReport:
            return render_clip(video, str(out), layers, cues, mode, opts, max_t=max_t,
                               progress_cb=prog, token=token, info=info)

        def done(report, err):
            self.render_busy = False
            panel.hide_render_progress()
            if isinstance(err, Cancelled):
                self.app.set_status("Render cancelled.")
                return
            if err is not None:
                self.app.set_status("Render failed.")
                messagebox.showerror("Render failed", str(err), parent=self.app)
                return
            self.app.set_status(f"{label}: done ({report.actual:.1f}s)  ->  {out.name}")
            if report.warning:
                messagebox.showwarning("Duration check", report.warning, parent=self.app)
            if auto_open:
                open_path(out)
            elif messagebox.askyesno(
                    "Export finished",
                    f"Saved:\n{out}\n\nDuration: {report.actual:.1f}s (source {st.duration:.1f}s)\n\n"
                    "Play the video now?", parent=self.app):
                open_path(out)

        self.bridge.run_bg(work, done, name="render")
