import io
import json
import types

import pytest

from ai_battery import claude_usage as cu
from ai_battery.app import Widget

OK, EXPIRED, OFFLINE = ({"windows": []}, "", 0), (None, "expired", 2), (None, "offline", 1)


@pytest.fixture
def run(monkeypatch):
    """run([results of fetch in order]) -> (result, number of renewals); nothing real is called."""
    monkeypatch.setattr(cu, "_next_renewal", 0.0)
    monkeypatch.setattr(cu, "needs_login", lambda: False)
    monkeypatch.setattr(cu, "online", lambda: True)
    renewed = []
    monkeypatch.setattr(cu, "renew", lambda: renewed.append(1))

    def go(results, **kw):
        renewed.clear()
        left = list(results)
        monkeypatch.setattr(cu, "fetch", lambda: left.pop(0))
        return cu.fetch_renewing(**kw), len(renewed)
    return go


def test_expired_sign_in_is_renewed_and_read_again(run):
    assert run([EXPIRED, OK]) == (OK, 1)
    assert run([EXPIRED, OK]) == (OK, 1)  # it worked, so the next expiry is renewed at once


def test_no_renewal_when_it_works_or_is_offline(run):
    assert run([OK]) == (OK, 0)
    assert run([OFFLINE]) == (OFFLINE, 0)


def test_an_expired_sign_in_without_a_network_is_not_refused(run, monkeypatch):
    monkeypatch.setattr(cu, "online", lambda: False)
    assert run([EXPIRED]) == ((None, cu.OFFLINE, 1), 0)
    monkeypatch.setattr(cu, "online", lambda: True)
    assert run([EXPIRED, OK]) == (OK, 1)  # and it does not wait an hour once the network is back


def test_failed_renewal_waits_unless_you_ask(run):
    failed = (None, cu.RENEW_FAILED, 2)
    assert run([EXPIRED, EXPIRED]) == (failed, 1)
    assert run([EXPIRED]) == (failed, 0)
    assert run([EXPIRED, OK], force=True) == (OK, 1)


def test_renew_uses_the_sign_in_and_survives_a_missing_claude(monkeypatch):
    seen = {}

    def fake(args, **kw):
        seen.update(kw, args=args)
        raise FileNotFoundError
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(cu.subprocess, "run", fake)
    cu.renew()
    assert "ANTHROPIC_API_KEY" not in seen["env"] and "haiku" in seen["args"]


def test_alert_once_until_it_works_again():
    said = []
    w = types.SimpleNamespace(sign_in_needed=True, sign_in_told=False, settings={}, shown=lambda q: True,
                              notify=lambda *a: said.append(a), login_needed=False, login_asked_at=None)
    Widget.tell_sign_in(w); Widget.tell_sign_in(w)
    assert len(said) == 1
    w.sign_in_needed = False; Widget.tell_sign_in(w)
    w.sign_in_needed = True; Widget.tell_sign_in(w)
    assert len(said) == 2


@pytest.mark.parametrize("cred, needed", [
    (None, True),
    ({"claudeAiOauth": {"accessToken": "", "refreshToken": "", "expiresAt": 0, "loginEnded": "time_limit"}}, True),
    ({"claudeAiOauth": {"accessToken": "a", "refreshToken": "r", "expiresAt": 0}}, False),
])
def test_needs_login_when_no_refresh_token_is_left(monkeypatch, tmp_path, cred, needed):
    path = tmp_path / ".credentials.json"
    if cred is not None:
        path.write_text(json.dumps(cred), encoding="utf-8")
    monkeypatch.setattr(cu, "CRED", path)
    assert cu.needs_login() is needed


def test_ended_sign_in_is_not_renewed_in_vain(run, monkeypatch):
    monkeypatch.setattr(cu, "needs_login", lambda: True)
    assert run([EXPIRED]) == ((None, cu.LOGIN_NEEDED, 2), 0)
    assert run([EXPIRED], force=True) == ((None, cu.LOGIN_NEEDED, 2), 0)


