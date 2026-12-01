"""Reproducible benchmark: python benchmarks/bench.py

Generates synthetic screenshots and PDFs, converts them, and prints a
Markdown table of token savings and accuracy against the known source text.
Synthetic renders are cleaner than real screenshots, so treat accuracy here
as an upper bound and savings as typical.
"""

from __future__ import annotations

import difflib
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from seivings import convert, convert_image  # noqa: E402
from pdfgen import make_pdf  # noqa: E402
from render import MONO, SANS, render  # noqa: E402

CODE = '''import json
from pathlib import Path


def load_config(path: str) -> dict:
    """Read a JSON config, falling back to defaults."""
    defaults = {"retries": 3, "timeout": 10.0, "verbose": False}
    p = Path(path)
    if not p.exists():
        return defaults
    with p.open() as fh:
        data = json.load(fh)
    for key, value in defaults.items():
        data.setdefault(key, value)
    return data


class RetryPolicy:
    def __init__(self, retries=3, backoff=0.5):
        self.retries = retries
        self.backoff = backoff

    def delays(self):
        return [self.backoff * 2 ** i for i in range(self.retries)]'''

PROSE = '''Large language models read images as grids of patches, and every patch
costs a token. A screenshot of an article, an error message or a page of
documentation can therefore cost thousands of tokens, even though the words
inside it would cost a few hundred as plain text. Converting the image to
text before sending it keeps the meaning and frees most of that budget.

The trade off is fidelity. Text loses colors, layout and anything drawn
rather than written, such as charts, diagrams and photos. That is why every
conversion comes with a verdict instead of a blind promise of savings.'''


PHONE = "\n".join(textwrap.wrap(" ".join(PROSE.split()), 42))


def on_canvas(img: Image.Image, size: tuple[int, int], dark: bool) -> Image.Image:
    canvas = Image.new("RGB", size, (30, 30, 30) if dark else (255, 255, 255))
    canvas.paste(img, (40, 40))
    return canvas


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def chart() -> Image.Image:
    img = Image.new("RGB", (1600, 1000), "white")
    d = ImageDraw.Draw(img)
    for i, h in enumerate([300, 520, 410, 760, 640, 880]):
        d.rectangle((150 + i * 230, 900 - h, 300 + i * 230, 900), fill=(60, 120 + i * 20, 200))
    d.line((120, 900, 1520, 900), fill="black", width=4)
    return img


def main() -> None:
    rows = []
    cases = [
        ("Code, retina editor window (1600x1000, dark)",
         on_canvas(render(CODE, MONO, 26, dark=True), (1600, 1000), True), CODE),
        ("Docs page, full HD screenshot (1920x1080)",
         on_canvas(render(PROSE, SANS, 18), (1920, 1080), False), PROSE),
        ("Phone screenshot (1170x2532)",
         on_canvas(render(PHONE, SANS, 40, width=1090), (1170, 2532), False), PHONE),
        ("Tight 1x crop of a paragraph",
         render(PROSE, SANS, 12), PROSE),
        ("Bar chart, no text", chart(), None),
    ]
    for name, img, truth in cases:
        r = convert_image(img)
        acc = f"{100 * sim(r.text, truth):.1f}%" if truth else "n/a"
        rows.append((name, r.original_tokens, r.text_tokens, r.saved_pct, acc, r.verdict))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lines = PROSE.split("\n") * 6
        pages = ["\n".join(lines[:45]) for _ in range(10)]
        r = convert(make_pdf(tmp / "report.pdf", pages, font_size=10))
        rows.append(("10 page text PDF (Letter)", r.original_tokens, r.text_tokens,
                     r.saved_pct, "100.0% (text layer)", r.verdict))

        scan = tmp / "scan.pdf"  # Letter page scanned at 200 DPI
        on_canvas(render(PROSE, SANS, 30, pad=150), (1700, 2200), False).save(
            scan, "PDF", resolution=200)
        r = convert(scan)
        rows.append(("1 page scanned PDF", r.original_tokens, r.text_tokens, r.saved_pct,
                     f"{100 * sim(r.text, PROSE):.1f}%", r.verdict))

    print("| Input | As image/PDF | As text | Saved | Text accuracy | Verdict |")
    print("|---|---:|---:|---:|---:|---|")
    for name, orig, txt, pct, acc, verdict in rows:
        saved = "n/a" if pct is None or verdict == "keep_original" else f"{pct:.0f}%"
        print(f"| {name} | {orig:,} | {txt:,} | {saved} | {acc} | `{verdict}` |")


if __name__ == "__main__":
    main()
