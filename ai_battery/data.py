"""Files the widget reads and writes. No tokens are used anywhere here.

~/.claude/jam-usage.json     Gemini remaining quota. The ask-gemini skill writes it after every call;
                             the widget only rewrites it when you pick "Gemini 지금 갱신" (agy usage, free).
~/.claude/claude-usage.json  Claude remaining quota, written by claude_usage.fetch() (unofficial endpoint).
~/.claude/jam.json           Gemini default model family and effort, shared with the ask-gemini skill.
~/.claude/ai-battery-agy-models.json  the models agy offers now (agy models, free), read once a day.
~/.claude/ai-battery.json    this widget's own settings (position, shown or hidden, hidden rings, theme, opacity, alerts).
~/.claude/ai-battery-status.json   which services are connected (connection.py). Peddy reads it too.
~/.claude/ai-battery-history.json  past readings for the forecast and the alerts already shown (watch.py).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home() / ".claude"
JAM_USAGE = HOME / "jam-usage.json"
CLAUDE_USAGE = HOME / "claude-usage.json"
JAM_CONFIG = HOME / "jam.json"
SETTINGS = HOME / "ai-battery.json"
HISTORY = HOME / "ai-battery-history.json"
STATUS = HOME / "ai-battery-status.json"
AGY_MODELS = HOME / "ai-battery-agy-models.json"
SAVED = HOME / "jam-saved.json"   # tokens agy read instead of Claude, written by the skill

FAMILIES = ["Neon", "Carbon", "Helium", "Hydrogen", "Opus", "Sonnet"]  # the order shown; Opus/Sonnet: Claude inside Antigravity
REPLACED = {"Hydrogen": "Helium"}  # agy still offers the old one, so it is hidden once the new one is there
EFFORTS = ["low", "medium", "high", "xhigh"]
JAM_DEFAULTS = {"model": "Neon", "effort": "high"}
# used until agy has been asked (refresh_models) or has told the skill its list (jam.json "models"). No versions: agy's own Gemini names
# have none, and a family name always means its newest model
KNOWN = [
    "Gemini Neon (Low)", "Gemini Neon (Medium)", "Gemini Neon (High)", "Gemini Neon (XHigh)",
    "Gemini Carbon (Low)", "Gemini Carbon (Medium)", "Gemini Carbon (High)",
    "Gemini Helium (Low)", "Gemini Helium (Medium)", "Gemini Helium (High)", "Gemini Helium (XHigh)",
    "Claude Opus (Low)", "Claude Opus (Medium)", "Claude Opus (High)",
    "Claude Sonnet (Low)", "Claude Sonnet (Medium)", "Claude Sonnet (High)",
]
# "Gemini Neon (High)", "Gemini 4 Neon (High)", "Claude Opus 5.5 (Low)"; a preview does not match
FAMILY = re.compile(r"(?:Gemini|Claude)(?: (?P<v1>\d[\d.]*))? ([A-Za-z]+)(?: (?P<v2>\d[\d.]*))? \((\w+)\)")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
NO_AGY = "agy를 찾지 못했어요"
AGY_SIGN_IN = "agy 로그인이 필요해요. 터미널에서 agy login을 실행해 주세요"
# "Please sign in to view account usage. ...", "not signed in; run 'agy login' to sign in"
SIGNED_OUT = re.compile(r"sign in to view|not signed in|not logged in|signed out", re.I)
AGY_KEY = "gemini:antigravity"  # the name of agy's sign-in in the Windows Credential Manager


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _when(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


# ---- usage -----------------------------------------------------------------------------------

def _windows(raw: list, now: datetime) -> dict:
    """{'5h': {...}, 'weekly': {...}}; a window whose reset time has passed counts as full again."""
    out = {}
    for w in raw or []:
        name, rem = w.get("window"), w.get("remaining")
        if name not in ("5h", "weekly") or rem is None:
            continue
        resets = _when(w.get("resets_at"))
        passed = bool(resets and resets <= now)
        out[name] = {"remaining": 1.0 if passed else max(0.0, min(1.0, float(rem))),
                     "resets_at": None if passed else resets, "reset_passed": passed}
    return out


def _age_min(at: str | None, now: datetime) -> int | None:
    t = _when(at)
    return None if t is None else max(0, int((now - t).total_seconds() // 60))


def _agy_group(prefix: str, now: datetime | None) -> dict | None:
    now = now or datetime.now(timezone.utc)
    data = read_json(JAM_USAGE)
    for g in data.get("groups") or []:
        if (g.get("name") or "").lower().startswith(prefix):
            return {"windows": _windows(g.get("windows"), now), "age_min": _age_min(data.get("at"), now),
                    "read_at": _when(data.get("at"))}
    return None


def jam_usage(now: datetime | None = None) -> dict | None:
    """Gemini's own quota in Antigravity."""
    return _agy_group("gemini", now)


