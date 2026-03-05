"""Thumbnail generation for images and video files."""
from __future__ import annotations

import warnings
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw

from importmedia.core.settings import VIDEO_EXTENSIONS

_VIDEO_BG = (45, 45, 45)
_VIDEO_FG = (200, 200, 200)

# Cap image size before loading to avoid DecompressionBomb warning on large
# RAW/TIFF files. We only need a tiny thumbnail so loading at reduced size
# is both safe and much faster.
_MAX_PIXELS = 40_000_000   # ~6700x6000 — well above any thumbnail need
Image.MAX_IMAGE_PIXELS = _MAX_PIXELS


def make_thumbnail(path: Path, size: tuple[int, int] = (48, 48)) -> Optional[Image.Image]:
    """Return a PIL Image thumbnail for *path*, or None on failure."""
    try:
        if path.suffix.lower() in VIDEO_EXTENSIONS:
            return _video_placeholder(size)
        return _image_thumbnail(path, size)
    except Exception:
        return None


def make_preview(path: Path, max_size: tuple[int, int] = (320, 320)) -> Optional[Image.Image]:
    """Return a larger preview image for the preview panel."""
    try:
        if path.suffix.lower() in VIDEO_EXTENSIONS:
            return _video_placeholder(max_size)
        return _image_thumbnail(path, max_size)
    except Exception:
        return None


def _image_thumbnail(path: Path, size: tuple[int, int]) -> Image.Image:
    # Suppress any residual DecompressionBomb warnings — we've already
    # capped MAX_IMAGE_PIXELS, so this is a belt-and-suspenders measure.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        with Image.open(path) as img:
            img.thumbnail(size, Image.LANCZOS)
            bg = Image.new("RGBA", size, (30, 30, 30, 255))
            offset = ((size[0] - img.width) // 2, (size[1] - img.height) // 2)
            if img.mode in ("RGBA", "LA"):
                bg.paste(img, offset, img)
            else:
                bg.paste(img.convert("RGBA"), offset)
            return bg.convert("RGB")


def _video_placeholder(size: tuple[int, int]) -> Image.Image:
    img  = Image.new("RGB", size, _VIDEO_BG)
    draw = ImageDraw.Draw(img)
    cx, cy = size[0] // 2, size[1] // 2
    r = min(size) // 4
    pts = [(cx - r + 4, cy - r), (cx - r + 4, cy + r), (cx + r, cy)]
    draw.polygon(pts, fill=_VIDEO_FG)
    return img
