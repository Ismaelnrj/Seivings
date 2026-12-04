# Proposal: restore the Spanish "¡" in the local engine

* **Status:** proposal, not implemented
* **Date:** 2026-12-04
* **Affects:** `local` engine with RapidOCR (the default), and every path that uses it: CLI, Python API, PDF pages, the Claude Code hook, the MCP server
* **Reversibility:** easily reversible (one function, no data or format changes)

## Summary

1. **The bug.** The default local engine never outputs the opening exclamation mark "¡". It drops it silently: `¡Hola!` becomes `Hola!`. In my tests it was missing in 40 of 40 cases. Everything else that is specific to Spanish reads well: "¿" 24/24, "ñ" 48/48, lowercase accented vowels 112/112.
2. **Root cause.** [High confidence] The recognition model bundled with RapidOCR 3.10 (`PP-OCRv6_rec_small.onnx`) has 18,708 characters in its dictionary, including "¿", "ñ" and every accented vowel, but **not "¡" (U+00A1)**. No setting can make it output a character it does not have.
3. **Recommendation.** Add a small post OCR step that puts "¡" back only when the pixels show one, using the same approach as the checkbox detector: strict shape tests and silence when in doubt. A prototype brings back **75% of single "¡" marks with 0 false marks** in 756 test lines, at a cost of 0.3% extra time.
4. **Do first, whatever you decide:** fix the README. It says RapidOCR's "English models are bundled" and that other languages need Tesseract. With RapidOCR 3.10 (our minimum version), the bundled model is multilingual and covers Spanish, French, German, Portuguese, Italian, Chinese, Japanese and about 45 other languages.
5. **Honest priority.** For the main use of Seivings (an LLM reads the text), a missing "¡" barely changes the meaning. The fix matters for exact text uses (copying UI strings, localization QA, legal text) and for how polished Seivings looks to Spanish speaking users. It is a fidelity fix, not a correctness fix.

## 1. The problem, measured

The trigger was a Spanish meme caption, `¡Estudiame esta!`, which Seivings read as `Estudiame esta!`.

Character survey: 10 Spanish lines, 4 fonts (Liberation Sans regular and bold, DejaVu Sans, Liberation Serif), 18 and 28 px, black on white, rendered with Pillow.

| Character | RapidOCR (default) | Tesseract `--lang spa` |
|---|---:|---:|
| ¡ | **0/40** | 40/40 |
| ¿ | 24/24 | 24/24 |
| ñ | 48/48 | 48/48 |
| á í ó (lowercase) | 96/96 | 96/96 |
| ü | 16/16 | **0/16** (read as "ú" or "ii") |
| Ü | 7/8 | 0/8 |
| Í Ó Ú (uppercase, in an all capitals run) | 13/24 | 22/24 |
| « » | 16/16 | 16/16 |

A second symptom: a doubled `¡¡Increíble!!` is sometimes read as `lncreíble!!` or `ilncreíble!!`. The unreadable marks get forced into "l" or "i" and the word is corrupted.

**What is not affected**

* **The fact check of the `claude` engine.** Its tokenizer only keeps `[A-Za-z0-9]`, so "¡" is ignored on both sides and causes no false `review` verdicts. [High confidence, read from `core.verify`]
* **The `claude` engine itself** should read "¡" correctly, since a vision model has no fixed character list. [Medium confidence: not tested, because that engine has not been run against the live API yet]

## 2. Options considered

| Option | Brings back "¡" | Cost and side effects | Verdict |
|---|---|---|---|
| **A. Pixel verified restore after RapidOCR** | 75% of single marks (prototype), 0 false marks | About 120 lines of code, 0.3% extra time | **Recommended** |
| B. Send Spanish to Tesseract (today's `--lang spa`) | 40/40 | Needs a system install; loses "ü"; about 6 times the word errors of RapidOCR on the repo's real screenshot benchmark (9.1% vs 1.5%, measured on English) | Keep as an option, not as the fix |
| C. Use RapidOCR's Latin model instead | No | Its dictionary (`ppocrv5_latin_dict.txt`, 836 entries) has "¿" but no "¡" either | Rejected [Medium confidence: I checked PaddleOCR's dictionary file; the ONNX download from modelscope.cn was blocked in my environment, so I could not open the model itself] |
| D. Add "¡" from the text alone (a "!" with no opening mark) | Close to 100% where "¡" is present | **Makes up characters.** Chat and social media users often write `Hola!` with no "¡", and it would also touch English text | Rejected: breaks the rule "prefer silence to guessing" |
| E. Only document the limitation | No | Free | The fallback if A fails its success criteria |

