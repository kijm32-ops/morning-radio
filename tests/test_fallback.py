import pytest

from morning_radio.config import Settings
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
    assert settings.director_models == ["main", "x", "y"]
    assert settings.tts_models == [settings.tts_model]


def test_thinking_level_only_for_main_model(monkeypatch):
    from morning_radio.director import _generation_config

    monkeypatch.setenv("DIRECTOR_MODEL", "main")
    monkeypatch.setenv("DIRECTOR_THINKING_LEVEL", "medium")
    settings = Settings.from_env()
    assert _generation_config(settings, "main") == {"thinking_level": "medium"}
    assert _generation_config(settings, "lite") == {}
