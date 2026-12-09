"""Assemble the Seivings web page into web/dist, ready for static hosting.

    python web/build.py

Needs the seivings Python package installed (for RapidOCR's models and
onnxruntime, which reads their character list) and npm (for onnxruntime-web
and coi-serviceworker). Nothing large is kept in the repository: the models
come from the installed rapidocr package and the runtime from npm.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WEB = Path(__file__).resolve().parent
DIST = WEB / "dist"
ORT_WEB = "onnxruntime-web@1.31.1"
COI = "coi-serviceworker@0.1.7"
STATIC = ["index.html", "app.js", "ocr.js", "text.js", "teams.html", "site.css", "mark.svg", "privacy.html"]
FONTS = ["archivo.woff2", "OFL.txt"]
MODELS = {"det.onnx": "PP-OCRv6_det_small.onnx", "rec.onnx": "PP-OCRv6_rec_small.onnx"}

NOTICE = """Seivings web page
Copyright 2026 Ismael Naranjo Morales. Licensed under FSL-1.1-ALv2:
https://github.com/Ismaelnrj/Seivings/blob/main/LICENSE.md

It includes:
- PP-OCRv6 small detection and recognition models from PaddleOCR
  (https://github.com/PaddlePaddle/PaddleOCR), Apache License 2.0, as packaged by
  RapidOCR (https://github.com/RapidAI/RapidOCR), Apache License 2.0.
- ONNX Runtime Web (https://github.com/microsoft/onnxruntime), MIT License.
- coi-serviceworker (https://github.com/gzuidhof/coi-serviceworker), MIT License.
- The Archivo typeface (https://github.com/Omnibus-Type/Archivo), SIL Open Font
  License 1.1: fonts/OFL.txt.
"""


def add_models(dest: Path) -> None:
    """The OCR models and their character list, from the installed rapidocr."""
    import onnxruntime as ort
    import rapidocr

    (dest / "models").mkdir(parents=True, exist_ok=True)
    models = Path(rapidocr.__file__).parent / "models"
    for out, src in MODELS.items():
        shutil.copy(models / src, dest / "models" / out)
    session = ort.InferenceSession(str(models / MODELS["rec.onnx"]), providers=["CPUExecutionProvider"])
    chars = session.get_modelmeta().custom_metadata_map["character"].splitlines()
    (dest / "models" / "dict.json").write_text(json.dumps(chars, ensure_ascii=False), encoding="utf-8")


def add_runtime(dest: Path, coi: bool = False) -> None:
    """onnxruntime-web (WebAssembly only) and, for a web page, coi-serviceworker."""
    (dest / "ort").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["npm", "install", "--silent", "--no-audit", "--no-fund", "--prefix", tmp, ORT_WEB, COI],
                       check=True)
        nm = Path(tmp) / "node_modules"
        for name in ("ort.wasm.min.js", "ort-wasm-simd-threaded.wasm", "ort-wasm-simd-threaded.mjs"):
            shutil.copy(nm / "onnxruntime-web" / "dist" / name, dest / "ort" / name)
        if coi:
            shutil.copy(nm / "coi-serviceworker" / "coi-serviceworker.min.js", dest / "coi-serviceworker.js")


def main() -> int:
    from seivings import __version__

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    for name in STATIC:
        shutil.copy(WEB / name, DIST / name)
    (DIST / "fonts").mkdir()
    for name in FONTS:
        shutil.copy(WEB / "fonts" / name, DIST / "fonts" / name)
    # The version names the model cache, so a new release refreshes it.
    html = (DIST / "index.html").read_text(encoding="utf-8")
    html = html.replace('<script src="coi-serviceworker.js"></script>',
                        f'<script>window.SEIVINGS_VERSION = "{__version__}";</script>\n'
                        '<script src="coi-serviceworker.js"></script>', 1)
    (DIST / "index.html").write_text(html, encoding="utf-8")
    (DIST / "NOTICE.txt").write_text(NOTICE, encoding="utf-8")

    add_models(DIST)
    add_runtime(DIST, coi=True)

    size = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(f"built {DIST} ({size / 1e6:.1f} MB) for seivings {__version__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
