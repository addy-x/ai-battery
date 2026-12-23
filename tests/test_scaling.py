import os
import subprocess
import sys
from pathlib import Path

# in a process of its own, with an empty home: no real usage, settings or keyboard hook
DRAW = """
import json
from pathlib import Path
from ai_battery import app, data

assert data.HOME == Path.home() / ".claude" and not (data.HOME / "claude-usage.json").exists()
app.SpaceHook = lambda *a: None
app.Widget.refresh_claude = app.Widget.refresh_models = lambda self, **k: None
w = app.Widget()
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
        assert len(boxes) > (8 if is_open else 1), boxes
        clash = [(a, b) for n, a in enumerate(boxes) for b in boxes[n + 1:]
                 if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
        assert not clash, (scale, clash)
        assert max(b[2] for b in boxes) <= wide and max(b[3] for b in boxes) <= high, (scale, wide, high, boxes)
print("drawn")
"""


def test_no_text_on_another_on_larger_screens(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "ai-battery.json").write_text('{"right": -5000, "bottom": 1000}', "utf-8")
    out = subprocess.run([sys.executable, "-c", DRAW], capture_output=True, text=True, timeout=60,
                         cwd=Path(__file__).parent.parent, env={**os.environ, "USERPROFILE": str(tmp_path)})
    assert out.stdout.strip() == "drawn", out.stderr
