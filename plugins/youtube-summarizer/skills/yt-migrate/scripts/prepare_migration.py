#!/usr/bin/env python3
"""Turn an old summary page's store into Pod TLDR tool calls.

Usage: prepare_migration.py <store-dir> [--skip-file FILE]

<store-dir> is where `ArtifactData` saved the old page's documents with
`out_dir`: one JSON file per document under `videos/` and, if it has one,
`queue/`. --skip-file lists YouTube video ids already in the Pod TLDR library,
one per line; those are left out.

Prints one JSON object:

  {"summaries": [{"video_id", "item", "title", "summary"}],
   "queue": [{"video_id", "item", "resummarize"?}],
   "skipped": [{"video_id", "reason"}]}

Each `summaries` entry is the `item` and `summary` arguments of one
save_summary call; each `queue` entry is the `link` (and `resummarize`, when
present) of one enqueue call. Make the save_summary calls first.

Two document shapes are read:
  - the library page (videos/<id> with `summary.bottomLine`, `keyIdeas`,
    `timeline`, and `source` for the channel), plus its `queue/<id>`
    documents for links still waiting;
  - the older plugin page (videos/<id> with `status`, `tldr`, `highlights`,
    `takeaways`), where documents that are not `done` are still queued. A
    queued one that still has its earlier summary ("Summarize again" or a
    retry) is copied and queued again with `resummarize`.

Nothing here talks to the network. Text from the store is passed through as
data; the server trims text to its limits. Values the server would refuse
outright (a duration over MAX_DURATION_SECONDS, a language tag over 35
characters) are dropped.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TIME_RE = re.compile(r"^(?:\d{1,2}:)?\d{1,2}:\d{2}$")
LANG_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
RATINGS = ("watch", "skim", "skip")
MAX_DURATION_SECONDS = 864000  # SummaryInput.durationSeconds in the server
MAX_LANGUAGE = 35
WAITING = (
    "pending",
    "queued",
    "processing",
    "failed",
    "needs_local",
    "processing_local",
)


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def clock(seconds: Any) -> str:
    """Whole seconds as M:SS or H:MM:SS; empty if not a usable number."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return ""
    s = int(seconds)
    if s < 0:
        return ""
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def from_library_page(doc: dict[str, Any]) -> dict[str, Any] | None:
    s = doc.get("summary")
    if not isinstance(s, dict):
        return None
    key_ideas = [
        {"idea": text(r.get("idea")), "detail": text(r.get("detail"))}
        for r in items(s.get("keyIdeas"))
        if isinstance(r, dict) and (text(r.get("idea")) or text(r.get("detail")))
    ]
    timeline = []
    for r in items(s.get("timeline")):
        if not isinstance(r, dict) or not text(r.get("topic")):
            continue
        t = text(r.get("time"))
        timeline.append(
            {"time": t if TIME_RE.match(t) else "", "topic": text(r.get("topic"))}
        )
    rating = text(s.get("rating")).lower()
    summary: dict[str, Any] = {
        "bottomLine": text(s.get("bottomLine")),
        "rating": rating if rating in RATINGS else None,
        "verdict": text(s.get("verdict")),
        "flags": [text(f) for f in items(s.get("flags")) if text(f)],
        "keyIdeas": key_ideas,
        "timeline": timeline,
        "title": text(doc.get("title")) or None,
        "creator": text(doc.get("source")) or None,
    }
    return summary if summary["bottomLine"] or key_ideas else None


def from_plugin_page(doc: dict[str, Any]) -> dict[str, Any] | None:
    key_ideas = [
        {"idea": "", "detail": text(t)} for t in items(doc.get("takeaways")) if text(t)
    ]
    timeline = []
    for r in items(doc.get("highlights")):
        if not isinstance(r, dict):
            continue
        headline, detail = text(r.get("headline")), text(r.get("detail"))
        topic = f"{headline}. {detail}" if headline and detail else headline or detail
        if topic:
            timeline.append({"time": clock(r.get("seconds")), "topic": topic})
    duration = doc.get("durationSeconds")
    language = text(doc.get("language"))
    summary: dict[str, Any] = {
        "bottomLine": text(doc.get("tldr")),
        "keyIdeas": key_ideas,
        "timeline": timeline,
        "title": text(doc.get("title")) or None,
        "creator": text(doc.get("channel")) or None,
        "durationSeconds": int(duration)
        if isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and 0 <= duration <= MAX_DURATION_SECONDS
        else None,
        "language": language
        if LANG_RE.match(language) and len(language) <= MAX_LANGUAGE
        else None,
    }
    return summary if summary["bottomLine"] or key_ideas else None


def load(folder: Path) -> dict[str, dict[str, Any]]:
    docs: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return docs
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        docs[path.stem] = data if isinstance(data, dict) else {}
    return docs


def prepare(store: Path, skip: set[str]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {"summaries": [], "queue": [], "skipped": []}
    done: set[str] = set()

    def skipped(video_id: str, reason: str) -> None:
        out["skipped"].append({"video_id": video_id, "reason": reason})

    for video_id, doc in load(store / "videos").items():
        if not ID_RE.match(video_id) or text(doc.get("videoId")) not in ("", video_id):
            skipped(video_id, "not a YouTube video id")
            continue
        if video_id in skip:
            skipped(video_id, "already in the Pod TLDR library")
            done.add(video_id)
            continue
        if "summary" in doc:
            summary = from_library_page(doc)
        elif "status" in doc:
            status = doc.get("status")
            summary = from_plugin_page(doc)
            if status != "done":
                if status not in WAITING:
                    skipped(video_id, "unknown status")
                    continue
                entry: dict[str, Any] = {
                    "video_id": video_id,
                    "item": watch_url(video_id),
                }
                if summary is not None:
                    # Being summarized again: keep the earlier summary, then redo it.
                    entry["resummarize"] = True
                out["queue"].append(entry)
                done.add(video_id)
                if summary is None:
                    continue
        else:
            summary = None
        if summary is None:
            skipped(video_id, "no summary text")
            continue
        done.add(video_id)
        out["summaries"].append(
            {
                "video_id": video_id,
                "item": watch_url(video_id),
                "title": summary.get("title") or video_id,
                "summary": summary,
            }
        )

    for video_id, doc in load(store / "queue").items():
        if video_id in done or video_id in skip:
            continue
        if not ID_RE.match(video_id):
            skipped(video_id, "not a YouTube video id")
        elif doc.get("status", "pending") in WAITING:
            out["queue"].append({"video_id": video_id, "item": watch_url(video_id)})
        elif doc.get("status") != "done":
            skipped(video_id, "unknown status")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("store", type=Path)
    parser.add_argument("--skip-file", type=Path)
    args = parser.parse_args(argv)
    if not (args.store / "videos").is_dir() and not (args.store / "queue").is_dir():
        print(f"error: no videos/ or queue/ folder in {args.store}", file=sys.stderr)
        return 2
    skip: set[str] = set()
    if args.skip_file:
        skip = {
            line.strip()
            for line in args.skip_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    json.dump(prepare(args.store, skip), sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
