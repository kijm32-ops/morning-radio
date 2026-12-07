from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable

import requests

from .config import Settings
from .kakao_auth import load_refresh_token, store_refresh_token
from .models import EpisodePlan


class KakaoError(RuntimeError):
    pass


# Run 47738309195: the token request to kauth.kakao.com hit a connect timeout and
# the whole delivery failed. A connection that never opened did not reach Kakao,
# so sending it again is safe; errors after the request was sent are not retried.
CONNECT_RETRY_DELAYS = (5.0, 15.0, 30.0)


def _post(
    url: str,
    *,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs,
) -> requests.Response:
    for attempt, delay in enumerate((*CONNECT_RETRY_DELAYS, None), start=1):
        try:
            return requests.post(url, **kwargs)
        except requests.exceptions.ConnectionError as exc:
            if delay is None or isinstance(exc, requests.exceptions.ReadTimeout):
                raise
            print(
                f"[kakao] {url}: {type(exc).__name__} (attempt {attempt}); retrying in {delay:.0f}s",
                file=sys.stderr,
            )
            sleep(delay)
    raise AssertionError("unreachable")


def _access_token(settings: Settings) -> str:
    if not settings.kakao_rest_api_key or not settings.kakao_token_encryption_key:
        raise KakaoError("KAKAO_REST_API_KEY / KAKAO_TOKEN_ENCRYPTION_KEY가 필요합니다.")

    refresh_token = load_refresh_token(settings.kakao_token_encryption_key)
    if not refresh_token:
        raise KakaoError("data/kakao_auth.json이 없습니다. setup_kakao.py를 먼저 실행하세요.")

    data = {
        "grant_type": "refresh_token",
        "client_id": settings.kakao_rest_api_key,
        "refresh_token": refresh_token,
    }
    if settings.kakao_client_secret:
        data["client_secret"] = settings.kakao_client_secret

    response = _post("https://kauth.kakao.com/oauth/token", data=data, timeout=20)
    response.raise_for_status()
    payload = response.json()
    token = payload.get("access_token")
    if not token:
        raise KakaoError("Kakao token 응답에 access_token이 없습니다.")

    rotated = payload.get("refresh_token")
    if rotated:
        if not isinstance(rotated, str):
            raise KakaoError("Kakao가 잘못된 refresh_token 형식을 반환했습니다.")
        store_refresh_token(rotated, settings.kakao_token_encryption_key)

    return token


def send_ready_message(
    settings: Settings,
    plan: EpisodePlan,
    player_url: str | None = None,
    *,
    text_edition: bool = False,
) -> None:
    url = (player_url or settings.player_base_url).strip()
    if not url:
        raise KakaoError("PLAYER_BASE_URL이 필요합니다.")

    token = _access_token(settings)
    description = (
        f"{plan.teaser}\n"
        f"약 {plan.target_minutes}분 · 오늘의 핵심 이야기 {len(plan.segments)}개"
    )
    heading = "🎙️ 오늘 아침 AI RADIO가 준비됐습니다."
    button = "▶ 출근길에 듣기"
    if text_edition:
        heading = "오늘 MORNING RADIO 대본이 준비됐습니다. 오디오 생성이 지연됐습니다."
        description = plan.teaser
        button = "오늘 대본 읽기"
    template = {
        "object_type": "text",
        "text": f"{heading}\n\n{plan.title}\n{description}",
        "link": {"web_url": url, "mobile_web_url": url},
        "button_title": button,
    }
    response = _post(
        "https://kapi.kakao.com/v2/api/talk/memo/default/send",
        headers={"Authorization": f"Bearer {token}"},
        data={"template_object": json.dumps(template, ensure_ascii=False)},
        timeout=20,
    )
    response.raise_for_status()
    if response.json().get("result_code") != 0:
        raise KakaoError(f"Kakao message 실패: {response.text}")
