"""The Claude Code hook: redirect image reads to Seivings text only when safe."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from seivings import hook, ocr

FIXTURES = Path(__file__).parent / "fixtures"

pytestmark = pytest.mark.skipif(not ocr.available(), reason="no local OCR engine")


def event(project: Path, file: Path, session: str = "s1") -> dict:
    return {
        "session_id": session,
        "cwd": str(project),
        "scratchpad_dir": str(project / ".scratch"),
        "hook_event_name": "PreToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": str(file)},
        "tool_use_id": "toolu_test",
    }


@pytest.fixture
def project(tmp_path):
    for name in ("chat.png", "dashboard.png"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    return tmp_path


def test_text_heavy_screenshot_is_redirected_to_text(project):
    out = hook.decide(event(project, project / "chat.png"))
    spec = out["hookSpecificOutput"]
    assert spec["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in spec  # normal permission flow still applies
    target = Path(spec["updatedInput"]["file_path"])
    assert target.suffix == ".txt" and target.parent == project / ".scratch" / "seivings"
    text = target.read_text()
    assert text.startswith("[seivings] chat.png was converted to text")
    assert f"Read {project / 'chat.png'} again" in text
    assert "My deploy fails" in text
    assert "Read" in spec["additionalContext"]


def test_second_read_gets_the_original(project):
    assert hook.decide(event(project, project / "chat.png")) is not None
    assert hook.decide(event(project, project / "chat.png")) is None
    # Another session starts fresh, and reuses the cached conversion.
    assert hook.decide(event(project, project / "chat.png", session="s2")) is not None


def test_review_verdict_passes_through(project):
    # The dashboard's chart cannot be carried by local OCR text.
    assert hook.decide(event(project, project / "dashboard.png")) is None


def test_files_outside_the_project_pass_through(project, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    shutil.copy(FIXTURES / "chat.png", elsewhere / "chat.png")
    assert hook.decide(event(project, elsewhere / "chat.png")) is None


def test_non_images_tiny_images_and_opt_out_pass_through(project, monkeypatch):
    (project / "notes.md").write_text("hello")
    assert hook.decide(event(project, project / "notes.md")) is None
    Image.new("RGB", (120, 80), "white").save(project / "icon.png")
    assert hook.decide(event(project, project / "icon.png")) is None
    other = dict(event(project, project / "chat.png"), tool_name="Write")
    assert hook.decide(other) is None
    monkeypatch.setenv("SEIVINGS_HOOK", "off")
    assert hook.decide(event(project, project / "chat.png")) is None


def test_command_line_hook_never_blocks(project):
    cmd = [sys.executable, "-m", "seivings.hook"]
    bad = subprocess.run(cmd, input="not json", capture_output=True, text=True)
    assert bad.returncode == 0 and bad.stdout == ""
    good = subprocess.run(cmd, input=json.dumps(event(project, project / "chat.png")),
                          capture_output=True, text=True)
    assert good.returncode == 0
    assert json.loads(good.stdout)["hookSpecificOutput"]["updatedInput"]["file_path"].endswith(".txt")
