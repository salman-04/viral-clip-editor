"""FFmpeg export: bakes all layers into the video.

DURATION LOCK
-------------
The output always has the same duration as the source clip:
  * video is normalised to constant frame-rate with reset timestamps
    (``fps=...,setpts=PTS-STARTPTS``), so variable-frame-rate sources cannot drift,
  * audio timestamps are re-synchronised (``aresample=async=1:first_pts=0``),
  * a hard ``-t <source duration>`` cap is applied,
  * after rendering, the output duration is probed and compared with the source.
"""

from __future__ import annotations

import dataclasses
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..config import BLUR_SIGMA, FG_WIDTH, EXPORT_SCALE, OUT_H, OUT_W
from ..logging_setup import get_logger
from .ffmpeg_tools import CancelToken, FFmpegError, VideoInfo, probe_video, run_ffmpeg
from .layers import is_image, layer_timing
from .render import layer_cues, render_image_layer, render_text_layer, should_reframe
from .srt import Cue

log = get_logger("export")


@dataclass
class ExportOptions:
    encoder: str = "libx264"
    crf: int = 23
    preset: str = "veryfast"
    audio_bitrate: str = "160k"
    verify: bool = True

    @classmethod
    def from_settings(cls, settings) -> "ExportOptions":
        s = settings.section("export")
        return cls(
            encoder=str(s.get("encoder", "libx264")),
            crf=int(s.get("crf", 23)),
            preset=str(s.get("preset", "veryfast")),
            audio_bitrate=str(s.get("audio_bitrate", "160k")),
            verify=bool(s.get("verify_duration", True)),
        )

    def for_preview(self) -> "ExportOptions":
        return dataclasses.replace(self, preset="ultrafast")


@dataclass
class RenderReport:
    expected: float
    actual: float
    warning: str = ""


def build_overlays(layers: list[dict], cues: list[Cue], tmpdir: str,
                   max_t: Optional[float] = None) -> list[dict]:
    """Pre-render every overlay to a PNG at 1080x1920 scale."""
    S = EXPORT_SCALE
    out: list[dict] = []
    counter = [0]

    def save(im) -> str:
        counter[0] += 1
        p = os.path.join(tmpdir, f"ov_{counter[0]:04d}.png")
        im.save(p)
        return p

    for L in layers:
        if not L.get("visible", True):
            continue
        s, e = layer_timing(L)
        kind = L.get("type")
        if kind == "subtitle":
            for c in layer_cues(L, cues):
                if max_t is not None and c.start >= max_t:
                    break
                start = max(c.start, s or 0.0)
                end = c.end if e is None else min(c.end, e)
                if end <= start:
                    continue
                r = render_text_layer(L, S, c.text)
                if r:
                    out.append({"path": save(r.img), "x": r.x, "y": r.y, "start": start, "end": end})
            continue
        r = render_image_layer(L, S) if is_image(L) else render_text_layer(L, S)
        if r:
            out.append({"path": save(r.img), "x": r.x, "y": r.y, "start": s, "end": e})
    return out


def _enable(start: Optional[float], end: Optional[float]) -> str:
    parts = []
    if start is not None and start > 0:
        parts.append(f"gte(t,{start:.3f})")
    if end is not None:
        parts.append(f"lt(t,{end:.3f})")
    return f":enable='{'*'.join(parts)}'" if parts else ""


def build_filter_complex(overlays: list[dict], reframe: bool, fps_expr: str = "30") -> str:
    q = 4  # the blur is computed at 1/4 size (identical look, much faster)
    parts = [f"[0:v]fps={fps_expr},setpts=PTS-STARTPTS[v0]"]
    if reframe:
        parts.append("[v0]split=2[bg][fg]")
        parts.append(
            f"[bg]scale={OUT_W // q}:{OUT_H // q}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W // q}:{OUT_H // q},gblur=sigma={BLUR_SIGMA / q},"
            f"scale={OUT_W}:{OUT_H},setsar=1[bgblur]")
        parts.append(f"[fg]scale={FG_WIDTH}:-2[fgscaled]")
        parts.append("[bgblur][fgscaled]overlay=(W-w)/2:(H-h)/2[b0]")
    else:
        parts.append(
            f"[v0]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},setsar=1[b0]")
    last = "b0"
    for i, o in enumerate(overlays, 1):
        parts.append(
            f"[{last}][{i}:v]overlay=x={o['x']}:y={o['y']}{_enable(o.get('start'), o.get('end'))}[b{i}]")
        last = f"b{i}"
    parts.append(f"[{last}]format=yuv420p[out]")
    return ";".join(parts)


def encoder_args(opts: ExportOptions) -> list[str]:
    crf = str(int(opts.crf))
    enc = opts.encoder
    if enc == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", crf, "-b:v", "0"]
    if enc == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", crf, "-preset", "medium"]
    if enc == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp",
                "-qp_i", crf, "-qp_p", crf, "-qp_b", crf]
    return ["-c:v", "libx264", "-preset", opts.preset, "-crf", crf]


def render_clip(video_path, out_path, layers: list[dict], cues: list[Cue], reframe_mode: str,
                options: ExportOptions, max_t: Optional[float] = None,
                progress_cb: Optional[Callable[[float], None]] = None,
                token: Optional[CancelToken] = None,
                info: Optional[VideoInfo] = None) -> RenderReport:
    """Render a clip with all layers. The output keeps the source duration."""
    info = info or probe_video(video_path)
    if not info.valid:
        raise FFmpegError("Could not read the video (duration / size). Is the file valid?")
    reframe = should_reframe(reframe_mode, info.width, info.height)
    total = min(info.duration, max_t) if max_t else info.duration
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="vce_ov_") as td:
        overlays = build_overlays(layers, cues, td, max_t)
        fc = build_filter_complex(overlays, reframe, info.fps_expr)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostats",
               "-progress", "pipe:1", "-i", video_path]
        for o in overlays:
            cmd += ["-i", o["path"]]
        cmd += ["-filter_complex", fc, "-map", "[out]"]
        if info.has_audio:
            cmd += ["-map", "0:a:0", "-af", "aresample=async=1:first_pts=0"]
        cmd += ["-t", f"{total:.3f}"]
        cmd += encoder_args(options)
        cmd += ["-pix_fmt", "yuv420p"]
        if info.has_audio:
            cmd += ["-c:a", "aac", "-b:a", options.audio_bitrate]
        cmd += ["-movflags", "+faststart", out_path]
        try:
            run_ffmpeg(cmd, total, progress_cb, token)
        except Exception:
            try:
                if os.path.exists(out_path):
                    os.remove(out_path)
            except OSError:
                pass
            raise

    actual = total
    warning = ""
    if options.verify:
        try:
            actual = probe_video(out_path).duration or total
            if abs(actual - total) > max(0.35, total * 0.02):
                warning = (f"Output duration is {actual:.2f}s but the expected duration is "
                           f"{total:.2f}s. Please report this with the clip's details.")
                log.warning(warning)
        except Exception as exc:  # verification must never fail the export
            log.warning("Duration verification skipped: %s", exc)
    return RenderReport(expected=total, actual=actual, warning=warning)
