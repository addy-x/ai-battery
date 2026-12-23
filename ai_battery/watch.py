"""What the widget works out from the readings over time: low-quota alerts and "runs out in ...".

~/.claude/ai-battery-history.json  {"samples": {"claude/5h": [[read at, remaining, resets at], ...]},
                                    "levels": {"claude/5h": 0 | 1 | 2}}
The levels are kept so that a restart does not repeat an alert.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import data

NAMES = {"gemini": "Gemini", "ag": "Antigravity Claude·GPT", "claude": "Claude (구독)"}
WINDOWS = {"5h": "5시간", "weekly": "주간"}
# Gemini and Antigravity are read only when they are used (on purpose): between calls the quota does not
# move, so an old reading is still right and is never faded. Claude is read every 5 minutes, so a
# reading older than this many minutes means the reading is failing, and it is drawn faded.
READ_ON_USE = ("gemini", "ag")
CLAUDE_STALE_MIN = 20
# per window: how far back the pace is measured, and the shortest stretch worth trusting (seconds)
PACE = {"5h": (60 * 60, 10 * 60), "weekly": (24 * 3600, 3 * 3600)}
MIN_DROP = 0.01
SAME_RESET = 30 * 60   # reset times wobble between readings; a bigger change is a new window


def stale(quota: str, usage: dict | None) -> bool:
    if usage is None or quota in READ_ON_USE:
        return False  # None = nothing read yet: shown as "-" instead
    age = usage.get("age_min")
    return age is None or age > CLAUDE_STALE_MIN


def level(rem: float) -> int:
    """0 = fine, 1 = 30% or less, 2 = 10% or less. The same steps as the colours."""
    return 2 if rem <= 0.10 else 1 if rem <= 0.30 else 0


def add_sample(samples: list, at: float, rem: float, resets: float | None) -> bool:
    """Add a reading in place; False if it is not new. A new window starts the list again, and a
    stretch without use keeps only its first and last reading."""
    if samples:
        t, r, s = samples[-1]
        if at <= t:
            return False
        if rem > r + 0.005 or (s and resets and abs(resets - s) > SAME_RESET):
            samples.clear()
    if len(samples) >= 2 and samples[-1][1] == samples[-2][1] == rem:
        samples.pop()
    samples.append([at, rem, resets])
    return True


def seconds_left(samples: list, window: str, now: float) -> float | None:
    """Seconds until it runs out at the recent pace, only if that comes before the reset."""
    back, shortest = PACE[window]
    if len(samples) < 2:
        return None
    t1, r1, resets = samples[-1]
    if r1 <= 0 or now - t1 > back:
        return None
    start = t1 - back
    t0, r0, _ = samples[0]
    for (ta, ra, _), (tb, rb, _) in zip(samples, samples[1:]):
        if ta <= start <= tb:  # where the line between two readings crosses the start
            t0, r0 = start, ra + (rb - ra) * (start - ta) / (tb - ta)
            break
    if t1 - t0 < shortest or r0 - r1 < MIN_DROP:
        return None
    empty = t1 + r1 * (t1 - t0) / (r0 - r1)
    if resets and empty >= resets:
        return None
    return max(0.0, empty - now)


class Watch:
    def __init__(self) -> None:
        saved = data.read_json(data.HISTORY)
        self.samples: dict[str, list] = saved.get("samples") or {}
        self.levels: dict[str, int] = saved.get("levels") or {}

    def update(self, usages: dict[str, dict | None], now: datetime | None = None) -> list[str]:
        """Take in the current readings, return the alerts to show (one line each)."""
        now = now or datetime.now(timezone.utc)
        alerts, changed = [], False
        for quota, usage in usages.items():
            for window, w in (usage or {}).get("windows", {}).items():
                key, rem, resets = f"{quota}/{window}", w["remaining"], w["resets_at"]
                at = usage.get("read_at")
                if at and not w["reset_passed"]:  # after the reset "full" is worked out, not read
                    s = self.samples.setdefault(key, [])
                    if add_sample(s, at.timestamp(), rem, resets.timestamp() if resets else None):
                        oldest = at.timestamp() - 2 * PACE[window][0]
                        while len(s) > 2 and s[1][0] < oldest:
                            s.pop(0)
                        changed = True
                new, old = level(rem), self.levels.get(key, 0)
                if new != old or key not in self.levels:
                    self.levels[key] = new
                    changed = True
                name = f"{NAMES[quota]} {WINDOWS[window]}"
                if new > old:
                    when = data.until(resets, now)
                    alerts.append(f"{name} {round(rem * 100)}% 남았어요" + (f" ({when} 리셋)" if when else ""))
                elif old and not new:
                    alerts.append(f"{name} 다시 찼어요 ({round(rem * 100)}%)")
        if changed:
            data.write_json(data.HISTORY, {"samples": self.samples, "levels": self.levels})
        return alerts

    def forecast(self, quota: str, now: datetime | None = None) -> str:
        """'이 속도면 5시간 몫이 40분 뒤 바닥나요' for the window that runs out first, or ''."""
        now = now or datetime.now(timezone.utc)
        found = []
        for window, name in WINDOWS.items():
            s = self.samples.get(f"{quota}/{window}") or []
            if s and s[-1][2] and s[-1][2] <= now.timestamp():
                continue  # already reset
            if s and quota in READ_ON_USE:  # not used since the last reading: the pace slows down
                s = s + [[now.timestamp(), *s[-1][1:]]]
            left = seconds_left(s, window, now.timestamp())
            if left is not None:
                found.append((left, name))
        if not found:
            return ""
        left, name = min(found)
        return f"이 속도면 {name} 몫이 {data.span(left)} 바닥나요"
