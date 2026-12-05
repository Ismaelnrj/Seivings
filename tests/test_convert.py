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


def _ui_image(rows, size=15, fg=(20, 20, 20), width=1100):
    from PIL import ImageFont
    font = ImageFont.truetype(SANS, size)
    pitch = round(size * 1.8)
    img = Image.new("RGB", (width, pitch * len(rows) + 40), "white")
    d = ImageDraw.Draw(img)
    for i, (left, right) in enumerate(rows):
        d.text((20, 20 + i * pitch), left, font=font, fill=fg)
        d.text((520, 20 + i * pitch), right, font=font, fill=fg)
    return img


UI_ROWS = [
    ("Deploy fails on CI", "My deploy fails with a missing config file."),
    ("Refactor auth module", "The build step no longer copies the folder."),
    ("SQL index question", "Check the Dockerfile and the last commit."),
    ("Weekly planning", "Thanks, that fixed it for the whole team."),
]


FIXTURES = Path(__file__).parent / "fixtures"


def _word_recall(truth: str, got: str) -> float:
    import collections
    import re
    def words(t):
        return [w.lower().strip(".,:'") for w in re.findall(r"[A-Za-z0-9$%@/.:'+\-]+", t)]
    tw, gw = collections.Counter(words(truth)), collections.Counter(words(got))
    return sum(min(c, gw[w]) for w, c in tw.items()) / max(1, sum(tw.values()))


@needs_ocr
def test_real_chat_screenshot_uses_text_mode():
    # Regression: a sidebar next to chat bubbles once looked like code
    # indentation, and layout mode then glued words ("Deployfailson").
    res = convert(FIXTURES / "chat.png")
    assert res.mode == "text"
    for phrase in ("My deploy fails with", "no longer copies the config folder"):
        assert phrase in res.text


@needs_ocr
@pytest.mark.parametrize("name", ["chat", "dashboard", "settings", "form"])
def test_real_screenshots_word_recall(name):
    # Floors for the current engine on real browser screenshots. Raise them
    # when accuracy improves; a drop below them is a regression.
    floors = {
        "rapidocr": {"chat": 0.9, "dashboard": 0.95, "settings": 0.95, "form": 0.95},
        "tesseract": {"chat": 0.7, "dashboard": 0.9, "settings": 0.6, "form": 0.7},
    }
    floor = floors[ocr.pick_engine()][name]
    res = convert(FIXTURES / f"{name}.png")
    truth = (FIXTURES / f"{name}.txt").read_text()
    assert _word_recall(truth, res.text) >= floor


@needs_ocr
def test_monospace_detection():
    from seivings import ocr as o
    assert o.is_monospace(o.run(render(CODE, MONO, 20))) is True
    assert o.is_monospace(o.run(render(PROSE, SANS, 20))) is False


@needs_ocr
def test_faint_gray_captions_are_kept():
    # Regression: light gray UI captions vanished under global binarization.
    rows = [(left, "") for left, _ in UI_ROWS] + [("", r) for _, r in UI_ROWS]
    res = convert_image(_ui_image(rows, size=13, fg=(161, 161, 170)))
    found = sum(phrase in res.text for phrase in ("Deploy fails", "auth module", "index question"))
    assert found >= 2


@pytest.mark.skipif(not ocr.tesseract_available() or MONO is None, reason="tesseract not installed")
@pytest.mark.parametrize("dark", [False, True])
def test_tesseract_engine_still_works(dark):
    res = convert_image(render(CODE, MONO, 28, dark=dark), ocr_engine="tesseract")
    assert res.engine == "tesseract" and res.mode == "code"
    assert similarity(res.text, CODE) > 0.95


@pytest.mark.skipif(not ocr.rapidocr_available(), reason="rapidocr not installed")
def test_charts_are_flagged_by_the_local_engine():
    # Regression: with larger RapidOCR boxes, a dashboard whose chart text
    # cannot carry was reported as use_text.
    res = convert(FIXTURES / "dashboard.png", engine="local")
    assert res.verdict == "review"
    assert any("charts, diagrams or pictures" in n for n in res.notes)
    chat = convert(FIXTURES / "chat.png", engine="local")
    assert chat.verdict == "use_text"
    # Regression: input box borders next to their text once counted as
    # chart graphics, so plain forms were sent to review.
    form = convert(FIXTURES / "form.png", engine="local")
    assert form.verdict == "use_text"


def _sidebar_form():
    """A form with a sidebar of sentences beside it, one gutter apart, whose
    lines happen to sit on the same rows (like GitHub's new release page)."""
    from PIL import ImageFont
    font = ImageFont.truetype(SANS, 16)
    img = Image.new("RGB", (900, 330), "white")
    d = ImageDraw.Draw(img)
    form = ["Release title", "Seivings 0.1.0", "Release notes", "First release of the tool", "Target", "main"]
    side = ["It is common practice to", "prefix version names with", "the letter v. Good tags", "are v1.0.0 or v2.3.4 here", "If the tag is not meant", "for production use it"]
    for i, (a, b) in enumerate(zip(form, side)):
        d.text((20, 20 + i * 48), a, font=font, fill=(20, 20, 20))
        d.text((300, 20 + i * 48), b, font=font, fill=(90, 90, 90))
    return img


