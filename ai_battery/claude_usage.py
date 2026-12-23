"""Read Claude plan usage (5-hour / weekly) without using tokens and save it for a widget.

Unofficial: it calls the endpoint Claude Code's /usage reads (api.anthropic.com/api/oauth/usage)
with the Claude Code sign-in kept in ~/.claude/.credentials.json. It may break when Anthropic
changes that endpoint. The token is only sent to api.anthropic.com, never printed or saved.
It never refreshes the sign-in itself (that would rotate the refresh token under Claude Code).
When the token has expired, fetch_renewing() runs Claude Code for one very short question, and
Claude Code renews its own sign-in. The desktop app does not do that, so without this the reading
stands still until `claude` is used in a terminal.

  python claude_usage.py          # save ~/.claude/claude-usage.json and print a short line
  python claude_usage.py --min 5  # skip the request when the saved reading is under 5 minutes old

Exit code 0 = saved (or fresh enough), 1 = request failed, 2 = not signed in or token expired.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HOME = Path.home() / ".claude"
CRED = HOME / ".credentials.json"
OUT = HOME / "claude-usage.json"
URL = "https://api.anthropic.com/api/oauth/usage"
MODELS_URL = "https://api.anthropic.com/v1/models?limit=1000"
PICKED = HOME / "ai-battery-models.json"   # model names found through MODELS_URL: {alias: {"id", "at"}}
PICKED_FOR = 24 * 60 * 60                  # use a found name this long before trying the alias again (seconds)
RENEW_MODEL = "haiku"                      # Claude Code's alias for its newest Haiku
RENEW_MODEL_FIXED = "claude-haiku-5-5"     # last try, when the alias and the model list both fail
NO_MODEL = re.compile(r"issue with the selected model|not_found_error|model\b[^\n]*\b(?:not exist|not found)", re.I)
RENEW_EVERY = 60 * 60   # after a renewal that did not help, wait this long before the next (seconds)
RENEW_FAILED = "Claude 로그인이 만료됐어요. 터미널에서 claude를 열고 /login 해 주세요"
NOT_SIGNED_IN = "Claude Code 로그인 정보가 없어요"
OFFLINE = "인터넷에 연결되면 Claude 사용량을 다시 읽을게요"
LOGIN_NEEDED = "Claude 로그인 기간이 끝났어요. 다시 로그인해야 사용량을 읽을 수 있어요"

log = logging.getLogger("ai_battery")
_lock = threading.Lock()
_next_renewal = 0.0


def _out(text: str) -> None:
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))


def _write(data: dict, path: Path | None = None) -> None:
    path = path or OUT
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _token() -> tuple[str | None, str]:
    try:
        o = json.loads(CRED.read_text(encoding="utf-8")).get("claudeAiOauth") or {}
    except (OSError, ValueError):
        return None, NOT_SIGNED_IN
    if not o.get("accessToken"):
        return None, NOT_SIGNED_IN
    if (o.get("expiresAt") or 0) / 1000 < time.time():
        return None, "로그인 토큰이 만료됐어요. Claude Code를 한 번 쓰면 갱신돼요"
    return o["accessToken"], o.get("subscriptionType") or ""


def fetch() -> tuple[dict | None, str, int]:
    token, plan = _token()
    if not token:
        return None, plan, 2
    req = urllib.request.Request(URL, headers={
        "Authorization": "Bearer " + token,
        "anthropic-beta": "oauth-2025-04-20",
        "User-Agent": "claude-usage-widget",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return None, f"사용량 서버 오류 HTTP {e.code}", 2 if e.code in (401, 403) else 1
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, f"사용량을 못 읽었어요: {e}", 1
    windows = []
    for key, label in (("five_hour", "5h"), ("seven_day", "weekly")):
        w = body.get(key) or {}
        if w.get("utilization") is not None:
            used = w.get("utilization_precise", w["utilization"])
            windows.append({"window": label, "remaining": round(1 - used / 100, 4), "resets_at": w.get("resets_at")})
    saved = {"at": datetime.now().isoformat(timespec="seconds"), "plan": plan, "windows": windows}
    _write(saved)
    return saved, "", 0


def newest_stable(family: str, ids: list[str]) -> str | None:
    """The highest version of a family among model ids. Only plain ids count (claude-haiku-5-5, with or
    without a date), so previews and other variants are never picked."""
    best = None
    for i in ids:
        m = re.fullmatch(rf"claude-{family}-(\d{{1,2}})(?:-(\d{{1,2}}))?(?:-(\d{{8}}))?", i)
        if m:
            rank = (int(m[1]), int(m[2] or 0), m[3] is None, m[3] or "")  # the undated name before a dated one
            best = max(best or (rank, i), (rank, i))
    return best[1] if best else None


def _picked(family: str) -> str | None:
    """The name saved by _pick(), while it is less than a day old."""
    try:
        got = json.loads(PICKED.read_text(encoding="utf-8"))[family]
        return got["id"] if 0 <= time.time() - got["at"] < PICKED_FOR else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _pick(family: str) -> str | None:
    """Ask the model list for the newest stable model of a family and save it. None = could not."""
    token, _ = _token()
    if not token:
        return None
    req = urllib.request.Request(MODELS_URL, headers={
        "Authorization": "Bearer " + token,
        "anthropic-version": "2023-06-01",
        "anthropic-beta": "oauth-2025-04-20",
        "User-Agent": "claude-usage-widget",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read().decode("utf-8"))
        name = newest_stable(family, [m["id"] for m in body["data"]])
    except (OSError, ValueError, KeyError, TypeError) as e:  # URLError and HTTPError are OSErrors
        log.warning("Claude model list: %s", type(e).__name__)
        return None
    if name:
        try:
            _write({family: {"id": name, "at": time.time()}}, PICKED)
        except OSError as e:
            log.warning("Claude model name not saved: %s", type(e).__name__)
    return name


def renew() -> None:
    """Let Claude Code renew its own sign-in: one question to the smallest model with no tools,
    settings or saved session (about 700 tokens). Whether it worked shows in the next fetch().
    Only when the model does not exist is another name tried: the alias (or the name found earlier
    today), then the newest stable one from the model list, then the fixed name."""
    first = _picked(RENEW_MODEL) or RENEW_MODEL
    if _ask(first):
        return
    found = _pick(RENEW_MODEL)
    if found and found != first and _ask(found):
        return
    if RENEW_MODEL_FIXED not in (first, found):
        _ask(RENEW_MODEL_FIXED)


def _exe() -> str:
    return shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")


def _env() -> dict:
    """An API key or another session's variables would make claude use something other than the sign-in."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("ANTHROPIC_", "CLAUDE"))}


