"""The Claude Code hook: redirect image reads to Seivings text only when safe."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from seivings import __version__, hook, ocr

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


@pytest.fixture(autouse=True)
def no_real_settings(tmp_path_factory, monkeypatch):
    # The hook reads Claude Code settings; keep the tests away from this machine's.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path_factory.mktemp("config")))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr(hook, "MANAGED_DIRS", [], raising=False)


@pytest.fixture
def project(tmp_path):
    for name in ("chat.png", "dashboard.png"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    return tmp_path


def test_text_heavy_screenshot_is_redirected_to_text(project):
    out = hook.decide(event(project, project / "chat.png"))
    spec = out["hookSpecificOutput"]
    assert spec["hookEventName"] == "PreToolUse"
    # Approves reading its own text file, so auto mode does not deny the
    # changed call; Claude Code still applies deny and ask rules to it.
    assert spec["permissionDecision"] == "allow"
    target = Path(spec["updatedInput"]["file_path"])
    assert target.suffix == ".txt" and target.parent == project / ".scratch" / "seivings"
    # Regression: Path.with_suffix cut "0.2.1" to "0.2", so caches from
    # different patch releases collided.
    assert target.name.endswith(f"-{__version__}.txt")
    text = target.read_text()
    header, body = text.split("\n", 1)
    assert header.startswith("[seivings: chat.png as text") and "Read the same path again" in header
    assert len(header) < 160  # every character is paid for on every read
    assert "My deploy fails" in body
    assert "additionalContext" not in spec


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


def test_resaved_screenshot_is_converted_again(project):
    shot = project / "chat.png"
    assert hook.decide(event(project, shot)) is not None
    # The same name, new content (a screenshot taken again after a change).
    shutil.copy(FIXTURES / "settings.png", shot)
    out = hook.decide(event(project, shot))
    assert out is not None
    assert "Email alerts" in Path(out["hookSpecificOutput"]["updatedInput"]["file_path"]).read_text()
    assert hook.decide(event(project, shot)) is None  # now a second read of this image


def settings(folder: Path, deny=(), ask=(), name="settings.json"):
    (folder / ".claude").mkdir(parents=True, exist_ok=True)
    (folder / ".claude" / name).write_text(json.dumps({"permissions": {"deny": list(deny), "ask": list(ask)}}))


def test_read_deny_and_ask_rules_are_respected(project, monkeypatch):
    # Claude Code checks rules against the redirected text file, so a redirect
    # would slip past a rule written for the image. Such images are left alone.
    (project / "secrets").mkdir()
    shutil.copy(FIXTURES / "chat.png", project / "secrets" / "chat.png")
    settings(project, deny=["Read(./secrets/**)", "Bash(rm *)"])
    assert hook.decide(event(project, project / "secrets" / "chat.png")) is None
    assert hook.decide(event(project, project / "chat.png")) is not None  # not covered

    for rules in ({"ask": ["Read"]}, {"deny": ["Read(*.png)"]}, {"ask": ["Read(chat.png)"]},
                  {"deny": ["Read(/chat.png)"]},
                  {"deny": [f"Read(//{project.as_posix().lstrip('/')}/**)"]}):
        settings(project, **rules, name="settings.local.json")
        assert hook.decide(event(project, project / "chat.png", session=str(rules))) is None, rules

    settings(project, name="settings.local.json")
    settings(project, deny=["Read(!chat.png)", "Read(*.env)", "Edit(**)"])  # none blocks reading chat.png
    assert hook.decide(event(project, project / "chat.png", session="clear")) is not None


def test_user_settings_and_unreadable_settings(project, monkeypatch, tmp_path_factory):
    config = tmp_path_factory.mktemp("cfg")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    (config / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Read(~/Documents/**)", "Read(//**/chat.png)"]}}))
    assert hook.decide(event(project, project / "chat.png")) is None
    (config / "settings.json").write_text("{ not json")
    assert hook.decide(event(project, project / "chat.png", session="s2")) is None  # fail closed
    (config / "settings.json").write_text("{}")
    assert hook.decide(event(project, project / "chat.png", session="s3")) is not None


def test_non_ascii_project_path_with_a_windows_code_page(tmp_path, monkeypatch):
    # Regression: the hook read stdin in the system encoding, so on Windows a
    # project under C:\Users\Begoña was mangled and the image skipped.
    project = tmp_path / "proyecto_año"
    project.mkdir()
    shutil.copy(FIXTURES / "chat.png", project / "captura.png")
    payload = json.dumps(event(project, project / "captura.png"), ensure_ascii=False).encode("utf-8")
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    out = subprocess.run([sys.executable, "-m", "seivings.hook"], input=payload, capture_output=True, env=env)
    assert out.returncode == 0
    assert json.loads(out.stdout)["hookSpecificOutput"]["updatedInput"]["file_path"].endswith(".txt")
