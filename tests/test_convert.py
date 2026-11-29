import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from seivings import cli, convert, convert_image, ocr

from pdfgen import make_pdf
from render import MONO, SANS, render

needs_ocr = pytest.mark.skipif(
    not ocr.available() or MONO is None or SANS is None,
    reason="tesseract or test fonts (DejaVu) not installed",
)

CODE = '''def merge_intervals(intervals):
    """Merge overlapping [start, end] pairs."""
    if not intervals:
        return []
    merged = [intervals[0]]

    for start, end in intervals[1:]:
        last = merged[-1]
        if start <= last[1]:
            last[1] = max(last[1], end)
        else:
            merged.append([start, end])
    return merged'''

PROSE = '''Tokens are the unit LLMs bill by. A screenshot of a page of text can cost
thousands of visual tokens, while the same words as plain text often cost
a few hundred. Seivings converts the image locally, so the model reads
the text instead and your context window lasts longer.'''


def similarity(a: str, b: str) -> float:
    import difflib
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


@needs_ocr
@pytest.mark.parametrize("dark", [False, True])
def test_code_screenshot_keeps_indentation(dark):
    img = render(CODE, MONO, 28, dark=dark)  # a 2x (retina) screenshot
    res = convert_image(img)
    assert res.mode == "code"
    assert similarity(res.text, CODE) > 0.97
    got = res.text.split("\n")
    assert got[2] == "    if not intervals:"
    assert got[3] == "        return []"
    assert res.verdict == "use_text"
    assert res.saved_pct > 50


@needs_ocr
def test_prose_screenshot():
    res = convert_image(render(PROSE, SANS, 30))
    assert res.mode == "text"
    assert similarity(res.text, PROSE) > 0.98
    assert res.confidence > 85
    assert res.verdict == "use_text"


@needs_ocr
def test_tiny_crop_is_not_worth_converting():
    # A tightly cropped 1x screenshot is already cheap as an image.
    res = convert_image(render(PROSE, SANS, 12))
    assert res.text_tokens >= res.original_tokens
    assert res.verdict == "keep_original"


@needs_ocr
def test_image_without_text_keeps_original():
    img = Image.new("RGB", (800, 600), "white")
    d = ImageDraw.Draw(img)
    for i in range(0, 800, 40):
        d.ellipse((i, 200, i + 120, 420), outline=(i % 255, 90, 160), width=6)
    res = convert_image(img)
    assert res.verdict in ("keep_original", "review")


def test_pdf_text_layer_without_ocr(tmp_path):
    pdf = make_pdf(tmp_path / "doc.pdf", ["Hello PDF world\nSecond line", "Page two"])
    res = convert(pdf)
    assert res.kind == "pdf" and res.pages == 2 and res.ocr_pages == 0
    assert "Hello PDF world" in res.text and "[page 2]" in res.text
    assert res.original_tokens > 2 * 1000  # two page images
    assert res.verdict == "use_text"


@needs_ocr
def test_scanned_pdf_falls_back_to_ocr(tmp_path):
    page = render(PROSE, SANS, 40, pad=120)
    pdf = tmp_path / "scan.pdf"
    page.save(pdf, "PDF", resolution=200)
    res = convert(pdf)
    assert res.ocr_pages == 1
    assert similarity(res.text, PROSE) > 0.95


def make_docx(path: Path, paragraphs: list[str], table: list[list[str]]) -> Path:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    rows = "".join(
        "<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in row) + "</w:tr>"
        for row in table
    )
    xml = f'<?xml version="1.0"?><w:document {w}><w:body>{body}<w:tbl>{rows}</w:tbl></w:body></w:document>'
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return path


def test_docx(tmp_path):
    doc = make_docx(tmp_path / "a.docx", ["Title", "Body text."], [["Name", "Qty"], ["Apples", "3"]])
    res = convert(doc)
    assert res.text == "Title\nBody text.\nName | Qty\nApples | 3"
    assert res.original_tokens is None


def test_unsupported_type(tmp_path):
    f = tmp_path / "notes.xyz"
    f.write_text("hi")
    with pytest.raises(ValueError):
        convert(f)


def test_cli_json_and_out_dir(tmp_path, capsys):
    pdf = make_pdf(tmp_path / "r.pdf", ["CLI check"])
    assert cli.main([str(pdf), "--json", "-q"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["text"] == "CLI check" and data["verdict"] == "use_text"

    out = tmp_path / "out"
    assert cli.main([str(pdf), "-o", str(out), "-q", "--fence", "text"]) == 0
    assert (out / "r.pdf.txt").read_text() == "```text\nCLI check\n```\n"


def test_cli_reports_bad_files(tmp_path, capsys):
    assert cli.main([str(tmp_path / "missing.png")]) == 1
    assert "missing.png" in capsys.readouterr().err
