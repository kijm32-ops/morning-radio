from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import pytest

from morning_radio.sources import (
    KST,
    SourceError,
    _all_mail_folder,
    _latest_subject_message,
    _recent_headers,
    collect_from_directory,
)


def test_collect_from_directory(tmp_path: Path):
    (tmp_path / "world.txt").write_text("world", encoding="utf-8")
    (tmp_path / "morning.txt").write_text("morning", encoding="utf-8")
    docs = collect_from_directory(tmp_path)
    status = {doc.source: doc.status for doc in docs}
    assert status == {"world": "ok", "morning": "ok", "ptis": "failed"}


def _message(subject: str, age_hours: float, body: str = "body") -> bytes:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["Date"] = format_datetime(datetime.now(KST) - timedelta(hours=age_hours))
    msg.set_content(body)
    return msg.as_bytes()


class FakeImap:
    def __init__(self, messages: list[bytes], folders: list[bytes] | None = None):
        self.messages = messages
        self.folders = folders or []

    def list(self):
        return "OK", self.folders

    def search(self, charset, *criteria):
        self.criteria = criteria
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.messages)))]

    def fetch(self, message_set, parts):
        if isinstance(message_set, bytes):
            message_set = message_set.decode()
        first, _, last = message_set.partition(":")
        last = last or first
        out = []
        for number in range(int(first), int(last) + 1):
            raw = self.messages[number - 1]
            if "HEADER.FIELDS" in parts:
                head = raw.split(b"\n\n", 1)[0] + b"\n\n"
                out.append((f"{number} (BODY[HEADER.FIELDS]".encode(), head))
            else:
                out.append((f"{number} (BODY[]".encode(), raw))
            out.append(b")")
        return "OK", out


def test_all_mail_folder_uses_special_use_flag_not_name():
    client = FakeImap(
        [],
        folders=[
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren \\All) "/" "[Gmail]/&vPSwuNzVzNQ-"',
        ],
    )
    assert _all_mail_folder(client) == '"[Gmail]/&vPSwuNzVzNQ-"'


def test_all_mail_folder_missing_returns_none():
    assert _all_mail_folder(FakeImap([], folders=[b'(\\HasNoChildren) "/" "INBOX"'])) is None


def test_latest_message_skips_error_notices_and_old_mail():
    client = FakeImap(
        [
            _message("WORLD BRIEFING | 2026년 10월 4일", age_hours=60),
            _message("WORLD BRIEFING | 2026년 10월 5일", age_hours=20, body="real"),
            _message("WORLD BRIEFING 오류 | 2026년 10월 6일", age_hours=2),
        ]
    )
    headers = _recent_headers(client)
    hit = _latest_subject_message(client, headers, "WORLD BRIEFING", 36)
    assert hit.subject == "WORLD BRIEFING | 2026년 10월 5일"
    assert "real" in hit.message.get_payload(decode=True).decode()


def test_latest_message_raises_when_all_candidates_too_old():
    client = FakeImap([_message("[PTIS] 오늘의 특가 리포트", age_hours=100)])
    headers = _recent_headers(client)
    with pytest.raises(SourceError):
        _latest_subject_message(client, headers, "[PTIS]", 36)


def test_malformed_date_does_not_stop_collection():
    broken = _message("WORLD BRIEFING 깨진 날짜", 1).replace(
        b"Date: ", b"Date: not a date ", 1
    )
    good = _message("WORLD BRIEFING 정상", 2)
    client = FakeImap([good, broken])
    headers = _recent_headers(client)
    assert len(headers) == 2
    hit = _latest_subject_message(client, headers, "WORLD BRIEFING", 24)
    assert hit.subject == "WORLD BRIEFING 정상"


def test_today_only_rejects_yesterdays_eligible_mail(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 7, 6, 40, tzinfo=KST).astimezone(tz)

    monkeypatch.setattr("morning_radio.sources.datetime", FixedDateTime)
    message = EmailMessage()
    message["Subject"] = "[PTIS] 전날 리포트"
    message["Date"] = format_datetime(datetime(2026, 12, 6, 23, 50, tzinfo=KST))
    message.set_content("report")
    client = FakeImap([message.as_bytes()])
    headers = _recent_headers(client)
    assert _latest_subject_message(client, headers, "[PTIS]", 12).subject == message["Subject"]
    with pytest.raises(SourceError):
        _latest_subject_message(client, headers, "[PTIS]", 12, today_only=True)


def _morning_settings(monkeypatch):
    from morning_radio.config import Settings

    monkeypatch.setenv("SOURCE_MAX_AGE_HOURS", "12")
    monkeypatch.setenv("SOURCE_TODAY_ONLY", "1")
    monkeypatch.delenv("PTIS_MAX_AGE_HOURS", raising=False)
    return Settings.from_env()


def test_morning_edition_falls_back_to_yesterdays_ptis(monkeypatch):
    from morning_radio.sources import _find_source_message

    settings = _morning_settings(monkeypatch)
    client = FakeImap([_message("[PTIS] 어제", 20), _message("WORLD BRIEFING 어제", 20)])
    headers = _recent_headers(client)
    assert _find_source_message(client, headers, "ptis", "[PTIS]", settings).subject == "[PTIS] 어제"
    with pytest.raises(SourceError):
        _find_source_message(client, headers, "world", "WORLD BRIEFING", settings)


def test_todays_ptis_wins_over_yesterdays(monkeypatch):
    from morning_radio.sources import _find_source_message

    settings = _morning_settings(monkeypatch)
    client = FakeImap([_message("[PTIS] 어제", 20), _message("[PTIS] 오늘", 1)])
    headers = _recent_headers(client)
    assert _find_source_message(client, headers, "ptis", "[PTIS]", settings).subject == "[PTIS] 오늘"


def test_ptis_older_than_window_is_not_used(monkeypatch):
    from morning_radio.sources import _find_source_message

    settings = _morning_settings(monkeypatch)
    client = FakeImap([_message("[PTIS] 그저께", 40)])
    headers = _recent_headers(client)
    with pytest.raises(SourceError):
        _find_source_message(client, headers, "ptis", "[PTIS]", settings)


def test_header_search_is_bounded_by_date_not_count():
    from morning_radio.sources import _imap_date

    client = FakeImap([_message("WORLD BRIEFING", 1)])
    _recent_headers(client, 36)
    assert client.criteria[0] == "SINCE"
    expected = _imap_date(datetime.now(KST) - timedelta(hours=36, days=1))
    assert client.criteria[1] == expected
    assert _imap_date(datetime(2026, 3, 5)) == "05-Mar-2026"
