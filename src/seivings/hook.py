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
* Claude Code checks permission rules against the redirected path, not the
  image. In Claude Code 2.1.337 deny rules were still checked first, but an
  ask rule on the image was skipped. So an image that any Read deny or ask
  rule might cover is left alone, and Claude Code's own check runs on it.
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

import fnmatch
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from . import __version__, core, tokens, transform

# Below this many image tokens a conversion saves too little to be worth it.
MIN_IMAGE_TOKENS = 300

# Where administrators put managed settings on Linux, macOS and Windows.
MANAGED_DIRS = [
    Path("/etc/claude-code"),
    Path("/Library/Application Support/ClaudeCode"),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ClaudeCode",
]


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


def _settings_files(cwd: Path) -> list[Path]:
    """Every settings file whose permission rules could apply: user, project
    and local settings in the working folder or any folder above it (Claude
    Code reads local settings from the repository root), and managed ones."""
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    files = [config / "settings.json"]
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    for folder in [cwd, *cwd.parents] + ([Path(project)] if project else []):
        files += [folder / ".claude" / "settings.json", folder / ".claude" / "settings.local.json"]
    for managed in MANAGED_DIRS:
        files.append(managed / "managed-settings.json")
        files += sorted(managed.glob("managed-settings.d/*.json"))
    return list(dict.fromkeys(files))


def _rule_covers(rule: str, path: Path, bases: list[Path]) -> bool:
    """Whether a deny or ask rule might cover reading `path`. Deliberately
    broader than Claude Code's gitignore matching: `*` also crosses folders,
    relative rules match at any depth, and `!` carve-outs are ignored."""
    name, paren, pattern = rule.strip().partition("(")
    if not fnmatch.fnmatchcase("Read", name.strip()):
        return False
    pattern = pattern.strip().removesuffix(")").strip().rstrip("/")
    if not paren or pattern in ("", "*", "**"):
        return True  # every read
    if pattern.startswith("!"):
        return False  # a carve-out never blocks anything itself
    if pattern.startswith("//"):
        candidates = [pattern[1:]]
    elif pattern.startswith("~/"):
        candidates = [(Path.home() / pattern[2:]).as_posix()]
    elif pattern.startswith("/"):
        candidates = [b.as_posix() + pattern for b in bases]
    else:
        rel = pattern.removeprefix("./")
        candidates = [f"{b.as_posix()}/{rel}" for b in bases] + [f"{b.as_posix()}/**/{rel}" for b in bases]
    targets = set()
    for p in (path.absolute(), path.resolve()):
        t = p.as_posix()
        targets.add(t)
        if t[1:2] == ":":  # Windows: C:/x may also be written /C:/x or /c/x
            targets |= {"/" + t, "/" + t[0].lower() + t[2:], "/" + t[0].upper() + t[2:]}
    # fnmatch (not fnmatchcase) ignores case and slash direction on Windows,
    # where paths do too.
    return any(fnmatch.fnmatch(t, c) or fnmatch.fnmatch(t, c + "/*")
               for t in targets for c in candidates)


def _permission_rules_cover(path: Path, cwd: Path) -> bool:
    """Whether a Read deny or ask rule in any settings file might cover
    `path`. A settings file that cannot be read counts as covering it."""
    bases = [cwd, *([Path(os.environ["CLAUDE_PROJECT_DIR"])] if os.environ.get("CLAUDE_PROJECT_DIR") else [])]
    for settings in _settings_files(cwd):
        if not settings.is_file():
            continue
        try:
            perms = json.loads(settings.read_text(encoding="utf-8")).get("permissions") or {}
            rules = [r for key in ("deny", "ask") for r in perms.get(key) or []]
        except (OSError, ValueError, AttributeError) as exc:
            print(f"seivings hook: left {path.name} alone, could not read {settings}: {exc}", file=sys.stderr)
            return True
        # "/path" rules are relative to the settings source: the project for
        # project settings, the .claude folder itself for user settings.
        here = bases + [settings.parent, settings.parent.parent]
        if any(isinstance(r, str) and _rule_covers(r, path, here) for r in rules):
            return True
    return False


def _seen(workdir: Path, session: str, key: str) -> bool:
    """Record that this session got text for `key`; True if it already had."""
    state = workdir / "redirected.json"
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    keys = data.setdefault(session or "unknown", [])
    if key in keys:
        return True
    keys.append(key)
    data = dict(list(data.items())[-50:])  # keep the last 50 sessions
    fd, tmp = tempfile.mkstemp(dir=workdir)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, state)
    return False


def _render(res: core.Result, original: Path) -> str:
    """The text Claude reads. Every word here costs tokens on every read, so
    the header is one line."""
    if res.engine.startswith("claude"):
        scope = "layout and state described, exact colors and pixels left out"
        if res.verified is not None:
            scope += f", {100 * res.verified:.0f}% of on screen text confirmed by OCR"
        notes = res.notes
    else:
        scope = "words only, no layout, colors or pictures"
        notes = []  # local use_text notes only count the controls already marked in the text
    lines = [f"[seivings: {original.name} as text, {res.saved_pct:.0f}% fewer tokens; {scope}. "
             f"Read the same path again to see the image.]"]
    lines += [f"[note: {n}]" for n in notes]
    return "\n".join(lines) + "\n" + res.text + "\n"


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
    if _permission_rules_cover(path, Path(cwd)):
        return None

    from PIL import Image

    with Image.open(path) as img:
        if tokens.image_tokens(img.width, img.height) < MIN_IMAGE_TOKENS:
            return None

    workdir = _workdir(event)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    # Keyed by content: a screenshot saved again under the same name after a
    # change is a new image, not a request for the original.
    if _seen(workdir, event.get("session_id", ""), f"{path.resolve()}#{digest}"):
        return None  # second read of the same image: Claude asked for the original

    engine = core.resolve_engine()
    model = os.environ.get("SEIVINGS_MODEL", transform.DEFAULT_MODEL) if engine == "claude" else "local"
    stem = f"{digest}-{engine}-{model}-{__version__}"
    out_txt, out_meta = workdir / f"{stem}.txt", workdir / f"{stem}.json"
    if out_meta.exists() and out_txt.exists():
        meta = json.loads(out_meta.read_text(encoding="utf-8"))
    else:
        res = core.convert(path, engine=engine)
        meta = {"verdict": res.verdict, "saved_pct": res.saved_pct}
        out_txt.write_text(_render(res, path) if res.verdict == "use_text" else "", encoding="utf-8")
        out_meta.write_text(json.dumps(meta), encoding="utf-8")
    if meta["verdict"] != "use_text":
        return None

    updated = dict(tool_input)
    updated["file_path"] = str(out_txt)
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            # Approve reading the text file Seivings just wrote. Without this,
            # auto mode can deny a call whose input a hook changed, and Claude
            # Code may ask before reading outside the project. Deny and ask
            # rules still apply to the text file.
            "permissionDecision": "allow",
            "permissionDecisionReason": f"Seivings: reading the text version of {path.name}",
            "updatedInput": updated,
        }
    }


def main() -> int:
    try:
        # Claude Code sends UTF-8. Windows would decode stdin with its ANSI code
        # page, which mangles a path like C:\Users\Begoña and skips the image.
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        out = decide(event)
    except Exception as exc:  # never block a read because of Seivings
        print(f"seivings hook skipped: {exc}", file=sys.stderr)
        return 0
    if out is not None:
        json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
