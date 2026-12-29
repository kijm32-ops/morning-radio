from __future__ import annotations

import re
import sys
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

_TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}
_TRANSIENT_MARKERS = (
    "service_unavailable",
    "high demand",
    "overloaded",
    "resource_exhausted",
    "deadline exceeded",
    "timed out",
    "rate limit",
)
_STATUS_IN_MESSAGE = re.compile(r"error code:\s*(\d{3})", re.IGNORECASE)
# 하루 한도 소진은 몇 초 뒤 재시도해도 풀리지 않고, 실패한 요청도 한도에 들어갈 수 있다.
_DAILY_QUOTA = re.compile(r"per day|daily|retry in \d+h", re.IGNORECASE)


def is_payment_required(exc: BaseException) -> bool:
    # Billing exhaustion belongs to the account, not a single model.
    text = str(exc).lower()
    return (getattr(exc, "status_code", None) == 402
            or bool(re.search(r"error code:\s*402", text))
            or "payment_required" in text
            or "prepayment credits are depleted" in text)


def is_daily_quota_exhausted(exc: BaseException) -> bool:
    return bool(_DAILY_QUOTA.search(str(exc)))


_MODEL_UNAVAILABLE = re.compile(
    r"no longer available|is not found for api version|model .*not found|not supported for", re.IGNORECASE
)


def is_model_unavailable(exc: BaseException) -> bool:
    """The model itself cannot be used (retired, renamed, not offered to this key).
    Retrying the same model is pointless, but another model may work."""
    status = getattr(exc, "status_code", None)
    text = str(exc)
    if status == 404 or re.search(r"error code:\s*404", text, re.IGNORECASE):
        return True
    return bool(_MODEL_UNAVAILABLE.search(text))


def is_transient(exc: BaseException) -> bool:
    """일시적인 서버/쿼터 오류인지 판단한다. 인증·요청 오류(4xx)와 하루 한도 소진은 재시도하지 않는다."""
    if is_payment_required(exc) or is_daily_quota_exhausted(exc):
        return False
    if "timeout" in type(exc).__name__.lower():
        return True
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status in _TRANSIENT_STATUS
    text = str(exc).lower()
    match = _STATUS_IN_MESSAGE.search(text)
    if match:
        return int(match.group(1)) in _TRANSIENT_STATUS
    return any(marker in text for marker in _TRANSIENT_MARKERS)


def call_with_retry(
    fn: Callable[[], T],
    *,
    label: str,
    attempts: int = 5,
    base_delay: float = 10.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt == attempts or not is_transient(exc):
                raise
            delay = base_delay * 2 ** (attempt - 1)
            print(
                f"[retry] {label}: {type(exc).__name__} (attempt {attempt}/{attempts}); "
                f"retrying in {delay:.0f}s",
                file=sys.stderr,
            )
            sleep(delay)
    raise AssertionError("unreachable")


def call_with_model_fallback(
    models: list[str],
    call: Callable[[str], T],
    *,
    label: str,
    attempts: int = 5,
    sleep: Callable[[float], None] = time.sleep,
    on_model: Callable[[str], None] | None = None,
) -> T:
    """Try each model in order. Moves to the next one when a model stays overloaded
    after retries, its daily quota is spent (quotas are per model) or the model is not
    available at all. Any other error is raised at once.

    When every model failed and at least one of them was only overloaded, that
    overload error is raised, so the caller can treat the run as "try later"."""
    if not models:
        raise ValueError("no models configured")
    transient: Exception | None = None
    for index, model in enumerate(models):
        try:
            result = call_with_retry(
                lambda: call(model), label=f"{label} [{model}]", attempts=attempts, sleep=sleep
            )
        except Exception as exc:
            if is_payment_required(exc):
                raise
            if not (is_transient(exc) or is_daily_quota_exhausted(exc) or is_model_unavailable(exc)):
                raise
            if is_transient(exc):
                transient = exc
            if index == len(models) - 1:
                if transient is not None and transient is not exc:
                    raise transient from exc
                raise
            print(
                f"[fallback] {label}: {model} unavailable ({type(exc).__name__}); "
                f"trying {models[index + 1]}",
                file=sys.stderr,
            )
            continue
        if on_model:
            on_model(model)
        return result
    raise AssertionError("unreachable")
