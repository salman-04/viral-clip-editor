"""Batch processing of a folder of clips (runs in a worker thread)."""

from __future__ import annotations

import copy
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..config import VIDEO_EXTS
from ..logging_setup import get_logger
from .exporter import ExportOptions, render_clip
from .ffmpeg_tools import CancelToken, Cancelled, probe_video
from .srt import parse_srt

log = get_logger("batch")

PENDING, RUNNING, DONE, FAILED, SKIPPED, CANCELLED = (
    "pending", "running", "done", "failed", "skipped", "cancelled")


@dataclass
class BatchItem:
    video: Path
    srt: Optional[Path] = None
    status: str = PENDING
    message: str = ""
    output: Optional[Path] = None


def list_batch_videos(folder, suffix: str = "_styled") -> list[Path]:
    return sorted(p for p in Path(folder).iterdir()
                  if p.is_file() and p.suffix.lower() in VIDEO_EXTS
                  and not p.stem.endswith(suffix))


def make_items(folder, suffix: str = "_styled") -> list[BatchItem]:
    items = []
    for v in list_batch_videos(folder, suffix):
        srt = v.with_suffix(".srt")
        items.append(BatchItem(video=v, srt=srt if srt.exists() else None))
    return items


def _fmt_eta(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class BatchRunner:
    """Processes items one by one. A failing clip is logged and the batch continues.

    All callbacks are invoked from the worker thread - the UI must marshal them.
    """

    def __init__(self, items: list[BatchItem], out_dir, layers: list[dict], reframe: str,
                 options: ExportOptions, hook_generator, use_ai: bool, skip_existing: bool,
                 suffix: str,
                 on_log: Callable[[str], None],
                 on_item: Callable[[int, BatchItem], None],
                 on_progress: Callable[[float, str], None],
                 on_finished: Callable[[dict], None]):
        self.items = items
        self.out_dir = Path(out_dir)
        self.layers = layers
        self.reframe = reframe
        self.options = options
        self.hook_generator = hook_generator
        self.use_ai = use_ai
        self.skip_existing = skip_existing
        self.suffix = suffix
        self.on_log, self.on_item = on_log, on_item
        self.on_progress, self.on_finished = on_progress, on_finished
        self.token = CancelToken()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="batch")
        self._thread.start()

    def cancel(self) -> None:
        self.token.cancel()

    # ------------------------------------------------------------------
    def _log(self, msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        log.info(msg)
        self.on_log(line)
        try:
            with open(self.out_dir / "batch_log.txt", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def _run(self) -> None:
        n = len(self.items)
        counts = {"ok": 0, "failed": 0, "skipped": 0, "cancelled": False, "out_dir": str(self.out_dir)}
        durations: list[float] = []
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self._log(f"Cannot create output folder: {exc}")
            counts["failed"] = n
            self.on_finished(counts)
            return
        self._log(f"=== Batch started: {n} clips -> {self.out_dir} ===")

        for i, item in enumerate(self.items):
            if self.token.cancelled:
                counts["cancelled"] = True
                break
            out = self.out_dir / f"{item.video.stem}{self.suffix}.mp4"
            item.output = out
            if self.skip_existing and out.exists():
                item.status, item.message = SKIPPED, "output already exists"
                counts["skipped"] += 1
                self.on_item(i, item)
                self._log(f"{item.video.name}: skipped (already processed)")
                continue

            item.status, item.message = RUNNING, ""
            self.on_item(i, item)
            t0 = time.time()
            self.on_progress(i / n, f"[{i + 1}/{n}] {item.video.name}")
            try:
                cues = []
                if item.srt and item.srt.exists():
                    cues = parse_srt(item.srt)
                    self._log(f"{item.video.name}: SRT loaded ({len(cues)} cues)")
                else:
                    self._log(f"{item.video.name}: WARNING no matching .srt - subtitles skipped")

                clip_layers = []
                for L in copy.deepcopy(self.layers):
                    if L.get("type") in ("logo", "sticker") and not os.path.exists(L.get("file_path", "")):
                        self._log(f"{item.video.name}: WARNING image missing, layer skipped: "
                                  f"{L.get('file_path')}")
                        continue
                    clip_layers.append(L)

                if self.use_ai and cues:
                    for L in clip_layers:
                        if L.get("type") == "hook":
                            res = self.hook_generator.generate(cues)
                            L["text"] = res.text
                            self._log(f"{item.video.name}: hook \"{res.text}\" [{res.source}"
                                      f"{': ' + res.note if res.note else ''}]")

                info = probe_video(item.video)

                def prog(frac, i=i, name=item.video.name):
                    eta = ""
                    if durations:
                        avg = sum(durations) / len(durations)
                        eta = f" - ETA {_fmt_eta(avg * (n - i - frac))}"
                    self.on_progress((i + frac) / n, f"[{i + 1}/{n}] {name} - {int(frac * 100)}%{eta}")

                report = render_clip(item.video, out, clip_layers, cues, self.reframe,
                                     self.options, progress_cb=prog, token=self.token, info=info)
                durations.append(time.time() - t0)
                item.status = DONE
                item.message = f"{report.actual:.1f}s"
                counts["ok"] += 1
                msg = f"{item.video.name}: OK -> {out.name} ({report.actual:.1f}s of {report.expected:.1f}s)"
                if report.warning:
                    msg += f"  WARNING: {report.warning}"
                self._log(msg)
            except Cancelled:
                item.status, item.message = CANCELLED, "cancelled"
                counts["cancelled"] = True
                self.on_item(i, item)
                self._log(f"{item.video.name}: cancelled")
                break
            except Exception as exc:
                item.status = FAILED
                item.message = str(exc).splitlines()[0][:120] if str(exc) else "error"
                counts["failed"] += 1
                self._log(f"{item.video.name}: ERROR {exc}")
                log.exception("clip failed")
            self.on_item(i, item)

        self._log(f"=== Finished. OK: {counts['ok']}  Failed: {counts['failed']}  "
                  f"Skipped: {counts['skipped']}{'  (cancelled)' if counts['cancelled'] else ''} ===")
        self.on_finished(counts)
