"""Small stateless helpers shared by core and UI code."""

from __future__ import annotations

import os
import re
import subprocess
import sys

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def fmt_time(t: float) -> str:
    t = max(0.0, float(t))
    m = int(t // 60)
    return f"{m:02d}:{t - 60 * m:04.1f}"


def fmt_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def safe_color(color: str, default: str = "#FFFFFF") -> str:
    return color if isinstance(color, str) and _HEX_RE.match(color) else default


def contrast_color(hexcolor: str) -> str:
    h = safe_color(hexcolor).lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def open_path(path) -> bool:
    """Open a file or folder with the OS default application."""
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False
