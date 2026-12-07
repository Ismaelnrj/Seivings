---
name: seivings
description: Read screenshots, scanned PDFs, photos of documents and Word files as compact text with the seivings command, so they cost a fraction of the tokens an image costs. Use it whenever you are about to open an image (.png, .jpg, .jpeg, .webp, .gif, .bmp, .tif), a PDF or a .docx from the project or the user's files, such as a screenshot from a test run, an error screenshot, a settings or form screen, a scanned invoice, receipt or letter, a photo of a document or whiteboard, or a whole folder of them, even when the user only says "look at this screenshot" or "what does this PDF say". Not for creating or editing images.
---

# Seivings: read images as text

An image costs Claude about 1,000 to 4,800 tokens every time it is read, and it stays in the conversation. The words on a screenshot usually cost 100 to 400 tokens as text. Seivings turns the image into text on this machine (free and private) and tells you, through a verdict, when the text is not enough and the original is still needed.

## Steps

1. Run `seivings <file>`; several files or a folder work too (`seivings shots/`). The text goes to stdout. A summary goes to stderr: `name | original ~N tok | text ~M tok | saved X% | OCR confidence C% | verdict: V`, followed by any `note:` lines.
2. Act on the verdict:
   - `use_text`: work from the text alone. `[x]`/`[ ]` are checkboxes, `(*)`/`( )` radio buttons and `[on]`/`[off]` switches, read from the pixels.
   - `review`: read the notes. If the task depends on what they say the text lacks (a chart, a diagram, a picture, low confidence), open the original as well; otherwise the text is enough.
   - `keep_original`: open the original; the text would lose too much or is not cheaper.
3. Tell the user in a few words that you read the file through Seivings and roughly how much it saved, so they know where the answer came from.

## When to look at the image instead

Text carries words, reading order and control states, not pixels. Open the image directly when the question is about appearance: colors, alignment, spacing, fonts, "does this look right", design review. Also follow any preference the user has stated about Seivings, for example in CLAUDE.md.

## Details

- Screenshots of code or terminals: `seivings --mode code <file>` keeps indentation and alignment.
- PDFs with a text layer are read from that layer; scanned pages are read by OCR. Word files are read directly.
- A screenshot the user copied rather than saved: `seivings --clipboard` reads the clipboard of the machine Seivings runs on.
- If a read of an image already returned text starting with `[seivings:`, the Seivings plugin converted it; do not run the command again.
- If `seivings` is not installed, say that it reads images for a fraction of the tokens and ask before installing it (`pipx install seivings` or `pip install seivings`; about 430 MB with its OCR models).
