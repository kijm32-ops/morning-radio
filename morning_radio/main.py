from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv

from .audio import combine_to_mp3, duration_seconds
from .config import Settings
from .director import build_episode_plan
from .models import SourceDocument
from .player import build_player_site, build_text_edition
from .retry import is_transient
from .sources import collect_from_directory, collect_from_gmail
from .tts import synthesize_segments


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a MORNING RADIO episode")
    parser.add_argument("--source-mode", choices=["gmail", "directory"], default="gmail")
    parser.add_argument("--source-dir", type=Path, default=Path("data/inbox"))
    parser.add_argument("--work-dir", type=Path, default=Path("output"))
    parser.add_argument("--public-dir", type=Path, default=Path("public"))
    parser.add_argument("--text-fallback-dir", type=Path)
    parser.add_argument("--plan-only", action="store_true")
    return parser.parse_args()


# sysexits EX_TEMPFAIL: the workflow waits and runs the build again on this code.
EXIT_TRY_LATER = 75


def main() -> int:
    try:
        return build()
    except Exception as exc:
        if not is_transient(exc):
            raise
        print(
            f"[main] temporary failure after retries: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return EXIT_TRY_LATER


SOURCE_POLL_SECONDS = 120


def collect_waiting_for_required(
    collect: Callable[[], list[SourceDocument]],
    settings: Settings,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[SourceDocument]:
    """Collect sources, and while a required one (today's briefing mail) has not
    arrived yet, check again every few minutes for up to SOURCE_WAIT_MINUTES."""
    deadline = clock() + settings.source_wait_minutes * 60
    while True:
        sources = collect()
        missing = [
            item.source
            for item in sources
            if item.source in settings.required_sources and item.status == "failed"
        ]
        if not missing or clock() + SOURCE_POLL_SECONDS > deadline:
            return sources
        print(
            f"[source] waiting for {', '.join(missing)}; checking again in {SOURCE_POLL_SECONDS}s",
            file=sys.stderr,
        )
        sleep(SOURCE_POLL_SECONDS)


def build() -> int:
    load_dotenv()
    args = parse_args()
    settings = Settings.from_env()

    if settings.free_only and not settings.gemini_api_key:
        raise RuntimeError("MORNING_RADIO_FREE_API_KEY is required in free-only mode")

    if args.source_mode == "gmail":
        sources = collect_waiting_for_required(lambda: collect_from_gmail(settings), settings)
    else:
        sources = collect_from_directory(args.source_dir)
    for item in sources:
        print(f"[source] {item.source}: {item.status}" + (f" - {item.text}" if item.status == "failed" else ""))
    ok_sources = [item for item in sources if item.status != "failed"]
    if not ok_sources:
        raise RuntimeError("WORLD/MORNING/PTIS 소스가 모두 실패했습니다.")

    args.work_dir.mkdir(parents=True, exist_ok=True)
    plan = build_episode_plan(settings, sources)
    plan_path = args.work_dir / "episode-plan.json"
    plan_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    if args.plan_only:
        print(plan_path)
        return 0

    if args.text_fallback_dir:
        build_text_edition(plan, args.text_fallback_dir)

    segment_paths = synthesize_segments(settings, plan, args.work_dir / "segments")
    mp3_path = combine_to_mp3(segment_paths, args.work_dir / "morning-radio.mp3")
    build_player_site(plan, sources, mp3_path, args.public_dir)

    actual_duration = duration_seconds(mp3_path)
    if actual_duration < 900:
        print(f"[duration] target 900s, actual {actual_duration:.1f}s; short episode (no automatic regeneration)", file=sys.stderr)
    manifest = {
        "title": plan.title,
        "date": plan.date,
        "duration_seconds": actual_duration,
        "minimum_duration_met": actual_duration >= 900,
        "sources": {item.source: item.status for item in sources},
        "mp3": str(mp3_path),
        "public": str(args.public_dir),
    }
    (args.work_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
