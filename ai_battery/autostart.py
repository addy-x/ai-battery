"""Start the widget when you sign in to Windows (HKCU Run entry), with no console window."""
from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Task Manager and Settings > Startup turn an entry off here and leave the Run entry in place
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
NAME = "AI Battery"
FLAG = "--autostart"  # started by Windows, not by you: a hidden widget stays hidden


def command() -> str:
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):  # the built AI Battery.exe
        return f'"{exe}" {FLAG}'
    w = exe.with_name("pythonw.exe")
    root = Path(__file__).resolve().parent.parent
    return f'"{w if w.is_file() else exe}" -m ai_battery --cwd "{root}" {FLAG}'


def _value(key: str):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, NAME)[0]
    except FileNotFoundError:
        return None


def _delete(key: str) -> None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NAME)
    except FileNotFoundError:
        pass


def get() -> bool:
    """Will Windows really start it? An odd first byte in StartupApproved means it was turned off there."""
    if _value(RUN_KEY) is None:
        return False
    approved = _value(APPROVED_KEY)
    return not (approved and approved[0] & 1)


def set(on: bool) -> None:  # noqa: A001 - reads well as autostart.set(True)
    import winreg
    _delete(APPROVED_KEY)  # or an entry turned off in Task Manager would stay off
    if on:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, command())
    else:
        _delete(RUN_KEY)
