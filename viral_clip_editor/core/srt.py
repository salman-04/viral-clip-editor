"""SRT parsing and subtitle helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional


@dataclass
class Cue:
    start: float
    end: float
    text: str


_TIME_RE = re.compile(
    r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def _to_sec(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000.0


def parse_srt(path) -> list[Cue]:
    raw: Optional[str] = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            raw = Path(path).read_text(encoding=enc)
            break
        except (UnicodeDecodeError, OSError):
            continue
    if raw is None:
        return []
    return parse_srt_text(raw)


def parse_srt_text(raw: str) -> list[Cue]:
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", raw):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            m = _TIME_RE.search(line)
            if not m:
                continue
            g = m.groups()
            start, end = _to_sec(*g[0:4]), _to_sec(*g[4:8])
            text = " ".join(x.strip() for x in lines[i + 1:] if x.strip())
            text = re.sub(r"<[^>]+>", "", text)
            text = re.sub(r"\{\\[^}]*\}", "", text).strip()
            if text and end > start:
                cues.append(Cue(start, end, text))
            break
    cues.sort(key=lambda c: c.start)
    return cues


def active_cue(cues: Iterable[Cue], t: float) -> Optional[Cue]:
    for c in cues:
        if c.start <= t < c.end:
            return c
    return None


def split_cues(cues: list[Cue], words_per_chunk: int) -> list[Cue]:
    """Split long cues into short chunks (e.g. 3 words) with proportional timing."""
    n = int(words_per_chunk or 0)
    if n <= 0:
        return cues
    out: list[Cue] = []
    for c in cues:
        words = c.text.split()
        if len(words) <= n:
            out.append(c)
            continue
        chunks = [words[i:i + n] for i in range(0, len(words), n)]
        if len(chunks) > 1 and len(chunks[-1]) == 1 and n > 1:
            chunks[-2] += chunks.pop()
        total_chars = sum(len(" ".join(ch)) for ch in chunks) or 1
        t, dur = c.start, c.end - c.start
        for ch in chunks:
            text = " ".join(ch)
            share = len(text) / total_chars * dur
            out.append(Cue(t, t + share, text))
            t += share
    return out
