"""Layer model.

Layers are plain dicts (JSON-friendly, easy to save in presets):

    logo / sticker : file_path, x, y, width, height, rotation
    hook / text    : text, x, y (top-left of text box), size, color, font, ...
    subtitle       : like text, but x, y = CENTER of the text; text comes from the SRT

Common keys on every layer: visible, locked, opacity (0-100), start, end
(seconds; end = 0 means "until the end of the clip").
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import CANVAS_H, CANVAS_W
from .fonts import DEFAULT_FONT
from .images import image_aspect

IMAGE_TYPES = ("logo", "sticker")
TEXT_TYPES = ("hook", "text", "subtitle")
ALL_TYPES = IMAGE_TYPES + TEXT_TYPES
SINGLE_TYPES = ("hook", "subtitle")  # only one of each is allowed

TYPE_LABELS = {
    "logo": "Logo", "sticker": "Sticker", "hook": "Hook text",
    "text": "Text", "subtitle": "Subtitles",
}

# One-click looks for text layers
STYLE_PRESETS: dict[str, dict] = {
    "Viral Yellow": {"color": "#FFE600", "stroke": 2, "stroke_color": "#000000", "bold": True,
                     "shadow": 0, "bg_enabled": False, "uppercase": False},
    "Clean White": {"color": "#FFFFFF", "stroke": 0, "stroke_color": "#000000", "bold": True,
                    "shadow": 2, "shadow_color": "#000000", "bg_enabled": False, "uppercase": False},
    "Black Box": {"color": "#FFFFFF", "stroke": 0, "bold": True, "shadow": 0,
                  "bg_enabled": True, "bg_color": "#000000", "bg_opacity": 70,
                  "bg_padding": 6, "bg_radius": 6, "uppercase": False},
    "Gold Box": {"color": "#161616", "stroke": 0, "bold": True, "shadow": 0,
                 "bg_enabled": True, "bg_color": "#FFD400", "bg_opacity": 100,
                 "bg_padding": 6, "bg_radius": 6, "uppercase": False},
    "Neon Green": {"color": "#39FF14", "stroke": 2, "stroke_color": "#003300", "bold": True,
                   "shadow": 0, "bg_enabled": False, "uppercase": False},
    "Impact Meme": {"font": "Impact", "color": "#FFFFFF", "stroke": 3, "stroke_color": "#000000",
                    "bold": False, "uppercase": True, "shadow": 0, "bg_enabled": False},
}


def _common() -> dict:
    return {"visible": True, "locked": False, "opacity": 100, "start": 0.0, "end": 0.0}


def _text_base() -> dict:
    return {
        "text": "", "x": 20, "y": 60, "size": 30, "color": "#FFFFFF",
        "bold": True, "italic": False, "font": DEFAULT_FONT, "font_file": "",
        "stroke": 2, "stroke_color": "#000000", "max_width": 230,
        "align": "center", "uppercase": False, "line_spacing": 12,
        "shadow": 0, "shadow_color": "#000000",
        "bg_enabled": False, "bg_color": "#000000", "bg_opacity": 60,
        "bg_padding": 6, "bg_radius": 6,
    }


def is_image(layer: dict) -> bool:
    return layer.get("type") in IMAGE_TYPES


def is_text(layer: dict) -> bool:
    return layer.get("type") in TEXT_TYPES


def new_image_layer(kind: str, path: str, width: Optional[int] = None) -> dict:
    width = int(width or (80 if kind == "logo" else 120))
    height = max(1, round(width * image_aspect(path)))
    if kind == "logo":
        x, y = 10, 10
    else:
        x, y = (CANVAS_W - width) // 2, (CANVAS_H - height) // 2
    d = {"type": kind, "file_path": str(path).replace("\\", "/"),
         "x": x, "y": y, "width": width, "height": height, "rotation": 0}
    d.update(_common())
    return d


def new_text_layer(kind: str) -> dict:
    d = {"type": kind}
    d.update(_text_base())
    d.update(_common())
    if kind == "hook":
        d.update({"text": "Your hook here", "x": 20, "y": 60, "size": 30})
    elif kind == "text":
        d.update({"text": "Your text", "x": 20, "y": 200, "size": 26})
    elif kind == "subtitle":
        d.update({"x": 135, "y": 410, "size": 22, "color": "#FFE600", "max_width": 240,
                  "words_per_chunk": 0})
    return d


def normalize_layer(raw: dict) -> Optional[dict]:
    """Fill defaults for a layer loaded from a preset (also upgrades v1 presets)."""
    kind = raw.get("type")
    if kind in IMAGE_TYPES:
        d = {"type": kind, "file_path": "", "x": 10, "y": 10, "width": 80, "height": 80,
             "rotation": 0}
        d.update(_common())
    elif kind in TEXT_TYPES:
        d = new_text_layer(kind)
    else:
        return None
    d.update(raw)
    return d


def layer_title(layer: dict) -> str:
    kind = layer.get("type", "?")
    label = TYPE_LABELS.get(kind, kind)
    if kind in IMAGE_TYPES:
        return f"{label}: {Path(layer.get('file_path', '')).name or '(no file)'}"
    if kind == "subtitle":
        return "Subtitles (from SRT)"
    txt = " ".join(str(layer.get("text", "")).split())
    return f'{label}: "{txt[:22]}{"…" if len(txt) > 22 else ""}"'


def layer_timing(layer: dict) -> tuple[Optional[float], Optional[float]]:
    """(start, end) in seconds; None means unbounded."""
    try:
        s = float(layer.get("start", 0) or 0)
        e = float(layer.get("end", 0) or 0)
    except (TypeError, ValueError):
        s = e = 0.0
    return (s if s > 0 else None), (e if e > 0 else None)


def layer_active(layer: dict, t: float) -> bool:
    if not layer.get("visible", True):
        return False
    s, e = layer_timing(layer)
    if s is not None and t < s:
        return False
    if e is not None and t >= e:
        return False
    return True