def ag_claude_usage(now: datetime | None = None) -> dict | None:
    """Antigravity's "Claude and GPT models" quota (Opus/Sonnet through agy), not the Claude plan."""
    return _agy_group("claude", now)


def saved_tokens(today: str | None = None) -> dict:
    """{'today': n, 'total': n, 'calls': n}: input tokens agy read for the skill. An estimate of what
    Claude did not have to read itself: Claude might have read less, or more."""
    data = read_json(SAVED)
    day = (data.get("days") or {}).get(today or time.strftime("%Y-%m-%d")) or {}
    total = data.get("total") or {}
    return {"today": int(day.get("in") or 0), "total": int(total.get("in") or 0), "calls": int(total.get("calls") or 0)}


def tokens(n: int) -> str:
    """12345 -> '1.2만', 950 -> '950'."""
    if n >= 100_000_000:
        return f"{n / 100_000_000:.1f}억"
    if n >= 10_000:
        return f"{n / 10_000:.1f}만"
    return f"{n:,}"


def claude_usage(now: datetime | None = None) -> dict | None:
    now = now or datetime.now(timezone.utc)
    data = read_json(CLAUDE_USAGE)
    if not data.get("windows"):
        return None
    return {"windows": _windows(data["windows"], now), "age_min": _age_min(data.get("at"), now),
            "read_at": _when(data.get("at")), "plan": data.get("plan")}


def lowest(usage: dict | None) -> float | None:
    if not usage or not usage["windows"]:
        return None
    return min(w["remaining"] for w in usage["windows"].values())


def until(t: datetime | None, now: datetime | None = None) -> str:
    """'2시간 5분 뒤' / '3일 4시간 뒤'."""
    if t is None:
        return ""
    return span((t - (now or datetime.now(timezone.utc))).total_seconds())


