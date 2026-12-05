"""Checkbox, radio button and switch detection in the local engine."""

import re
from pathlib import Path

import pytest

from seivings import controls, convert, ocr

from render import ARIAL, MONO, SANS, render

FIXTURES = Path(__file__).parent / "fixtures"

pytestmark = pytest.mark.skipif(
    not (ocr.rapidocr_available() and SANS and MONO), reason="needs RapidOCR (with OpenCV) and test fonts")

MARK = r"(\[x\]|\[ \]|\(\*\)|\( \)|\[on\]|\[off\])"

NATIVE = ["[x] Remember me", "[ ] Subscribe", "[x] I accept", "( ) Free", "(*) Pro", "( ) Team",
          "Dark mode [on]", "Desktop notifications [off]"]

CASES = {
    # file: (marks that must appear, labels that must stay unmarked)
    "controls/native_light_1x.png": (NATIVE, []),
    "controls/native_dark_2x.png": (NATIVE, []),
    "controls/primer_light_2x.png": (
        ["[x] Enable", "[ ] Allow", "(*) Monthly", "( ) Yearly"],
        ["Open issues", "Project board", "Ana Torres", "Plain bullet"]),  # icons that look like controls
    "controls/tiny_windows_11px.png": (
        ["[x] Cheese", "[ ] Olives", "[ ] Peppers", "[x] Basil"],
        ["Starred repositories", "Server online", "Draft status"]),
    "settings.png": (["Email alerts [on]", "Weekly digest [off]", "Mentions [on]", "Marketing [off]"], []),
}


def flat(path):
    res = convert(FIXTURES / path, engine="local")
    return " ".join(res.text.split()), res


@pytest.mark.parametrize("path", sorted(CASES))
def test_controls_are_read(path):
    text, res = flat(path)
    must, traps = CASES[path]
    for mark in must:
        assert mark in text, f"{mark!r} missing from: {text}"
    for label in traps:
        assert not re.search(MARK + r"\s*" + re.escape(label.split()[0]), text), f"{label!r} wrongly marked"
        assert not re.search(re.escape(label) + r"\s*" + MARK, text), f"{label!r} wrongly marked"
    assert any("checkbox" in n for n in res.notes)


@pytest.mark.parametrize("path", ["chat.png", "dashboard.png", "form.png"])
def test_screens_without_controls_get_no_marks(path):
    text, _ = flat(path)
    assert not re.search(MARK, text)


PROSE = """Option A or option B: choose O or 0, then a o and an O.
Is it 0 or O? Do you go to Oslo or to Ohio? Yes, I do.
O Canada and O Fortuna are songs. 0 errors, 0 warnings, 10 tests.
On Monday the build passed.
Or later, after the review.
OK, merge it.
Of course it works."""


@pytest.mark.parametrize("font", ["sans", "mono"])
@pytest.mark.parametrize("size", [11, 14, 28])
@pytest.mark.parametrize("dark", [False, True])
def test_letters_o_and_zero_are_not_radio_buttons(font, size, dark):
    img = render(PROSE, SANS if font == "sans" else MONO, size, dark=dark)
    res = ocr.run(img)
    words = [(w.text, w.left, w.top, w.width, w.height) for w in res.words]
    found = controls.detect(img, ocr._group_lines(res.words))
    marks = [(c.kind, c.on, c.box, c.label.text, getattr(c.misread, "text", None)) for c in found]
    assert controls.annotate(img, res) == 0, f"font {Path(SANS if font == 'sans' else MONO).name}: {marks} words {words}"


def _font(size=16):
    from PIL import ImageFont
    return ImageFont.truetype(SANS, size)


@pytest.mark.parametrize("face", ["sans", "arial"])
def test_switch_in_another_column_is_not_claimed(face):
    # Regression: a switch in a right column was attached to a left heading.
    # With Arial, OCR also reads the switch's knob as a letter ("O" or "C").
    from PIL import Image, ImageDraw, ImageFont
    if face == "arial" and ARIAL is None:
        pytest.skip("Arial or Liberation Sans not installed")
    font = _font() if face == "sans" else ImageFont.truetype(ARIAL, 16)
    img = Image.new("RGB", (900, 120), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 40), "Account", font=font, fill=(20, 20, 20))
    d.text((420, 44), "Email alerts", font=font, fill=(20, 20, 20))
    d.rounded_rectangle((800, 42, 840, 64), radius=11, fill=(34, 197, 94))
    d.ellipse((820, 44, 838, 62), fill="white")
    res = ocr.run(img)
    controls.annotate(img, res)
    text = " ".join(ocr.to_text(res).split())
    assert "Email alerts [on]" in text and "Account [" not in text
    assert text.endswith("[on]")  # the knob misread as a letter is dropped


def test_transparent_png():
    # Regression: the detector saw transparent pixels as black.
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (500, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((20, 40, 33, 53), outline=(120, 120, 120, 255), width=2)
    d.text((44, 37), "Transparent checkbox", font=_font(), fill=(20, 20, 20, 255))
    d.rectangle((20, 70, 33, 83), fill=(0, 117, 255, 255))
    d.line((23, 77, 26, 80, 31, 73), fill="white", width=2)
    d.text((44, 67), "Checked on transparency", font=_font(), fill=(20, 20, 20, 255))
    res = ocr.run(img)
    controls.annotate(img, res)
    text = " ".join(ocr.to_text(res).split())
    assert "[ ] Transparent checkbox" in text and "[x] Checked on transparency" in text


def test_misread_controls_mid_sentence_are_letters():
    # Regression from Windows: with Consolas, whose zero has a slash, every
    # "0" in "Is it 0 or O?" and "0 errors, 0 warnings" became a ticked box.
    # Word boxes exactly as RapidOCR returned them there.
    from seivings.ocr import Word

    def line(*words):
        return [Word(t, left, 47, width, 14, 99.0, 0, 0, 0) for t, left, width in words]

    sentence = line(("o", 16, 6), ("Canada", 27, 37), ("and", 69, 19), ("o", 92, 7), ("Fortuna", 106, 42),
                    ("are", 153, 19), ("songs.", 176, 38), ("0", 218, 7), ("errors,", 230, 44),
                    ("0", 279, 7), ("warnings,", 291, 56))
    misread = [m.text for _, m, _ in controls._anchors(sentence, 14) if m is not None]
    assert "0" not in misread  # letters "o" go on to the color check ("O Canada")
    # Misread controls still count, spaced widely or tightly ("Size: O S O M").
    group = line(("O", 16, 9), ("Free", 30, 30), ("O", 120, 9), ("Pro", 134, 22))
    assert [m.text for _, m, _ in controls._anchors(group, 14) if m is not None] == ["O", "O"]
    tight = line(("Size:", 16, 30), ("O", 50, 9), ("S", 62, 8), ("O", 74, 9), ("M", 86, 10))
    assert [m.text for _, m, _ in controls._anchors(tight, 14) if m is not None] == ["O", "O"]
    # A zero that starts a line or follows a wide gap may still be a control.
    assert [m.text for _, m, _ in controls._anchors(line(("0", 16, 9), ("Small", 30, 30)), 14)] == ["0"]
