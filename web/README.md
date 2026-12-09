# Seivings web page

Turn a screenshot into compact text in any browser, on a phone or a computer.
Everything runs on the device: the page reads the image with the same OCR
models as the Python package (RapidOCR's PP-OCRv6 small, run by
onnxruntime-web) and applies the same reading order and verdicts. The image is
never uploaded.

| File | Role |
|---|---|
| `index.html`, `app.js` | The page: choose, paste or drop a screenshot; copy the text |
| `ocr.js` | Detection and recognition, mirroring RapidOCR 3.10; chart detector |
| `text.js` | Reading order, token estimate and verdict, mirroring the Python package |
| `build.py` | Assembles `web/dist`: models from the installed rapidocr package, runtime from npm |
| `run.cjs`, `check.py` | Opens the built page in headless Chromium and compares it with the Python package |

```bash
pip install -e .            # from the repository root
python web/build.py         # writes web/dist (about 46 MB)
python web/check.py         # needs Node and Playwright; CI runs it on every push
```

Measured against the Python package (2026-12-07): on 71 test images the page
gives the same verdict on 70 (the other is a 16-bit image that the browser
decodes correctly as nearly black) and 97.6% identical text at the median.
On the four test screenshots, word recall and verdicts match exactly. With 4
threads it reads a screenshot in 1.3 to 2.5 s in desktop Chromium; phone
speed is not measured yet.

Switches and checkboxes are found but not read yet: when a screenshot shows any, the verdict is
`review`, so the image is kept. Found in 31 of the 31 test images that have them, with no false
alarm on 40 images without (including avatars, status dots and icons). The first version found
13 of 31; one sizing fix later, on the same images, 31, so new styles may score lower.

Not ported yet: reading switch and checkbox states, and code mode (indentation).
