"""Preset save / load (preset.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..config import CANVAS_H, CANVAS_W
from .layers import normalize_layer

PRESET_VERSION = 2


@dataclass
class PresetData:
    layers: list = field(default_factory=list)
    reframe: str = "auto"
    name: str = ""


def save_preset(path, layers: list[dict], reframe: str = "auto", name: str = "") -> None:
    data = {
        "app": "viral_clip_editor",
        "version": PRESET_VERSION,
        "name": name or Path(path).stem,
        "created": datetime.now().isoformat(timespec="seconds"),
        "canvas": {"width": CANVAS_W, "height": CANVAS_H},
        "reframe": reframe,
        "layers": layers,
    }
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_preset(path) -> PresetData:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    layers = [n for n in (normalize_layer(L) for L in data.get("layers", [])) if n]
    reframe = data.get("reframe", "auto")
    if reframe not in ("auto", "always", "never"):
        reframe = "auto"
    return PresetData(layers=layers, reframe=reframe, name=data.get("name", Path(path).stem))
