import json
from datetime import datetime, timedelta, timezone

import pytest

from ai_battery import claude_usage, data

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Every file the widget touches lives in tmp_path, never the real ~/.claude."""
    for name in ("JAM_USAGE", "CLAUDE_USAGE", "JAM_CONFIG", "SETTINGS", "SAVED", "HISTORY", "AGY_MODELS", "STATUS"):
        monkeypatch.setattr(data, name, tmp_path / getattr(data, name).name)
    monkeypatch.setattr(claude_usage, "OUT", tmp_path / "claude-usage.json")
    monkeypatch.setattr(claude_usage, "CRED", tmp_path / ".credentials.json")
    return tmp_path


def test_jam_usage_reads_the_skill_file_and_refills_passed_windows():
    data.write_json(data.JAM_USAGE, {"at": "2026-12-10T20:50:00", "groups": [
        {"name": "Gemini Models", "windows": [
            {"window": "weekly", "remaining": 0.95, "resets_at": "2026-12-13T00:53:24Z"},
            {"window": "5h", "remaining": 0.2, "resets_at": "2026-12-10T11:00:00Z"}]},
        {"name": "Claude and GPT models", "windows": [{"window": "5h", "remaining": 0.1}]}]})
    u = data.jam_usage(NOW)
    assert u["windows"]["weekly"]["remaining"] == 0.95
    assert u["windows"]["5h"] == {"remaining": 1.0, "resets_at": None, "reset_passed": True}
    assert data.lowest(u) == 0.95


def test_claude_usage_and_missing_files():
    assert data.claude_usage(NOW) is None and data.jam_usage(NOW) is None
    data.write_json(data.CLAUDE_USAGE, {"at": "2026-12-10T11:30:00+00:00", "plan": "pro", "windows": [
        {"window": "5h", "remaining": 0.706, "resets_at": "2026-12-10T13:40:00.43+00:00"},
        {"window": "weekly", "remaining": 0.457, "resets_at": "2026-12-13T00:00:00+00:00"}]})
    u = data.claude_usage(NOW)
    assert u["age_min"] == 30 and data.lowest(u) == 0.457


def test_until():
    assert data.until(NOW + timedelta(hours=2, minutes=5), NOW) == "2시간 5분 뒤"
    assert data.until(NOW + timedelta(days=2, hours=13), NOW) == "2일 13시간 뒤"
    assert data.until(NOW + timedelta(minutes=7), NOW) == "7분 뒤"
    assert data.until(NOW - timedelta(minutes=1), NOW) == "곧"


def test_jam_picker_keeps_the_skills_keys_and_falls_back_like_the_skill():
    data.write_json(data.JAM_CONFIG, {"model": "Neon", "effort": "high", "models": data.KNOWN})
    cfg = data.set_jam(model="Carbon")
    assert json.loads(data.JAM_CONFIG.read_text(encoding="utf-8"))["models"] == data.KNOWN
    assert data.offered("Carbon", cfg["models"]) == ["low", "medium", "high"]
    cfg = data.set_jam(effort="xhigh")
    assert data.effective(cfg) == ("Carbon", "high")  # Carbon has no XHigh
    assert data.effective(data.set_jam(model="Helium")) == ("Helium", "xhigh")


def test_jam_config_defaults_without_a_file():
    cfg = data.jam_config()
    assert (cfg["model"], cfg["effort"]) == ("Neon", "high")
    assert data.family_of("Gemini 4 Neon (High)") == "Neon"


def test_claude_fetch_without_sign_in_says_so_and_sends_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(claude_usage.urllib.request, "urlopen", lambda *a, **k: called.append(a))
    saved, err, code = claude_usage.fetch()
    assert saved is None and code == 2 and "로그인" in err and not called


def test_claude_fetch_saves_remaining(monkeypatch, home):
    (home / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "test-token", "expiresAt": 9_999_999_999_000, "subscriptionType": "pro"}}), encoding="utf-8")

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return json.dumps({"five_hour": {"utilization": 29.0, "resets_at": "2026-12-10T13:40:00+00:00"},
                               "seven_day": {"utilization": 55.0, "utilization_precise": 54.3}}).encode()

    seen = {}
    def fake(req, timeout):
        seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
        return Resp()
    monkeypatch.setattr(claude_usage.urllib.request, "urlopen", fake)
    saved, err, code = claude_usage.fetch()
    assert code == 0 and seen["url"] == claude_usage.URL and seen["auth"] == "Bearer test-token"
    assert [w["remaining"] for w in saved["windows"]] == [0.71, 0.457]
    assert data.claude_usage()["plan"] == "pro"


def test_agy_claude_group_and_models():
    data.write_json(data.JAM_USAGE, {"at": "2026-12-10T20:50:00", "groups": [
        {"name": "Gemini Models", "windows": [{"window": "5h", "remaining": 0.9}]},
        {"name": "Claude and GPT models", "windows": [{"window": "weekly", "remaining": 0.71}]}]})
    assert data.ag_claude_usage(NOW)["windows"]["weekly"]["remaining"] == 0.71
    cfg = data.set_jam(model="Opus", effort="xhigh")
    assert data.offered("Opus", cfg["models"]) == ["low", "medium", "high"]
    assert data.display_name(cfg) == "Claude Opus (High)" and data.is_claude("Opus")
    assert data.family_of("Claude Sonnet 5.5 (Low)") == "Sonnet"


def test_saved_tokens():
    assert data.saved_tokens("2026-12-10") == {"today": 0, "total": 0, "calls": 0}
    data.write_json(data.SAVED, {"total": {"in": 123456, "out": 10, "calls": 3},
                                 "days": {"2026-12-10": {"in": 8608, "out": 182, "calls": 1}}})
    assert data.saved_tokens("2026-12-10") == {"today": 8608, "total": 123456, "calls": 3}
    assert (data.tokens(123456), data.tokens(8608)) == ("12.3만", "8,608")


def test_clamp_keeps_the_widget_inside_the_area():
    from ai_battery.app import clamp
    area = (0, 0, 2560, 1392)
    assert clamp(2500, 1380, 100, 44, area) == (2460, 1348)
    assert clamp(-50, -10, 100, 44, area) == (0, 0)
    assert clamp(300, 300, 100, 44, area) == (300, 300)


def test_model_names_of_any_version():
    new = {"model": "neon", "effort": "high", "models": ["Gemini Neon (High)", "Gemini Neon (Low)"]}
    assert data.offered("Neon", new["models"]) == ["low", "high"] and data.display_name(new) == "Gemini Neon (High)"
    both = {**new, "models": ["Gemini 5 Neon (High)", "Gemini 10 Neon (High)", "Gemini 11 Neon Preview (High)"]}
    assert data.display_name(both) == "Gemini 10 Neon (High)"
    assert data.family_of("Gemini 5.5 Carbon (High)") == data.family_of("Gemini Carbon") == "Carbon"


def test_models_come_from_agy(monkeypatch):
    said = ("Fetching available models...\ngemini-4-neon-high\tGemini Neon (High)\n"
            "gemini-helium-high\tGemini Helium (High)\ngemini-4-hydrogen-high\tGemini Hydrogen (High)\n"
            "gemini-x\tGemini Argon (Low)\ngemini-y\tGemini Argon Preview (Low)\n"
            "gemini-pro-orchestrator\tOrchestrator (Carbon)\nclaude-opus-5-5-low\tClaude Opus 5.5 (Low)\n")
    monkeypatch.setattr(data, "_agy", lambda *a: (said, ""))
    data.write_json(data.JAM_CONFIG, {"model": "neon", "models": ["Gemini 4 Hydrogen (High)"]})
    assert data.refresh_models() == ""
    models = data.jam_config()["models"]
    assert data.families(models, "Neon") == ["Neon", "Helium", "Opus", "Argon"]  # Hydrogen became Helium
    assert data.families(models, "Hydrogen") == ["Neon", "Helium", "Hydrogen", "Opus", "Argon"]
    assert data.read_json(data.JAM_CONFIG)["models"] == ["Gemini 4 Hydrogen (High)"]  # the skill's own
    for bad in (("", "agy를 찾지 못했어요"), ("Please sign in", "")):
        monkeypatch.setattr(data, "_agy", lambda *a, r=bad: r)
        assert data.refresh_models() and data.jam_config()["models"] == models  # the old list stays


def test_models_without_agy():
    assert data.families(data.jam_config()["models"], "Neon") == ["Neon", "Carbon", "Helium", "Opus", "Sonnet"]
