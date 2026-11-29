"""Transform an image into compact text or code with a Claude vision model.

Extraction (OCR) only recovers the words. A transform also carries what the
words alone miss: layout, which toggle is on, who wrote each chat message,
the values behind a chart, the arrows in a diagram. Each image is written in
the most compact format that fits it (code, Python for charts, Mermaid for
diagrams, Markdown for tables and documents, an outline for UIs), so the
model that does the real work can read text instead of the image.

The transform is checked afterwards against local OCR (see core.verify), so
invented text is caught before anyone trusts it.
"""

from __future__ import annotations

import base64
import io
import json
import os
from dataclasses import dataclass

from PIL import Image

from . import tokens

DEFAULT_MODEL = "claude-sonnet-5-5"
# Anthropic recommends low effort for extraction style work on Sonnet 5.5;
# it keeps thinking (billed as output) short.
DEFAULT_EFFORT = "low"
EFFORTS = ("low", "medium", "high", "xhigh", "max")

# List prices in USD per million tokens (input, output), November 2026.
PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}

# Server side retry on another model if this one declines for policy
# reasons. On models without a fallback the request simply runs alone.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Base64 inflates by a third; stay well under the 5 MB per image limit.
MAX_IMAGE_BYTES = 3_500_000

KINDS = ["code", "terminal", "chart", "table", "diagram", "ui", "document", "photo", "mixed", "other"]

SYSTEM = """You turn an image into compact text that another AI model will read instead of the image. That reader never sees the image: anything you leave out is lost, and anything you invent will be believed. Be complete about what matters and brief about everything else.

What to capture:
- All visible text, exactly as written, including numbers, labels, menu items and code. Do not fix typos. Write [unreadable] for text you cannot read; never guess.
- What the text alone would miss: layout and grouping; which items are selected, on, off, highlighted, disabled or in error; who wrote each message in a chat; chart types, axes and values; arrows and connections in diagrams; icons that carry meaning.
- Skip decoration that carries no information, such as shadows, generic icons and background art.

Choose the most compact format that fits, and set "kind" to match:
- code: the code itself with exact indentation. Set "language".
- terminal: the text exactly as shown.
- chart: Python. Put the data in lists or dicts, then a short matplotlib snippet that redraws the chart. Copy printed values exactly; mark values you estimated from the drawing with "# estimated".
- table: a Markdown table.
- diagram: Mermaid.
- ui: an indented outline, one element per line, with state in brackets. For example:
  sidebar (dark)
    "Chats"
    "Deploy fails on CI" [selected]
  toggle "Email alerts" [on]
- document: Markdown with headings, lists and tables.
- photo: two or three sentences about what matters in it.
- mixed: one section per part, each in the format that fits it.

In ui outlines, diagrams and charts, put on screen text in double quotes so it can be told apart from your descriptions. In "lost", briefly name anything important the text could not carry, or leave it empty."""

SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "language": {"type": "string", "description": "Programming language for code, else empty"},
        "content": {"type": "string"},
        "lost": {"type": "string"},
    },
    "required": ["kind", "language", "content", "lost"],
    "additionalProperties": False,
}


class TransformError(RuntimeError):
    pass


@dataclass
class Transform:
    kind: str
    language: str
    content: str
    lost: str
    model: str
    input_tokens: int
    output_tokens: int

    @property
    def cost_usd(self) -> float | None:
        price = PRICES.get(self.model)
        if price is None:
            return None
        return (self.input_tokens * price[0] + self.output_tokens * price[1]) / 1_000_000


def has_credentials() -> bool:
    """Whether a Claude API credential is configured in the environment."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def tier_for(model: str) -> str:
    """Claude 4.7 and later read images on the high resolution tier."""
    older = ("claude-3", "claude-haiku-4-5", "claude-sonnet-4", "claude-opus-4-5",
             "claude-opus-4-6", "claude-opus-4-1", "claude-opus-4-0")
    return "standard" if model.startswith(older) else "high"


def encode_image(img: Image.Image, model: str) -> tuple[str, str]:
    """Resize to exactly what the model would process (same tokens, smaller
    upload), then encode as PNG, or JPEG when the PNG is too large."""
    if img.mode not in ("RGB", "L"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, rgba).convert("RGB")
    size = tokens.resized_size(img.width, img.height, tier_for(model))
    if size != img.size:
        img = img.resize(size, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    media = "image/png"
    if buf.tell() > MAX_IMAGE_BYTES:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=90)
        media = "image/jpeg"
    return base64.standard_b64encode(buf.getvalue()).decode("ascii"), media


def transform_image(img: Image.Image, model: str = DEFAULT_MODEL, effort: str | None = DEFAULT_EFFORT,
                    hint: str | None = None, client=None) -> Transform:
    """Send one image to Claude and return its compact text form."""
    import anthropic

    if client is None:
        client = anthropic.Anthropic()
    data, media = encode_image(img, model)
    prompt = "Transform this image."
    if hint:
        prompt += f" {hint}"
    output_config: dict = {"format": {"type": "json_schema", "schema": SCHEMA}}
    if effort:
        output_config["effort"] = effort
    try:
        resp = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=SYSTEM,
            output_config=output_config,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
                    {"type": "text", "text": prompt},
                ],
            }],
        )
    except anthropic.AuthenticationError as exc:
        raise TransformError("the Anthropic API key was rejected") from exc
    except anthropic.APIStatusError as exc:
        raise TransformError(f"Claude API error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise TransformError("could not reach the Claude API") from exc

    if resp.stop_reason == "refusal":
        details = getattr(resp, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        raise TransformError(f"Claude declined this image ({category or 'no category'})")
    if resp.stop_reason == "max_tokens":
        raise TransformError("the transform was longer than the output limit")
    text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), None)
    if text is None:
        raise TransformError("Claude returned no text")
    try:
        out = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TransformError("Claude returned malformed JSON") from exc
    return Transform(
        kind=out.get("kind", "other"),
        language=out.get("language", ""),
        content=(out.get("content") or "").strip("\n"),
        lost=(out.get("lost") or "").strip(),
        model=getattr(resp, "model", model) or model,
        input_tokens=resp.usage.input_tokens,
        output_tokens=resp.usage.output_tokens,
    )
