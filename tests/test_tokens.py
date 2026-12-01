import pytest

from seivings import tokens

# Rows from Anthropic's vision docs: (size, standard tokens, high tokens).
DOC_TABLE = [
    ((200, 200), 64, 64),
    ((1000, 1000), 1296, 1296),
    ((1092, 1092), 1521, 1521),
    ((1920, 1080), 1560, 2691),
    ((2000, 1500), 1564, 3888),
    ((3840, 2160), 1560, 4784),
]


@pytest.mark.parametrize("size,standard,high", DOC_TABLE)
def test_image_tokens_match_published_table(size, standard, high):
    assert tokens.image_tokens(*size, tier="standard") == standard
    assert tokens.image_tokens(*size, tier="high") == high


def test_reference_resize_example():
    # The A4 scan example from the docs.
    assert tokens.resized_size(1075, 1520, "standard") == (924, 1307)
    assert tokens.resized_size(1075, 1520, "high") == (1075, 1520)


def test_tall_images_resize_on_the_long_edge():
    w, h = tokens.resized_size(1170, 2532, "high")  # phone screenshot
    assert h > w
    assert tokens.count_image_tokens(w, h) <= 4784


def test_pdf_pages_capped_at_standard_tier():
    assert tokens.pdf_page_image_tokens(612, 792) <= 1568
    assert tokens.pdf_page_image_tokens(595, 842) <= 1568


def test_text_tokens_are_conservative():
    assert tokens.text_tokens("") == 0
    assert tokens.text_tokens("a" * 35) == 10
