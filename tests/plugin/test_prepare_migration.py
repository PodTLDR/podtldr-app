from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "plugins/youtube-summarizer/skills/yt-migrate/scripts/prepare_migration.py"
)


def run(store: Path, *args: str) -> dict:
    out = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(store), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(out.stdout)


def write(folder: Path, doc_id: str, data: object) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{doc_id}.json").write_text(json.dumps(data), encoding="utf-8")


LIBRARY_DOC = {
    "videoId": "58n-n-3oRic",
    "title": "A talk",
    "source": "Some Channel",
    "createdAt": "2026-11-28T01:00:00.000Z",
    "transcriptChars": 1000,
    "url": "https://www.youtube.com/watch?v=58n-n-3oRic",
    "summary": {
        "bottomLine": "The point.",
        "rating": "Watch",
        "verdict": "For engineers.",
        "flags": ["Dated", "", 3],
        "keyIdeas": [{"idea": "Loop", "detail": "An agent is a loop."}, {"idea": ""}],
        "timeline": [
            {"time": "0:00", "topic": "Intro"},
            {"time": "soon", "topic": "No time"},
            {"time": "1:00"},
        ],
    },
}


def test_library_page_document(tmp_path):
    write(tmp_path / "videos", "58n-n-3oRic", LIBRARY_DOC)
    plan = run(tmp_path)
    assert plan["queue"] == [] and plan["skipped"] == []
    [entry] = plan["summaries"]
    assert entry["item"] == "https://www.youtube.com/watch?v=58n-n-3oRic"
    assert entry["title"] == "A talk"
    assert entry["summary"] == {
        "bottomLine": "The point.",
        "rating": "watch",
        "verdict": "For engineers.",
        "flags": ["Dated"],
        "keyIdeas": [{"idea": "Loop", "detail": "An agent is a loop."}],
        "timeline": [
            {"time": "0:00", "topic": "Intro"},
            {"time": "", "topic": "No time"},
        ],
        "title": "A talk",
        "creator": "Some Channel",
    }


def test_unknown_rating_becomes_null(tmp_path):
    doc = json.loads(json.dumps(LIBRARY_DOC))
    doc["summary"]["rating"] = "maybe"
    write(tmp_path / "videos", "58n-n-3oRic", doc)
    assert run(tmp_path)["summaries"][0]["summary"]["rating"] is None


def test_older_plugin_page_documents(tmp_path):
    videos = tmp_path / "videos"
    write(
        videos,
        "aaaaaaaaaaa",
        {
            "videoId": "aaaaaaaaaaa",
            "status": "done",
            "title": "Old one",
            "channel": "Chan",
            "durationSeconds": 3725,
            "language": "en",
            "tldr": "Short.",
            "highlights": [
                {"seconds": 65, "headline": "Start", "detail": "It starts."},
                {"seconds": 3700, "headline": "End"},
            ],
            "takeaways": ["Do this."],
        },
    )
    write(videos, "bbbbbbbbbbb", {"videoId": "bbbbbbbbbbb", "status": "queued"})
    write(videos, "ccccccccccc", {"videoId": "ccccccccccc", "status": "weird"})
    plan = run(tmp_path)
    [entry] = plan["summaries"]
    assert entry["summary"] == {
        "bottomLine": "Short.",
        "keyIdeas": [{"idea": "", "detail": "Do this."}],
        "timeline": [
            {"time": "1:05", "topic": "Start. It starts."},
            {"time": "1:01:40", "topic": "End"},
        ],
        "title": "Old one",
        "creator": "Chan",
        "durationSeconds": 3725,
        "language": "en",
    }
    assert plan["queue"] == [
        {
            "video_id": "bbbbbbbbbbb",
            "item": "https://www.youtube.com/watch?v=bbbbbbbbbbb",
        }
    ]
    assert plan["skipped"] == [{"video_id": "ccccccccccc", "reason": "unknown status"}]


def test_queue_collection_and_skips(tmp_path):
    write(tmp_path / "videos", "58n-n-3oRic", LIBRARY_DOC)
    write(tmp_path / "videos", "bad", LIBRARY_DOC)
    write(tmp_path / "videos", "ddddddddddd", {"summary": {"bottomLine": ""}})
    write(tmp_path / "queue", "eeeeeeeeeee", {"status": "pending"})
    write(tmp_path / "queue", "58n-n-3oRic", {"status": "pending"})
    write(tmp_path / "queue", "fffffffffff", {"status": "done"})
    skip = tmp_path / "skip.txt"
    skip.write_text("58n-n-3oRic\n\n", encoding="utf-8")
    plan = run(tmp_path, "--skip-file", str(skip))
    assert plan["summaries"] == []
    assert plan["queue"] == [
        {
            "video_id": "eeeeeeeeeee",
            "item": "https://www.youtube.com/watch?v=eeeeeeeeeee",
        }
    ]
    assert {(s["video_id"], s["reason"]) for s in plan["skipped"]} == {
        ("58n-n-3oRic", "already in the Pod TLDR library"),
        ("bad", "not a YouTube video id"),
        ("ddddddddddd", "no summary text"),
    }


def test_mismatched_video_id_is_skipped(tmp_path):
    write(tmp_path / "videos", "aaaaaaaaaaa", LIBRARY_DOC)
    assert run(tmp_path)["skipped"] == [
        {"video_id": "aaaaaaaaaaa", "reason": "not a YouTube video id"}
    ]


def test_missing_store_fails(tmp_path):
    with pytest.raises(subprocess.CalledProcessError) as e:
        run(tmp_path)
    assert e.value.returncode == 2


def test_requeued_plugin_doc_keeps_its_summary(tmp_path):
    write(
        tmp_path / "videos",
        "dQw4w9WgXcQ",
        {"status": "queued", "tldr": "Earlier summary.", "takeaways": ["One"]},
    )
    plan = run(tmp_path)
    [entry] = plan["summaries"]
    assert entry["summary"]["bottomLine"] == "Earlier summary."
    assert plan["queue"] == [
        {
            "video_id": "dQw4w9WgXcQ",
            "item": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "resummarize": True,
        }
    ]
    assert plan["skipped"] == []


def test_queue_doc_with_unknown_status_is_reported(tmp_path):
    write(tmp_path / "queue", "dQw4w9WgXcQ", {"status": "archived"})
    plan = run(tmp_path)
    assert plan["queue"] == []
    assert plan["skipped"] == [{"video_id": "dQw4w9WgXcQ", "reason": "unknown status"}]


def test_values_the_server_refuses_are_dropped(tmp_path):
    write(
        tmp_path / "videos",
        "dQw4w9WgXcQ",
        {
            "status": "done",
            "tldr": "Long.",
            "durationSeconds": 864001,
            "language": "en-" + "-".join(["abcdefgh"] * 4),
        },
    )
    summary = run(tmp_path)["summaries"][0]["summary"]
    assert summary["durationSeconds"] is None
    assert summary["language"] is None
