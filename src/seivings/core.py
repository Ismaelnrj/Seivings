"""Turn images, PDFs and Word documents into compact text, and report how
many tokens that saves.

Two engines:
* claude: a Claude vision model transforms the image into compact text or
  code that keeps the whole picture (layout, state, chart data), checked
  word by word against local OCR.
* local: OCR on this machine. Free and private, but it only recovers words.

"auto" means local for now: the claude engine is experimental and opt in
(--engine claude or SEIVINGS_ENGINE=claude). If a Claude call fails,
Seivings falls back to local OCR and says so.
"""

from __future__ import annotations

import difflib
import os
import re
import unicodedata
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageOps

from . import controls, ocr, tokens, transform

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
PDF_EXTS = {".pdf"}
DOCX_EXTS = {".docx"}
SUPPORTED = IMAGE_EXTS | PDF_EXTS | DOCX_EXTS

MODES = ("auto", "text", "code")
ENGINES = ("auto", "claude", "local")

# A PDF page is treated as scanned when it has no text layer at all, or a
# picture and less extractable text than this.
MIN_PAGE_CHARS = 20
# Render scale for OCR of scanned PDF pages (72 DPI * 4 = 288 DPI).
PDF_OCR_SCALE = 4
MIN_CONFIDENCE = 70.0
# Share of the image that is text free graphics (charts, diagrams, photos)
# above which local OCR alone loses real information. Measured: text only
# screenshots 0.03 or less, dashboards and charts 0.18 or more.
MAX_GRAPHICS = 0.08
# Share of on screen texts in a transform that local OCR must confirm.
MIN_VERIFIED = 0.85
# Share of words (three or more characters) taller than they are wide above
# which the text is sideways. Measured with RapidOCR: 68 upright images 0.14
# or less, 10 screenshots turned 90 degrees either way 0.67 or more.
MAX_SIDEWAYS = 0.5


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
    engine: str = "local"  # local OCR engine name, or the Claude model used
    content_kind: str | None = None  # code, chart, ui, ... (Claude engine)
    transform_cost_usd: float | None = None
    verified: float | None = None  # share of on screen texts OCR confirmed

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
        if self.content_kind:
            parts.append(f"as {self.content_kind}")
        if self.engine.startswith("claude"):
            cost = "" if self.transform_cost_usd is None else f" ${self.transform_cost_usd:.4f}"
            parts.append(f"engine {self.engine}{cost}")
        if self.verified is not None:
            parts.append(f"verified {100 * self.verified:.0f}%")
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
             conf: float | None, graphics: float | None, notes: list[str]) -> str:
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
    if graphics is not None and graphics >= MAX_GRAPHICS:
        notes.append(f"charts, diagrams or pictures cover about {100 * graphics:.0f}% of the image; "
                     "local OCR cannot carry them (the Claude engine can)")
        verdict = "review"
    return verdict


def _sideways(words: list) -> bool:
    """Whether the text runs vertically, as on a page turned 90 degrees. OCR
    then reads it as confident nonsense, so the verdict must not pass it."""
    long = [w for w in words if len(w.text) >= 3]
    if len(long) < 5:
        return False
    return sum(w.height > w.width for w in long) / len(long) > MAX_SIDEWAYS


def _graphics_fraction(img: Image.Image, words: list, width: int = 640, cell: int = 16) -> float:
    """Share of the image made of text free graphics.

    Splits a small copy of the image into cells and counts cells that hold
    many edges but no recognized text. Solid panels (sidebars, chat bubbles,
    buttons) have edges only along their borders, so they barely count;
    chart bars, diagram lines and photo detail count a lot.
    """
    from PIL import ImageDraw, ImageFilter, ImageOps

    scale = min(1.0, width / img.width)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    small = ImageOps.grayscale(ocr.on_white(img)).resize(size)
    edges = small.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
    # The edge filter fires along the image border itself; blank it.
    ImageDraw.Draw(edges).rectangle((0, 0, size[0] - 1, size[1] - 1), outline=0, width=2)
    # Ignore edges within 1.5 text lines of any text: input boxes, buttons,
    # tabs and underlines frame text, and are not graphics. Charts and
    # photos sit further away from their labels.
    import statistics
    line_h = statistics.median(w.height for w in words) if words else 0
    pad = max(4.0, 1.5 * line_h * scale)
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    for w in words:
        draw.rectangle((w.left * scale - pad, w.top * scale - pad,
                        w.right * scale + pad, (w.top + w.height) * scale + pad), fill=255)
    e, m = edges.load(), mask.load()
    total = graphic = 0
    for cy in range(0, size[1], cell):
        for cx in range(0, size[0], cell):
            total += 1
            texty, hits, n = False, 0, 0
            for y in range(cy, min(size[1], cy + cell)):
                for x in range(cx, min(size[0], cx + cell)):
                    n += 1
                    if m[x, y]:
                        texty = True
                        break
                    if e[x, y]:
                        hits += 1
                if texty:
                    break
            if not texty and n and hits / n > 0.06:
                graphic += 1
    return graphic / max(1, total)


