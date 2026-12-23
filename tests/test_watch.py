from datetime import datetime, timedelta, timezone

import pytest

from ai_battery import data, watch

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
T = NOW.timestamp()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "HISTORY", tmp_path / "history.json")


def usage(rem, window="5h", at=NOW, resets=NOW + timedelta(hours=3), passed=False):
    return {"windows": {window: {"remaining": rem, "resets_at": resets, "reset_passed": passed}}, "read_at": at}


def test_alerts_once_per_step_and_survive_a_restart():
    w = watch.Watch()
    assert w.update({"claude": usage(0.5)}, NOW) == []
    assert w.update({"claude": usage(0.29)}, NOW) == ["Claude (구독) 5시간 29% 남았어요 (3시간 0분 뒤 리셋)"]
    assert w.update({"claude": usage(0.28)}, NOW) == []
    w = watch.Watch()
    assert w.update({"claude": usage(0.28)}, NOW) == []
    assert len(w.update({"claude": usage(0.10)}, NOW)) == 1
    assert w.update({"claude": usage(1.0, resets=None, passed=True)}, NOW) == ["Claude (구독) 5시간 다시 찼어요 (100%)"]
    assert w.update({"claude": usage(1.0, resets=None, passed=True)}, NOW) == []


def test_missing_reading_changes_nothing():
    w = watch.Watch()
    w.update({"claude": usage(0.2)}, NOW)
    assert w.update({"claude": None}, NOW) == [] and w.levels == {"claude/5h": 1}


def test_stale_limits():
    assert not watch.stale("claude", {"age_min": 20}) and watch.stale("claude", {"age_min": 21})
    # read only when used, so an old reading is still right
    assert not watch.stale("gemini", {"age_min": 99999}) and not watch.stale("ag", {"age_min": 99999})
    assert watch.stale("claude", {"age_min": None}) and not watch.stale("claude", None)


def test_forecast_uses_the_recent_pace():
    w = watch.Watch()
    for m, rem in ((60, 0.8), (30, 0.6), (0, 0.4)):  # 40 points an hour -> 1 hour left, reset in 3
        w.update({"claude": usage(rem, at=NOW - timedelta(minutes=m))}, NOW)
    assert w.forecast("claude", NOW) == "이 속도면 5시간 몫이 1시간 0분 뒤 바닥나요"
    assert w.forecast("claude", NOW + timedelta(minutes=20)) == "이 속도면 5시간 몫이 40분 뒤 바닥나요"
    assert w.forecast("claude", NOW + timedelta(hours=2)) == ""  # reading too old
    assert w.forecast("gemini", NOW) == ""


def test_time_without_use_slows_the_gemini_pace():
    w = watch.Watch()
    far = NOW + timedelta(hours=4, minutes=30)
    for m, rem in ((30, 0.8), (0, 0.4)):
        w.update({"gemini": usage(rem, at=NOW - timedelta(minutes=m), resets=far)}, NOW)
    assert w.forecast("gemini", NOW) == "이 속도면 5시간 몫이 30분 뒤 바닥나요"
    assert w.forecast("gemini", NOW + timedelta(minutes=30)) == "이 속도면 5시간 몫이 1시간 0분 뒤 바닥나요"
    assert w.forecast("gemini", NOW + timedelta(hours=1)) == ""  # an hour without use


def test_no_forecast_when_it_lasts_until_the_reset_or_the_data_is_thin():
    reset = T + 1800
    assert watch.seconds_left([[T - 3600, 0.8, reset], [T, 0.4, reset]], "5h", T) is None
    far = T + 9000
    assert watch.seconds_left([[T - 60, 0.8, far], [T, 0.4, far]], "5h", T) is None       # one minute only
    assert watch.seconds_left([[T - 3600, 0.4, far], [T, 0.395, far]], "5h", T) is None   # hardly used
    assert watch.seconds_left([[T, 0.4, far]], "5h", T) is None


def test_pace_ignores_what_came_before_the_look_back():
    far = T + 4 * 3600
    old_idle = [[T - 7200, 1.0, far], [T - 3600, 1.0, far], [T, 0.5, far]]
    assert watch.seconds_left(old_idle, "5h", T) == pytest.approx(3600)


def test_samples_restart_on_a_new_window_and_stay_short_when_idle():
    s = []
    for i in range(5):
        assert watch.add_sample(s, T + i * 300, 0.5, T + 9000 + i)
    assert s == [[T, 0.5, T + 9000], [T + 1200, 0.5, T + 9004]]
    assert not watch.add_sample(s, T, 0.5, None)
    watch.add_sample(s, T + 1500, 0.9, T + 20000)
    assert len(s) == 1
