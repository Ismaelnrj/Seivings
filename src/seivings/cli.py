"""Command line interface.

Converted text goes to stdout so it can be piped, or with --copy onto the
clipboard. The savings summary goes to stderr so it never pollutes the text.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path

from . import __version__, clipboard, core, ocr, transform

EPILOG = """engines:
  claude  Claude transforms the image into compact text or code that keeps
          the whole picture (layout, state, chart data). Needs ANTHROPIC_API_KEY;
          the image is sent to Anthropic. Checked against local OCR.
  local   OCR on this machine: free and private, but only the words.
  auto    local for now (default): the claude engine is experimental and opt in.

examples:
  seivings screenshot.png                 print the text, savings on stderr
  seivings --engine claude shot.png       whole picture transform (needs ANTHROPIC_API_KEY)
  seivings -e claude --model claude-haiku-5-5 a.png   cheapest Claude transform
  seivings --mode code snippet.png        keep indentation (code, terminals, tables)
  seivings --sheet sheet.png a.png b.png  the text, plus one small numbered picture of all of them
  seivings report.pdf -o out/             write out/report.pdf.txt
  seivings docs/ --json                   every supported file in a folder, as JSON
  seivings -c                             replace the screenshot on the clipboard with its
                                          text, then paste it into claude.ai or any chat
