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


def _doc(source, status):
    from datetime import datetime

    from morning_radio.models import SourceDocument

    return SourceDocument(
        source=source, title=source, captured_at=datetime.now(), status=status, text="x", origin="t"
    )


def _settings(monkeypatch, wait):
    from morning_radio.config import Settings

    monkeypatch.setenv("SOURCE_WAIT_MINUTES", str(wait))
    monkeypatch.delenv("REQUIRED_SOURCES", raising=False)
    return Settings.from_env()


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_waits_until_required_sources_arrive(monkeypatch):
    rounds = [
        [_doc("world", "ok"), _doc("morning", "failed"), _doc("ptis", "failed")],
        [_doc("world", "ok"), _doc("morning", "ok"), _doc("ptis", "failed")],
    ]
    clock = _Clock()
    result = main_module.collect_waiting_for_required(
        lambda: rounds.pop(0), _settings(monkeypatch, 20), sleep=clock.sleep, clock=clock
    )
    assert [d.status for d in result] == ["ok", "ok", "failed"]
    assert clock.now == main_module.SOURCE_POLL_SECONDS


def test_gives_up_waiting_after_deadline(monkeypatch):
    calls = []
    clock = _Clock()

    def collect():
        calls.append(clock.now)
        return [_doc("world", "ok"), _doc("morning", "failed")]

    result = main_module.collect_waiting_for_required(
        collect, _settings(monkeypatch, 10), sleep=clock.sleep, clock=clock
    )
    assert result[1].status == "failed"
    assert clock.now <= 10 * 60
    assert calls == [0, 120, 240, 360, 480, 600]


def test_no_wait_by_default(monkeypatch):
    calls = []

    def collect():
        calls.append(1)
        return [_doc("world", "failed")]

    main_module.collect_waiting_for_required(
        collect, _settings(monkeypatch, 0), sleep=lambda s: pytest.fail("slept")
    )
    assert calls == [1]
