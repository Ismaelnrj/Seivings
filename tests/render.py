"""Render text into screenshot like images for tests and benchmarks."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/TTF",
    "/Library/Fonts",
    "/System/Library/Fonts",  # macOS system fonts (Menlo)
    "/System/Library/Fonts/Supplemental",  # macOS (Arial)
    "C:/Windows/Fonts",
]


def find_font(names: list[str]) -> str | None:
    for d in FONT_DIRS:
        for n in names:
            p = Path(d) / n
            if p.exists():
                return str(p)
    return None


MONO = find_font(["DejaVuSansMono.ttf", "consola.ttf", "Menlo.ttc"])
SANS = find_font(["DejaVuSans.ttf", "arial.ttf", "Arial.ttf"])
# Arial, or Liberation Sans, which has the same letter widths: the common UI font on Windows.
ARIAL = find_font(["arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"])


def render(text: str, font_path: str | None, size: int = 14, dark: bool = False,
           pad: int = 16, width: int | None = None, line_gap: float = 1.45) -> Image.Image:
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    lines = text.split("\n")
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    text_w = max((probe.textlength(ln, font=font) for ln in lines), default=0)
    pitch = round(size * line_gap)
    w = width or int(text_w + 2 * pad)
    h = pitch * len(lines) + 2 * pad
    bg, fg = ((30, 30, 30), (212, 212, 212)) if dark else ((255, 255, 255), (20, 20, 20))
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        d.text((pad, pad + i * pitch), ln, font=font, fill=fg)
    return img
