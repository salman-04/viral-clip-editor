"""Pillow rendering shared by the live preview (scale 1) and the export (scale 4).

Because the same code draws both, the canvas is a faithful WYSIWYG of the output.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PIL import Image, ImageColor, ImageDraw, ImageFilter

from ..config import BLUR_SIGMA, CANVAS_H, CANVAS_W, FG_WIDTH, OUT_W
from .fonts import get_font
from .images import resized_rgba
from .layers import is_image, layer_active
from .srt import Cue, active_cue, split_cues

import os

_MEASURE = ImageDraw.Draw(Image.new("L", (1, 1)))


@dataclass
class Rendered:
    img: Image.Image
    x: int
    y: int
    margin: int = 0

    @property
    def box(self) -> tuple[int, int, int, int]:
        """Content box (x, y, w, h) without the transparent margin."""
        m = self.margin
        return (self.x + m, self.y + m, self.img.width - 2 * m, self.img.height - 2 * m)


@dataclass
class Placement:
    index: int
    rendered: Rendered


def hex_to_rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    try:
        r, g, b = ImageColor.getrgb(color)[:3]
    except (ValueError, TypeError):
        r, g, b = 0, 0, 0
    return r, g, b, int(alpha)


def _with_opacity(img: Image.Image, opacity: int) -> Image.Image:
    if opacity >= 100:
        return img
    opacity = max(0, opacity)
    lut = [int(i * opacity / 100) for i in range(256)]
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lut))
    return out


def wrap_text(text: str, font, max_px: float) -> list[str]:
    out: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            out.append("")
            continue
        line = words[0]
        for w in words[1:]:
            test = f"{line} {w}"
            if _MEASURE.textlength(test, font=font) <= max_px:
                line = test
            else:
                out.append(line)
                line = w
        out.append(line)
    return out


def render_text_layer(layer: dict, scale: float, text: Optional[str] = None) -> Optional[Rendered]:
    """Render a text / hook / subtitle layer. Returns None if the text is empty."""
    txt = layer.get("text", "") if text is None else text
    if layer.get("uppercase"):
        txt = (txt or "").upper()
    txt = (txt or "").strip()
    if not txt:
        return None

    size = float(layer.get("size", 30)) * scale
    font = get_font(layer.get("font", "Arial"), bool(layer.get("bold")),
                    bool(layer.get("italic")), size, layer.get("font_file", "") or "")
    stroke = int(round(float(layer.get("stroke", 0)) * scale))
    max_w = float(layer.get("max_width", 230)) * scale
    bg_on = bool(layer.get("bg_enabled"))
    pad_bg = int(round(float(layer.get("bg_padding", 6)) * scale)) if bg_on else 0
    shadow = int(round(float(layer.get("shadow", 0)) * scale))

    lines = wrap_text(txt, font, max(10.0, max_w - 2 * stroke - 2 * pad_bg))
    joined = "\n".join(lines)
    spacing = int(round(size * float(layer.get("line_spacing", 12)) / 100.0))
    is_sub = layer.get("type") == "subtitle"
    align = "center" if is_sub else layer.get("align", "center")

    bbox = _MEASURE.multiline_textbbox((0, 0), joined, font=font, spacing=spacing,
                                       align=align, stroke_width=stroke)
    tw, th = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
    margin = 2 + shadow * 2
    W = tw + 2 * pad_bg + 2 * margin
    H = th + 2 * pad_bg + 2 * margin
    img = Image.new("RGBA", (max(1, W), max(1, H)), (0, 0, 0, 0))

    if bg_on:
        bg = Image.new("RGBA", img.size, (0, 0, 0, 0))
        alpha = int(255 * max(0, min(100, int(layer.get("bg_opacity", 60)))) / 100)
        radius = int(round(float(layer.get("bg_radius", 6)) * scale))
        ImageDraw.Draw(bg).rounded_rectangle(
            (margin, margin, W - margin - 1, H - margin - 1), radius=max(0, radius),
            fill=hex_to_rgba(layer.get("bg_color", "#000000"), alpha))
        img = Image.alpha_composite(img, bg)

    tx = margin + pad_bg - bbox[0]
    ty = margin + pad_bg - bbox[1]

    if shadow > 0:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        scol = layer.get("shadow_color", "#000000")
        ImageDraw.Draw(sh).multiline_text(
            (tx + shadow, ty + shadow), joined, font=font, fill=scol, spacing=spacing,
            align=align, stroke_width=stroke, stroke_fill=scol)
        sh = sh.filter(ImageFilter.GaussianBlur(max(1.0, shadow * 0.6)))
        img = Image.alpha_composite(img, sh)

    tl = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(tl).multiline_text(
        (tx, ty), joined, font=font, fill=layer.get("color", "#FFFFFF"), spacing=spacing,
        align=align, stroke_width=stroke, stroke_fill=layer.get("stroke_color", "#000000"))
    img = Image.alpha_composite(img, tl)
    img = _with_opacity(img, int(layer.get("opacity", 100)))

    block_w = tw + 2 * pad_bg
    block_h = th + 2 * pad_bg
    lx, ly = float(layer.get("x", 0)) * scale, float(layer.get("y", 0)) * scale
    if is_sub:  # x, y = centre of the text block
        px, py = lx - block_w / 2 - margin, ly - block_h / 2 - margin
    else:       # x, y = top-left of the text box (width = max_width)
        if align == "left":
            px = lx
        elif align == "right":
            px = lx + max_w - block_w
        else:
            px = lx + (max_w - block_w) / 2
        px, py = px - margin, ly - margin
    return Rendered(img, int(round(px)), int(round(py)), margin)


def render_image_layer(layer: dict, scale: float) -> Optional[Rendered]:
    path = layer.get("file_path")
    if not path or not os.path.exists(path):
        return None
    try:
        w = max(1, int(round(float(layer.get("width", 80)) * scale)))
        h = max(1, int(round(float(layer.get("height", 80)) * scale)))
        img = resized_rgba(path, w, h)
    except Exception:
        return None
    img = _with_opacity(img, int(layer.get("opacity", 100)))
    lx, ly = float(layer.get("x", 0)) * scale, float(layer.get("y", 0)) * scale
    cx, cy = lx + w / 2, ly + h / 2
    rot = float(layer.get("rotation", 0) or 0)
    if rot:
        img = img.rotate(-rot, expand=True, resample=Image.BICUBIC)
    return Rendered(img, int(round(cx - img.width / 2)), int(round(cy - img.height / 2)), 0)


def render_layer(layer: dict, scale: float = 1, text: Optional[str] = None) -> Optional[Rendered]:
    """Render any layer (uses placeholder text for empty text / subtitle layers)."""
    if is_image(layer):
        return render_image_layer(layer, scale)
    if text is None and layer.get("type") == "subtitle":
        text = "Subtitle text preview"
    r = render_text_layer(layer, scale, text)
    if r is None and text is None:
        r = render_text_layer(layer, scale, "Hook text" if layer.get("type") == "hook" else "Text")
    return r


def layer_box(layer: dict) -> Optional[tuple[int, int, int, int]]:
    r = render_layer(layer, 1)
    return r.box if r else None


def layer_cues(layer: dict, cues: list[Cue]) -> list[Cue]:
    return split_cues(cues, int(layer.get("words_per_chunk", 0) or 0))


def cover_resize(img: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / img.width, h / img.height)
    nw, nh = max(w, round(img.width * s)), max(h, round(img.height * s))
    r = img.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return r.crop((left, top, left + w, top + h))


def should_reframe(mode: str, w: int, h: int) -> bool:
    """auto = blurred-background reframe only when the source is not already vertical."""
    mode = (mode or "auto").lower()
    if mode == "always":
        return True
    if mode == "never":
        return False
    return (w / h) > 0.7 if h else True


def compose_base(frame: Image.Image, do_reframe: bool) -> Image.Image:
    """Canvas-sized (270x480) background - mirrors the FFmpeg filter graph."""
    W, H = CANVAS_W, CANVAS_H
    if not do_reframe:
        return cover_resize(frame, W, H)
    bg = cover_resize(frame, W, H).filter(ImageFilter.GaussianBlur(BLUR_SIGMA * W / OUT_W))
    fgw = round(FG_WIDTH * W / OUT_W)
    fgh = max(1, round(frame.height * fgw / frame.width))
    bg.paste(frame.resize((fgw, fgh), Image.LANCZOS), ((W - fgw) // 2, (H - fgh) // 2))
    return bg


def _ghost(im: Image.Image, factor: float = 0.4) -> Image.Image:
    lut = [int(i * factor) for i in range(256)]
    out = im.copy()
    out.putalpha(im.getchannel("A").point(lut))
    return out


def compose_preview(base: Image.Image, layers: list[dict], cues: list[Cue], t: float,
                    selected: Optional[int] = None) -> tuple[Image.Image, list[Placement]]:
    """Draw all layers over the base. Returns (image, placements for hit-testing)."""
    img = base.copy()
    placements: list[Placement] = []
    for i, L in enumerate(layers):
        if not L.get("visible", True):
            continue
        active = layer_active(L, t)
        if not active and i != selected:
            continue
        ghost = not active
        if is_image(L):
            r = render_image_layer(L, 1)
        elif L.get("type") == "subtitle":
            cue = active_cue(layer_cues(L, cues), t)
            if cue:
                r = render_text_layer(L, 1, cue.text)
            else:
                r, ghost = render_text_layer(L, 1, "Subtitle text preview"), True
        else:
            r = render_text_layer(L, 1)
            if r is None:
                r = render_text_layer(L, 1, "Hook text" if L.get("type") == "hook" else "Text")
                ghost = True
        if r is None:
            continue
        im = _ghost(r.img) if ghost else r.img
        img.paste(im, (r.x, r.y), im)
        placements.append(Placement(i, r))
    return img, placements
