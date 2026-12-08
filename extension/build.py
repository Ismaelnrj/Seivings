"""Assemble the Chrome extension into extension/dist (load it unpacked from
there) and extension/seivings-extension.zip.

    python extension/build.py

Shares the OCR files with the web page: web/ocr.js, web/text.js, and the
models and runtime that web/build.py collects.
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = HERE / "dist"
FILES = ["manifest.json", "background.js", "content.js", "offscreen.html", "offscreen.js", "popup.html", "popup.js"]


def icons(dest: Path) -> None:
    """A simple mark: a white S on the Seivings blue."""
    from PIL import Image, ImageDraw, ImageFont

    (dest / "icons").mkdir(parents=True, exist_ok=True)
    for size in (16, 48, 128):
        big = 512
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, big - 1, big - 1), radius=110, fill=(47, 91, 234, 255))
        font = None
        for name in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"):
            try:
                font = ImageFont.truetype(name, 360)
                break
            except OSError:
                continue
        font = font or ImageFont.load_default(360)
        d.text((big / 2, big / 2 + 10), "S", font=font, fill="white", anchor="mm")
        img.resize((size, size), Image.LANCZOS).save(dest / "icons" / f"{size}.png")


def main() -> int:
    sys.path.insert(0, str(ROOT / "web"))
    import build as web

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    for name in FILES:
        shutil.copy(HERE / name, DIST / name)
    for name in ("ocr.js", "text.js"):
        shutil.copy(ROOT / "web" / name, DIST / name)
    (DIST / "NOTICE.txt").write_text(web.NOTICE.replace("Seivings web page", "Seivings for Chrome")
                                     .replace("- coi-serviceworker (https://github.com/gzuidhof/coi-serviceworker), MIT License.\n", ""),
                                     encoding="utf-8")
    web.add_models(DIST)
    web.add_runtime(DIST)
    icons(DIST)
    out = HERE / "seivings-extension.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(DIST.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(DIST))
    size = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(f"built {DIST} ({size / 1e6:.1f} MB) and {out.name} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
