"""Font discovery and loading (Windows system fonts + custom font files)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import ImageFont

# family -> (regular, bold, italic, bold-italic) file names
FONT_FAMILIES: dict[str, tuple[str, str, str, str]] = {
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Arial Black": ("ariblk.ttf",) * 4,
    "Impact": ("impact.ttf",) * 4,
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "Trebuchet MS": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Comic Sans MS": ("comic.ttf", "comicbd.ttf", "comici.ttf", "comicz.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
}


def _font_dirs() -> list[Path]:
    dirs = [Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    dirs += [Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/truetype/liberation"),
             Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental")]
    return [d for d in dirs if d.exists()]


_FONT_DIRS = _font_dirs()


def find_font_file(name: str) -> Optional[Path]:
    for d in _FONT_DIRS:
        for candidate in (d / name, d / name.lower()):
            if candidate.exists():
                return candidate
    return None


AVAILABLE_FONTS: list[str] = [
    fam for fam, files in FONT_FAMILIES.items() if find_font_file(files[0])
] or ["Arial"]
DEFAULT_FONT: str = "Arial" if "Arial" in AVAILABLE_FONTS else AVAILABLE_FONTS[0]


@lru_cache(maxsize=512)
def get_font(family: str, bold: bool, italic: bool, px: float, font_file: str = ""):
    px = max(4, int(round(px)))
    if font_file and os.path.exists(font_file):
        try:
            return ImageFont.truetype(font_file, px)
        except OSError:
            pass
    files = FONT_FAMILIES.get(family, FONT_FAMILIES["Arial"])
    idx = (1 if bold else 0) + (2 if italic else 0)
    for name in (files[idx], files[0], "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        p = find_font_file(name)
        if p:
            try:
                return ImageFont.truetype(str(p), px)
            except OSError:
                continue
    try:
        return ImageFont.load_default(px)
    except Exception:
        return ImageFont.load_default()
