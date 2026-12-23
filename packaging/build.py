"""Build dist/AI Battery/AI Battery.exe with PyInstaller, and dist/AI-Battery-Setup.exe (also as a zip), which installs it.

  .venv/Scripts/python.exe -m pip install -r requirements.txt pyinstaller
  .venv/Scripts/python.exe packaging/build.py
"""
import os
import shutil
import sys
import zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import PyInstaller.__main__  # noqa: E402

from ai_battery import __version__, ring, theme  # noqa: E402

NAME = "AI Battery"
BUILD = ROOT / "build"

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('041204B0', [
          StringStruct('FileDescription', '{n}'), StringStruct('ProductName', '{n}'),
          StringStruct('OriginalFilename', '{n}.exe'),
          StringStruct('FileVersion', '{v}'), StringStruct('ProductVersion', '{v}')])]),
        VarFileInfo([VarStruct('Translation', [0x412, 1200])])])
"""


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    # the tray's ring, large; Pillow makes the smaller sizes from it
    icon = BUILD / "ai-battery.ico"
    ring.ring(256, 44, 0.75, theme.DARK.gemini, (142, 142, 147, 110), (0, 0, 0, 0)).save(
        icon, sizes=[(n, n) for n in (16, 20, 24, 32, 48, 64, 128, 256)])
    info = BUILD / "version.txt"
    parts = tuple(map(int, __version__.split("."))) + (0,)
    info.write_text(VERSION_INFO.format(t=parts, n=NAME, v=__version__), encoding="utf-8")
    PyInstaller.__main__.run([
        str(ROOT / "ai_battery" / "__main__.py"), "--name", NAME, "--noconfirm", "--clean",
        "--onedir", "--windowed", "--icon", str(icon), "--version-file", str(info),
        "--paths", str(ROOT), "--hidden-import", "pystray._win32",
        "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD), "--specpath", str(BUILD),
    ])
    licenses(ROOT / "dist" / NAME / "licenses")
    setup_file(VERSION_INFO.format(t=parts, n="AI-Battery-Setup", v=__version__), icon)


def licenses(folder: Path) -> None:
    """The licence of this app and of everything packed with it, next to the app. One that is missing stops the build."""
    python = Path(sys.base_prefix)
    found = {
        "LICENSE.txt": ROOT / "LICENSE",
        "THIRD_PARTY_NOTICES.md": ROOT / "THIRD_PARTY_NOTICES.md",
        "Python-LICENSE.txt": python / "LICENSE.txt",
        "Python-included-software.txt": python / "Doc" / "html" / "_sources" / "license.rst.txt",   # OpenSSL and others
        "Tcl-Tk-license.terms.txt": python / "tcl" / "tk8.6" / "license.terms",
    }
    for name, package, file in (("pystray-COPYING.txt", "pystray", "COPYING"),
                                ("pystray-COPYING.LGPL.txt", "pystray", "COPYING.LGPL"),
                                ("Pillow-LICENSE.txt", "pillow", "LICENSE"), ("six-LICENSE.txt", "six", "LICENSE"),
                                ("PyInstaller-COPYING.txt", "pyinstaller", "COPYING.txt")):
        found[name] = next(Path(f.locate()) for f in metadata.files(package)
                           if f.name == file and ".dist-info" in str(f))
    folder.mkdir()
    for name, source in found.items():
        shutil.copyfile(source, folder / name)


def setup_file(info_text: str, icon: Path) -> None:
    """dist/AI-Battery-Setup.exe: the app and install.ps1 in one file, and the same in a zip."""
    name = "AI-Battery-Setup"
    payload = shutil.make_archive(str(BUILD / "payload"), "zip", ROOT / "dist" / NAME)
    info = BUILD / "setup-version.txt"
    info.write_text(info_text, encoding="utf-8")
    PyInstaller.__main__.run([
        str(ROOT / "packaging" / "setup_main.py"), "--name", name, "--noconfirm", "--clean",
        "--onefile", "--windowed", "--icon", str(icon), "--version-file", str(info), "--paths", str(ROOT),
        "--add-data", f"{payload}{os.pathsep}.", "--add-data", f"{ROOT / 'packaging' / 'install.ps1'}{os.pathsep}.",
        "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD), "--specpath", str(BUILD),
    ])
    with zipfile.ZipFile(ROOT / "dist" / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "dist" / f"{name}.exe", f"{name}.exe")


if __name__ == "__main__":
    main()
