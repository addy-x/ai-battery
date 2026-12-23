"""Which services are connected. The one place this is decided: the widget draws by it, and Peddy reads it.

~/.claude/ai-battery-status.json  {"at": "2026-12-24T09:00:00", "quotas": {"gemini": "on", "ag": "off", "claude": "login"}}

  on     signed in. Stays so when a reading is old or fails, e.g. without a network
  login  was signed in, but only signing in again helps
  off    never signed in, signed out, or the program is not installed: not shown

Claude goes by Claude Code's sign-in file, and by whether its last renewal helped. Gemini and Antigravity share the
sign-in of agy, so they go by what agy last answered. "ag" is also off until agy has reported that quota.
What you switched off in the tray is a setting (ai-battery.json "hide") and not part of this.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from . import claude_usage, data

ON, LOGIN, OFF = "on", "login", "off"
SAVE_EVERY = 5 * 60    # also without a change, so that a reader can tell whether this app still keeps the file
AGY_SERVER = "https://oauth2.googleapis.com/"   # where agy signs in; only asked whether it answers
LOGIN_LOOKS = 5        # while agy needs a sign-in, ask it again at every fifth look


class Connection:
    def __init__(self) -> None:
        saved = data.read_json(data.STATUS)
        was = saved.get("quotas") if isinstance(saved.get("quotas"), dict) else {}
        known = lambda quota, other: was[quota] if was.get(quota) in (ON, LOGIN, OFF) else other
        # until agy has answered: as last time, and the first time by whether it was ever read
        self.agy = known("gemini", ON if data.read_json(data.JAM_USAGE).get("groups") else OFF)
        self.agy_at = data._when(saved.get("at"))
        self.claude = known("claude", OFF)
        self.refused: int | None = None   # the sign-in file (its time) that could not be renewed
        self.mark: tuple | None = None
        self.looks = 0
        self.saved: tuple[dict, float] | None = None

    # ---- what the refreshes found out (called from their threads) --------------------------------

    def claude_answered(self, code: int) -> None:
        """The exit code of claude_usage.fetch_renewing(). 1, a network or server error, says nothing."""
        if code == 0:
            self.refused = None
        elif code == 2:
            self.refused = claude_usage.stamp()

    def agy_answered(self, err: str) -> None:
        """The result of data.refresh_models() or refresh_jam(). Any other error says nothing."""
        if not err:
            self.agy = ON
        elif err == data.NO_AGY:
            self.agy = OFF
        elif err == data.AGY_SIGN_IN and data.agy_saved_sign_in() is False:  # signing out removes it
            self.agy = OFF
        elif err == data.AGY_SIGN_IN and claude_usage.online(AGY_SERVER):  # still there: it ran out
            self.agy = LOGIN
        else:
            return
        self.agy_at = datetime.now(timezone.utc)

    def agy_moved(self) -> bool:
        """Is it worth asking agy? When it was installed or removed, or its sign-in came or went."""
        mark = data.agy_installed(), data.agy_saved_sign_in()
        moved = self.mark is not None and mark != self.mark
        self.mark = mark
        self.looks = self.looks + 1 if self.agy == LOGIN else 0
        return moved or (self.looks > 0 and self.looks % LOGIN_LOOKS == 0)

    # ---- the answer ------------------------------------------------------------------------------

    def states(self) -> dict[str, str]:
        signed = claude_usage.sign_in()
        if signed == ON and self.refused is not None and self.refused == claude_usage.stamp():
            signed = LOGIN
        self.claude = signed or self.claude  # None = the file is just being written
        read = data._when(data.read_json(data.JAM_USAGE).get("at"))
        if self.agy != ON and read and self.agy_at and read > self.agy_at:  # the skill has read it since
            self.agy = ON
        return {"gemini": self.agy, "ag": self.agy if data.ag_claude_usage() else OFF, "claude": self.claude}

    def save(self, states: dict[str, str]) -> None:
        now = time.monotonic()
        if self.saved and self.saved[0] == states and now - self.saved[1] < SAVE_EVERY:
            return
        data.write_json(data.STATUS, {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "quotas": states})
        self.saved = dict(states), now
