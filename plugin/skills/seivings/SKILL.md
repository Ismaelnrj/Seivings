---
name: seivings
description: Read screenshots, scanned PDFs, photos of documents and Word files as compact text with the seivings command, at a fraction of the tokens an image costs. Use it whenever you are about to open image files (.png, .jpg, .webp, .gif, .tif), PDFs or .docx files from the project, especially several at once, large or retina screenshots, scans, or captures from a test run, even if the user only says "look at these screenshots". Not for questions about how something looks, and not for creating or editing images.
---

# Seivings

Run `seivings <files or folder>` instead of opening the images. It prints the text of each file, then one summary line per file ending in a verdict:

- `use_text`: answer from the text. `[x]`/`[ ]`, `(*)`/`( )` and `[on]`/`[off]` are checkbox, radio and switch states read from the pixels.
- `review`: the notes say what the text lacks (a chart, a picture, low confidence). Open the original only if the task needs that part.
- `keep_original`: open the original.

Open the image directly, without Seivings, when the question is about a chart's shape, a picture, or appearance (colors, alignment, layout): text cannot carry those, so converting first would only add cost. Text also cannot show whether a page bears a handwritten signature, initials, a stamp or handwriting; when the answer depends on that (for example who signed), look at that page itself, only that page of a PDF. For code or terminal screenshots, add `--mode code` to keep indentation.

Say in a few words that you read the files through Seivings and roughly what it saved. If `seivings` is not installed, ask before installing it (`pipx install seivings`, about 430 MB).
