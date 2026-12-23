import os
import sys

import pytest

from ai_battery import autostart

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows registry")
TEST_KEY = r"Software\ai-battery-test"


@pytest.fixture
def keys(monkeypatch):
    """A throwaway key, so the real startup entries are not touched."""
    import winreg
    run, approved = TEST_KEY + r"\Run", TEST_KEY + r"\Approved"
    for k in (run, approved):
        winreg.CreateKey(winreg.HKEY_CURRENT_USER, k).Close()
    monkeypatch.setattr(autostart, "RUN_KEY", run)
    monkeypatch.setattr(autostart, "APPROVED_KEY", approved)
    yield approved
    for k in (run, approved, TEST_KEY):
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)


def test_command_of_the_built_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\AI Battery\AI Battery.exe")
    assert autostart.command() == r'"C:\Apps\AI Battery\AI Battery.exe" --autostart'


def test_command_from_source():
    assert "-m ai_battery --cwd" in autostart.command()


def test_on_and_off(keys):
    assert not autostart.get()
    autostart.set(True)
    assert autostart.get()
    assert autostart._value(autostart.RUN_KEY) == autostart.command()
    autostart.set(False)
    assert not autostart.get()
    autostart.set(False)  # already off: no error


def test_turned_off_in_task_manager(keys):
    import winreg
    autostart.set(True)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, keys, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, autostart.NAME, 0, winreg.REG_BINARY, bytes([3]) + bytes(11))
    assert not autostart.get()
    autostart.set(True)
    assert autostart.get()
