"""Waits for one shortcut key and opens the spell window. Loads no Qt, so it stays small.

Windows is asked for this single key (RegisterHotKey); other keys never reach this process.
Start: --listen. Stop: --stop-listening. A second listener ends at once.
"""
import ctypes
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from .settings import DEFAULTS, Settings

kernel32, user32 = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
kernel32.CreateEventW.restype = kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.SetEvent.argtypes = kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
EVENT, MODS = "Local\\KnightCompanionListener", {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
NO_REPEAT, WM_HOTKEY, QS_ALL, ALREADY_EXISTS, MODIFY = 0x4000, 0x0312, 0x04FF, 183, 0x0002


def parse(text):
    """"Ctrl+Alt+K" as (modifiers, key code). None unless it is Ctrl, Alt or Win with a letter, digit or F key."""
    *mods, key = [p.strip().lower() for p in text.split("+")]
    if not mods or any(m not in MODS for m in mods) or set(mods) == {"shift"}:
        return None
    if len(key) == 1 and key.isascii() and key.isalnum():
        code = ord(key.upper())
    elif key[:1] == "f" and key[1:].isdecimal() and 1 <= int(key[1:]) <= 24:
        code = 0x6F + int(key[1:])
    else:
        return None
    return sum(MODS[m] for m in set(mods)), code


def command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--spell"]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "run_knight.pyw"), "--spell"]


def open_spell():
    child = subprocess.Popen(command(), env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}, close_fds=True)
    user32.AllowSetForegroundWindow(child.pid)                # so that the words can be typed without a click


def listen(on_key=open_spell, name=EVENT, key=None):
    """0 when told to stop or already running, 1 if another program owns the key."""
    stop = kernel32.CreateEventW(None, True, False, name)
    if ctypes.get_last_error() == ALREADY_EXISTS:
        kernel32.CloseHandle(stop)
        return 0
    try:
        mods, code = parse(key or Settings()["spell_key"]) or parse(DEFAULTS["spell_key"])
        if not user32.RegisterHotKey(None, 1, mods | NO_REPEAT, code):
            return 1
        try:
            handles, msg = (wintypes.HANDLE * 1)(stop), wintypes.MSG()
            while user32.MsgWaitForMultipleObjects(1, handles, False, 0xFFFFFFFF, QS_ALL) == 1:
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_HOTKEY:
                        on_key()
        finally:
            user32.UnregisterHotKey(None, 1)
        return 0
    finally:
        kernel32.CloseHandle(stop)


def stop_listening(name=EVENT):
    handle = kernel32.OpenEventW(MODIFY, False, name)
    if handle:
        kernel32.SetEvent(handle)
        kernel32.CloseHandle(handle)
    return 0
