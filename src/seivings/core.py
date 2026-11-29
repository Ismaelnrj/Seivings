"""Turn images, PDFs and Word documents into compact text, and report how
many tokens that saves."""

from __future__ import annotations

import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

from . import ocr, tokens

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
PDF_EXTS = {".pdf"}
DOCX_EXTS = {".docx"}
SUPPORTED = IMAGE_EXTS | PDF_EXTS | DOCX_EXTS

MODES = ("auto", "text", "code")

# A PDF page is treated as scanned when it has no text layer at all, or a
# picture and less extractable text than this.
MIN_PAGE_CHARS = 20
# Render scale for OCR of scanned PDF pages (72 DPI * 4 = 288 DPI).
PDF_OCR_SCALE = 4
MIN_CONFIDENCE = 70.0
MIN_COVERAGE = 0.02


@dataclass
class Result:
    source: str
    kind: str  # image | pdf | docx
    mode: str  # text | code
    text: str
    text_tokens: int
    original_tokens: int | None  # what sending the original would cost
    confidence: float | None  # OCR confidence 0 to 100, None if no OCR ran
    verdict: str  # use_text | review | keep_original
    notes: list[str] = field(default_factory=list)
    pages: int | None = None
    ocr_pages: int = 0

    @property
    def saved_tokens(self) -> int | None:
        if self.original_tokens is None:
            return None
        return self.original_tokens - self.text_tokens

    @property
    def saved_pct(self) -> float | None:
        if not self.original_tokens:
            return None
        return 100.0 * (self.original_tokens - self.text_tokens) / self.original_tokens

    def to_dict(self) -> dict:
        d = asdict(self)
        d["saved_tokens"] = self.saved_tokens
        d["saved_pct"] = None if self.saved_pct is None else round(self.saved_pct, 1)
        return d

    def summary(self) -> str:
        parts = [Path(self.source).name]
        if self.original_tokens is not None:
            parts.append(f"original ~{self.original_tokens:,} tok")
        parts.append(f"text ~{self.text_tokens:,} tok")
        if self.saved_pct is not None and self.verdict != "keep_original":
            parts.append(f"saved {self.saved_pct:.0f}%")
        if self.confidence is not None:
            parts.append(f"OCR confidence {self.confidence:.0f}%")
        parts.append(f"verdict: {self.verdict}")
        line = " | ".join(parts)
        for note in self.notes:
            line += f"\n  note: {note}"
        return line


def _normalize(text: str, mode: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [ln.rstrip() for ln in text.split("\n")]
    if mode == "text":
        lines = [re.sub(r"[ \t]{2,}", " ", ln) for ln in lines]
    text = "\n".join(lines)
    # Keep at most one blank line in text, two in code (PEP 8 style spacing).
    text = re.sub(r"\n{3,}" if mode == "text" else r"\n{4,}", "\n\n" if mode == "text" else "\n\n\n", text)
    return text.strip("\n")


def _verdict(text: str, text_tok: int, original_tok: int | None,
             conf: float | None, coverage: float | None, notes: list[str]) -> str:
    if not text.strip():
        notes.append("no text found; the content is probably visual (photo, chart, diagram)")
        return "keep_original"
    if original_tok is not None and text_tok >= original_tok:
        notes.append("the text is not cheaper than the original")
        return "keep_original"
    verdict = "use_text"
    if conf is not None and conf < MIN_CONFIDENCE:
        notes.append("low OCR confidence; check the text against the original")
        verdict = "review"
    if coverage is not None and coverage < MIN_COVERAGE:
        notes.append("text covers little of the image; it may hold visual information text cannot carry")
        verdict = "review"
    return verdict


def _ocr_image(img: Image.Image, mode: str, lang: str) -> tuple[str, str, ocr.OCRResult]:
    # Page segmentation: 3 (automatic) suits prose, UI and multi column
    # layouts; 6 (one uniform block) reads code listings more accurately.
    result = ocr.run(img, lang=lang, psm=6 if mode == "code" else 3)
    if mode == "auto":
        mode = "code" if ocr.looks_like_code(result) else "text"
        if mode == "code":
            result = ocr.run(img, lang=lang, psm=6)
    text = ocr.to_code(result) if mode == "code" else ocr.to_text(result)
    return _normalize(text, mode), mode, result


def convert_image(img: Image.Image, source: str = "<image>", mode: str = "auto",
                  lang: str = "eng", tier: str = "high") -> Result:
    text, used_mode, res = _ocr_image(img, mode, lang)
    text_tok = tokens.text_tokens(text)
    orig_tok = tokens.image_tokens(img.width, img.height, tier)
    notes: list[str] = []
    verdict = _verdict(text, text_tok, orig_tok, res.confidence, res.coverage, notes)
    return Result(source=source, kind="image", mode=used_mode, text=text,
                  text_tokens=text_tok, original_tokens=orig_tok,
                  confidence=round(res.confidence, 1), verdict=verdict, notes=notes)


def convert_pdf(path: Path, mode: str = "auto", lang: str = "eng") -> Result:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    pdf = pdfium.PdfDocument(str(path))
    chunks: list[str] = []
    notes: list[str] = []
    orig_tok = 0
    confs: list[tuple[float, int]] = []
    ocr_pages = 0
    image_pages: list[int] = []
    modes_used: set[str] = set()
    try:
        n = len(pdf)
        for i in range(n):
            page = pdf[i]
            w_pt, h_pt = page.get_size()
            textpage = page.get_textpage()
            raw = textpage.get_text_bounded()
            textpage.close()
            page_mode = "code" if mode == "code" else "text"
            has_images = any(True for _ in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=2))
            chars = len(raw.strip())
            scanned = chars == 0 or (has_images and chars < MIN_PAGE_CHARS)
            if not scanned:
                # Only an explicit text mode collapses spacing; auto keeps the
                # text layer's spacing so code listings survive.
                page_text = _normalize(raw, "text" if mode == "text" else "code")
                if has_images:
                    image_pages.append(i + 1)
            elif ocr.available():
                img = page.render(scale=PDF_OCR_SCALE).to_pil()
                page_text, page_mode, res = _ocr_image(img, mode, lang)
                confs.append((res.confidence, max(1, len(page_text))))
                ocr_pages += 1
            else:
                page_text = _normalize(raw, page_mode)
                notes.append(f"page {i + 1} looks scanned but Tesseract is not installed")
            page.close()
            modes_used.add(page_mode)
            # What Claude bills for this page as a PDF: its image plus its text layer.
            orig_tok += tokens.pdf_page_image_tokens(w_pt, h_pt) + tokens.text_tokens(_normalize(raw, "text"))
            label = f"[page {i + 1}]" if n > 1 else ""
            chunks.append(f"{label}\n{page_text}".strip() if label else page_text)
    finally:
        pdf.close()

    text = "\n\n".join(c for c in chunks if c)
    text_tok = tokens.text_tokens(text)
    conf = None
    if confs:
        total = sum(k for _, k in confs)
        conf = round(sum(c * k for c, k in confs) / total, 1)
    if image_pages:
        notes.append(f"pages with pictures the text does not describe: {_ranges(image_pages)}")
    verdict = _verdict(text, text_tok, orig_tok, conf, None, notes)
    used = "code" if modes_used == {"code"} else "text"
    return Result(source=str(path), kind="pdf", mode=used, text=text,
                  text_tokens=text_tok, original_tokens=orig_tok, confidence=conf,
                  verdict=verdict, notes=notes, pages=n, ocr_pages=ocr_pages)


