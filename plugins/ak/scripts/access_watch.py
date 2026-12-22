#!/usr/bin/env python3
"""Run a capture script that drives Access, and end it when a dialog holds it.

Code of the application can raise a message box, a file picker or the VBA editor's run-time
error dialog. Each waits for a person, so the script driving Access waits with it: before
this, until the whole timeout had passed, and then once more for the retry. This watches the
Access process the script names in its pid file. A dialog that stays on screen unchanged ends
that Access process, and only that one, and the caller gets the dialog's own words. No button
is ever pressed: what "OK" does in an unknown application is not known.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HOLD_SECONDS = 10.0
POLL_SECONDS = 0.5
# A progress window ("Now outputting ...") is a dialog too; its only button cancels.
CANCEL_LABELS = {"cancel", "\u30ad\u30e3\u30f3\u30bb\u30eb"}
VBA_TITLE = "microsoft visual basic"


def waits_for_a_person(dialog: dict[str, Any]) -> bool:
    """Whether a dialog offers an answer other than cancelling the work it reports."""
    labels = [str(b).replace("&", "").strip().casefold() for b in dialog.get("buttons") or []]
    return any(label and label not in CANCEL_LABELS for label in labels)


def describe(dialog: dict[str, Any]) -> str:
    """The dialog in one line: its title and what it says."""
    text = " ".join(" ".join(dialog.get("text") or []).split())
    return f"{dialog.get('title') or 'dialog'}: {text}" if text else str(dialog.get("title") or "dialog")


def is_vba_error(reason: str) -> bool:
    """Whether what held the run is the VBA editor's dialog (a compile or run-time error)."""
    return VBA_TITLE in reason.casefold()


def is_compile_error(reason: str) -> bool:
    """A VBA dialog that is not a run-time error: the code never ran."""
    return is_vba_error(reason) and "run-time error" not in reason.casefold() and "\u5b9f\u884c\u6642\u30a8\u30e9\u30fc" not in reason


class Hold:
    """Decides, from successive looks at the open dialogs, when one is holding the run."""

    def __init__(self, seconds: float = HOLD_SECONDS) -> None:
        self.seconds = seconds
        self.shown = ""
        self.since = 0.0

    def look(self, dialogs: list[dict[str, Any]], now: float) -> str:
        """What holds the run, once the same dialogs have stood for the whole time; else ''."""
        shown = " | ".join(describe(d) for d in dialogs if waits_for_a_person(d))
        if shown != self.shown:
            self.shown, self.since = shown, now
        return shown if shown and now - self.since >= self.seconds else ""


def open_dialogs(pid: int) -> list[dict[str, Any]]:
    """The visible dialog windows of one process; [] where there is no Windows desktop."""
    if sys.platform != "win32" or pid <= 0:
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user32.EnumChildWindows.argtypes = [wintypes.HWND, callback, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = user32.IsWindowEnabled.argtypes = [wintypes.HWND]
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPWSTR, wintypes.UINT, wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t)]

    def class_of(handle: int) -> str:
        buffer = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(handle, buffer, 128)
        return buffer.value

    def text_of(handle: int) -> str:
        # WM_GETTEXT with a time limit: a window of a busy process must not hold the watcher.
        buffer, answer = ctypes.create_unicode_buffer(512), ctypes.c_size_t()
        user32.SendMessageTimeoutW(handle, 0x000D, 512, buffer, 0x0002, 200, ctypes.byref(answer))
        return buffer.value

    tops: list[int] = []

    def top(handle: int, _data: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(handle) and class_of(handle) == "#32770":
            tops.append(handle)
        return True

    user32.EnumWindows(callback(top), 0)
    found = []
    for handle in tops:
        dialog: dict[str, Any] = {"title": text_of(handle), "text": [], "buttons": []}

        def child(inner: int, _data: int, into: dict[str, Any] = dialog) -> bool:
            kind = class_of(inner)
            if kind == "Static" and text_of(inner):
                into["text"].append(text_of(inner))
            elif kind == "Button" and user32.IsWindowEnabled(inner):
                into["buttons"].append(text_of(inner))
            return True

        user32.EnumChildWindows(handle, callback(child), 0)
        found.append(dialog)
    return found


def read_pid(pid_file: Path) -> int:
    try:
        return int(pid_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def end_process(pid_file: Path) -> None:
    """Close the Access process the script started, and only that one."""
    pid = read_pid(pid_file)
    if pid > 0:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)


def run_watched(command: list[str], pid_file: Path, timeout: float,
                hold_seconds: float = HOLD_SECONDS) -> tuple[str, str]:
    """Run the script; (what it printed, why it was ended). The reason is '' when it ended by
    itself. After Access is closed the script gets a moment to write what it had."""
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
        hold, reason = Hold(hold_seconds), ""
        started = time.monotonic()
        try:
            while process.poll() is None:
                now = time.monotonic()
                held = hold.look(open_dialogs(read_pid(pid_file)), now)
                if held:
                    reason = f"held by a dialog: {held}"
                elif now - started > timeout:
                    reason = f"not finished in {timeout:g}s"
                if reason:
                    end_process(pid_file)
                    try:
                        process.wait(20)
                    except subprocess.TimeoutExpired:
                        pass
                    break
                try:
                    process.wait(POLL_SECONDS)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if process.poll() is None:
                end_process(pid_file)
                process.kill()
                process.wait()
        output.seek(0)
        return output.read().decode("utf-8", errors="replace").strip(), reason
