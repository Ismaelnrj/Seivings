"""Local OCR through the Tesseract command line tool.

We call the `tesseract` binary directly and parse its TSV output, so there is
no Python wrapper dependency. Word boxes from the TSV let us rebuild layout:
indentation and alignment for code, terminals and tables.
"""

from __future__ import annotations

import os
import shutil
import statistics
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field

from PIL import Image, ImageOps

INSTALL_HELP = (
    "Tesseract OCR was not found. Seivings needs it for images and scanned pages.\n"
    "  macOS:          brew install tesseract\n"
    "  Ubuntu/Debian:  sudo apt install tesseract-ocr\n"
    "  Windows:        https://github.com/UB-Mannheim/tesseract/wiki\n"
    "Or point SEIVINGS_TESSERACT at the binary."
)

# Upscale small images: Tesseract is most accurate when glyphs are tall.
MIN_SHORT_SIDE = 1200
MAX_UPSCALE = 3


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class Word:
    text: str
    left: int
    top: int
    width: int
    height: int
    conf: float
    block: int
    par: int
    line: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def center_y(self) -> float:
        return self.top + self.height / 2


@dataclass
class OCRResult:
    words: list[Word] = field(default_factory=list)
    width: int = 0
    height: int = 0

    @property
    def confidence(self) -> float:
        """Mean word confidence (0 to 100), weighted by word length."""
        scored = [(w.conf, len(w.text)) for w in self.words if w.conf >= 0]
        total = sum(n for _, n in scored)
        if not total:
            return 0.0
        return sum(c * n for c, n in scored) / total

    @property
    def coverage(self) -> float:
        """Fraction of the image area covered by recognized word boxes."""
        if not self.width or not self.height:
            return 0.0
        area = sum(w.width * w.height for w in self.words)
        return min(1.0, area / (self.width * self.height))


# The Windows installer does not add Tesseract to PATH, so look in its
# default install folders too.
WINDOWS_DEFAULTS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


def tesseract_path() -> str:
    env = os.environ.get("SEIVINGS_TESSERACT")
    if env:
        if os.path.isfile(env):
            return env
        raise OCRUnavailable(f"SEIVINGS_TESSERACT points at a missing file: {env}")
    path = shutil.which("tesseract")
    if path:
        return path
    if os.name == "nt":
        for candidate in WINDOWS_DEFAULTS:
            if os.path.isfile(candidate):
                return candidate
    raise OCRUnavailable(INSTALL_HELP)


def available() -> bool:
    try:
        tesseract_path()
        return True
    except OCRUnavailable:
        return False