@pytest.mark.skipif(not ocr.rapidocr_available() or SANS is None, reason="needs RapidOCR and fonts")
def test_sidebar_text_does_not_land_between_label_and_value():
    # Regression: the sidebar's "v1.0.0 or v2.3.4" was read between "Release
    # title" and its value, so a reader could take it for the title.
    lines = convert_image(_sidebar_form(), engine="local").text.split("\n")
    lines = [ln for ln in lines if ln.strip()]
    i = lines.index("Release title")
    assert lines[i + 1] == "Seivings 0.1.0"


@pytest.mark.skipif(not ocr.rapidocr_available(), reason="needs RapidOCR")
def test_slivers_are_fast():
    # Regression: RapidOCR scaled a 3 x 400 image to 736 x 98,000 (36 s).
    import time
    start = time.time()
    res = convert_image(Image.new("RGB", (3, 400), "white"), engine="local")
    assert time.time() - start < 5 and res.verdict == "keep_original"


@pytest.mark.skipif(not ocr.rapidocr_available() or SANS is None, reason="needs RapidOCR and fonts")
def test_same_row_reads_left_to_right():
    from PIL import ImageFont
    font = ImageFont.truetype(SANS, 18)
    img = Image.new("RGB", (700, 80), "white")
    d = ImageDraw.Draw(img)
    for x, y, word in ((20, 30, "GitHub"), (240, 28, "GitLab"), (460, 26, "Google")):  # tops differ slightly
        d.text((x, y), word, font=font, fill=(20, 20, 20))
    text = " ".join(convert_image(img, engine="local").text.split())
    assert text == "GitHub GitLab Google"


def test_languages_rapidocr_covers_stay_on_rapidocr(monkeypatch):
    monkeypatch.delenv("SEIVINGS_OCR", raising=False)
    monkeypatch.setattr(ocr, "rapidocr_available", lambda: True)
    assert ocr.pick_engine(None, "spa") == "rapidocr"
    assert ocr.pick_engine(None, "eng+deu") == "rapidocr"
    assert ocr.pick_engine(None, "rus") == "tesseract"      # no Cyrillic in the model
    assert ocr.pick_engine(None, "eng+rus") == "tesseract"  # every language must be covered
    assert ocr.pick_engine(None, "vie") == "tesseract"      # tone marks missing
    assert ocr.pick_engine("tesseract", "spa") == "tesseract"  # explicit choice wins (keeps "¡")
    monkeypatch.setattr(ocr, "rapidocr_available", lambda: False)
    assert ocr.pick_engine(None, "spa") == "tesseract"


@pytest.mark.skipif(not ocr.rapidocr_available(), reason="needs RapidOCR")
def test_phone_photo_is_turned_upright(tmp_path):
    # Phones store pixels sideways plus an EXIF tag saying how to turn them.
    # Regression: the tag was ignored and the text came out as nonsense
    # with a use_text verdict.
    upright = Image.open(Path(__file__).parent / "fixtures" / "settings.png").convert("RGB")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees clockwise to view
    photo = tmp_path / "photo.jpg"
    upright.transpose(Image.Transpose.ROTATE_90).save(photo, quality=95, exif=exif)
    res = convert(photo)
    assert "Email alerts" in res.text and "Weekly digest" in res.text
    assert res.verdict == "use_text"


@pytest.mark.skipif(not ocr.rapidocr_available(), reason="needs RapidOCR")
@pytest.mark.parametrize("turn", [Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_270])
def test_sideways_text_is_never_passed(turn):
    # Without an EXIF tag the image cannot be turned back, and OCR reads the
    # sideways text as confident nonsense. The verdict must not pass it.
    img = Image.open(Path(__file__).parent / "fixtures" / "settings.png").transpose(turn)
    res = convert_image(img)
    assert res.verdict == "review"
    assert any("sideways" in note for note in res.notes)


def test_piped_output_is_utf8_with_a_windows_code_page(tmp_path):
    # Regression: on Windows, output piped to Claude Code (/seivings:paste)
    # used the ANSI code page, so "¿" reached Claude as an invalid byte.
    import os
    import subprocess
    import sys

    doc = make_docx(tmp_path / "es.docx", ["¿Configuración?", "Señor Muñoz, 日本語"], [])
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    out = subprocess.run([sys.executable, "-m", "seivings", "-q", str(doc)], capture_output=True, env=env)
    assert out.returncode == 0
    assert out.stdout.decode("utf-8").splitlines()[:2] == ["¿Configuración?", "Señor Muñoz, 日本語"]
