"""Thin wrappers over the few Windows calls the app needs (ctypes only)."""
import base64
import ctypes
import json
import os
import subprocess
import sys
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path

shell32 = ctypes.WinDLL("shell32", use_last_error=True)
crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32")

HIDDEN, SYSTEM, OFFLINE, RECALL_OPEN, RECALL_DATA = 0x2, 0x4, 0x1000, 0x40000, 0x400000

_FOLDERS = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def known_folder(name):
    """Real location of a user folder, also when OneDrive or the user moved it."""
    guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(_FOLDERS[name]).bytes_le)
    out = ctypes.c_wchar_p()
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)):
        return Path.home() / name.capitalize()
    path = Path(out.value)
    ole32.CoTaskMemFree(out)
    return path


def user_folders():
    return {name: known_folder(name) for name in _FOLDERS}


# ---------------------------------------------------------------- secrets
class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(func, raw):
    src = _Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
    dst = _Blob()
    if not func(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):   # 1 = never show a prompt
        raise OSError("Windows could not protect or read the saved key")
    data = ctypes.string_at(dst.data, dst.size)
    kernel32.LocalFree(ctypes.cast(dst.data, ctypes.c_void_p))
    return data


def protect(text):
    """Encrypt for the current Windows user only."""
    return base64.b64encode(_dpapi(crypt32.CryptProtectData, text.encode())).decode()


def unprotect(text):
    return _dpapi(crypt32.CryptUnprotectData, base64.b64decode(text)).decode()


# ------------------------------------------------------------ recycle bin
class _BinInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("bytes", ctypes.c_int64), ("items", ctypes.c_int64)]


def recycle_bin():
    """(number of items, total bytes) over all drives."""
    info = _BinInfo(ctypes.sizeof(_BinInfo))
    if shell32.SHQueryRecycleBinW(None, ctypes.byref(info)):
        raise OSError("Windows could not read the Recycle Bin")
    return info.items, info.bytes


def empty_recycle_bin():
    """Permanent. Callers must have asked the user first."""
    code = shell32.SHEmptyRecycleBinW(None, None, 1 | 2 | 4)    # no second dialog, progress window or sound
    if code:
        raise OSError(f"Windows could not empty the Recycle Bin (0x{code & 0xFFFFFFFF:08X})")


# ------------------------------------------------------- start with Windows
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE = "KnightCompanion"


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{Path(__file__).resolve().parent.parent / "run_knight.pyw"}"'


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
            return winreg.QueryValueEx(key, _VALUE)[0] == launch_command()
    except OSError:
        return False


def set_start_with_windows(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, _VALUE, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, _VALUE)
            except FileNotFoundError:
                pass


# ------------------------------------------------------------------- misc
class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


def seconds_since_input():
    info = _LastInput(ctypes.sizeof(_LastInput))
    user32.GetLastInputInfo(ctypes.byref(info))
    return ((kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000


def start_apps():
    """{name: launch target} of everything in the Start menu. The command line is fixed."""
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
              "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)")
    try:
        exe = Path(os.environ["SystemRoot"]) / r"System32\WindowsPowerShell\v1.0\powershell.exe"
        out = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=30,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
        apps = {a["Name"]: "shell:AppsFolder\\" + a["AppID"] for a in json.loads(out.decode("utf-8-sig"))}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        apps = {}
    if not apps:
        for base in (os.environ.get("ProgramData", ""), os.environ.get("APPDATA", "")):
            menu = Path(base) / r"Microsoft\Windows\Start Menu\Programs"
            apps.update({p.stem: str(p) for p in menu.rglob("*.lnk")})
    return apps


def explorer(*args):
    exe = str(Path(os.environ["SystemRoot"]) / "explorer.exe")
    subprocess.Popen([exe, *args])


def reveal(path):
    exe = str(Path(os.environ["SystemRoot"]) / "explorer.exe")
    subprocess.Popen(f'"{exe}" /select,"{path}"')       # explorer needs this exact quoting; " cannot occur in a path
