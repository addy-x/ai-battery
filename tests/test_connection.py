import json
import os
from types import SimpleNamespace

import pytest

from ai_battery import claude_usage as cu
from ai_battery import connection, data
from ai_battery.app import Widget
from ai_battery.connection import LOGIN, OFF, ON, Connection

SIGNED_IN = {"claudeAiOauth": {"accessToken": "a", "refreshToken": "r", "expiresAt": 0}}
ENDED = {"claudeAiOauth": {"accessToken": "", "refreshToken": "", "expiresAt": 0, "loginEnded": "time_limit"}}
GEMINI, AG = {"name": "Gemini Models", "windows": []}, {"name": "Claude and GPT models", "windows": []}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Nothing here reads the real files, runs agy or cmdkey, or uses the network."""
    for name in ("JAM_USAGE", "CLAUDE_USAGE", "SETTINGS", "STATUS", "AGY_MODELS"):
        monkeypatch.setattr(data, name, tmp_path / getattr(data, name).name)
    monkeypatch.setattr(cu, "CRED", tmp_path / ".credentials.json")
    monkeypatch.setattr(cu, "online", lambda *a: True)
    monkeypatch.setattr(data, "agy_saved_sign_in", lambda: True)
    monkeypatch.setattr(data, "agy_installed", lambda: True)
    return tmp_path


def sign_in(content=SIGNED_IN, at=1):
    cu.CRED.write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")
    os.utime(cu.CRED, ns=(at, at))


def usage(*groups, at="2026-12-10T09:00:00"):
    data.write_json(data.JAM_USAGE, {"at": at, "groups": list(groups)})


def test_nothing_is_connected_at_first():
    assert Connection().states() == {"gemini": OFF, "ag": OFF, "claude": OFF}


def test_claude_comes_with_a_sign_in_and_goes_with_it():
    c = Connection()
    sign_in({"mcpOAuth": {}})                    # of other programs, not of Claude
    assert c.states()["claude"] == OFF
    sign_in()                                    # the access token has expired: Claude Code renews it
    assert c.states()["claude"] == ON
    sign_in(ENDED)
    assert c.states()["claude"] == LOGIN
    sign_in("{half")                             # just being written
    assert c.states()["claude"] == LOGIN
    cu.CRED.unlink()
    assert c.states()["claude"] == OFF


def test_a_network_error_changes_nothing_and_a_refused_renewal_asks_for_a_sign_in():
    c = Connection()
    sign_in()
    c.claude_answered(1)
    assert c.states()["claude"] == ON
    c.claude_answered(2)
    assert c.states()["claude"] == LOGIN
    c.claude_answered(1)
    assert c.states()["claude"] == LOGIN
    sign_in(at=10**9)                            # signed in again
    assert c.states()["claude"] == ON


def test_agy_goes_by_its_last_answer(monkeypatch):
    c = Connection()
    usage(GEMINI)
    c.agy_answered("")
    assert c.states() == {"gemini": ON, "ag": OFF, "claude": OFF}
    usage(GEMINI, AG)
    assert c.states()["ag"] == ON
    c.agy_answered("agy models 결과가 없어요")      # e.g. no network
    assert c.states()["gemini"] == ON
    monkeypatch.setattr(cu, "online", lambda *a: False)
    c.agy_answered(data.AGY_SIGN_IN)             # without a network it may say that too
    assert c.states()["gemini"] == ON
    monkeypatch.setattr(cu, "online", lambda *a: True)
    c.agy_answered(data.AGY_SIGN_IN)
    assert c.states() == {"gemini": LOGIN, "ag": LOGIN, "claude": OFF}
    monkeypatch.setattr(data, "agy_saved_sign_in", lambda: False)
    c.agy_answered(data.AGY_SIGN_IN)             # signed out; the usage file is still there
    assert c.states() == {"gemini": OFF, "ag": OFF, "claude": OFF}
    c.agy_answered("")
    c.agy_answered(data.NO_AGY)
    assert c.states()["gemini"] == OFF


def test_a_newer_reading_by_the_skill_means_agy_is_signed_in():
    data.write_json(data.STATUS, {"at": "2026-12-10T09:00:00", "quotas": {"gemini": OFF}})
    usage(GEMINI, at="2026-12-10T08:00:00")
    assert Connection().states()["gemini"] == OFF
    usage(GEMINI, at="2026-12-10T09:30:00")
    assert Connection().states()["gemini"] == ON


def test_agy_is_asked_when_its_sign_in_comes_or_goes(monkeypatch):
    c = Connection()
    assert [c.agy_moved(), c.agy_moved()] == [False, False]
    monkeypatch.setattr(data, "agy_saved_sign_in", lambda: False)
    assert [c.agy_moved(), c.agy_moved()] == [True, False]
    c.agy = LOGIN                                # signing in again does not show from outside
    assert [c.agy_moved() for _ in range(connection.LOGIN_LOOKS)] == [False] * (connection.LOGIN_LOOKS - 1) + [True]


@pytest.mark.parametrize("said, err", [
    (("Please sign in to view available models. Launch the CLI without arguments to sign in.", ""), data.AGY_SIGN_IN),
    (("", data.AGY_SIGN_IN), data.AGY_SIGN_IN), (("", data.NO_AGY), data.NO_AGY), (("Fetching available models...", ""), None)])
def test_what_agy_says_without_a_sign_in(monkeypatch, said, err):
    monkeypatch.setattr(data, "_agy", lambda *a: said)
    for ask in (data.refresh_models, data.refresh_jam):
        assert ask() == err if err else ask() not in ("", data.AGY_SIGN_IN, data.NO_AGY)


def test_the_states_are_kept_for_peddy_and_the_next_start(monkeypatch):
    c, now = Connection(), [1000.0]
    monkeypatch.setattr(connection.time, "monotonic", lambda: now[0])
    states = {"gemini": LOGIN, "ag": OFF, "claude": ON}
    c.save(states)
    saved = data.read_json(data.STATUS)
    assert saved["quotas"] == states and saved["at"]
    assert (Connection().agy, Connection().claude) == (LOGIN, ON)
    data.STATUS.unlink()
    c.save(states)
    assert not data.STATUS.exists()              # nothing new
    now[0] += connection.SAVE_EVERY
    c.save(states)
    assert data.STATUS.exists()


def widget(states, hide=(), **more):
    w = SimpleNamespace(states=states, settings={"hide": list(hide)}, **more)
    for name in ("shown", "connected", "can_flip"):
        setattr(w, name, getattr(Widget, name).__get__(w))
    return w


def test_what_was_switched_off_stays_off():
    w = widget({"gemini": ON, "ag": OFF, "claude": LOGIN}, hide=["gemini"])
    assert w.connected() == ["claude"]
    assert not w.can_flip("claude") and w.can_flip("ag") and w.can_flip("gemini")   # the last one to be seen stays
    w.states["claude"] = OFF
    assert w.connected() == [] and w.settings == {"hide": ["gemini"]}


def test_a_new_connection_is_read_at_once():
    asked, now = [], {"gemini": OFF, "ag": OFF, "claude": OFF}
    w = widget(dict(now), sign_in_needed=False, login_needed=False, refresh_menu=lambda: asked.append("menu"),
               connection=SimpleNamespace(states=lambda: dict(now), save=lambda s: None),
               refresh_claude=lambda **k: asked.append("claude"), refresh_jam=lambda: asked.append("agy"))
    Widget.connect(w)
    assert asked == []
    now["claude"] = ON
    Widget.connect(w)
    assert asked == ["claude", "menu"] and w.connected() == ["claude"]
    now.update(gemini=ON, claude=LOGIN)
    Widget.connect(w)
    assert asked == ["claude", "menu", "agy", "menu"] and w.connected() == ["gemini", "claude"]
    w.sign_in_needed = True
    now["claude"] = OFF
    Widget.connect(w)
    assert not w.sign_in_needed and w.connected() == ["gemini"]


def test_no_window_or_alert_for_claude_that_was_never_connected(monkeypatch):
    w = SimpleNamespace(connection=Connection(), sign_in_needed=False, login_needed=False, after_refresh=None,
                        refresh_claude=None, root=SimpleNamespace(after=lambda *a: None))
    said = []
    w.background = lambda fn, done: said.append(fn())
    monkeypatch.setattr(cu, "fetch_renewing", lambda force: (None, cu.LOGIN_NEEDED, 2))
    Widget.refresh_claude(w)
    Widget.refresh_claude(w, schedule=False)
    assert said == ["", cu.NOT_SIGNED_IN] and not w.sign_in_needed and not w.login_needed
    sign_in(ENDED)
    Widget.refresh_claude(w)
    assert w.sign_in_needed and w.login_needed
