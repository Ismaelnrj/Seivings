"""Put text on the system clipboard, with no extra dependencies.

Used by `seivings --copy`: the screenshot on the clipboard is replaced by its
text, ready to paste into claude.ai or any other chat. Text is handed over as
Unicode, never through a console code page, so accents and other scripts
arrive intact on every system.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time


class ClipboardError(RuntimeError):
    pass


def copy_text(text: str) -> None:
    """Replace the clipboard's contents with `text`."""
    if sys.platform == "win32":
        _copy_windows(text)
    elif sys.platform == "darwin":
        _run(["pbcopy"], text, {"LC_CTYPE": "UTF-8"})  # pbcopy reads bytes in the locale's encoding
    else:
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            if shutil.which(cmd[0]) and (cmd[0] != "wl-copy" or os.environ.get("WAYLAND_DISPLAY")):
                _run(cmd, text)
                return
        raise ClipboardError("install wl-clipboard (Wayland) or xclip (X11) to use the clipboard")


def _run(cmd: list[str], text: str, env: dict | None = None) -> None:
    try:
        subprocess.run(cmd, input=text.encode("utf-8"), check=True, timeout=10,
                       env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardError(f"{cmd[0]} failed: {exc}") from exc


def _copy_windows(text: str) -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    # Windows apps expect CRLF line ends; CF_UNICODETEXT is UTF-16 with a final NUL.
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    for _ in range(20):  # another program may hold the clipboard for a moment
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise ClipboardError("the clipboard is busy; try again")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        if not handle:
            raise ClipboardError("not enough memory for the text")
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            raise ClipboardError("could not lock the clipboard memory")
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT; Windows now owns the memory
            kernel32.GlobalFree(handle)
            raise ClipboardError("Windows refused the text")
    finally:
        user32.CloseClipboard()
