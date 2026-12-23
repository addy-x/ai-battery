"""Light and dark colours. The widget follows the Windows app mode unless light or dark is picked in
the tray menu.

Every text colour, and every ring colour the number can take, is at least 4.5:1 on `bg`
(tests/test_theme.py checks it). "warn" is yellow so it does not read as Claude's orange.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    border: str
    track: str      # the empty part of a ring or bar
    fill: str       # a chip that is not selected
    text: str
    muted: str
    disabled: str
    accent: str     # the selected chip, with on_accent text
    on_accent: str
    gemini: str
    ag_claude: str
    claude: str
    warn: str
    low: str


DARK = Theme("dark", bg="#1c1c1e", border="#3a3a3c", track="#3a3a3c", fill="#2c2c2e",
             text="#f5f5f7", muted="#aeaeb2", disabled="#6c6c70", accent="#0974df", on_accent="#ffffff",
             gemini="#4da3ff", ag_claude="#bf8cff", claude="#e8855f", warn="#ffd426", low="#ff6961")
LIGHT = Theme("light", bg="#ffffff", border="#d1d1d6", track="#e5e5ea", fill="#f2f2f7",
              text="#1c1c1e", muted="#55555a", disabled="#a1a1a6", accent="#0071ec", on_accent="#ffffff",
              gemini="#0068d9", ag_claude="#8a3fd1", claude="#b9502b", warn="#856000", low="#d01f17")


def mix(a: str, b: str, share: float) -> str:
    """`a` moved towards `b`: share 0 is a, 1 is b."""
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - share) + int(b[i:i + 2], 16) * share):02x}"
                         for i in (1, 3, 5))


CHOICES = {"system": "시스템 따르기", "light": "라이트", "dark": "다크"}


def current(choice: str = "system") -> Theme:
    """The picked theme, or the one for the Windows app mode (Settings > Personalisation > Colours);
    dark if that is unknown."""
    if choice in ("light", "dark"):
        return LIGHT if choice == "light" else DARK
    if os.name != "nt":
        return DARK
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return LIGHT if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else DARK
    except OSError:
        return DARK