"""


def _collect(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(f for f in p.rglob("*") if f.suffix.lower() in core.SUPPORTED))
        else:
            files.append(p)
    return files


def _clipboard_image():
    try:
        from PIL import ImageGrab
        data = ImageGrab.grabclipboard()
    except Exception as exc:  # platform specific failures (no xclip, no display)
        raise SystemExit(f"seivings: could not read the clipboard: {exc}")
    if data is None:
        raise SystemExit("seivings: the clipboard holds no image")
    if isinstance(data, list):  # some platforms return copied file paths
        return None, [str(p) for p in data]
    return data, []


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="seivings",
        description="Transform screenshots, scans, PDFs and Word documents into compact "
                    "text or code that keeps the whole picture, so LLMs spend fewer tokens.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("paths", nargs="*", help="files or folders to convert")
    ap.add_argument("-m", "--mode", choices=core.MODES, default="auto",
                    help="text: reading order, cheapest. code: keeps indentation and "
                         "spacing. auto (default): picks per file")
    ap.add_argument("-o", "--out", metavar="DIR",
                    help="write one .txt per input into DIR instead of stdout")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    ap.add_argument("--lang", default="eng",
                    help="text language(s), e.g. eng, spa, eng+spa (default: eng); languages "
                         "RapidOCR does not cover use Tesseract")
    ap.add_argument("--tier", choices=("high", "standard"), default="high",
                    help="Claude image tier for the estimate: high = Claude 4.7 and later "
                         "(default), standard = older models")
    ap.add_argument("--fence", metavar="LANG", nargs="?", const="",
                    help="wrap output in a Markdown code fence, optionally tagged LANG")
    ap.add_argument("-e", "--engine", choices=core.ENGINES, default=None,
                    help="claude, local, or auto (default; also SEIVINGS_ENGINE)")
    ap.add_argument("--model", default=None,
                    help=f"Claude model for the claude engine (default {transform.DEFAULT_MODEL}; "
                         "also SEIVINGS_MODEL)")
    ap.add_argument("--effort", choices=transform.EFFORTS, default=transform.DEFAULT_EFFORT,
                    help=f"Claude effort level (default {transform.DEFAULT_EFFORT})")
    ap.add_argument("--ocr", choices=ocr.ENGINES, default=None,
                    help="local OCR engine: rapidocr, tesseract, or auto (default)")
    ap.add_argument("--clipboard", action="store_true", help="read the image on the clipboard")
    ap.add_argument("-c", "--copy", action="store_true",
                    help="put the text on the clipboard instead of printing it; with no files, "
                         "convert the image on the clipboard. Text the verdict does not trust "
                         "(review, keep_original) is left out, so the image stays")
    ap.add_argument("--sheet", metavar="FILE",
                    help="also save one small, numbered contact sheet of the images (PNG): "
                         "send it with the text when where things are or how they look matters")
    ap.add_argument("-q", "--quiet", action="store_true", help="no savings summary on stderr")
    ap.add_argument("--version", action="version", version=f"seivings {__version__}")
    return ap


def _write_sheet(target: str, jobs: list[tuple[str, object]], quiet: bool) -> int:
    """Saves the contact sheet of the image jobs (PDFs and Word files are left out)."""
    from PIL import Image, ImageOps

    from . import sheet as contact
    from .tokens import image_tokens

    images = []
    for _label, item in jobs:
        if isinstance(item, Path):
            if item.suffix.lower() not in core.IMAGE_EXTS:
                continue
            with Image.open(item) as im:
                images.append(ImageOps.exif_transpose(im).convert("RGB"))
        else:
            images.append(item)
    if not images:
        print("seivings: --sheet needs at least one image", file=sys.stderr)
        return 2
    picture = contact.make_sheet(images)
    picture.save(target, "PNG", optimize=True)
    if not quiet:
        full = sum(image_tokens(im.width, im.height) for im in images)
        print(f"sheet | {len(images)} image{'s' if len(images) > 1 else ''} | "
              f"~{contact.sheet_tokens(picture):,} tok (full images ~{full:,} tok) | saved to {target}",
              file=sys.stderr)
    return 0


def _fence(text: str, lang: str | None) -> str:
    if lang is None:
        return text
    return f"```{lang}\n{text}\n```"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        # Always UTF-8: on Windows, output piped to another program (such as
        # Claude Code running /seivings:paste) would otherwise use the ANSI
        # code page and garble "¿Configuración?". Never crash on a character.
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        return _run(argv)
    except BrokenPipeError:  # output piped into head, less, etc.
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0


def _run(argv: list[str] | None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.copy and (args.out or args.json):
        parser.error("--copy cannot be combined with --out or --json")
    jobs: list[tuple[str, object]] = []  # (label, path or PIL image)

    if args.clipboard or (args.copy and not args.paths):
        img, copied_paths = _clipboard_image()
        if img is not None:
            jobs.append(("clipboard", img))
        args.paths = list(args.paths) + copied_paths
    jobs.extend((str(p), p) for p in _collect(args.paths))
    if not jobs:
        build_parser().print_usage(sys.stderr)
        print("seivings: give at least one file, folder, --clipboard or --copy", file=sys.stderr)
        return 2

    if args.out:
        Path(args.out).mkdir(parents=True, exist_ok=True)

    results: list[core.Result] = []
    left_out: list[tuple[str, str]] = []  # (label, verdict) not copied
    sink = io.StringIO() if args.copy else sys.stdout
    failed = 0
    multi = len(jobs) > 1
    # With --sheet, each text header carries its tile number on the sheet.
    tile = {}
    if args.sheet:
        for label, item in jobs:
            if not isinstance(item, Path) or item.suffix.lower() in core.IMAGE_EXTS:
                tile[label] = len(tile) + 1
    for label, item in jobs:
        try:
            opts = dict(mode=args.mode, lang=args.lang, tier=args.tier, engine=args.engine,
                        model=args.model, effort=args.effort, ocr_engine=args.ocr)
            if isinstance(item, Path):
                res = core.convert(item, **opts)
            else:
                res = core.convert_image(item, source=label, **opts)
        except ocr.OCRUnavailable as exc:
            print(f"seivings: {exc}", file=sys.stderr)
            return 3
        except Exception as exc:
            print(f"seivings: {label}: {exc}", file=sys.stderr)
            failed += 1
            continue
        results.append(res)
        if args.json:
            continue
        body = _fence(res.text, args.fence)
        if args.out:
            # Keep the original extension (shot.png.txt) so shot.png and
            # shot.pdf in one folder do not overwrite each other.
            target = Path(args.out) / f"{Path(label).name}.txt"
            target.write_text(body + "\n", encoding="utf-8")
        elif args.copy and res.verdict != "use_text":
            # Pasting the image is better here; never swap it for weaker text.
            left_out.append((label, res.verdict))
        else:
            if multi:
                print(f"==> {tile[label]}. {label} <==" if label in tile else f"==> {label} <==", file=sink)
            print(body, file=sink)
            if multi:
                print(file=sink)
        if not args.quiet:
            print(res.summary(), file=sys.stderr)

    if args.json:
        payload = [r.to_dict() for r in results]
        print(json.dumps(payload if multi else (payload[0] if payload else None),
                         ensure_ascii=False, indent=2))

    if args.copy:
        copied = sink.getvalue().rstrip("\n")
        if copied:
            try:
                clipboard.copy_text(copied)
            except clipboard.ClipboardError as exc:
                print(f"seivings: could not copy to the clipboard: {exc}", file=sys.stderr)
                return 3
            if not args.quiet:
                print("copied the text to the clipboard: paste it with Ctrl+V (Cmd+V on a Mac)",
                      file=sys.stderr)
        for label, verdict in left_out:
            where = ("the clipboard still holds the image, paste it as it is" if label == "clipboard"
                     else "send the image itself")
            print(f"seivings: {label}: not copied (verdict {verdict}, see the note above); {where}",
                  file=sys.stderr)

    if args.sheet:
        code = _write_sheet(args.sheet, jobs, quiet=args.quiet)
        if code:
            return code

    if not args.quiet and len(results) > 1:
        # Only files worth converting count: for the rest you would send the original.
        worth = [r for r in results
                 if r.original_tokens is not None and r.verdict != "keep_original"]
        orig = sum(r.original_tokens for r in worth)
        text = sum(r.text_tokens for r in worth)
        if orig:
            spent = sum(r.transform_cost_usd or 0 for r in results)
            cost = f" | transform cost ${spent:.4f}" if spent else ""
            print(f"total ({len(worth)} of {len(results)} files worth converting) | "
                  f"original ~{orig:,} tok | text ~{text:,} tok | "
                  f"saved {100 * (orig - text) / orig:.0f}%{cost}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