_WORD = re.compile(r"[^\W_]+")  # letters and digits in any alphabet

# Scripts the local OCR engines can read. Latin and digits always: invented
# Latin text must show up as unconfirmed, never hide as "unreadable".
# RapidOCR's bundled model also reads Greek, Chinese and Japanese (measured:
# it has no Cyrillic, Arabic, Hebrew, Devanagari, Hangul or Thai).
ALWAYS_READABLE = {"LATIN", "DIGIT"}
RAPIDOCR_SCRIPTS = ALWAYS_READABLE | {"GREEK", "CJK", "HIRAGANA", "KATAKANA"}
_SPLIT_INTO_CHARACTERS = {"CJK", "HIRAGANA", "KATAKANA"}  # written without spaces


def _script(ch: str) -> str:
    """The script of a character, from its Unicode name: LATIN, CYRILLIC..."""
    if ch.isdigit():
        return "DIGIT"
    name = unicodedata.name(ch, "")
    return name.split(" ")[0] if name else "OTHER"


def _tokens(text: str) -> list[str]:
    """Words in any alphabet, lowercased. Chinese and Japanese have no spaces
    between words, so they are compared character by character."""
    out: list[str] = []
    for tok in _WORD.findall(text):
        if any(_script(c) in _SPLIT_INTO_CHARACTERS for c in tok):
            out.extend(tok)
        elif len(tok) > 1 or tok.isdigit():
            out.append(tok.lower())
    return out


def _claims(t: transform.Transform) -> list[str]:
    """On screen texts a transform asserts, for checking against OCR."""
    if t.kind in ("code", "terminal", "document", "table", "other"):
        lines = []
        for ln in t.content.split("\n"):
            ln = re.sub(r"[|`*#>]+", " ", ln).strip(" -")
            if _WORD.search(ln):
                lines.append(ln)
        return lines
    quoted = re.findall(r'"([^"\n]{2,})"', t.content)
    if t.kind == "chart":
        quoted += re.findall(r"'([^'\n]{2,})'", t.content)
    return [q for q in quoted if _WORD.search(q)]


@dataclass
class Check:
    verified: float | None  # share of checkable on screen texts OCR confirmed
    missing: list[str]  # texts OCR could have read but did not find
    unreadable: list[str]  # texts in a script local OCR cannot read
    scripts: list[str]  # those scripts, for the note

    def __iter__(self):  # (verified, missing), as before
        return iter((self.verified, self.missing))


def verify(t: transform.Transform, ocr_words: list[str],
           readable: set[str] | None = None) -> Check:
    """Check the transform's on screen texts against what local OCR found.

    A text counts as found when at least 75% of its words match OCR words,
    allowing small spelling differences (OCR reads "CI" as "Cl" now and
    then). Texts written in a script the OCR engine cannot read are not
    counted either way: they are reported as unchecked, so a transform in
    Russian or Arabic can never pass as confirmed.
    """
    vocab = sorted({tok for w in ocr_words for tok in _tokens(w)})
    vocab_set = set(vocab)
    readable = (readable or ALWAYS_READABLE) | {_script(c) for tok in vocab for c in tok}
    checked, missing, unreadable, scripts = 0, [], [], set()
    for claim in _claims(t):
        toks = _tokens(claim)
        if not toks:
            continue
        checkable = [tok for tok in toks if _script(tok[0]) in readable]
        if not checkable:
            unreadable.append(claim)
            scripts.update(_script(tok[0]) for tok in toks)
            continue
        checked += 1
        hits = sum(tok in vocab_set or bool(difflib.get_close_matches(tok, vocab, n=1, cutoff=0.8))
                   for tok in checkable)
        if hits / len(checkable) < 0.75:
            missing.append(claim)
    ratio = (checked - len(missing)) / checked if checked else None
    return Check(ratio, missing, unreadable, sorted(scripts))