def test_failed_renewal_logs_why(monkeypatch, caplog):
    said = b"Failed to authenticate: this login reached its time limit and cannot be renewed."
    monkeypatch.setattr(cu.subprocess, "run", lambda *a, **kw: types.SimpleNamespace(returncode=1, stdout=b"", stderr=said))
    with caplog.at_level("INFO", logger="ai_battery"):
        assert cu._ask("haiku")
    assert "time limit" in caplog.text


def test_login_window_opens_once_then_again_after_an_hour(monkeypatch):
    from ai_battery import app
    asked, now = [], [1000.0]
    monkeypatch.setattr(app.time, "monotonic", lambda: now[0])
    w = types.SimpleNamespace(sign_in_needed=True, login_needed=True, sign_in_told=False, login_asked_at=None,
                              login_dialog=None, logging_in=False, settings={}, shown=lambda q: True,
                              ask_login=lambda: asked.append(now[0]), notify=lambda *a: None)
    Widget.tell_sign_in(w); Widget.tell_sign_in(w)
    assert len(asked) == 1
    now[0] += app.LOGIN_REMIND_S
    Widget.tell_sign_in(w)
    assert len(asked) == 2
    w.sign_in_needed = False; Widget.tell_sign_in(w)   # reading works again: start over
    assert w.login_asked_at is None


MISSING = (1,b"There's an issue with the selected model (x). It may not exist or you may not have access to it.")


@pytest.fixture
def ask(monkeypatch, tmp_path):
    """ask({model: (exit code, stdout)}, ids in the model list or None) -> models tried, in order."""
    monkeypatch.setattr(cu, "PICKED", tmp_path / "models.json")
    monkeypatch.setattr(cu, "_token", lambda: ("test", ""))

    def go(answers, ids=None):
        tried = []

        def fake_run(args, **kw):
            tried.append(args[args.index("--model") + 1])
            code, out = answers.get(tried[-1], MISSING)
            return types.SimpleNamespace(returncode=code, stdout=out, stderr=b"")

        def fake_open(req, timeout):
            if ids is None:
                raise OSError
            return io.BytesIO(json.dumps({"data": [{"id": i} for i in ids]}).encode())
        monkeypatch.setattr(cu.subprocess, "run", fake_run)
        monkeypatch.setattr(cu.urllib.request, "urlopen", fake_open)
        cu.renew()
        return tried
    return go


def test_alias_is_enough_and_other_failures_do_not_change_the_model(ask):
    assert ask({"haiku": (0, b"ok")}) == ["haiku"]
    assert ask({"haiku": (1, b"Not logged in. Please run /login")}) == ["haiku"]


def test_missing_model_uses_the_newest_stable_one_for_a_day(ask, monkeypatch):
    ids = ["claude-haiku-7-preview", "claude-haiku-5-5", "claude-haiku-6-1", "claude-sonnet-8"]
    works = {"claude-haiku-6-1": (0, b"ok")}
    assert ask(works, ids) == ["haiku", "claude-haiku-6-1"]
    assert ask(works) == ["claude-haiku-6-1"]  # saved: no alias, no list
    later = cu.time.time() + cu.PICKED_FOR + 1
    monkeypatch.setattr(cu.time, "time", lambda: later)
    assert ask({"haiku": (0, b"ok")}) == ["haiku"]


def test_fixed_name_is_the_last_try(ask):
    assert ask({}) == ["haiku", cu.RENEW_MODEL_FIXED]  # no list
    assert ask({}, ["claude-haiku-6"]) == ["haiku", "claude-haiku-6", cu.RENEW_MODEL_FIXED]


def test_newest_stable():
    assert cu.newest_stable("haiku", ["claude-haiku-4-5-20251001", "claude-haiku-5"]) == "claude-haiku-5"
    assert cu.newest_stable("haiku", ["claude-haiku-9-20270101", "claude-haiku-10"]) == "claude-haiku-10"
    assert cu.newest_stable("haiku", ["claude-haiku-5-5-20260901", "claude-haiku-5-5"]) == "claude-haiku-5-5"
    assert cu.newest_stable("haiku", ["claude-haiku-6-beta", "claude-opus-6"]) is None
