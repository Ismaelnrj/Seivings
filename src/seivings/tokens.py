"""Token estimates: what an image costs an LLM versus what its text costs.

Image math follows Anthropic's published rules for Claude vision input
(https://platform.claude.com/docs/en/build-with-claude/vision):

* An image costs ceil(width / 28) * ceil(height / 28) visual tokens.
* Oversized images are first scaled down to the largest aspect preserving
  size that fits the model tier's edge limit and visual token limit.
* High resolution tier (Claude 4.7 and later): 2,576 px edge, 4,784 tokens.
* Standard tier (older models): 1,568 px edge, 1,568 tokens.
* PDF pages are rasterized server side and capped at the standard tier on
  every model, and each page's extracted text is sent alongside the image.

Text tokens are an estimate. No tokenizer for current Claude models ships
offline, so we divide characters by CHARS_PER_TOKEN. The constant is
deliberately low, which overestimates text tokens and therefore
underestimates savings. Reported savings should be read as a floor.
"""

from __future__ import annotations

import math

PATCH = 28

TIERS: dict[str, tuple[int, int]] = {
    # name: (max_edge_px, max_visual_tokens)
    "high": (2576, 4784),
    "standard": (1568, 1568),
}

# PDF page images are always fitted to the standard tier.
PDF_PAGE_TIER = "standard"

CHARS_PER_TOKEN = 3.5


def count_image_tokens(width: int, height: int) -> int:
    """Visual tokens for an image that is already within the tier limits."""
    return math.ceil(width / PATCH) * math.ceil(height / PATCH)


def resized_size(width: int, height: int, tier: str = "high") -> tuple[int, int]:
    """The size Claude scales an image to before processing.

    Port of Anthropic's reference implementation. Images that already fit
    are returned unchanged.
    """
    max_edge, max_tokens = TIERS[tier]

    def fits(w: int, h: int) -> bool:
        return (
            math.ceil(w / PATCH) * PATCH <= max_edge
            and math.ceil(h / PATCH) * PATCH <= max_edge
            and count_image_tokens(w, h) <= max_tokens
        )

    if fits(width, height):
        return (width, height)
    if height > width:
        rh, rw = resized_size(height, width, tier)
        return (rw, rh)

    aspect = width / height
    lo, hi = 1, width  # lo always fits, hi never fits
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return (lo, max(round(lo / aspect), 1))


def image_tokens(width: int, height: int, tier: str = "high") -> int:
    """Visual tokens Claude bills for an image of this size on this tier."""
    return count_image_tokens(*resized_size(width, height, tier))


def pdf_page_image_tokens(width_pt: float, height_pt: float) -> int:
    """Estimated visual tokens for one PDF page.

    The API rasterizes pages at a resolution it does not publish, then fits
    them to the standard tier. We assume 150 DPI, which for any common page
    size lands at or near the 1,568 token cap.
    """
    w = max(1, round(width_pt / 72 * 150))
    h = max(1, round(height_pt / 72 * 150))
    return image_tokens(w, h, PDF_PAGE_TIER)


def text_tokens(text: str) -> int:
    """Conservative token estimate for a piece of text."""
    if not text:
        return 0
    return math.ceil(len(text) / CHARS_PER_TOKEN)
