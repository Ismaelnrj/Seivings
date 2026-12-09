"""Check the web page against the Python package on the test screenshots.

    python web/check.py

Builds web/dist, converts tests/fixtures/*.png in headless Chromium through
the page (web/run.cjs, needs Node and Playwright), and fails if:
* word recall against the exact page text falls below the Python test floors,
* the text differs much from what the Python package produces (reading order),
* its verdict differs from Python's (review where Python read switches or checkboxes),
* the page did not get threads (cross origin isolation) or logged an error.
"""

from __future__ import annotations

import collections
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
# Same floors as tests/test_convert.py for RapidOCR.
RECALL_FLOOR = {"chat": 0.9, "dashboard": 0.95, "settings": 0.95, "form": 0.95}
# Python marks checkbox and switch states, which the page does not do yet, so
# its text can differ by those markers; everything else should match.
MIN_SIMILARITY = 0.9


def words(t: str) -> list[str]:
    return [w.lower().strip(".,:'") for w in re.findall(r"[A-Za-z0-9$%@/.:'+\-]+", t)]


def recall(truth: str, got: str) -> float:
    tw, gw = collections.Counter(words(truth)), collections.Counter(words(got))
    return sum(min(c, gw[w]) for w, c in tw.items()) / max(1, sum(tw.values()))


def strip_markers(text: str) -> str:
    return re.sub(r"\s*(\[(x| |on|off)\]|\((\*| )\))", "", text)


def main() -> int:
    sys.path.insert(0, str(ROOT / "web"))
    import build

    from seivings import convert

    build.main()
    names = sorted(RECALL_FLOOR)
    images = [f"{n}.png" for n in names]
    proc = subprocess.run(["node", str(ROOT / "web" / "run.cjs"), str(ROOT / "web" / "dist"), str(FIXTURES), *images],
                          capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        print(proc.stderr)
        return 1
    out = json.loads(proc.stdout)
    failures = []
    print(f"isolated {out['isolated']}, threads {out['threads']}, ready in {out['loadMs'] / 1000:.1f} s")
    if not out["isolated"] or out["threads"] < 2:
        failures.append("the page did not get threads (cross origin isolation)")
    if out["errors"]:
        failures.append(f"page errors: {out['errors']}")
    for name in names:
        web = out["results"][f"{name}.png"]
        py = convert(FIXTURES / f"{name}.png")
        r = recall((FIXTURES / f"{name}.txt").read_text(), web["text"])
        sim = difflib.SequenceMatcher(None, strip_markers(py.text), web["text"], autojunk=False).ratio()
        print(f"{name:10s} recall {r:6.1%}  same as Python {sim:6.1%}  verdict {web['verdict']:13s} "
              f"(Python {py.verdict})  saved {web['savedPct']:4.0f}%  {web['ms'] / 1000:.1f} s")
        if r < RECALL_FLOOR[name]:
            failures.append(f"{name}: recall {r:.1%} below {RECALL_FLOOR[name]:.0%}")
        if sim < MIN_SIMILARITY:
            failures.append(f"{name}: text only {sim:.1%} like Python's")
        # The page cannot read switch and checkbox states yet, so where Python
        # marked some it must keep the image (review) rather than pass the text.
        expected = "review" if strip_markers(py.text) != py.text and py.verdict == "use_text" else py.verdict
        if web["verdict"] != expected:
            failures.append(f"{name}: verdict {web['verdict']}, expected {expected} (Python: {py.verdict})")
    ui = out["ui"]
    if not ui["text"] or "fewer tokens" not in ui["saved"]:
        failures.append(f"the page did not show a result: {ui}")
    for f in failures:
        print("FAIL:", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
