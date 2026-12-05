"""Find checkboxes, radio buttons and toggle switches next to text, and read
their state, so the local engine's text says what is selected.

OCR only reads words: "Remember me" comes out the same whether its box is
ticked or not. This module looks at the pixels right beside each text line
and marks the line:

    [x] Remember me          checked box        [ ] Subscribe     empty box
    (*) Pro                  selected radio     ( ) Free          unselected
    Dark mode [on]           switch on          Marketing [off]   switch off

It prefers silence to guessing. A control is only marked when its shape and
state are clear; radio buttons must come in a group, stacked or side by side
(which rules out a lone ring shaped icon); anything ambiguous is left
unmarked.

Uses OpenCV, which RapidOCR already installs; without it, nothing is marked.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from PIL import Image

try:
    import cv2
    import numpy as np
except ImportError:  # Tesseract only installs: no detection
    cv2 = np = None

# Color distance (RGB, Euclidean) from the local background.
INK = 45          # a pixel this far from the background belongs to something
CHECKED = 120     # a control's center this far from the background is on
UNCHECKED = 100   # ...and below this it is off (in between: not marked)
UNIFORM = 25      # max spread of an empty control's interior

# Letters and symbols OCR makes of checkboxes and radio buttons.
GLYPHS = {"O", "o", "0", "Q", "V", "v", "√", "✓", "✔", "☐", "☑", "○", "●", "◉", "口", "囗"}
# Real letters that look like a radio button.
ROUND_LETTERS = {"O", "o", "0", "Q"}


@dataclass
class Control:
    kind: str  # checkbox | radio | toggle
    on: bool
    box: tuple[int, int, int, int]  # left, top, right, bottom
    line: int  # index of the text line it labels
    label: object  # the ocr.Word it labels: before it, or after it for a switch
    misread: object = None  # the ocr.Word OCR made of the control ("V", "O")

    @property
    def marker(self) -> str:
        if self.kind == "checkbox":
            return "[x]" if self.on else "[ ]"
        if self.kind == "radio":
            return "(*)" if self.on else "( )"
        return "[on]" if self.on else "[off]"


def _dist(a, b):
    return np.sqrt(((a.astype(np.float32) - np.asarray(b, np.float32)) ** 2).sum(axis=-1))


def _spread(pixels) -> float:
    return float(pixels.reshape(-1, 3).std(axis=0).mean())


def _background(region):
    """Most common color of a region, at 16 levels per channel. Every other
    pixel is plenty for this and about five times faster."""
    flat = region[::2, ::2].reshape(-1, 3)
    q = flat // 16
    packed = (q[:, 0].astype(np.int32) << 8) | (q[:, 1].astype(np.int32) << 4) | q[:, 2]
    top = np.bincount(packed, minlength=4096).argmax()
    return flat[packed == top].mean(axis=0)


def _components(arr, box, text_mask, unmasked, h, nearest_to):
    """Control sized blobs in `box` (image coords), nearest to x=`nearest_to`
    first. Returns (local background, [(left, top, right, bottom), ...]).
    `text_mask` marks every OCR word on the page (letters are not controls);
    boxes in `unmasked` are words that may be misread controls."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None, []
    region = arr[y0:y1, x0:x1]
    bg = _background(region)
    blocked = text_mask[y0:y1, x0:x1].copy()
    for (l, t, r, b) in unmasked:
        l, t, r, b = max(l - x0, 0), max(t - y0, 0), min(r - x0, x1 - x0), min(b - y0, y1 - y0)
        if l < r and t < b:
            blocked[t:b, l:r] = False
    mask = ((_dist(region, bg) > INK) & ~blocked).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    boxes = []
    for i in range(1, n):
        x, y, w, hh, area = stats[i]
        if 0.5 * h <= hh <= 2.0 * h and w <= 3.2 * h and area >= 6:
            boxes.append((x + x0, y + y0, x + w + x0, y + hh + y0))
    # Keep outer boxes only: a radio's dot sits inside its ring.
    outer = [b for b in boxes if not any(o != b and o[0] <= b[0] and o[1] <= b[1]
                                         and o[2] >= b[2] and o[3] >= b[3] for o in boxes)]
    outer.sort(key=lambda b: abs((b[0] + b[2]) / 2 - nearest_to))
    return bg, outer


def _radius(h: int, w: int):
    """Distance of each pixel from the center, 1.0 at the inscribed circle."""
    yy, xx = np.mgrid[0:h, 0:w]
    return np.hypot(xx - (w - 1) / 2, yy - (h - 1) / 2) / (min(w, h) / 2)


