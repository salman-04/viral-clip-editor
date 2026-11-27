"""Cached image loading for logo / sticker layers."""

from __future__ import annotations

import os

from PIL import Image

_originals: dict = {}
_resized: dict = {}


def load_rgba(path: str) -> Image.Image:
    mtime = os.path.getmtime(path)
    hit = _originals.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    with Image.open(path) as im:
        img = im.convert("RGBA")
    _originals[path] = (mtime, img)
    return img


def image_aspect(path: str) -> float:
    """height / width of an image file (1.0 if unreadable)."""
    try:
        im = load_rgba(path)
        return im.height / im.width
    except Exception:
        return 1.0


def resized_rgba(path: str, w: int, h: int) -> Image.Image:
    """Cached resized copy. Callers must NOT modify the returned image in place."""
    key = (path, w, h)
    img = _resized.get(key)
    if img is None:
        if len(_resized) > 80:
            _resized.clear()
        img = load_rgba(path).resize((w, h), Image.LANCZOS)
        _resized[key] = img
    return img
