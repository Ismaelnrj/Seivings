"""A contact sheet: several screenshots shrunk onto one small, numbered picture.

Text carries the words; the sheet carries where things are and how they look,
at a fraction of the tokens of the full images. Tile n is the n-th input, so
"in 3, top right" points at the third screenshot.
"""

from __future__ import annotations

import math
import statistics

from PIL import Image, ImageDraw, ImageFont

from .tokens import image_tokens

WIDTH = 784  # 28 tokens wide: small, yet the layout of each screen stays readable
GAP = 8


def _columns(n: int) -> int:
    return 1 if n == 1 else 2 if n <= 4 else 3


def make_sheet(images: list[Image.Image], width: int = WIDTH) -> Image.Image:
    """One picture with every image fitted into an equal, numbered tile."""
    if not images:
        raise ValueError("no images for a contact sheet")
    n = len(images)
    cols = _columns(n)
    rows = math.ceil(n / cols)
    tile_w = (width - GAP * (cols + 1)) // cols
    # Tiles take the typical shape of the inputs (landscape screens stay wide,
    # phone screens tall), within bounds so one odd image cannot blow it up.
    aspect = statistics.median(im.width / im.height for im in images)
    tile_h = round(tile_w / min(max(aspect, 0.45), 2.4))
    sheet = Image.new("RGB", (width, GAP + rows * (tile_h + GAP)), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=16)
    except TypeError:  # Pillow older than 10.1
        font = ImageFont.load_default()
    for i, im in enumerate(images):
        r, c = divmod(i, cols)
        x0, y0 = GAP + c * (tile_w + GAP), GAP + r * (tile_h + GAP)
        thumb = im.convert("RGB")
        thumb.thumbnail((tile_w, tile_h), Image.LANCZOS)
        sheet.paste(thumb, (x0 + (tile_w - thumb.width) // 2, y0 + (tile_h - thumb.height) // 2))
        draw.rectangle((x0, y0, x0 + tile_w - 1, y0 + tile_h - 1), outline=(200, 200, 200))
        label = str(i + 1)
        lw = draw.textlength(label, font=font)
        draw.rectangle((x0, y0, x0 + lw + 10, y0 + 22), fill=(20, 26, 26))
        draw.text((x0 + 5, y0 + 2), label, fill="white", font=font)
    return sheet


def sheet_tokens(sheet: Image.Image) -> int:
    return image_tokens(sheet.width, sheet.height)
