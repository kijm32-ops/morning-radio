from __future__ import annotations

import os
from dataclasses import dataclass


def _list_env(name: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in os.getenv(name, "").split(",") if item.strip())


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    return int(raw)


# Tried after the models named in DIRECTOR_FALLBACK_MODELS / TTS_FALLBACK_MODELS,
# so a stale variable (e.g. a retired model) cannot end the chain early.
DEFAULT_DIRECTOR_FALLBACK_MODELS = (
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
DEFAULT_TTS_FALLBACK_MODELS = (
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gmail_user: str
    gmail_app_password: str
    world_subject: str
    morning_subject: str
    ptis_subject: str
    source_max_age_hours: int
    ptis_max_age_hours: int
    source_wait_minutes: int
    required_sources: tuple[str, ...]
    director_model: str
    tts_model: str
    director_fallback_models: tuple[str, ...]
    director_thinking_level: str
    tts_fallback_models: tuple[str, ...]
    voice_a: str
    voice_b: str
    target_minutes: int
    kakao_rest_api_key: str
    kakao_client_secret: str
    kakao_token_encryption_key: str
    player_base_url: str
    source_today_only: bool = False
    free_only: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        free_only = os.getenv("RADIO_FREE_ONLY") == "1"
        key_name = "MORNING_RADIO_FREE_API_KEY" if free_only else "GEMINI_API_KEY"
        return cls(
            gemini_api_key=os.getenv(key_name, "").strip(),
            free_only=free_only,
            gmail_user=os.getenv("GMAIL_USER", "").strip(),
            gmail_app_password=os.getenv("GMAIL_APP_PASSWORD", "").strip(),
            world_subject=os.getenv("WORLD_SUBJECT", "WORLD BRIEFING").strip(),
            morning_subject=os.getenv("MORNING_SUBJECT", "모닝 브리핑").strip(),
            ptis_subject=os.getenv("PTIS_SUBJECT", "[PTIS]").strip(),
            source_max_age_hours=_int_env("SOURCE_MAX_AGE_HOURS", 36),
            # PTIS often arrives after the morning build (GitHub cron runs late), so
            # yesterday's mail is allowed. The newest mail is used, so today's wins.
            ptis_max_age_hours=_int_env("PTIS_MAX_AGE_HOURS", 36),
            source_today_only=os.getenv("SOURCE_TODAY_ONLY") == "1",
            source_wait_minutes=_int_env("SOURCE_WAIT_MINUTES", 0),
            required_sources=_list_env("REQUIRED_SOURCES") or ("world", "morning"),
            director_model="gemini-3.8-flash" if free_only else os.getenv("DIRECTOR_MODEL", "gemini-3.8-flash").strip(),
            tts_model="gemini-3.8-flash-tts" if free_only else os.getenv("TTS_MODEL", "gemini-3.8-flash-tts").strip(),
            director_fallback_models=_list_env("DIRECTOR_FALLBACK_MODELS"),
            director_thinking_level=os.getenv("DIRECTOR_THINKING_LEVEL", "high").strip(),
            tts_fallback_models=_list_env("TTS_FALLBACK_MODELS"),
            voice_a=os.getenv("VOICE_A", "Puck").strip(),
            voice_b=os.getenv("VOICE_B", "Kore").strip(),
            target_minutes=_int_env("TARGET_MINUTES", 18),
            kakao_rest_api_key=os.getenv("KAKAO_REST_API_KEY", "").strip(),
            kakao_client_secret=os.getenv("KAKAO_CLIENT_SECRET", "").strip(),
            kakao_token_encryption_key=os.getenv("KAKAO_TOKEN_ENCRYPTION_KEY", "").strip(),
            player_base_url=os.getenv(
                "PLAYER_BASE_URL",
                "https://kijm32-ops.github.io/morning-radio/",
            ).strip(),
        )

    @property
    def director_models(self) -> list[str]:
        if self.free_only:
            return ["gemini-3.8-flash"]
        return _unique(
            [self.director_model, *self.director_fallback_models, *DEFAULT_DIRECTOR_FALLBACK_MODELS]
        )

    @property
    def tts_models(self) -> list[str]:
        if self.free_only:
            return ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
        return _unique([self.tts_model, *self.tts_fallback_models, *DEFAULT_TTS_FALLBACK_MODELS])


def _unique(models: list[str]) -> list[str]:
    return list(dict.fromkeys(m for m in models if m))