def resolve_engine(engine: str | None = None) -> str:
    engine = engine or os.environ.get("SEIVINGS_ENGINE", "auto")
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {ENGINES}")
    if engine == "auto":
        # The claude engine is experimental until it has been checked against
        # the live API, so nobody is sent to it (and billed) without asking.
        return "local"
    return engine


def _ocr_image(img: Image.Image, mode: str, lang: str,
               ocr_engine: str | None = None) -> tuple[str, str, ocr.OCRResult, int]:
    """Local OCR text, the mode used, the OCR result, and how many
    checkboxes, radio buttons and switches were marked."""
    # Tesseract page segmentation: 3 (automatic) suits prose, UI and multi
    # column layouts; 6 (one uniform block) reads code listings more
    # accurately. RapidOCR ignores it.
    engine = ocr.pick_engine(ocr_engine, lang)
    img = ocr.on_white(img)  # once, for OCR and the control detector alike
    result = ocr.run(img, lang=lang, psm=6 if mode == "code" else 3, engine=engine)
    if mode == "auto":
        mode = "code" if ocr.looks_like_code(result) else "text"
        if mode == "code" and engine == "tesseract":
            result = ocr.run(img, lang=lang, psm=6, engine=engine)
    # Mark checkboxes, radio buttons and switches: [x] [ ] (*) ( ) [on] [off].
    marked = controls.annotate(img, result) if mode != "code" else 0
    text = ocr.to_code(result) if mode == "code" else ocr.to_text(result)
    return _normalize(text, mode), mode, result, marked


def convert_image(img: Image.Image, source: str = "<image>", mode: str = "auto",
                  lang: str = "eng", tier: str = "high", engine: str | None = None,
                  model: str | None = None, effort: str | None = transform.DEFAULT_EFFORT,
                  ocr_engine: str | None = None, client=None) -> Result:
    """Convert one image. See the module docstring for the engines."""
    # Phone photos often store pixels sideways plus an EXIF tag saying how to
    # turn them; both engines need the image the way a person sees it.
    img = ImageOps.exif_transpose(img)
    orig_tok = tokens.image_tokens(img.width, img.height, tier)
    notes: list[str] = []
    if resolve_engine(engine) == "claude":
        model = model or os.environ.get("SEIVINGS_MODEL", transform.DEFAULT_MODEL)
        hint = "It shows source code." if mode == "code" else None
        try:
            t = transform.transform_image(img, model=model, effort=effort, hint=hint, client=client)
        except transform.TransformError as exc:
            notes.append(f"Claude transform failed ({exc}); used local OCR instead")
        else:
            return _from_transform(t, img, source, orig_tok, lang, ocr_engine, notes)
    return _from_local(img, source, mode, lang, orig_tok, ocr_engine, notes)


def _from_transform(t: transform.Transform, img: Image.Image, source: str, orig_tok: int,
                    lang: str, ocr_engine: str | None, notes: list[str]) -> Result:
    as_code = t.kind in ("code", "terminal", "chart", "diagram", "ui", "table")
    text = _normalize(t.content, "code" if as_code else "text")
    text_tok = tokens.text_tokens(text)
    check = None
    if ocr.available():
        engine = ocr.pick_engine(ocr_engine, lang)
        res = ocr.run(img, lang=lang, engine=engine)
        readable = RAPIDOCR_SCRIPTS if engine == "rapidocr" else ALWAYS_READABLE
        check = verify(t, [w.text for w in res.words], readable)
    else:
        notes.append("not verified: no local OCR engine is installed")
    verified, missing = (check.verified, check.missing) if check else (None, [])

    if not text.strip():
        notes.append("the transform is empty")
        verdict = "keep_original"
    elif text_tok >= orig_tok:
        notes.append("the text is not cheaper than the original")
        verdict = "keep_original"
    elif verified is not None and verified < MIN_VERIFIED:
        shown = ", ".join(repr(m) for m in missing[:3])
        notes.append(f"{len(missing)} on screen text(s) not confirmed by local OCR, e.g. {shown}")
        verdict = "review"
    elif check and check.unreadable:
        names = ", ".join(sc.title() for sc in check.scripts)
        notes.append(f"{len(check.unreadable)} on screen text(s) in a script local OCR cannot read "
                     f"({names}) could not be checked")
        verdict = "review"
    elif t.kind == "photo":
        notes.append("a photo described in words; visual detail is lost")
        verdict = "review"
    else:
        verdict = "use_text"
    if t.lost:
        notes.append(f"not carried: {t.lost}")
    cost = t.cost_usd
    return Result(source=source, kind="image", mode="code" if as_code else "text", text=text,
                  text_tokens=text_tok, original_tokens=orig_tok, confidence=None,
                  verdict=verdict, notes=notes, engine=t.model, content_kind=t.kind,
                  transform_cost_usd=None if cost is None else round(cost, 6),
                  verified=None if verified is None else round(verified, 3))