def span(secs: float) -> str:
    if secs <= 0:
        return "곧"
    m = int(secs // 60)
    d, h, mm = m // 1440, (m % 1440) // 60, m % 60
    if d:
        return f"{d}일 {h}시간 뒤"
    if h:
        return f"{h}시간 {mm}분 뒤"
    return f"{mm}분 뒤"


def _agy_exe() -> str:
    return shutil.which("agy") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe")


def agy_installed() -> bool:
    return Path(_agy_exe()).exists()


def agy_saved_sign_in() -> bool | None:
    """Does Windows keep a sign-in for agy? Only the names are listed, never what is in them. None = cannot tell."""
    try:
        p = subprocess.run(["cmdkey", "/list"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
                           creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if p.returncode else AGY_KEY.encode() in (p.stdout or b"")


def _agy(args: list[str], timeout: float) -> tuple[str, str]:
    """(what agy printed, error): run agy without a window."""
    agy = _agy_exe()
    if not agy_installed():
        return "", NO_AGY
    try:
        p = subprocess.run([agy, *args], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=timeout, creationflags=NO_WINDOW, cwd=str(Path.home()))
    except (OSError, subprocess.TimeoutExpired) as e:
        return "", f"agy {args[0]} 실패: {e}"
    said = (p.stdout or b"").decode("utf-8", "replace")
    why = (p.stderr or b"").decode("utf-8", "replace")
    return said, AGY_SIGN_IN if not said.strip() and SIGNED_OUT.search(why) else ""


def refresh_models(timeout: float = 90) -> str:
    """Run `agy models` (free) and save the names it offers. '' = ok; on an error the old list stays.
    Not saved in jam.json: that list belongs to the skill, which reads the names its own way."""
    raw, err = _agy(["models"], timeout)
    if err:
        return err
    names = [ln.split("\t")[-1].strip() for ln in raw.splitlines()]  # "gemini-helium-high<TAB>Gemini Helium (High)"
    names = [n for n in names if FAMILY.fullmatch(n)]
    if not names:
        return AGY_SIGN_IN if SIGNED_OUT.search(raw) else "agy models 결과가 없어요"
    write_json(AGY_MODELS, {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "models": names})
    return ""


def refresh_jam(timeout: float = 90) -> str:
    """Run `agy usage --json` (free) without a window and save it in the skill's format. '' = ok."""
    raw, err = _agy(["usage", "--json"], timeout)
    if err:
        return err
    try:
        data = json.loads(raw[raw.find("{"):]) if "{" in raw else {}
    except ValueError:
        data = {}
    groups = ((data.get("command") or {}).get("data") or {}).get("groups") or []
    if not groups:
        if SIGNED_OUT.search(raw):
            return AGY_SIGN_IN
        return (data.get("error") or "agy usage 결과가 없어요").splitlines()[0][:200]
    write_json(JAM_USAGE, {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "groups": [
        {"name": g.get("name"), "windows": [{"window": b.get("window"), "remaining": b.get("remaining_fraction"),
                                              "resets_at": b.get("reset_time")} for b in g.get("buckets") or []]}
        for g in groups]})
    return ""


# ---- Gemini model and effort ---------------------------------------------------------------------

def jam_config() -> dict:
    data = read_json(JAM_CONFIG)
    return {"model": data.get("model") or JAM_DEFAULTS["model"],
            "effort": (data.get("effort") or JAM_DEFAULTS["effort"]).lower(),
            "models": next((m for m in (read_json(AGY_MODELS).get("models"), data.get("models"))
                            if isinstance(m, list) and m), KNOWN)}


def family_of(model: str) -> str:
    m = re.sub(r"^(gemini|claude)\s*[\d.]*\s*", "", (model or "").strip(), flags=re.I)
    m = re.sub(r"\s*\(.*\)$", "", m)
    m = re.sub(r"\s*[\d.]+\s*$", "", m).strip().lower()
    return next((f for f in FAMILIES if f.lower() == m), model)


def families(models: list[str], selected: str) -> list[str]:
    """The families to show: those agy offers, known ones first. A replaced one only while it is selected."""
    got = list(dict.fromkeys(g.group(2) for g in map(FAMILY.fullmatch, models) if g))
    return [f for f in [f for f in FAMILIES if f in got] + [f for f in got if f not in FAMILIES]
            if f == selected or REPLACED.get(f) not in got]


def offered(family: str, models: list[str]) -> list[str]:
    """Efforts agy offers for a family, in order."""
    got = set()
    for name in models:
        g = FAMILY.fullmatch(name)
        if g and g.group(2).lower() == family.lower():
            got.add(g.group(4).lower())
    return [e for e in EFFORTS if e in got]


def effective(cfg: dict) -> tuple[str, str]:
    """(family, effort the skill will really use): a missing effort falls to the nearest lower one."""
    fam = family_of(cfg["model"])
    have = offered(fam, cfg["models"])
    e = cfg["effort"]
    if not have or e in have:
        return fam, e
    lower = [x for x in EFFORTS[:EFFORTS.index(e)] if x in have] if e in EFFORTS else []
    return fam, (lower[-1] if lower else have[0])


def display_name(cfg: dict) -> str:
    """The agy model name the skill will use, e.g. 'Gemini Carbon (High)', 'Claude Opus 5.5 (Low)'.
    With several versions in the list, the newest (a name without a version is the newest)."""
    fam, eff = effective(cfg)
    found = []
    for name in cfg["models"]:
        g = FAMILY.fullmatch(name)
        if g and g.group(2).lower() == fam.lower() and g.group(4).lower() == eff:
            v = g["v1"] or g["v2"]
            found.append(([int(n) for n in v.split(".") if n] if v else [float("inf")], name))
    return max(found)[1] if found else f"{fam} ({eff})"


def is_claude(family: str) -> bool:
    return family.lower() in ("opus", "sonnet", "haiku", "fable")


def set_jam(model: str | None = None, effort: str | None = None) -> dict:
    """Change the defaults in jam.json, keeping the skill's other keys (its learned model list)."""
    data = read_json(JAM_CONFIG)
    if model:
        data["model"] = model
    if effort:
        data["effort"] = effort
    data.setdefault("model", JAM_DEFAULTS["model"])
    data.setdefault("effort", JAM_DEFAULTS["effort"])
    write_json(JAM_CONFIG, data)
    return jam_config()
