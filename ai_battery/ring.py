"""Smooth gauges. Tk's canvas draws arcs without anti-aliasing, so they are drawn large with Pillow
and scaled down. Ends are round, and the round ends are part of the value, not added to it."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

SS = 8  # drawn this many times larger


def arc_span(value: float, radius: float, width: float) -> tuple[float, float]:
    """(start, end) in degrees clockwise from 12 o'clock for the centres of the two round ends.
    The painted length, ends included, is value * 360, but never less than one dot."""
    cap = math.degrees(math.asin(min(1.0, width / 2 / radius)))
    return cap, max(cap, 360 * value - cap)


def ring(size: int, width: float, value: float | None, colour: str, track, bg) -> Image.Image:
    """A size x size ring filled clockwise from the top. `bg` may be transparent, e.g. (0, 0, 0, 0)."""
    n, w = size * SS, width * SS
    img = Image.new("RGBA", (n, n), bg)
    d = ImageDraw.Draw(img)
    c, r = n / 2, n / 2 - w / 2 - SS / 2  # half a pixel of room, so the edge is not cut off
    box = (c - r - w / 2, c - r - w / 2, c + r + w / 2, c + r + w / 2)
    d.ellipse(box, outline=track, width=round(w))
    if value:
        if value >= 0.999:
            d.ellipse(box, outline=colour, width=round(w))
        else:
            a, b = arc_span(value, r, w)
            if b > a:
                d.arc(box, a - 90, b - 90, fill=colour, width=round(w))
            for deg in (a, b):
                t = math.radians(deg - 90)
                x, y = c + r * math.cos(t), c + r * math.sin(t)
                d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=colour)
    return img.resize((size, size), Image.LANCZOS)


def bar(width: int, height: int, value: float | None, colour: str, track, bg) -> Image.Image:
    """An upright capsule filled from the bottom."""
    w, h = width * SS, height * SS
    img = Image.new("RGBA", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), w / 2, fill=track)
    if value:
        d.rounded_rectangle((0, h - max(w, h * value), w - 1, h - 1), w / 2, fill=colour)
    return img.resize((width, height), Image.LANCZOS)


def slider(width: int, height: int, knob: int, line: int, part: float, colour: str, track, bg, edge) -> Image.Image:
    """A level capsule filled from the left with a round white knob; `part` is 0 to 1."""
    w, h, k, n = width * SS, height * SS, knob * SS, line * SS
    img = Image.new("RGBA", (w, h), bg)
    d = ImageDraw.Draw(img)
    x, y = k / 2 + (w - k) * part, h / 2
    d.rounded_rectangle((0, y - n / 2, w - 1, y + n / 2), n / 2, fill=track)
    d.rounded_rectangle((0, y - n / 2, max(x, n), y + n / 2), n / 2, fill=colour)
    d.ellipse((x - k / 2, y - k / 2, x + k / 2 - 1, y + k / 2 - 1), fill="#ffffff", outline=edge, width=SS)
    return img.resize((width, height), Image.LANCZOS)
