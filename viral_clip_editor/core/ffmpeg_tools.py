"""Thin, safe wrappers around ffmpeg / ffprobe."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image

from ..logging_setup import get_logger

log = get_logger("ffmpeg")

NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
KNOWN_ENCODERS = ("libx264", "h264_nvenc", "h264_qsv", "h264_amf")


class FFmpegError(RuntimeError):
    """FFmpeg exited with an error."""


class Cancelled(Exception):
    """The user cancelled the running job."""


class CancelToken:
    """Thread-safe cancel flag that can also kill the running ffmpeg process."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        self._event.set()
        with self._lock:
            self._terminate()

    def attach(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self._proc = proc
            if self._event.is_set():
                self._terminate()

    def detach(self) -> None:
        with self._lock:
            self._proc = None

    def _terminate(self) -> None:
        try:
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
        except Exception:
            pass


@dataclass
class VideoInfo:
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 30.0
    fps_expr: str = "30"
    has_audio: bool = False

    @property
    def valid(self) -> bool:
        return self.duration > 0 and self.width > 0 and self.height > 0


def run_cmd(cmd, timeout: Optional[float] = None) -> subprocess.CompletedProcess:
    """Run a command and capture text output. Never raises on non-zero exit."""
    return subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
        errors="replace", creationflags=NO_WINDOW, timeout=timeout)


def tools_present() -> bool:
    return bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe") or shutil.which("ffmpeg"))


def _first_line(cmd) -> str:
    try:
        r = run_cmd(cmd, timeout=15)
        text = (r.stdout or r.stderr or "").strip()
        return text.splitlines()[0] if text else ""
    except Exception:
        return ""


def ffmpeg_version() -> str:
    return _first_line(["ffmpeg", "-version"])


def ffprobe_version() -> str:
    return _first_line(["ffprobe", "-version"])


def available_encoders() -> list[str]:
    try:
        r = run_cmd(["ffmpeg", "-hide_banner", "-encoders"], timeout=20)
        found = [e for e in KNOWN_ENCODERS if re.search(rf"\b{e}\b", r.stdout or "")]
        return found or ["libx264"]
    except Exception:
        return ["libx264"]


def _parse_rate(value: str):
    try:
        if "/" in value:
            n, d = value.split("/")
            n, d = float(n), float(d)
            if n <= 0 or d <= 0:
                return None
            fps, expr = n / d, f"{int(n)}/{int(d)}"
        else:
            fps, expr = float(value), value
        if 1 <= fps <= 240:
            return fps, expr
    except (ValueError, ZeroDivisionError):
        pass
    return None


def probe_video(path) -> VideoInfo:
    """Read duration / size / fps / audio presence (ffprobe, falls back to ffmpeg -i)."""
    info = VideoInfo()
    data: dict = {}
    try:
        r = run_cmd(["ffprobe", "-v", "error", "-print_format", "json",
                     "-show_format", "-show_streams", path], timeout=60)
        data = json.loads(r.stdout or "{}")
    except (FileNotFoundError, ValueError, subprocess.TimeoutExpired):
        data = {}

    stream_duration = 0.0
    for s in data.get("streams", []) or []:
        ctype = s.get("codec_type")
        if ctype == "audio":
            info.has_audio = True
        elif ctype == "video" and info.width == 0:
            if (s.get("disposition") or {}).get("attached_pic") == 1:
                continue
            w, h = int(s.get("width", 0) or 0), int(s.get("height", 0) or 0)
            rot = 0
            try:
                rot = int(float((s.get("tags") or {}).get("rotate", 0)))
            except (ValueError, TypeError):
                pass
            for sd in s.get("side_data_list") or []:
                if "rotation" in sd:
                    try:
                        rot = int(float(sd["rotation"]))
                    except (ValueError, TypeError):
                        pass
            if abs(rot) % 180 == 90:
                w, h = h, w
            info.width, info.height = w, h
            for key in ("avg_frame_rate", "r_frame_rate"):
                parsed = _parse_rate(str(s.get(key, "")))
                if parsed:
                    info.fps, info.fps_expr = parsed
                    break
            try:
                stream_duration = float(s.get("duration", 0) or 0)
            except ValueError:
                stream_duration = 0.0
    try:
        info.duration = float((data.get("format") or {}).get("duration", 0) or 0)
    except ValueError:
        info.duration = 0.0
    if info.duration <= 0:
        info.duration = stream_duration

    if info.duration <= 0 or info.width <= 0:
        try:
            r = run_cmd(["ffmpeg", "-hide_banner", "-i", path], timeout=60)
        except FileNotFoundError:
            return info
        text = r.stderr or ""
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
        if m:
            info.duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        m = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", text)
        if m:
            info.width, info.height = int(m.group(1)), int(m.group(2))
        m = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
        if m:
            parsed = _parse_rate(m.group(1))
            if parsed:
                info.fps, info.fps_expr = parsed
        info.has_audio = info.has_audio or "Audio:" in text
    return info


def extract_frame(video, t: float, out_png) -> Optional[Image.Image]:
    """Extract a single frame at time t (seconds) as an RGB PIL image (or None)."""
    try:
        if os.path.exists(out_png):
            os.remove(out_png)
    except OSError:
        pass
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{max(0.0, t):.3f}", "-i", video, "-vframes", "1",
           "-vf", "scale='min(720,iw)':-2", out_png]
    try:
        run_cmd(cmd, timeout=60)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if os.path.exists(out_png):
        try:
            with Image.open(out_png) as im:
                return im.convert("RGB")
        except Exception:
            return None
    return None


def run_ffmpeg(cmd, total_seconds: float,
               progress_cb: Optional[Callable[[float], None]] = None,
               token: Optional[CancelToken] = None) -> None:
    """Run ffmpeg (expects `-progress pipe:1` in cmd). Raises FFmpegError / Cancelled."""
    cmd = [str(c) for c in cmd]
    log.info("ffmpeg start (%d args)", len(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW)
    if token:
        token.attach(proc)
    tail: deque = deque(maxlen=30)
    last_pct = -1
    code = -1
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.strip()
            if line.startswith(("out_time_us=", "out_time_ms=")):
                try:
                    secs = int(line.split("=", 1)[1]) / 1_000_000.0
                except ValueError:
                    continue
                if progress_cb and total_seconds > 0:
                    frac = max(0.0, min(1.0, secs / total_seconds))
                    pct = int(frac * 100)
                    if pct != last_pct:
                        last_pct = pct
                        progress_cb(frac)
            elif re.match(r"^[a-z_0-9]+=", line):
                continue
            elif line:
                tail.append(line)
        code = proc.wait()
    finally:
        if token:
            token.detach()
        if proc.poll() is None:
            proc.kill()
    if token and token.cancelled:
        raise Cancelled()
    if code != 0:
        raise FFmpegError(f"FFmpeg failed (exit code {code}):\n" + "\n".join(tail))
