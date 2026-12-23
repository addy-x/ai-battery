"""Where AI-Battery-Setup.exe starts: it unpacks the app it carries and installs it with install.ps1.

  AI-Battery-Setup.exe       asks, installs, and asks whether to start it
  AI-Battery-Setup.exe /S    only installs, without asking (exit code 0: done, anything else: not)
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from ai_battery import __version__

NAME = "AI Battery"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
TARGET = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME
SYSTEM = Path(os.environ["SystemRoot"])
OK_CANCEL, YES_NO, ERROR, INFO, FOREGROUND = 0x1, 0x4, 0x10, 0x40, 0x10000
PRESSED_OK, PRESSED_YES = 1, 6


def ask(text: str, kind: int) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, f"{NAME} {__version__} 설치", kind | FOREGROUND)


def install(source: str) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(
        [str(SYSTEM / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoProfile",
         "-ExecutionPolicy", "Bypass", "-File", str(HERE / "install.ps1"), "-Source", source],
        capture_output=True, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def main() -> int:
    quiet = any(a.lower() in ("/s", "/silent") for a in sys.argv[1:])
    if not quiet and ask(f"{NAME} {__version__}을 설치할까요? 10초쯤 걸려요.\n\n설치 위치: {TARGET}\n"
                         "켜져 있으면 끄고 바꿔요. 쓰던 설정은 그대로 남아요.\n"
                         "설치하면 Windows에 로그인할 때 저절로 켜져요. 트레이 메뉴에서 끌 수 있어요.",
                         OK_CANCEL | INFO) != PRESSED_OK:
        return 1
    ctypes.windll.kernel32.SetDllDirectoryW(None)   # or PowerShell would look for DLLs in this file's own folder
    with tempfile.TemporaryDirectory(prefix="setup-") as folder:
        with zipfile.ZipFile(HERE / "payload.zip") as z:
            z.extractall(folder)
        done = install(folder)
    if quiet:
        return done.returncode
    if done.returncode:
        ask("설치하지 못했어요.\n\n" + done.stderr.decode("mbcs", "replace").strip()[:600], ERROR)
        return done.returncode
    if ask(f"설치가 끝났어요. 시작 메뉴에서 '{NAME}'로 찾을 수 있어요.\n\n지금 켤까요?", YES_NO | INFO) == PRESSED_YES:
        subprocess.Popen([str(SYSTEM / "explorer.exe"), str(TARGET / f"{NAME}.exe")])   # not as a child of this setup
    return 0


if __name__ == "__main__":
    sys.exit(main())
