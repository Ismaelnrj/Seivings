"""`seivings --copy`: the screenshot on the clipboard becomes its text."""

import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from seivings import cli, clipboard, ocr

FIXTURES = Path(__file__).parent / "fixtures"
needs_ocr = pytest.mark.skipif(not ocr.available(), reason="no local OCR engine")


@pytest.fixture
def fake_clipboard(monkeypatch):
    """A clipboard holding one image; records what Seivings copies."""
    state = {"image": None, "copied": []}
    monkeypatch.setattr(cli, "_clipboard_image", lambda: (state["image"], []))
    monkeypatch.setattr(clipboard, "copy_text", lambda text: state["copied"].append(text))
    return state


@needs_ocr
def test_one_command_swaps_the_screenshot_for_its_text(fake_clipboard, capsys):
    fake_clipboard["image"] = Image.open(FIXTURES / "settings.png")
    assert cli.main(["-c"]) == 0
    assert len(fake_clipboard["copied"]) == 1
    assert "Email alerts [on]" in fake_clipboard["copied"][0]
    out = capsys.readouterr()
    assert out.out == ""  # the text goes to the clipboard, not the screen
    assert "copied the text to the clipboard" in out.err and "saved" in out.err


@needs_ocr
def test_the_image_stays_when_the_text_would_lose_something(fake_clipboard, capsys):
    # The dashboard's charts cannot be carried by text (verdict review): the
    # clipboard must keep the image, so pasting never makes things worse.
    fake_clipboard["image"] = Image.open(FIXTURES / "dashboard.png")
    assert cli.main(["-c"]) == 0
    assert fake_clipboard["copied"] == []
    err = capsys.readouterr().err
    assert "the clipboard still holds the image" in err and "verdict review" in err


@needs_ocr
def test_copy_files_and_option_conflicts(fake_clipboard, capsys):
    assert cli.main(["--copy", str(FIXTURES / "chat.png"), str(FIXTURES / "settings.png")]) == 0
    copied = fake_clipboard["copied"][0]
    assert f"==> {FIXTURES / 'chat.png'} <==" in copied and "Email alerts" in copied
    with pytest.raises(SystemExit) as exc:
        cli.main(["--copy", "--json", str(FIXTURES / "chat.png")])
    assert exc.value.code == 2


@pytest.mark.skipif(sys.platform not in ("win32", "darwin"), reason="needs a desktop clipboard")
def test_real_clipboard_keeps_every_character():
    text = "¿Configuración? Señor Muñoz, 日本語\nsecond line"
    try:
        clipboard.copy_text(text)
    except clipboard.ClipboardError as exc:
        pytest.skip(f"no clipboard here: {exc}")
    if sys.platform == "darwin":
        got = subprocess.run(["pbpaste"], capture_output=True, env={"LC_CTYPE": "UTF-8"}).stdout.decode("utf-8")
    else:
        got = _windows_clipboard_text()
    assert got.replace("\r\n", "\n") == text


def _windows_clipboard_text() -> str:
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    assert user32.OpenClipboard(None)
    try:
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        ptr = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