def preprocess(img: Image.Image) -> Image.Image:
    """Grayscale, flip dark themes to dark on light, upscale small images."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    gray = ImageOps.grayscale(img)
    # Dark mode screenshots (light text on dark background) OCR much better
    # inverted. The median pixel tells us which color is the background.
    hist = gray.histogram()
    half = (gray.width * gray.height) / 2
    running, median = 0, 0
    for value, count in enumerate(hist):
        running += count
        if running >= half:
            median = value
            break
    if median < 110:
        gray = ImageOps.invert(gray)
    short = min(gray.size)
    if short < MIN_SHORT_SIDE:
        factor = min(MAX_UPSCALE, MIN_SHORT_SIDE / short)
        if factor > 1.15:
            size = (round(gray.width * factor), round(gray.height * factor))
            gray = gray.resize(size, Image.LANCZOS)
    return gray


def run(img: Image.Image, lang: str = "eng", psm: int = 3) -> OCRResult:
    """OCR a PIL image and return word boxes in original image coordinates."""
    exe = tesseract_path()
    prepared = preprocess(img)
    scale = prepared.width / img.width
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        prepared.save(tmp)
        # The DPI hint stops a warning on PNGs that carry no resolution.
        cmd = [
            exe, tmp, "stdout",
            "-l", lang,
            "--psm", str(psm),
            "--dpi", "300",
            "tsv",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    finally:
        os.unlink(tmp)
    if proc.returncode != 0:
        raise RuntimeError(f"tesseract failed: {proc.stderr.strip()}")
    return OCRResult(words=_parse_tsv(proc.stdout, scale), width=img.width, height=img.height)


def _parse_tsv(tsv: str, scale: float) -> list[Word]:
    words: list[Word] = []
    lines = tsv.splitlines()
    for row in lines[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5":
            continue
        text = cols[11].strip()
        if not text:
            continue
        words.append(
            Word(
                text=text,
                left=round(int(cols[6]) / scale),
                top=round(int(cols[7]) / scale),
                width=max(1, round(int(cols[8]) / scale)),
                height=max(1, round(int(cols[9]) / scale)),
                conf=float(cols[10]),
                block=int(cols[2]),
                par=int(cols[3]),
                line=int(cols[4]),
            )
        )
    return words


# Layout reconstruction ------------------------------------------------------


def to_text(result: OCRResult) -> str:
    """Reading order text: one output line per OCR line, blank line between
    paragraphs. Cheapest form, best for prose, chats and UI screenshots."""
    out: list[str] = []
    prev_key = None
    prev_par = None
    current: list[str] = []
    for w in result.words:
        key = (w.block, w.par, w.line)
        if key != prev_key:
            if current:
                out.append(" ".join(current))
            par = (w.block, w.par)
            if prev_par is not None and par != prev_par:
                out.append("")
            prev_par = par
            current = []
            prev_key = key
        current.append(w.text)
    if current:
        out.append(" ".join(current))
    return "\n".join(out).strip()


def _group_lines(words: list[Word]) -> list[list[Word]]:
    """Group words into visual lines by vertical position, ignoring
    Tesseract's block structure (which can split code columns apart).

    Short glyphs such as underscores, dots and equals signs sit off the text
    midline, so they are attached afterwards to the line whose vertical span
    they touch instead of starting a line of their own.
    """
    if not words:
        return []
    med_h = statistics.median(w.height for w in words)
    tall = [w for w in words if w.height >= 0.6 * med_h]
    short = [w for w in words if w.height < 0.6 * med_h]
    lines: list[list[Word]] = []
    for w in sorted(tall, key=lambda w: (w.center_y, w.left)):
        if lines:
            last = lines[-1]
            last_cy = statistics.mean(x.center_y for x in last)
            if abs(w.center_y - last_cy) <= med_h * 0.5:
                last.append(w)
                continue
        lines.append([w])
    for w in short:
        best, best_d = None, None
        for line in lines:
            top = min(x.top for x in line)
            bottom = max(x.top + x.height for x in line)
            d = max(0.0, top - w.center_y, w.center_y - bottom)
            if best_d is None or d < best_d:
                best, best_d = line, d
        if best is not None and best_d is not None and best_d <= med_h * 0.6:
            best.append(w)
        else:
            lines.append([w])
    lines.sort(key=lambda ln: statistics.mean(x.center_y for x in ln))
    for line in lines:
        line.sort(key=lambda w: w.left)
    return lines


def _char_width(words: list[Word], lines: list[list[Word]] | None = None) -> float:
    """Estimate the monospace cell width.

    Ink width divided by length underestimates the cell (glyph bearings are
    not inked), so we prefer the distance between the starts of neighboring
    words separated by one space: (len(prev) + 1) cells.
    """
    samples = [w.width / len(w.text) for w in words if len(w.text) >= 2]
    if not samples:
        samples = [w.width / max(1, len(w.text)) for w in words]
    rough = statistics.median(samples) if samples else 8.0
    pairs: list[float] = []
    for line in lines or []:
        for a, b in zip(line, line[1:]):
            est = (b.left - a.left) / (len(a.text) + 1)
            if 0.85 * rough <= est <= 1.3 * rough:
                pairs.append(est)
    if len(pairs) >= 3:
        return statistics.median(pairs)
    return rough


def _indent_unit(lefts: list[float], char_w: float) -> int:
    """Most common step between distinct indentation levels, in characters."""
    levels: list[float] = []
    for x in sorted(lefts):
        if not levels or x - levels[-1] > char_w * 0.6:
            levels.append(x)
    steps = [round((b - a) / char_w) for a, b in zip(levels, levels[1:])]
    steps = [s for s in steps if 1 <= s <= 8]
    if not steps:
        return 4
    return Counter(steps).most_common(1)[0][0]


def to_code(result: OCRResult) -> str:
    """Layout preserving text: rebuilds indentation, inner spacing and blank
    lines from word positions. Use for code, terminals, tables and logs."""
    words = result.words
    if not words:
        return ""
    lines = _group_lines(words)
    char_w = _char_width(words, lines)
    base = min(line[0].left for line in lines)
    unit = _indent_unit([line[0].left for line in lines], char_w)

    pitches = [
        statistics.mean(x.center_y for x in b) - statistics.mean(x.center_y for x in a)
        for a, b in zip(lines, lines[1:])
    ]
    pitch = statistics.median(pitches) if pitches else 0

    out: list[str] = []
    prev_cy = None
    for line in lines:
        cy = statistics.mean(x.center_y for x in line)
        if prev_cy is not None and pitch > 0:
            gap_lines = round((cy - prev_cy) / pitch) - 1
            out.extend([""] * max(0, min(gap_lines, 3)))
        prev_cy = cy

        raw = (line[0].left - base) / char_w
        snapped = round(raw / unit) * unit
        indent = snapped if abs(raw - snapped) <= 1.0 else round(raw)

        parts = [" " * max(0, indent), line[0].text]
        for prev, w in zip(line, line[1:]):
            # Ink to ink distance in cells, minus the typical blank margin
            # glyphs leave inside their cells. It does not depend on the
            # recognized text length, which OCR sometimes gets wrong. Zero
            # means Tesseract split one token in two.
            gap = (w.left - prev.right) / char_w - BEARING
            parts.append(" " * max(0, round(gap)))
            parts.append(w.text)
        out.append(_straight_quotes("".join(parts).rstrip()))
    return "\n".join(out).strip("\n")


_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"})


def _straight_quotes(text: str) -> str:
    """Code never contains typographic quotes; OCR often invents them."""
    return text.translate(_QUOTES)


# Blank margin, in cells, that monospace glyphs leave between their ink and
# their neighbors. Tuned on rendered DejaVu Sans Mono and JetBrains Mono.
BEARING = 0.3

CODE_CHARS = set("{}[]();=<>_#$|\\/:*+&%")


def looks_like_code(result: OCRResult) -> bool:
    """Heuristic: lots of code punctuation, or many indented lines."""
    words = result.words
    if not words:
        return False
    chars = "".join(w.text for w in words)
    symbol_ratio = sum(c in CODE_CHARS for c in chars) / max(1, len(chars))
    lines = _group_lines(words)
    if len(lines) < 2:
        return symbol_ratio > 0.08
    char_w = _char_width(words, lines)
    base = min(line[0].left for line in lines)
    indented = sum((line[0].left - base) / char_w >= 1.5 for line in lines)
    return symbol_ratio > 0.06 or indented / len(lines) >= 0.25