**Opportunity cost of A over E:** about one to two days of work (implementation, fixtures, a held out validation set), plus a new code path to maintain that writes a character the recognizer did not produce. That time could instead go to the fact check gap in section 7, which affects verdict correctness for the `claude` engine.

## 3. Recommended design (option A)

The bundled model leaves the "¡" glyph unread, so it sits as unexplained ink just left of the word that starts the exclamation. The restore step adds "¡" only when **three independent tests** all pass:

1. **The text asks for it.** Starting at this word on the same visual line, a "!" closes the clause before any ".", "?", ":" or ";", and the clause has no "¡" yet.
2. **There is ink of the right shape.** Just left of the word's first glyph there is exactly one narrow column of ink (at most 30% of the letter height wide), made of exactly two parts: a small dot fully above a tall, thin stem.
3. **It is not an "i".** The stem drops below the baseline measured from the letters to its right. An "i" sits on the baseline; a "¡" goes below it. This test rejects every "i", "l", "|" and "1" in the negative set.

To handle italic fonts, the shape test runs on an upright view and on a view deslanted by about 12°.

**Where it goes:** at the end of `ocr._run_rapid`, so the CLI, the API, PDF pages, the hook, the MCP server and the fact check all get the fix. It does not run for Tesseract, which already outputs "¡".

### Prototype results

Test set: 6 fonts (Liberation Sans regular, bold and bold italic; Liberation Serif; DejaVu Sans; DejaVu Sans Mono) × 3 sizes (14, 18, 28 px) × 2 themes (light, dark) = 36 images. Each image has 7 Spanish lines with a single "¡", 1 line with "¡¡", and 13 negative lines with no "¡": English exclamations, words starting with i, j, l, `|Iil1!`, `if (!isValid)`, and `¿Dónde está el baño?`.

Single "¡" restored, out of 14 per cell:

| Font | 14 px | 18 px | 28 px |
|---|---:|---:|---:|
| Liberation Sans | 0 | 14 | 14 |
| Liberation Sans Bold | 14 | 14 | 14 |
| Liberation Sans Bold Italic | 2 | 3 | 14 |
| DejaVu Sans | 14 | 13 | 13 |
| Liberation Serif | 0 | 14 | 14 |
| DejaVu Sans Mono | 13 | 11 | 9 |
| **Total** | **43/84 (51%)** | **69/84 (82%)** | **78/84 (93%)** |

* **Overall:** 190/252 single marks (75%).
* **False marks:** 0 in 756 lines, and 0 on the 8 real browser screenshots in `tests/fixtures`. That last result is weak evidence: those screenshots contain only one word with "!".
* **Doubled "¡¡":** the first mark comes back in 22/36 cases, the second never. One mark per word is a deliberate limit.
* **Speed:** 26 ms added to 8.45 s of OCR over 12 images (0.3%).

**Caveat:** [High confidence] these numbers are optimistic. I tuned the thresholds on this same set over three rounds. The existing control detector went from 31% to 95% on new style sets once it was tuned, which is exactly why a held out set is needed (step 4 below).

### Known limits of the prototype

* **Small regular weight text (14 px)** in Liberation Sans and Serif: 0/14. The cause is not diagnosed yet [Low confidence guess: at that size the dot and stem blur into one shape].
* **Small italic text:** 2/14 at 14 px, 3/14 at 18 px.
* **Text over photos** (memes, video subtitles): the meme that started this was **not** fixed. The automatic threshold separates light skin from a dark sweater instead of text from background, and the "¡" merges with the neck. Seivings targets screenshots with flat backgrounds, so I would accept this limit for now.
* **"¡" already read as "i" or "l"** (the `lncreíble` case) is not repaired.

## 4. Implementation procedure

Before building, here is what the work depends on:

* **Target environment:** pure Python inside the existing package. It needs only numpy and OpenCV, which already come with RapidOCR. No new dependencies.
* **Assumptions:**
  * The "¡" glyph drops below the baseline in the fonts users see. This holds in the 6 fonts tested; some display fonts may differ.
  * RapidOCR word boxes stay within about half a letter height of the real glyphs. The prototype saw boxes off by up to 5 px at 28 px.
  * Future RapidOCR models may add "¡" to their dictionary. The step then does nothing, because its first test fails.
* **Realistic failure points:**
  * Word box drift in new RapidOCR versions.
  * Fonts where "¡" does not descend.
  * Anti aliasing at small sizes.
  * Dark themes with low contrast.

