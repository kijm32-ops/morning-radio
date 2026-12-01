import pytest

from morning_radio import main as main_module


class _Overloaded(Exception):
    status_code = 503


def test_temporary_failure_exits_with_try_later(monkeypatch):
    def fail():
        raise _Overloaded("Error code: 503 - service_unavailable")

    monkeypatch.setattr(main_module, "build", fail)
    assert main_module.main() == main_module.EXIT_TRY_LATER


def test_daily_quota_failure_is_raised(monkeypatch):
    def fail():
        raise Exception("Error code: 429 - limit: 20 requests per day. Please retry in 8h58m13s")

    monkeypatch.setattr(main_module, "build", fail)
    with pytest.raises(Exception, match="per day"):
        main_module.main()


def test_other_failure_is_raised(monkeypatch):
    def fail():
        raise RuntimeError("WORLD/MORNING/PTIS 소스가 모두 실패했습니다.")

    monkeypatch.setattr(main_module, "build", fail)
    with pytest.raises(RuntimeError):
        main_module.main()
