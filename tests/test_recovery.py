import json
from pathlib import Path
import pytest
from morning_radio.recovery import choose_previous, verify_artifact


def run(i, status="completed"):
    return {"id": i, "created_at": f"2026-12-28T21:{i:02d}:00Z", "status": status}


def job(name, step, outcome):
    return {"name": name, "steps": [{"name": step, "conclusion": outcome}]}


def select(history, jobs, **kwargs):
    return choose_previous(history, jobs.__getitem__, current_id=9, **kwargs)


def test_green_skip_does_not_count_as_delivery():
    assert select([run(1), run(9)], {1: [job("build", "Build episode", "skipped")]}) == ("generate", None)


def test_notify_failure_reuses_generated_episode_no_gemini():
    jobs = {1: [job("build", "Build episode", "success"), job("notify", "Send Kakao ready message", "failure")]}
    assert select([run(1), run(9)], jobs) == ("recover", 1)


def test_successful_send_prevents_duplicate_even_if_workflow_failed():
    jobs = {1: [job("build", "Build episode", "success"), job("notify", "Send Kakao ready message", "success")]}
    assert select([run(1)], jobs) == ("skip", None)


def test_recovered_episode_is_recoverable():
    assert select([run(1)], {1: [job("build", "Recover previous episode", "success")]}) == ("recover", 1)


def test_previous_attempt_without_complete_output_blocks_automatic_generation():
    jobs = {1: [job("build", "Build episode", "failure")]}
    assert select([run(1)], jobs) == ("blocked", None)
    assert select([run(1)], jobs, allow_regeneration=True) == ("generate", None)


def test_recovery_job_no_longer_exists_or_api_failure_is_not_a_new_build():
    with pytest.raises(KeyError):
        select([run(1)], {})


def put(root: Path, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, dict):
        path.write_text(json.dumps(value), encoding="utf-8")
    else:
        path.write_text(value, encoding="utf-8")


def test_artifact_validated_by_date_title_and_audio(tmp_path):
    plan = {"date": "2026-12-29", "title": "Morning"}
    put(tmp_path, "output/episode-plan.json", plan)
    put(tmp_path, "public/episode.json", {**plan, "duration_seconds": 920})
    put(tmp_path, "public/index.html", "ok")
    put(tmp_path, "public/audio/today.mp3", "fixture")
    put(tmp_path, "output/morning-radio.mp3", "fixture")
    put(tmp_path, "output/manifest.json", {**plan, "duration_seconds": 920})
    assert verify_artifact(tmp_path, "2026-12-29") == "audio"
    with pytest.raises(ValueError, match="not today's"):
        verify_artifact(tmp_path, "2026-12-30")


def test_missing_or_wrong_audio_fails_closed(tmp_path):
    put(tmp_path, "output/episode-plan.json", {"date": "2026-12-29", "title": "Morning"})
    put(tmp_path, "public/episode.json", {"date": "2026-12-29", "title": "Other", "duration_seconds": 920})
    put(tmp_path, "public/index.html", "ok")
    put(tmp_path, "public/audio/today.mp3", "fixture")
    with pytest.raises(ValueError, match="No complete"):
        verify_artifact(tmp_path, "2026-12-29")


def test_text_fallback_reuses_script_without_tts(tmp_path):
    put(tmp_path, "output/episode-plan.json", {"date": "2026-12-29", "title": "Morning"})
    put(tmp_path, "published-text/index.html", "Morning 2026-12-29")
    assert verify_artifact(tmp_path, "2026-12-29") == "text"

def test_corrupt_audio_fails_closed(tmp_path):
    plan = {"date": "2026-12-29", "title": "Morning"}
    put(tmp_path, "output/episode-plan.json", plan)
    put(tmp_path, "public/episode.json", {**plan, "duration_seconds": 920})
    put(tmp_path, "output/manifest.json", {**plan, "duration_seconds": 920})
    put(tmp_path, "public/index.html", "ok")
    put(tmp_path, "public/audio/today.mp3", "damaged")
    put(tmp_path, "output/morning-radio.mp3", "original")
    with pytest.raises(ValueError, match="No complete"):
        verify_artifact(tmp_path, "2026-12-29")