def _ranges(nums: list[int]) -> str:
    """[1, 2, 3, 7] -> "1 to 3, 7"."""
    out: list[str] = []
    start = prev = nums[0]
    for n in nums[1:] + [None]:
        if n is not None and n == prev + 1:
            prev = n
            continue
        out.append(str(start) if start == prev else f"{start} to {prev}")
        if n is not None:
            start = prev = n
    return ", ".join(out)


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_paragraph(p: ElementTree.Element) -> str:
    out: list[str] = []
    for el in p.iter():
        if el.tag == W_NS + "t" and el.text:
            out.append(el.text)
        elif el.tag == W_NS + "tab":
            out.append("\t")
        elif el.tag in (W_NS + "br", W_NS + "cr"):
            out.append("\n")
    return "".join(out)


def convert_docx(path: Path) -> Result:
    with zipfile.ZipFile(path) as zf:
        root = ElementTree.fromstring(zf.read("word/document.xml"))
        has_media = any(n.startswith("word/media/") for n in zf.namelist())
    body = root.find(W_NS + "body")
    blocks: list[str] = []
    for child in list(body) if body is not None else []:
        if child.tag == W_NS + "p":
            blocks.append(_docx_paragraph(child))
        elif child.tag == W_NS + "tbl":
            for row in child.iter(W_NS + "tr"):
                cells = []
                for cell in row.iter(W_NS + "tc"):
                    cells.append(" ".join(_docx_paragraph(p) for p in cell.iter(W_NS + "p")).strip())
                blocks.append(" | ".join(cells))
    text = _normalize("\n".join(blocks), "text")
    notes: list[str] = []
    if has_media:
        notes.append("the document contains images; they were not converted")
    verdict = _verdict(text, tokens.text_tokens(text), None, None, None, notes)
    return Result(source=str(path), kind="docx", mode="text", text=text,
                  text_tokens=tokens.text_tokens(text), original_tokens=None,
                  confidence=None, verdict=verdict, notes=notes)


def convert(path: str | Path, mode: str = "auto", lang: str = "eng", tier: str = "high") -> Result:
    """Convert one file. `mode` is auto, text or code. `tier` is the Claude
    image resolution tier used for the savings estimate: high (Claude 4.7 and
    later) or standard (older models)."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if tier not in tokens.TIERS:
        raise ValueError(f"tier must be one of {tuple(tokens.TIERS)}")
    p = Path(path)
    ext = p.suffix.lower()
    if ext in IMAGE_EXTS:
        with Image.open(p) as img:
            img.load()
            if getattr(img, "n_frames", 1) > 1:
                img.seek(0)
            return convert_image(img.copy(), source=str(p), mode=mode, lang=lang, tier=tier)
    if ext in PDF_EXTS:
        return convert_pdf(p, mode=mode, lang=lang)
    if ext in DOCX_EXTS:
        return convert_docx(p)
    raise ValueError(f"unsupported file type: {p.name} (supported: {', '.join(sorted(SUPPORTED))})")