def _sides_closed(ink) -> bool:
    """A checkbox outline has four complete sides (rounded corners allowed);
    icons such as a house or a document do not."""
    k = max(2, round(min(ink.shape) * 0.15))
    sides = (ink[:k].any(axis=0).mean(), ink[-k:].any(axis=0).mean(),
             ink[:, :k].any(axis=1).mean(), ink[:, -k:].any(axis=1).mean())
    return min(sides) >= 0.85


def _concentric(ink, rad) -> bool:
    """A radio button is rings and a dot, the same in every direction. Icons
    (gears, people, cubes) are not: some directions are inked, others not."""
    mixed = []
    for lo in np.arange(0.0, 1.0, 0.125):
        band = (rad >= lo) & (rad < lo + 0.125)
        if band.sum() >= 4:
            f = ink[band].mean()
            mixed.append(min(f, 1 - f))
    return bool(mixed) and float(np.mean(mixed)) <= 0.15


def _toggle(patch, ink, w):
    if ink.mean() < 0.55:  # a switch is a filled pill
        return None
    lum = patch.mean(axis=2)
    third = max(1, w // 3)
    left, right = lum[:, :third].mean(), lum[:, -third:].mean()
    if abs(left - right) >= 15:  # the knob is the lighter end
        return "toggle", bool(right > left)
    # No knob: an "on" switch is colored, an "off" one is gray.
    color = patch.reshape(-1, 3).astype(np.float32)
    return "toggle", bool((color.max(axis=1) - color.min(axis=1)).mean() > 60)


def _checkbox(patch, dist, w, h, center, spread):
    if not _sides_closed(dist > INK):
        return None
    if center >= CHECKED and (dist[int(h * .25):h - int(h * .25), int(w * .25):w - int(w * .25)] > INK).mean() >= 0.5:
        return "checkbox", True  # filled with an accent color
    # Checkmark only style: a tick drawn inside an empty box. A tick crosses
    # no full row or column (grid and list icons do), rises from the lower
    # middle to the upper right and leaves the upper left empty (picture and
    # document icons do not).
    border = max(2, int(min(w, h) * 0.18))
    body = patch[border:h - border, border:w - border]
    if body.size:
        strong = dist[border:h - border, border:w - border] > 2 * INK
        bh, bw = strong.shape
        full_line = max(strong.mean(axis=0).max(), strong.mean(axis=1).max())
        tick = (strong[: bh // 2, : bw // 2].mean() < 0.08 and strong[: bh // 2, bw // 2:].mean() > 0.05
                and strong[bh // 2:].mean() > 0.05)
        if 0.06 <= strong.mean() <= 0.55 and full_line < 0.7 and tick:
            return "checkbox", True
    if center < UNCHECKED and spread < UNIFORM and (body.size == 0 or _spread(body) < UNIFORM):
        return "checkbox", False
    return None


def _radio(patch, ink, bg, inner_color, center, spread):
    h, w = ink.shape
    rad = _radius(h, w)
    ring_mask = (rad > 0.8) & (rad < 1.0)
    ring = ink[ring_mask]
    if ring.size == 0 or ring.mean() < 0.4 or not _concentric(ink, rad):
        return None
    band = (rad > 0.45) & (rad < 0.7)
    band_ink = ink[band].mean() if band.any() else 0.0
    band_color = patch[band].mean(axis=0) if band.any() else bg
    center_to_band = float(_dist(inner_color, band_color))
    if (center >= CHECKED and band_ink >= 0.9 and center_to_band < 40
            and float(_dist(inner_color, patch[ring_mask].mean(axis=0))) < 40):
        return None  # one solid color, no ring or dot: a status dot or avatar
    if center >= CHECKED or (band_ink >= 0.6 and center_to_band > 60):
        return "radio", True  # a dot, or a thick ring around an empty center
    if center < UNCHECKED and spread < UNIFORM:
        return "radio", False
    return None


def _classify(arr, box, bg, text_h):
    """("checkbox"|"radio"|"toggle", on) or None when unclear. `text_h` is
    the height of the label's text: controls are about that size, while
    avatars and app icons beside a name are clearly larger."""
    l, t, r, b = box
    w, h = r - l, b - t
    if w < 5 or h < 5 or not 0.5 * text_h <= h <= 1.6 * text_h:
        return None
    patch = arr[t:b, l:r]
    dist = _dist(patch, bg)
    ink = dist > INK
    aspect = w / h
    if 1.5 <= aspect <= 2.9:
        return _toggle(patch, ink, w)
    # Checkboxes and radios measure 0.57 to 1.0 of the height of the label
    # word beside them in tests; an avatar beside a name measured 1.14.
    if not 0.75 <= aspect <= 1.33 or h > 1.05 * text_h:
        return None
    edge = np.concatenate([ink[0], ink[-1], ink[:, 0], ink[:, -1]]).mean()
    inset = 0.25 if edge >= 0.55 else 0.33
    il, it = int(w * inset), int(h * inset)
    inner = patch[it:h - it, il:w - il]
    if inner.size == 0:
        return None
    inner_color = inner.reshape(-1, 3).mean(axis=0)
    center = float(_dist(inner_color, bg))
    spread = _spread(inner)
    if edge >= 0.55:  # square outline
        return _checkbox(patch, dist, w, h, center, spread)
    if edge <= 0.5:  # round
        return _radio(patch, ink, bg, inner_color, center, spread)
    return None


def _misread_symbol(text: str) -> bool:
    """A "word" OCR made of a control rather than a real word: a known
    misread letter, or any single symbol (☐, □, ✓, •...). Real words such as
    "I" or "a" are kept."""
    return text in GLYPHS or (len(text) == 1 and not text.isalnum())


def _glyph(word, nxt, h) -> bool:
    """Whether `word` is probably a control that OCR read as a letter or
    symbol. Real short words ("On", "OK", "I") never are: their letters stay
    masked, so a round "O" cannot pass for a radio button."""
    if nxt is None or not _misread_symbol(word.text):
        return False
    return (0.3 <= word.width / word.height <= 1.6 and word.height <= 1.4 * h
            and nxt.left - word.right < 2 * h)


def _same_color_as_text(arr, box, label, bg) -> bool:
    """Letters share the color of the words around them; checkbox and radio
    outlines are usually gray or the theme color."""
    l, t, r, b = (int(v) for v in box)
    w, h = r - l, b - t
    middle = arr[t + h // 3:b - h // 3, l + w // 3:r - w // 3].reshape(-1, 3)
    if len(middle) and float(_dist(middle.mean(axis=0), bg)) > 30:
        return False  # filled or dotted in the middle: a control, not a letter O

    def core(pixels):
        # The strongest 30% of pixels: stroke color without soft edges,
        # which dominate small text and would make it look lighter.
        d = _dist(pixels, bg)
        keep = d >= np.quantile(d, 0.7)
        return pixels[keep].mean(axis=0) if keep.sum() >= 3 else None

    cand = arr[t:b, l:r].reshape(-1, 3)
    text = arr[label.top:label.top + label.height, label.left:label.right].reshape(-1, 3)
    cand, text = cand[_dist(cand, bg) > INK], text[_dist(text, bg) > INK]
    if len(cand) < 6 or len(text) < 6:
        return False
    a, b_ = core(cand), core(text)
    return a is not None and b_ is not None and float(_dist(a, b_)) < 60


def _anchors(line, h):
    """Words a control may sit in front of: the first word of the line, and
    any word after a wide gap (inline radio groups, table columns). Returns
    (label word, misread control word or None, left bound or None)."""
    out = []
    j = 0
    while j < len(line):
        w = line[j]
        prev = line[j - 1] if j else None
        nxt = line[j + 1] if j + 1 < len(line) else None
        after = line[j + 2] if j + 2 < len(line) else None
        bound = prev.right + 1 if prev else None
        wide = prev is None or w.left - prev.right > 1.0 * h
        # A zero inside a sentence ("0 errors, 0 warnings") is a number. It
        # needs this rule because code fonts such as Consolas put a slash or
        # dot inside it, which passes for a ticked box; a letter O is left to
        # the color check. Tightly spaced radios ("Size: O S O M") stay found.
        number = w.text == "0" and not wide
        # If the next word is itself a misread control ("： O S"), it pairs
        # with the word after it, and this one is ordinary punctuation.
        if not number and _glyph(w, nxt, h) and not (nxt is not None and _glyph(nxt, after, h)):
            out.append((nxt, w, bound))
            j += 2
            continue
        if wide:
            out.append((w, None, bound))
        j += 1
    return out


def _left_controls(arr, text_mask, i, line, h, cy):
    """Checkboxes and radio buttons in front of words on this line: at most
    one per anchor, so side by side radios and checkbox columns all count."""
    anchors = _anchors(line, h)
    unmasked = [(m.left, m.top, m.right, m.top + m.height) for _, m, _ in anchors if m is not None]
    found = []
    for label, misread, bound in anchors:
        left_edge = label.left - 3.2 * label.height
        if bound is not None:
            left_edge = max(left_edge, bound)
        box = (left_edge, cy - 1.1 * h, label.left - 1, cy + 1.1 * h)
        bg, boxes = _components(arr, box, text_mask, unmasked, h, label.left)
        for cbox in boxes[:3]:
            if abs((cbox[1] + cbox[3]) / 2 - cy) > 0.45 * h:
                continue  # not on the text's line
            if (misread is not None and misread.text in ROUND_LETTERS
                    and _same_color_as_text(arr, cbox, label, bg)):
                continue  # a real letter "O", as in "O Canada"
            kind_on = _classify(arr, cbox, bg, label.height)  # sized against its label
            if kind_on and kind_on[0] != "toggle":
                found.append(Control(kind_on[0], kind_on[1], cbox, i, label, misread))
                break
    return found


def _right_control(arr, text_mask, words, i, line, h, cy):
    """A switch after the line's text. The search stops at the next word on
    the same row: a switch beyond other text belongs to that text."""
    last, misread = line[-1], None
    row_top = min(w.top for w in line)
    row_bottom = max(w.top + w.height for w in line)
    stop = min((w.left for w in words if w.left > last.right and row_top <= w.center_y <= row_bottom),
               default=arr.shape[1])
    # OCR can read a switch's knob as one letter ("O", "C") after a wide gap.
    # Look under that letter too; it is dropped only if a switch is there.
    if len(line) >= 2 and len(last.text) == 1 and last.left - line[-2].right > 1.0 * h:
        last, misread = line[-2], last
    unmasked = [] if misread is None else [(misread.left, misread.top, misread.right, misread.top + misread.height)]
    box = (last.right + 1, cy - 1.6 * h, stop, cy + 1.6 * h)
    bg, boxes = _components(arr, box, text_mask, unmasked, h, last.right)
    for cbox in boxes[:3]:
        if abs((cbox[1] + cbox[3]) / 2 - cy) > 0.8 * h:
            continue
        if misread is not None and not (cbox[0] <= misread.left + misread.width / 2 <= cbox[2]):
            continue  # the letter is real text, not this switch's knob
        kind_on = _classify(arr, cbox, bg, h)
        if kind_on and kind_on[0] == "toggle":
            return Control("toggle", kind_on[1], cbox, i, last, misread)
    return None


def detect(img: Image.Image, lines: list) -> list[Control]:
    """Controls beside the given text lines (lists of ocr.Word). `img` should
    be what OCR read (see ocr.on_white)."""
    if cv2 is None or not lines:
        return []
    from . import ocr

    arr = np.asarray(ocr.on_white(img))
    words = [w for ln in lines for w in ln]
    text_mask = np.zeros(arr.shape[:2], dtype=bool)
    for w in words:
        text_mask[max(0, w.top):w.top + w.height, max(0, w.left):w.right] = True
    found: list[Control] = []
    for i, line in enumerate(lines):
        h = statistics.median(w.height for w in line)
        cy = statistics.mean(w.center_y for w in line)
        left = _left_controls(arr, text_mask, i, line, h, cy)
        if left:
            found.extend(left)
        else:
            switch = _right_control(arr, text_mask, words, i, line, h, cy)
            if switch:
                found.append(switch)
    return _keep_radio_groups(_one_line_each(found))


def _one_line_each(found: list[Control]) -> list[Control]:
    """A switch beside a title and its description belongs to the title."""
    seen: dict[tuple, Control] = {}
    for c in found:
        key = tuple(int(v) // 4 for v in c.box)
        if key not in seen or c.line < seen[key].line:
            seen[key] = c
    return sorted(seen.values(), key=lambda c: (c.line, c.box[0]))


def _keep_radio_groups(found: list[Control]) -> list[Control]:
    """Radio buttons come in groups, stacked or side by side; a lone ring is
    more likely an icon."""
    def grouped(c):
        size = c.box[3] - c.box[1]
        return any(o is not c and o.kind == "radio" and (
            (abs(o.box[0] - c.box[0]) <= 0.5 * size and abs(o.box[1] - c.box[1]) <= 5 * size)  # stacked
            or (abs(o.box[1] - c.box[1]) <= 0.3 * size and abs(o.box[0] - c.box[0]) <= 20 * size))  # side by side
            for o in found)
    return [c for c in found if c.kind != "radio" or grouped(c)]


def annotate(img: Image.Image, result) -> int:
    """Mark controls in an OCR result, in place. Returns how many. Never
    raises: a heuristic must not cost the user their text."""
    from . import ocr

    try:
        controls = detect(img, ocr._group_lines(result.words))
    except Exception:
        return 0
    drop = set()
    for c in controls:
        if c.kind == "toggle":
            c.label.text = f"{c.label.text} {c.marker}"
        else:
            c.label.text = f"{c.marker} {c.label.text}"
        if c.misread is not None:
            # OCR read the control as a letter or symbol ("V", "O", "□").
            # Drop it: it may sit on its own output line and seem to label
            # the next one.
            drop.add(id(c.misread))
    if drop:
        result.words = [w for w in result.words if id(w) not in drop]
    return len(controls)