### Steps

1. **Fix the README (now, about 15 minutes).** Replace "English models are bundled" with a sentence that says the bundled model is multilingual, and that the local engine does not output "¡". Add the limitation to the verdict notes if A is not done.
2. **Add the restore step.** Create `src/seivings/marks.py` (the prototype in the appendix, cleaned up) and call `marks.restore(img, result)` at the end of `ocr._run_rapid`, before the `OCRResult` is returned. Use `ocr._group_lines` for visual lines; RapidOCR's own `line` field follows detection boxes, not visual lines, and the first prototype failed because of that.
3. **Unit tests: `tests/test_marks.py`.** Render positives and negatives with DejaVu fonts, which CI already installs (`fonts-dejavu-core`). Two kinds of assertions:
   * **Hard gate:** zero false marks on every negative line. Add more lookalikes over time.
   * **Floor:** at least 80% recall at 18 px and above, so later changes cannot quietly break it.
4. **Held out validation.** Render Spanish UI pages with Chromium, the same way `tests/fixtures/controls/make_*.js` does. Use real CSS fonts (system UI, Roboto, Segoe UI if available), sizes from 12 to 20 px, light and dark themes, and include chat bubbles where users wrote "Hola!" without "¡". Measure **once, before any tuning**, and report those first sight numbers in the README, as the controls section already does.
5. **Bump the version to 0.2.1.** The hook's cache key includes `__version__`, so cached conversions refresh after the upgrade. Without a bump, users keep the old text.
6. **README update:** add a short "Spanish punctuation" note with the measured numbers and the known limits (small italic text, text over photos).

## 5. Second order effects

* **Positive:** Spanish UI strings come out exactly as shown. Seivings stays local and free. Spanish speaking users stop seeing a missing character that undermines trust in the "keeps the whole picture" claim.
* **Precedent:** this is the first place where Seivings writes a character the recognizer did not produce. Strict shape tests keep that honest. But it invites similar patches (for example the uppercase accent misses in section 1), and each one adds maintenance. I would set a rule now: patches like this ship only with a zero false mark gate in CI.
* **No change** to token counts in any meaningful way (one token per mark), to the `claude` engine, or to Tesseract users.

## 6. Success criteria

| Measure | Continue | Pivot | Stop |
|---|---|---|---|
| False "¡" on negative sets (synthetic and Chromium) | 0 | n/a | **Any false mark that tighter thresholds cannot remove** → drop A, ship E |
| Recall on the held out Chromium set, body text 16 px and above | ≥ 80% | 50 to 80%: ship, and document the limits | < 50% → ship E only |
| Extra time per image | < 2% | 2 to 5%: limit the step to lines that contain "!" | > 5% |
| Existing tests and benchmark (`benchmarks/bench.py`, word error rate of 1.5%) | No regression | n/a | Any regression |

## 7. Related findings (separate from this proposal)

These came up during the investigation. They are listed so they are not lost. Each one needs its own decision.

1. **The fact check silently skips non Latin scripts** (`claude` engine). `core._WORD` is `[A-Za-z0-9]+`, so a transform written in Russian, Greek, Chinese or Japanese yields no claims to check. `verify` returns `None`, and the verdict can be `use_text` with nothing confirmed. I checked this by calling `verify()` on an invented Russian UI against unrelated OCR words: the result was `(None, [])`, not a mismatch. [High confidence] This affects only the experimental `claude` engine today, but it should be fixed before that engine leaves experimental status. Fix: a Unicode aware tokenizer (`\w+` with `re.UNICODE`, ignoring underscores) and character based matching for CJK.
2. **`--lang spa` sends users to the weaker engine.** `ocr.pick_engine` uses RapidOCR only when `lang == "eng"`, yet the bundled model covers Spanish and about 50 other languages. Sending covered languages to RapidOCR would give Spanish users the more accurate engine with no Tesseract install. This depends on the "¡" fix, otherwise it would make "¡" worse for people who use `--lang spa` today. It must be measured on real Spanish screenshots first.
3. **Minor:** uppercase accented vowels in all capitals runs are sometimes lowercased (Ó 2/8), and " · " separators lose a space.

## Appendix: prototype

This is the prototype used for the numbers above, as tested. It imports `ocr._group_lines` from Seivings. It is a starting point, not production code: thresholds come from one tuning set, and some names and comments need cleanup.