def needs_login() -> bool:
    """True when Claude Code has no sign-in it can renew by itself: never signed in, signed out, or the
    sign-in reached its time limit (Claude Code then empties both tokens). Only `claude auth login` helps."""
    try:
        o = json.loads(CRED.read_text(encoding="utf-8")).get("claudeAiOauth") or {}
    except (OSError, ValueError):
        return True
    return not o.get("refreshToken")


def sign_in() -> str | None:
    """'on', 'login' (it reached its time limit: only a new sign-in helps) or 'off' (never signed in, or signed
    out). None = the file cannot be read just now. Signing out removes the sign-in; the time limit empties its tokens."""
    try:
        cred = json.loads(CRED.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "off"
    except (OSError, ValueError):
        return None
    o = cred.get("claudeAiOauth") if isinstance(cred, dict) else None
    if not isinstance(o, dict) or not o:
        return "off"
    fresh = o.get("accessToken") and (o.get("expiresAt") or 0) / 1000 >= time.time()
    return "on" if o.get("refreshToken") or fresh else "login"


def stamp() -> int | None:
    """Changes whenever the sign-in file is written."""
    try:
        return CRED.stat().st_mtime_ns
    except OSError:
        return None


def online(url: str = URL) -> bool:
    """Does the server answer at all? Asked without the sign-in."""
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "claude-usage-widget"}), timeout=10).close()
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):  # URLError is an OSError
        return False
    return True


def login():
    """Open a console window running `claude auth login`; it opens the browser to sign in.
    Returns the process, so the caller can read the usage again once it ends."""
    return subprocess.Popen([_exe(), "auth", "login"], env=_env(), cwd=tempfile.gettempdir(),
                            creationflags=0x00000010 if os.name == "nt" else 0)  # CREATE_NEW_CONSOLE


def _last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1][:200] if lines else ""


def _ask(model: str) -> bool:
    """Run Claude Code once. False = it has no such model; any other failure is not about the name."""
    try:
        p = subprocess.run([_exe(), "-p", "hi", "--model", model, "--safe-mode", "--strict-mcp-config",
                            "--tools", "", "--no-session-persistence", "--system-prompt", "Reply: ok"],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=90, env=_env(),
                           cwd=tempfile.gettempdir(), creationflags=0x08000000 if os.name == "nt" else 0)
        said = ((p.stdout or b"") + b"\n" + (p.stderr or b"")).decode("utf-8", "replace")
        if p.returncode:
            log.info("Claude sign-in renewal: claude exit %s (%s): %s", p.returncode, model, _last_line(said))
        else:
            log.info("Claude sign-in renewal: claude exit 0 (%s)", model)
        return p.returncode == 0 or not NO_MODEL.search(said)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("Claude sign-in renewal: %s", type(e).__name__)
        return True


def fetch_renewing(force: bool = False) -> tuple[dict | None, str, int]:
    """fetch(), and when the sign-in has expired renew it and fetch again. Code 2 = it still needs you.
    `force`: you asked for it, so do not wait out RENEW_EVERY."""
    global _next_renewal
    with _lock:  # the timer and the tray menu can ask at the same time
        got = fetch()
        if got[2] != 2:
            return got
        if needs_login():  # renewing cannot help; running claude would only fail again
            return None, LOGIN_NEEDED, 2
        if force or time.monotonic() >= _next_renewal:
            if not online():  # an expired sign-in without a network is not a sign-in that was refused
                return None, OFFLINE, 1
            _next_renewal = time.monotonic() + RENEW_EVERY
            renew()
            got = fetch()
            if got[2] != 2:
                _next_renewal = 0.0
                return got
        return None, RENEW_FAILED, 2


def line(saved: dict) -> str:
    label = {"5h": "5시간", "weekly": "주간"}
    return "Claude 남은 양 " + " · ".join(f"{label[w['window']]} {round(w['remaining'] * 100)}%" for w in saved["windows"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=float, default=0, help="저장된 값이 이 분보다 새로우면 요청하지 않음")
    a = ap.parse_args()
    if a.min and OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            if (datetime.now() - datetime.fromisoformat(old["at"])).total_seconds() < a.min * 60:
                _out(line(old) + " (저장된 값)")
                return 0
        except (OSError, ValueError, KeyError):
            pass
    saved, err, code = fetch()
    _out(line(saved) if saved else err)
    return code


if __name__ == "__main__":
    sys.exit(main())