def _from_local(img: Image.Image, source: str, mode: str, lang: str, orig_tok: int,
                ocr_engine: str | None, notes: list[str]) -> Result:
    text, used_mode, res, marked = _ocr_image(img, mode, lang, ocr_engine)
    text_tok = tokens.text_tokens(text)
    graphics = _graphics_fraction(img, res.words)
    if marked:
        notes.append(f"read the state of {marked} checkbox(es), radio button(s) or switch(es)")
    verdict = _verdict(text, text_tok, orig_tok, res.confidence, graphics, notes)
    # Checked even when the verdict is already review (low confidence, say):
    # "turn it upright" is the advice that actually fixes it.
    if verdict != "keep_original" and _sideways(res.words):
        notes.append("the text looks turned sideways, so it was probably misread; "
                     "rotate the image upright and convert it again")
        verdict = "review"
    return Result(source=source, kind="image", mode=used_mode, text=text,
                  text_tokens=text_tok, original_tokens=orig_tok,
                  confidence=round(res.confidence, 1), verdict=verdict, notes=notes,
                  engine=ocr.pick_engine(ocr_engine, lang))


def convert_pdf(path: Path, mode: str = "auto", lang: str = "eng", engine: str | None = None,
                model: str | None = None, effort: str | None = transform.DEFAULT_EFFORT,
                ocr_engine: str | None = None, client=None) -> Result:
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
    cost = 0.0
    engines_used: set[str] = set()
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
            elif ocr.available() or resolve_engine(engine) == "claude":
                img = page.render(scale=PDF_OCR_SCALE).to_pil()
                sub = convert_image(img, source=f"page {i + 1}", mode=mode, lang=lang,
                                    engine=engine, model=model, effort=effort,
                                    ocr_engine=ocr_engine, client=client)
                page_text, page_mode = sub.text, sub.mode
                engines_used.add(sub.engine)
                cost += sub.transform_cost_usd or 0.0
                if sub.confidence is not None:
                    confs.append((sub.confidence, max(1, len(page_text))))
                notes.extend(f"page {i + 1}: {note}" for note in sub.notes)
                ocr_pages += 1
            else:
                page_text = _normalize(raw, page_mode)
                notes.append(f"page {i + 1} looks scanned but no OCR engine is installed")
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
    claude = sorted(e for e in engines_used if e.startswith("claude"))
    return Result(source=str(path), kind="pdf", mode=used, text=text,
                  text_tokens=text_tok, original_tokens=orig_tok, confidence=conf,
                  verdict=verdict, notes=notes, pages=n, ocr_pages=ocr_pages,
                  engine=claude[0] if claude else "pdf text layer" if not ocr_pages else "local",
                  transform_cost_usd=round(cost, 6) if claude else None)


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
                  confidence=None, verdict=verdict, notes=notes, engine="docx text")


def convert(path: str | Path, mode: str = "auto", lang: str = "eng", tier: str = "high",
            engine: str | None = None, model: str | None = None,
            effort: str | None = transform.DEFAULT_EFFORT, ocr_engine: str | None = None,
            client=None) -> Result:
    """Convert one file.

    mode: auto, text or code (layout hint).
    tier: Claude image tier for the savings estimate, high (Claude 4.7 and
        later) or standard (older models).
    engine: auto, claude or local. model and effort apply to claude.
    ocr_engine: auto, rapidocr or tesseract.
    """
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
            return convert_image(img.copy(), source=str(p), mode=mode, lang=lang, tier=tier,
                                 engine=engine, model=model, effort=effort,
                                 ocr_engine=ocr_engine, client=client)
    if ext in PDF_EXTS:
        return convert_pdf(p, mode=mode, lang=lang, engine=engine, model=model, effort=effort,
                           ocr_engine=ocr_engine, client=client)
    if ext in DOCX_EXTS:
        return convert_docx(p)
    raise ValueError(f"unsupported file type: {p.name} (supported: {', '.join(sorted(SUPPORTED))})")
