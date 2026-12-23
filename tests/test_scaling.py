import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

# in a process of its own, with an empty home: no real usage, settings or keyboard hook
DRAW = """
import json
from pathlib import Path
from ai_battery import app, data

assert data.HOME == Path.home() / ".claude" and (data.HOME / "test-home").exists()
app.SpaceHook = lambda *a: None
app.Widget.refresh_claude = app.Widget.refresh_models = app.Widget.look_at_agy = lambda self, **k: None
w = app.Widget()
assert w.connected() == json.loads((data.HOME / "test-home").read_text("utf-8"))
for scale in (1, 1.25, 1.5, 2):
    w.root.tk.call("tk", "scaling", scale * 96 / 72)
    w.s, (w.font_b, w.font_s) = scale, app.fonts(w.root)
    for is_open in (False, True):
        w.set_open(is_open)
        w.draw()
        w.root.update()
        cv = w.cv
        boxes = [cv.bbox(i) for i in cv.find_all() if cv.type(i) == "text"]
        wide, high = map(int, w.root.geometry().split("+")[0].split("-")[0].split("x"))
        assert len(boxes) >= (3 if is_open else max(1, len(w.connected()))), boxes
        clash = [(a, b) for n, a in enumerate(boxes) for b in boxes[n + 1:]
                 if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
        assert not clash, (scale, clash)
        assert max(b[2] for b in boxes) <= wide and max(b[3] for b in boxes) <= high, (scale, wide, high, boxes)
print("drawn")
"""


FULL = [{"window": "5h", "remaining": 1, "resets_at": None}, {"window": "weekly", "remaining": 0.4, "resets_at": None}]
IN = {"claudeAiOauth": {"accessToken": "a", "refreshToken": "r", "expiresAt": 0}}
ENDED = {"claudeAiOauth": {"accessToken": "", "refreshToken": "", "expiresAt": 0}}


@pytest.mark.parametrize("agy, groups, cred, hide, seen", [
    ("off", [], None, [], []),
    ("off", [], IN, ["claude"], []),
    ("off", ["Gemini Models"], IN, [], ["claude"]),
    ("on", ["Gemini Models"], IN, [], ["gemini", "claude"]),
    ("on", ["Gemini Models", "Claude and GPT models"], IN, [], ["gemini", "ag", "claude"]),
    ("login", ["Gemini Models", "Claude and GPT models"], ENDED, [], ["gemini", "ag", "claude"]),
], ids=["none", "all switched off", "one", "two", "three", "sign in again"])
def test_no_text_on_another_on_larger_screens(tmp_path, agy, groups, cred, hide, seen):
    home, now = tmp_path / ".claude", time.strftime("%Y-%m-%dT%H:%M:%S")
    home.mkdir()
    for name, content in {"test-home": seen, "ai-battery.json": {"right": -5000, "bottom": 1000, "hide": hide},
                          "ai-battery-status.json": {"at": now, "quotas": {"gemini": agy}},
                          "jam-usage.json": {"at": now, "groups": [{"name": g, "windows": FULL} for g in groups]},
                          "claude-usage.json": {"at": now, "windows": FULL}, ".credentials.json": cred}.items():
        if content is not None:
            (home / name).write_text(json.dumps(content), "utf-8")
    out = subprocess.run([sys.executable, "-c", DRAW], capture_output=True, text=True, timeout=60,
                         cwd=Path(__file__).parent.parent, env={**os.environ, "USERPROFILE": str(tmp_path)})
    assert out.stdout.strip() == "drawn", out.stderr
