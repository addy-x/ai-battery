import os
from types import SimpleNamespace

import pytest

from ai_battery import opacity, ring, theme
from ai_battery.app import Widget, colour


def lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("t", [theme.LIGHT, theme.DARK], ids=lambda t: t.name)
def test_text_and_rings_are_readable(t):
    got = {n: contrast(getattr(t, n), t.bg) for n in ("gemini", "ag_claude", "claude", "warn", "low")}
    got["chip"] = contrast(t.text, t.fill)
    got["selected"] = contrast(t.on_accent, t.accent)
    assert min(got.values()) >= 4.5, got
    assert min(contrast(t.text, t.bg), contrast(t.muted, t.bg)) >= 7


def test_colour_turns_at_30_and_10_percent():
    t = theme.DARK
    assert [colour(t, v, t.claude) for v in (None, 0.31, 0.30, 0.10)] == [t.muted, t.claude, t.warn, t.low]


def test_round_ends_do_not_add_to_the_value():
    cap = ring.arc_span(0.5, 14, 4)[0]
    assert ring.arc_span(0.5, 14, 4) == (cap, 180 - cap)
    assert ring.arc_span(0.01, 14, 4) == (cap, cap)  # still one visible dot


def test_ring_is_filled_clockwise_from_the_top():
    img = ring.ring(40, 4, 0.5, "#ff0000", "#00ff00", "#000000")
    right, left = img.getpixel((37, 20)), img.getpixel((2, 20))
    assert right[0] > 200 and right[1] < 20
    assert left[1] > 200 and left[0] < 20
    assert img.getpixel((20, 20))[:3] == (0, 0, 0)


def test_a_picked_theme_wins_over_windows():
    assert theme.current("light") is theme.LIGHT and theme.current("dark") is theme.DARK
    assert theme.current("system") is theme.current()


@pytest.mark.parametrize("t,behind", [(theme.DARK, "#ffffff"), (theme.LIGHT, "#000000")], ids=["dark", "light"])
def test_the_number_is_readable_at_the_default_opacity(t, behind):
    through = 1 - opacity.DEFAULT / 100
    assert contrast(theme.mix(t.text, behind, through), theme.mix(t.bg, behind, through)) >= 4.5


def test_opacity_values():
    assert [opacity.valid(v) for v in (None, "x", -5, 0, 5, 83, "85%", 999, float("nan"))] == [70, 70, 0, 0, 5, 83, 85, 100, 70]
    assert [opacity.typed(v) for v in ("0", "8", "85", "85%", "", "101", "-80", "８０")] == [0, 8, 85, 85, None, None, None, None]


@pytest.mark.skipif(os.name != "nt", reason="asks Windows where the mouse is")
def test_a_widget_at_0_percent_leaves_space_alone():
    def over(percent, is_open=False):
        everywhere = (-100000, -100000, 100000, 100000)
        return Widget.pointer_over(SimpleNamespace(settings={}, rect=everywhere, open=is_open, opacity=lambda: percent))
    assert [over(0), over(1), over(0, is_open=True)] == [False, True, True]
