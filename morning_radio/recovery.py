"""Select a same-day episode without calling Gemini. GitHub Actions only."""
from __future__ import annotations

import argparse
from datetime import datetime, time, timezone
import json
import hashlib
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
WORKFLOW = "build-radio.yml"


def gh_json(route: str):
    return json.loads(subprocess.check_output(["gh", "api", route], text=True))


def step_succeeded(job, name):
    return any(step.get("name") == name and step.get("conclusion") == "success"
               for step in job.get("steps", []))


def choose_previous(runs, jobs_for, current_id, *, allow_regeneration=False):
    """A green skip is not delivery. An attempted build must not silently repeat.

    The caller downloads and verifies the selected artifact's KST date and
    completeness before publishing. API/list errors propagate (fail closed).
    """
    candidate = None
    attempted = False
    for run in sorted(runs, key=lambda r: (r["created_at"], r["id"]), reverse=True):
        if run["id"] == current_id or run["status"] != "completed":
            continue
        jobs = jobs_for(run["id"])
        for job in jobs:
            if job["name"] == "notify" and step_succeeded(job, "Send Kakao ready message"):
                return ("skip", None)
            if job["name"] != "build":
                continue
            if step_succeeded(job, "Build episode") or step_succeeded(job, "Recover previous episode"):
                if candidate is None:
                    candidate = run["id"]
            if any(step.get("name") == "Build episode" and step.get("conclusion") in
                   ("failure", "cancelled", "success", "timed_out")
                   for step in job.get("steps", [])):
                attempted = True
    if candidate is not None:
        return ("recover", candidate)
    if attempted and not allow_regeneration:
        return ("blocked", None)
    return ("generate", None)


def decide(repo: str, branch: str, current_id: int, *, morning: bool, allow_regeneration: bool):
    now = datetime.now(KST)
    if morning and now.time() < time(6, 37):
        return "early", None
    from urllib.parse import urlencode
    midnight = datetime.combine(now.date(), time.min, tzinfo=KST).astimezone(timezone.utc)
    query = urlencode({"branch": branch, "created": ">=" + midnight.isoformat(),
                       "per_page": 100})
    data = gh_json(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?{query}")
    if data["total_count"] > len(data["workflow_runs"]):
        raise RuntimeError("Incomplete same-day workflow history; will not regenerate")
    def jobs_for(run_id):
        payload = gh_json(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")
        if payload["total_count"] > len(payload["jobs"]):
            raise RuntimeError("Incomplete workflow job history")
        return payload["jobs"]
    return choose_previous(data["workflow_runs"], jobs_for, current_id,
                           allow_regeneration=allow_regeneration)


def verify_artifact(root: Path, today: str) -> str:
    """Never pass yesterday's or incomplete content to Pages or Kakao."""
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    plan = read(root / "output" / "episode-plan.json")
    if plan.get("date") != today:
        raise ValueError("Artifact is not today's KST episode")
    site = root / "public"
    meta = site / "episode.json"
    audio = site / "audio" / "today.mp3"
    index = site / "index.html"
    def digest(path):
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").digest()

    original = root / "output" / "morning-radio.mp3"
    manifest_path = root / "output" / "manifest.json"
    if all(p.is_file() and p.stat().st_size > 0 for p in (meta, audio, index, original, manifest_path)):
        data, manifest = read(meta), read(manifest_path)
        if (data.get("date") == manifest.get("date") == today
                and data.get("title") == manifest.get("title") == plan.get("title")
                and data.get("duration_seconds", 0) > 0
                and abs(data["duration_seconds"] - manifest.get("duration_seconds", 0)) < 0.1
                and digest(audio) == digest(original)):
            return "audio"
    text = root / "published-text" / "index.html"
    if text.is_file() and text.stat().st_size > 0 and today in text.read_text(encoding="utf-8"):
        return "text"
    raise ValueError("No complete, dated audio or text artifact; generation remains blocked")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    decision = sub.add_parser("decide")
    decision.add_argument("--morning", action="store_true")
    decision.add_argument("--allow-regeneration", action="store_true")
    verify = sub.add_parser("verify")
    verify.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.command == "verify":
        print(verify_artifact(args.root, datetime.now(KST).date().isoformat()))
    else:
        mode, run_id = decide(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REF_NAME"],
                              int(os.environ["GITHUB_RUN_ID"]), morning=args.morning,
                              allow_regeneration=args.allow_regeneration)
        print(f"mode={mode}")
        if run_id is not None:
            print(f"run_id={run_id}")


if __name__ == "__main__":
    main()
