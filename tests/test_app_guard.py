from types import SimpleNamespace


def test_poll_keeps_going_after_an_error():
    from ai_battery.app import POLL_MS, Widget
    later = []

    def broken():
        raise RuntimeError("bad round")

    fake = SimpleNamespace(_poll=broken, root=SimpleNamespace(after=lambda ms, fn: later.append((ms, fn))))
    fake.poll = lambda: Widget.poll(fake)
    Widget.poll(fake)
    assert later and later[0][0] == POLL_MS


def test_redraw_keeps_going_after_an_error():
    from ai_battery.app import REDRAW_MS, Widget
    later = []

    def broken():
        raise ValueError("bad file")

    fake = SimpleNamespace(notify=None, space=None, draw=broken,
                           root=SimpleNamespace(after=lambda ms, fn: later.append((ms, fn))))
    fake.tick = lambda: Widget.tick(fake)
    Widget.tick(fake)
    assert later and later[0][0] == REDRAW_MS