```python
"""Prototype: restore the Spanish opening "¡" that RapidOCR cannot emit.

The bundled recognizer has no "¡" in its dictionary, so the glyph is left
unread just left of the word that starts the exclamation. We only look where
the text says one belongs (a "!" closes a clause that has no "¡"), and only
accept ink shaped like "¡": one narrow column, a dot above a stem, and a stem
that drops below the baseline (an "i" sits on it).
"""
import cv2
import numpy as np

from seivings import ocr


def _needs_opening(words, j):
    """True when word j starts an exclamation the OCR text never opened."""
    if words[j].text[:1] in "¡!":
        return False
    for w in words[j:]:
        if "¡" in w.text:
            return False
        if "!" in w.text:
            return True
        if w.text[-1:] in ".?:;":  # the clause ended without "!"
            return False
    return False


def _runs(mask):
    """Runs of columns that hold ink, as (start, end) inclusive."""
    cols = np.where(mask.any(axis=0))[0]
    if not len(cols):
        return []
    runs, s, p = [], cols[0], cols[0]
    for c in cols[1:]:
        if c != p + 1:
            runs.append((s, p))
            s = c
        p = c
    runs.append((s, p))
    return runs


def _is_inverted_mark(gray, w, prev_right):
    h = w.height
    x0 = max(0, w.left - int(1.0 * h))
    if prev_right is not None:
        x0 = max(x0, prev_right - int(0.1 * h))
    x1 = min(gray.shape[1], w.left + int(1.2 * h))
    y0 = max(0, w.top - int(0.15 * h))
    y1 = min(gray.shape[0], w.top + int(1.3 * h))
    region = gray[y0:y1, x0:x1]
    if region.size == 0 or x1 - x0 < 4:
        return False
    t, _ = cv2.threshold(region, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    ink = region < t
    if ink.mean() > 0.5:  # light text on a dark background
        ink = ~ink
    base = int(w.top + 0.8 * h) - y0
    rel = w.left - x0
    for slant in (0.0, 0.21):  # upright, then about 12 degrees of italic
        view = ink
        if slant:
            pad = int(slant * ink.shape[0]) + 1
            m = np.float32([[1, slant, pad - slant * base], [0, 1, 0]])
            view = cv2.warpAffine(ink.astype(np.uint8), m, (ink.shape[1] + 2 * pad, ink.shape[0]),
                                  flags=cv2.INTER_NEAREST) > 0
            if _shape_ok(view, rel + pad, h):
                return True
        elif _shape_ok(view, rel, h):
            return True
    return False


def _shape_ok(ink, rel, h):
    runs = _runs(ink)
    if len(runs) < 2:
        return False
    # The word's first glyph is the run that starts nearest the box edge
    # (RapidOCR word boxes are a few pixels loose either way).
    k = min(range(len(runs)), key=lambda i: abs(runs[i][0] - rel))
    if k == 0:
        return False
    a, b = runs[k - 1]
    if rel - b > 0.7 * h:  # too far from the word
        return False
    # Baseline and letter height from the glyphs to the right.
    bottoms, tops = [], []
    for s, e in runs[k:]:
        rows = np.where(ink[:, s:e + 1].any(axis=1))[0]
        tops.append(rows[0])
        bottoms.append(rows[-1])
    baseline = float(np.median(bottoms))
    letter_h = baseline - min(tops)
    if letter_h < 5:
        return False
    if b - a + 1 > 0.3 * letter_h:  # one narrow column
        return False
    col = ink[:, a:b + 1].astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(col, connectivity=8)
    comps = sorted((s for s in stats[1:] if s[cv2.CC_STAT_AREA] >= 2), key=lambda s: s[1])
    if len(comps) != 2:
        return False
    dot, stem = comps
    if dot[1] + dot[3] > stem[1]:  # the dot is fully above the stem
        return False
    if dot[3] > 0.35 * letter_h or stem[3] < 0.4 * letter_h:
        return False
    stem_bottom = stem[1] + stem[3] - 1
    return stem_bottom - baseline >= max(1.0, 0.08 * letter_h)  # drops below the baseline


def restore(img, result):
    """Prefix "¡" to words where the pixels show one. Returns the count."""
    gray = np.array(img.convert("L"))
    fixed = 0
    for words in ocr._group_lines(result.words):
        words = sorted(words, key=lambda w: w.left)
        for j, w in enumerate(words):
            if not _needs_opening(words, j):
                continue
            prev_right = words[j - 1].right if j else None
            if _is_inverted_mark(gray, w, prev_right):
                w.text = "¡" + w.text
                fixed += 1
    return fixed
```
