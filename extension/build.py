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
    """The Seivings mark: a brass coin whose square hole is a sieve (3 x 3 square holes).
    Drawn on a 32 unit grid so the holes land on whole pixels at 16 px."""
    from PIL import Image, ImageDraw

    (dest / "icons").mkdir(parents=True, exist_ok=True)
    brass = (201, 154, 53, 255)
    # 128 px keeps 16 px of clear space on each side, as the Chrome Web Store asks.
    for size, pad in ((16, 0), (32, 0), (48, 0), (128, 16)):
        unit = 32  # supersampling: one grid unit of the 32 grid is `unit` pixels per output pixel scale
        art = size - 2 * pad
        big = art * unit
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((0, 0, big - 1, big - 1), fill=brass)
        k = big / 32
        for i in range(3):
            for j in range(3):
                x, y = (8 + 6 * i) * k, (8 + 6 * j) * k
                d.rectangle((x, y, x + 4 * k - 1, y + 4 * k - 1), fill=(0, 0, 0, 0))
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.paste(img.resize((art, art), Image.LANCZOS), (pad, pad))
        out.save(dest / "icons" / f"{size}.png")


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
    (DIST / "fonts").mkdir()
    for name in web.FONTS:
        shutil.copy(ROOT / "web" / "fonts" / name, DIST / "fonts" / name)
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
