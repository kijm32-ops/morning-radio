import pytest

from morning_radio.config import (
    DEFAULT_DIRECTOR_FALLBACK_MODELS,
    DEFAULT_TTS_FALLBACK_MODELS,
    Settings,
)
from morning_radio.retry import call_with_model_fallback


class _Err(Exception):
    def __init__(self, status_code, message="error"):
        super().__init__(f"Error code: {status_code} - {message}")
        self.status_code = status_code


def _no_sleep(_):
    pass


def test_falls_back_when_overloaded():
    calls = []

    def call(model):
        calls.append(model)
        if model == "a":
            raise _Err(503, "high demand")
        return f"ok:{model}"

    used = []
    result = call_with_model_fallback(["a", "b"], call, label="t", attempts=2, sleep=_no_sleep, on_model=used.append)
    assert result == "ok:b"
    assert calls == ["a", "a", "b"]
    assert used == ["b"]


def test_falls_back_on_daily_quota_without_retrying():
    calls = []

    def call(model):
        calls.append(model)
        if model == "a":
            raise _Err(429, "limit: 20 requests per day. Please retry in 8h58m13s")
        return "ok"

    assert call_with_model_fallback(["a", "b"], call, label="t", sleep=_no_sleep) == "ok"
    assert calls == ["a", "b"]


def test_other_errors_do_not_fall_back():
    def call(model):
        raise _Err(400, "bad request")

    with pytest.raises(_Err):
        call_with_model_fallback(["a", "b"], call, label="t", sleep=_no_sleep)


def test_last_model_error_is_raised():
    def call(model):
        raise _Err(503, "high demand")

    with pytest.raises(_Err):
        call_with_model_fallback(["a", "b"], call, label="t", attempts=1, sleep=_no_sleep)


def test_settings_model_lists(monkeypatch):
    monkeypatch.setenv("DIRECTOR_MODEL", "main")
    monkeypatch.setenv("DIRECTOR_FALLBACK_MODELS", " x, main ,y,, ")
    monkeypatch.delenv("TTS_FALLBACK_MODELS", raising=False)
    settings = Settings.from_env()
    assert settings.director_models[:3] == ["main", "x", "y"]
    assert settings.director_models[3:] == [
        m for m in DEFAULT_DIRECTOR_FALLBACK_MODELS if m not in ("main", "x", "y")
    ]
    assert settings.tts_models == [settings.tts_model, *DEFAULT_TTS_FALLBACK_MODELS]


def test_thinking_level_only_for_main_model(monkeypatch):
    from morning_radio.director import _generation_config

    monkeypatch.setenv("DIRECTOR_MODEL", "main")
    monkeypatch.setenv("DIRECTOR_THINKING_LEVEL", "medium")
    settings = Settings.from_env()
    assert _generation_config(settings, "main") == {"thinking_level": "medium"}
    assert _generation_config(settings, "lite") == {}


def test_retired_model_is_skipped():
    calls = []

    def call(model):
        calls.append(model)
        if model == "old":
            raise _Err(404, "This model models/old is no longer available to new users.")
        return f"ok:{model}"

    assert call_with_model_fallback(["old", "new"], call, label="t", sleep=_no_sleep) == "ok:new"
    assert calls == ["old", "new"]


def test_overload_is_reported_when_last_model_is_retired():
    """Run 47233960467: three models overloaded, then a retired model. The run must
    end as "overloaded" (try later), not as a hard failure."""

    def call(model):
        if model == "old":
            raise _Err(404, "no longer available")
        raise _Err(503, "high demand")

    with pytest.raises(_Err) as info:
        call_with_model_fallback(["a", "b", "old"], call, label="t", attempts=1, sleep=_no_sleep)
    assert info.value.status_code == 503


def test_payment_required_is_terminal_even_with_quota_words():
    calls = []
    def call(model):
        calls.append(model)
        raise _Err(402, "prepayment credits are depleted; daily rate limit")
    with pytest.raises(_Err):
        call_with_model_fallback(["a", "b"], call, label="t", sleep=lambda _: pytest.fail("retried"))
    assert calls == ["a"]


def test_free_mode_never_uses_old_key_or_configured_paid_models(monkeypatch):
    monkeypatch.setenv("RADIO_FREE_ONLY", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "old-test-key")
    monkeypatch.delenv("MORNING_RADIO_FREE_API_KEY", raising=False)
    monkeypatch.setenv("DIRECTOR_MODEL", "unapproved")
    monkeypatch.setenv("DIRECTOR_FALLBACK_MODELS", "unapproved")
    monkeypatch.setenv("TTS_MODEL", "unapproved")
    monkeypatch.setenv("TTS_FALLBACK_MODELS", "unapproved")
    cfg = Settings.from_env()
    assert cfg.gemini_api_key == ""
    assert cfg.director_models == ["gemini-3.8-flash"]
    assert cfg.tts_models == ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
    monkeypatch.setenv("MORNING_RADIO_FREE_API_KEY", "free-test-key")
    assert Settings.from_env().gemini_api_key == "free-test-key"

def test_free_tts_paces_and_stops_at_ten_requests():
    from morning_radio.tts import FreeTTSBudget, TTSError
    t = [0.]
    def sleep(seconds):
        t[0] += seconds
    budget = FreeTTSBudget(clock=lambda: t[0], sleep=sleep)
    for _ in range(10):
        budget.before_request("flash-tts")
    assert t[0] == 9 * 21
    with pytest.raises(TTSError, match="10 requests"):
        budget.before_request("flash-tts")
    budget.before_request("lite-tts")
    assert budget.counts == {"flash-tts": 10, "lite-tts": 1}
