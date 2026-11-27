"""Global constants and filesystem locations."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "Viral Clip Editor"
APP_ID = "ViralClipEditor"
REPO_URL = ""

# Preview canvas (9:16) and output video size
CANVAS_W, CANVAS_H = 270, 480
OUT_W, OUT_H = 1080, 1920
EXPORT_SCALE = OUT_W // CANVAS_W  # canvas units -> output pixels (4)

# Blurred-background reframe (same technique as the verified vertical.py command)
FG_WIDTH = 800
BLUR_SIGMA = 50

VIDEO_EXTS = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"})
IMAGE_EXTS = ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp")

PROJECT_DIR = Path(__file__).resolve().parent.parent
PRESETS_DIR = PROJECT_DIR / "presets"


def _data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / APP_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


DATA_DIR = _data_dir()
LOG_DIR = DATA_DIR / "logs"
SETTINGS_PATH = DATA_DIR / "settings.json"
