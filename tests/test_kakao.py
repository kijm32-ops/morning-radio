import pytest
import requests

from morning_radio import kakao


class _Resp:
    status_code = 200


def test_connect_timeout_is_retried(monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        if len(calls) < 3:
            raise requests.exceptions.ConnectTimeout("connect timed out")
        return _Resp()

    monkeypatch.setattr(kakao.requests, "post", post)
    slept = []
    assert isinstance(kakao._post("https://kauth.kakao.com/oauth/token", sleep=slept.append), _Resp)
    assert len(calls) == 3
    assert slept == list(kakao.CONNECT_RETRY_DELAYS[:2])


def test_gives_up_after_all_retries(monkeypatch):
    def post(url, **kwargs):
        raise requests.exceptions.ConnectionError("refused")

    monkeypatch.setattr(kakao.requests, "post", post)
    slept = []
    with pytest.raises(requests.exceptions.ConnectionError):
        kakao._post("https://x", sleep=slept.append)
    assert slept == list(kakao.CONNECT_RETRY_DELAYS)


def test_read_timeout_is_not_retried(monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        raise requests.exceptions.ReadTimeout("read timed out")

    monkeypatch.setattr(kakao.requests, "post", post)
    with pytest.raises(requests.exceptions.ReadTimeout):
        kakao._post("https://x", sleep=lambda s: pytest.fail("slept"))
    assert len(calls) == 1
