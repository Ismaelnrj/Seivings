"""An icon read as a lone CJK character is dropped; real CJK writing never is."""

from seivings.ocr import Word, _drop_icon_glyphs


def line(text, i):
    return [Word(text=t, left=10 * j, top=20 * i, width=8, height=12, conf=95.0, block=0, par=0, line=i)
            for j, t in enumerate(text.split())]


LATIN = ["cursor / plugins", "Code Issues 162", "Files main", "plugins / pstack /", "mattpocock / skills"]


def texts(lines):
    return [" ".join(w.text for w in ln) for ln in lines]


def test_lone_glyph_on_a_latin_page_is_dropped():
    lines = [line(t, i) for i, t in enumerate(LATIN)] + [line("凸", 9)]
    assert texts(_drop_icon_glyphs(lines)) == LATIN


def test_cjk_page_keeps_its_one_character_lines():
    page = ["设置", "通知", "是", "隐私与安全", "は", "로그인"]
    lines = [line(t, i) for i, t in enumerate(page)]
    assert texts(_drop_icon_glyphs(lines)) == page


def test_cjk_words_on_a_latin_page_are_kept():
    page = LATIN + ["日本", "Tokyo 東京 office"]
    lines = [line(t, i) for i, t in enumerate(page)] + [line("凸", 9)]
    # "日本" and "東京" are writing, so the page has CJK text: nothing is dropped
    assert texts(_drop_icon_glyphs(lines)) == page + ["凸"]


def test_short_pages_are_left_alone():
    lines = [line("OK", 0), line("凸", 1)]
    assert texts(_drop_icon_glyphs(lines)) == ["OK", "凸"]


def test_latin_single_letters_are_kept():
    lines = [line(t, i) for i, t in enumerate(LATIN)] + [line("A", 9), line("x", 10)]
    assert texts(_drop_icon_glyphs(lines)) == LATIN + ["A", "x"]
