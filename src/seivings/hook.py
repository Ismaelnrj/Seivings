"""Claude Code hook: when Claude is about to read an image, hand it the
Seivings text instead, if that is safe and cheaper.

Installed as the console script `seivings-hook` and wired to the Read tool by
the plugin in plugin/. Claude Code sends the tool call as JSON on stdin; this
script either prints nothing (the read goes ahead untouched) or prints a
PreToolUse decision that points the read at a text file holding the
transform.

Rules, so the hook never makes things worse:
* Only images inside the session's project folder are touched, so the
  redirect never reaches a file Claude could not already read.
* Only a use_text verdict redirects; review and keep_original pass through.
* Reading the same image a second time in a session gets the original. The
  note in the text says so, which gives Claude an escape hatch whenever it
  needs the pixels.
* Any error lets the original read go ahead.
* Results are cached by file content, so a screenshot is converted (and,
  with the Claude engine, paid for) once.

Turn it off with SEIVINGS_HOOK=off.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from . import __version__, core, tokens, transform

# Below this many image tokens a conversion saves too little to be worth it.
MIN_IMAGE_TOKENS = 300


def _workdir(event: dict) -> Path:
    base = event.get("scratchpad_dir") or os.environ.get("XDG_CACHE_HOME") or \
        os.path.join(os.path.expanduser("~"), ".cache")
    path = Path(base) / "seivings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _seen(workdir: Path, session: str, path: Path) -> bool:
    """Record that this session got text for `path`; True if it already had."""
    state = workdir / "redirected.json"
    try:
        data = json.loads(state.read_text())
    except (OSError, ValueError):
        data = {}
    paths = data.setdefault(session or "unknown", [])
    key = str(path.resolve())
    if key in paths:
        return True
    paths.append(key)
    data = dict(list(data.items())[-50:])  # keep the last 50 sessions
    fd, tmp = tempfile.mkstemp(dir=workdir)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, state)
    return False


def _render(res: core.Result, original: Path) -> str:
    head = (f"[seivings] {original.name} was converted to text to save tokens: original "
            f"~{res.original_tokens:,} tok, this text ~{res.text_tokens:,} tok "
            f"({res.saved_pct:.0f}% saved). Engine: {res.engine}.")
    if res.content_kind:
        head += f" Shown as: {res.content_kind}."
    if res.verified is not None:
        head += f" On screen text confirmed by OCR: {100 * res.verified:.0f}%."
    if res.engine.startswith("claude"):
        scope = "Layout and state are described; exact colors and pixels are not."
    else:
        scope = "Words only: layout, colors, icons and pictures are not included."
    lines = [head, f"[seivings] {scope} To see the original image, Read {original} again."]
    lines += [f"[seivings] note: {n}" for n in res.notes]
    return "\n".join(lines) + "\n\n" + res.text + "\n"


def decide(event: dict) -> dict | None:
    """The hook's output for one PreToolUse event, or None to pass through."""
    if os.environ.get("SEIVINGS_HOOK", "").lower() in ("off", "0", "false", "no"):
        return None
    if event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") != "Read":
        return None
    tool_input = event.get("tool_input") or {}
    raw = tool_input.get("file_path")
    if not raw:
        return None
    path = Path(raw)
    if path.suffix.lower() not in core.IMAGE_EXTS or not path.is_file():
        return None
    cwd = event.get("cwd")
    if not cwd or not _inside(path, Path(cwd)):
        return None

    from PIL import Image

    with Image.open(path) as img:
        if tokens.image_tokens(img.width, img.height) < MIN_IMAGE_TOKENS:
            return None

    workdir = _workdir(event)
    if _seen(workdir, event.get("session_id", ""), path):
        return None  # second read: Claude asked for the original

    engine = core.resolve_engine()
    model = os.environ.get("SEIVINGS_MODEL", transform.DEFAULT_MODEL) if engine == "claude" else "local"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    cache = workdir / f"{digest}-{engine}-{model}-{__version__}"
    out_txt, out_meta = cache.with_suffix(".txt"), cache.with_suffix(".json")
    if out_meta.exists() and out_txt.exists():
        meta = json.loads(out_meta.read_text())
    else:
        res = core.convert(path, engine=engine)
        meta = {"verdict": res.verdict, "saved_pct": res.saved_pct}
        out_txt.write_text(_render(res, path) if res.verdict == "use_text" else "", encoding="utf-8")
        out_meta.write_text(json.dumps(meta))
    if meta["verdict"] != "use_text":
        return None

    updated = dict(tool_input)
    updated["file_path"] = str(out_txt)
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "updatedInput": updated,
            "additionalContext": (
                f"Seivings replaced the image {path} with a text version "
                f"({meta['saved_pct']:.0f}% fewer tokens). Read {path} again if you need the original."
            ),
        }
    }


def main() -> int:
    try:
        event = json.load(sys.stdin)
        out = decide(event)
    except Exception as exc:  # never block a read because of Seivings
        print(f"seivings hook skipped: {exc}", file=sys.stderr)
        return 0
    if out is not None:
        json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
