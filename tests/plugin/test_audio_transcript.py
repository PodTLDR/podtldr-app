"""The podcast transcript script: feed transcripts, speech-to-text (mocked), and its output format.

No test reaches the network or a paid API: http_request, ffmpeg and the clock are replaced.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugins" / "pod-tldr" / "skills" / "summarize" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import fetch_audio_transcript as fat  # noqa: E402
import fetch_transcript as ft  # noqa: E402

FEED_URL = "https://feeds.example.com/show.xml"
LINE = re.compile(r"^\[(?:\d+:)?\d{2}:\d{2}\|\d+s\] \S")


def feed_xml(language="en", transcript=None, audio="https://cdn.example.com/ep1.mp3"):
    t = (
        f'<podcast:transcript url="{transcript[0]}" type="{transcript[1]}"/>'
        if transcript
        else ""
    )
    return f"""<?xml version="1.0"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0"><channel>
<title>Example Show</title><link>https://example.com</link><language>{language}</language>
<item><title>Episode one</title><guid>ep-1</guid><pubDate>Mon, 01 Dec 2025 10:00:00 GMT</pubDate>
<itunes:duration>40:00</itunes:duration><enclosure url="{audio}" type="audio/mpeg"/>{t}</item>
</channel></rss>""".encode()


class FakeNet:
    """Answers http_request from a dict of url -> (status, body) or a callable(url, data, headers)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(
        self,
        url,
        data=None,
        headers=None,
        method=None,
        timeout=60,
        max_bytes=0,
        public_only=True,
        to_file=None,
    ):
        self.calls.append(
            {"url": url, "data": data, "headers": headers or {}, "public": public_only}
        )
        route = self.routes.get(url.split("?")[0])
        if route is None:
            return 404, {}, b""
        status, body = route(url, data, headers or {}) if callable(route) else route
        if to_file is not None:
            to_file.write(body)
            return status, {}, b""
        return status, {}, body


@pytest.fixture
def net(monkeypatch):
    def install(routes):
        fake = FakeNet(routes)
        monkeypatch.setattr(fat, "http_request", fake)
        return fake

    return install


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("POD_TLDR_KEYS_FILE", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.setattr(fat.time, "sleep", lambda s: None)


def run(argv, capsys):
    code = 0
    try:
        fat.main(argv)
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr()
    return code, out.out, out.err


def body_lines(out):
    return [ln for ln in out.split("\n\n", 1)[1].splitlines() if ln]


# ------------------------------------------------------------------ parsers


def test_srt():
    srt = "1\n00:00:01,500 --> 00:00:04,000\nHello <i>there</i>\n\n2\n01:02:03,000 --> 01:02:05,000\nLater &amp; on\n"
    assert fat.parse_cues(srt) == [(1.5, "Hello there"), (3723.0, "Later & on")]


def test_vtt_with_speakers_and_short_times():
    vtt = (
        "WEBVTT\n\nNOTE a comment\n\n"
        "00:05.000 --> 00:07.000\n<v Ann>Hi, I'm Ann.\n\n"
        "cue-2\n00:08.000 --> 00:09.000 align:start\n<v Ann>Still me.\n\n"
        "00:10.250 --> 00:12.000\n<v.loud Bob>And I'm Bob.</v>\n"
    )
    assert fat.parse_cues(vtt) == [
        (5.0, "Ann: Hi, I'm Ann."),
        (8.0, "Still me."),
        (10.25, "Bob: And I'm Bob."),
    ]


def test_json_transcript():
    data = {
        "version": "1.0.0",
        "segments": [
            {"speaker": "Ann", "startTime": 0.4, "endTime": 2, "body": "Hello"},
            {"speaker": "Ann", "startTime": 2.1, "endTime": 3, "body": "again"},
            {"startTime": "x", "body": "bad time"},
            {"speaker": "Bob", "startTime": 3.2, "body": "Hi"},
        ],
    }
    assert fat.parse_json_transcript(data) == [
        (0.4, "Ann: Hello"),
        (2.1, "again"),
        (3.2, "Bob: Hi"),
    ]
    assert fat.parse_json_transcript([1, 2]) == []


def test_plain_and_html():
    assert fat.plain_text(
        "<p>One &amp; two</p><script>x()</script><p>Three</p>", True
    ) == [
        "One & two",
        "Three",
    ]
    assert fat.plain_text("a\n\nb\n", False) == ["a", "b"]


def test_feed_parsing_and_entities():
    feed = fat.parse_feed(
        feed_xml(transcript=("https://example.com/t.srt", "application/x-subrip"))
    )
    (ep,) = feed["episodes"]
    assert (feed["title"], feed["language"]) == ("Example Show", "en")
    assert (ep["guid"], ep["duration"], ep["audio"]) == (
        "ep-1",
        2400,
        "https://cdn.example.com/ep1.mp3",
    )
    assert ep["published"] == "2025-12-01T10:00:00+00:00"
    assert ep["transcripts"][0]["type"] == "application/x-subrip"
    with pytest.raises(fat.Failed):
        fat.parse_feed(b'<!DOCTYPE r [<!ENTITY a "x">]><rss><channel/></rss>')
    with pytest.raises(fat.Failed):
        fat.parse_feed(b"<html/>")


def test_episode_links_match_the_server():
    link = fat.episode_link(FEED_URL, "tag:example.com,2025:ep/2")
    assert link == FEED_URL + "#guid=tag:example.com,2025:ep/2"
    assert fat.split_episode_link(link) == (FEED_URL, "tag:example.com,2025:ep/2")


def test_private_hosts_are_refused(monkeypatch):
    monkeypatch.delenv("POD_TLDR_ALLOW_PRIVATE", raising=False)
    for url in (
        "http://127.0.0.1/feed.xml",
        "http://[::1]/a.mp3",
        "file:///etc/passwd",
    ):
        with pytest.raises(fat.Failed):
            fat._public_only(url)


# ------------------------------------------------------------------ the transcript script hands podcasts over


@pytest.mark.parametrize(
    "arg, youtube",
    [
        ("dQw4w9WgXcQ", True),
        ("https://youtu.be/dQw4w9WgXcQ", True),
        ("https://www.youtube.com/watch?v=bad", True),  # YouTube, and refused there
        (FEED_URL + "#guid=ep-1", False),
        ("https://cdn.example.com/ep1.mp3", False),
        (FEED_URL, False),
    ],
)
def test_dispatch(arg, youtube):
    assert ft.is_youtube(arg) is youtube


def test_fetch_transcript_passes_podcasts_on(monkeypatch):
    seen = {}
    monkeypatch.setattr(fat, "main", lambda argv: seen.setdefault("argv", argv))
    monkeypatch.setattr(
        sys, "argv", ["fetch_transcript.py", FEED_URL + "#guid=ep-1", "--lang", "zh,en"]
    )
    ft.main()
    assert seen["argv"] == [
        FEED_URL + "#guid=ep-1",
        "--max-chars",
        "25000",
        "--stt",
        "auto",
        "--lang",
        "zh",
    ]


# ------------------------------------------------------------------ end to end, mocked


def test_feed_transcript_comes_first(net, capsys):
    srt = "".join(
        f"{i}\n00:{i // 60:02d}:{i % 60:02d},000 --> 00:{i // 60:02d}:{i % 60:02d},900\nLine {i}\n\n"
        for i in range(0, 95, 5)
    )
    fake = net(
        {
            FEED_URL: (
                200,
                feed_xml(transcript=("https://example.com/t.srt", "application/srt")),
            ),
            "https://example.com/t.srt": (200, srt.encode()),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    assert "Transcript source: publisher" in out and "Timestamps: yes" in out
    assert "Title: Episode one" in out and "Show: Example Show" in out
    assert "URL: https://cdn.example.com/ep1.mp3" in out
    lines = body_lines(out)
    assert lines and all(LINE.match(ln) for ln in lines)
    assert lines[0].startswith("[00:00|0s] Line 0") and "[00:25|25s]" in out
    assert not any("api.groq.com" in c["url"] for c in fake.calls)


def groq_answer(segments, language="English"):
    def answer(url, data, headers):
        assert headers["Authorization"] == "Bearer gsk_test"
        assert b'name="model"\r\n\r\nwhisper-large-v3-turbo' in data
        assert b'name="response_format"\r\n\r\nverbose_json' in data
        return 200, json.dumps({"language": language, "segments": segments}).encode()

    return answer


def test_speech_to_text_with_groq(net, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    segs = [
        {"start": i * 6.0, "end": i * 6 + 5, "text": f" Words {i}"} for i in range(10)
    ]
    fake = net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"\xff\xfb" + b"\0" * 1000),
            "https://api.groq.com/openai/v1/audio/transcriptions": groq_answer(segs),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    assert "Transcript source: speech_to_text" in out
    assert "Transcript from: Groq whisper-large-v3-turbo" in out
    assert "Transcript language: en" in out
    lines = body_lines(out)
    assert all(LINE.match(ln) for ln in lines)
    assert lines[0].startswith("[00:00|0s] Words 0 Words 1")
    (groq,) = [c for c in fake.calls if "groq" in c["url"]]
    assert groq["public"] is False and b'name="language"\r\n\r\nen' in groq["data"]


def test_long_audio_is_split_and_timestamps_offset(net, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(fat, "GROQ_MAX_BYTES", 100)
    monkeypatch.setattr(fat.shutil, "which", lambda name: "/usr/bin/" + name)
    cuts = []

    class Done:
        returncode, stderr = 0, ""

    def fake_ffmpeg(cmd, **kw):
        start, out = int(cmd[cmd.index("-ss") + 1]), cmd[-1]
        cuts.append(start)
        with open(out, "wb") as fh:  # two chunks of audio, then past the end
            fh.write(b"x" * (5000 if start < 2400 else 10))
        return Done()

    monkeypatch.setattr(fat.subprocess, "run", fake_ffmpeg)
    net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x" * 1000),
            "https://api.groq.com/openai/v1/audio/transcriptions": groq_answer(
                [
                    {"start": 0.0, "text": "Start of a part"},
                    {"start": 30.0, "text": "More"},
                ]
            ),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    assert cuts == [0, 1200, 2400]
    lines = body_lines(out)
    assert lines[0].startswith("[00:00|0s] Start of a part")
    assert any(ln.startswith("[20:00|1200s] Start of a part") for ln in lines)


def test_long_audio_without_ffmpeg_says_so(net, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(fat, "GROQ_MAX_BYTES", 100)
    monkeypatch.setattr(fat.shutil, "which", lambda name: None)
    net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x" * 1000),
        }
    )
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 1 and "ffmpeg" in err


def test_chinese_goes_to_fun_asr(net, capsys, monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-test")
    base = "https://dashscope.aliyuncs.com/api/v1"
    polls = []

    def submit(url, data, headers):
        assert headers["X-DashScope-Async"] == "enable"
        body = json.loads(data)
        assert body["model"] == "fun-asr"
        assert body["input"]["file_urls"] == ["https://cdn.example.com/ep1.mp3"]
        return 200, json.dumps(
            {"output": {"task_id": "t1", "task_status": "PENDING"}}
        ).encode()

    def poll(url, data, headers):
        polls.append(url)
        status = "RUNNING" if len(polls) == 1 else "SUCCEEDED"
        return 200, json.dumps(
            {
                "output": {
                    "task_status": status,
                    "results": [
                        {
                            "subtask_status": "SUCCEEDED",
                            "transcription_url": "https://oss.example.com/r.json",
                        }
                    ],
                }
            }
        ).encode()

    result = {
        "transcripts": [
            {
                "sentences": [
                    {"begin_time": 61000, "end_time": 63000, "text": "第二句。"},
                    {"begin_time": 500, "end_time": 3000, "text": "大家好。"},
                ]
            }
        ]
    }
    fake = net(
        {
            FEED_URL: (200, feed_xml(language="zh-cn")),
            base + "/services/audio/asr/transcription": submit,
            base + "/tasks/t1": poll,
            "https://oss.example.com/r.json": (200, json.dumps(result).encode()),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    assert (
        "Transcript from: Alibaba fun-asr" in out
        and "Transcript language: zh-cn" in out
    )
    # Sorted by time, then merged into ~20-second lines like every other transcript.
    assert body_lines(out) == ["[00:00|0s] 大家好。 第二句。"]
    # The audio is read by DashScope from its link; nothing is downloaded here.
    assert not any(c["url"].endswith(".mp3") for c in fake.calls)


def test_missing_key_is_a_clear_failure(net, capsys):
    net({FEED_URL: (200, feed_xml())})
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4
    assert "GROQ_API_KEY" in err and "keys.env" in err


def test_keys_file(tmp_path, monkeypatch):
    path = tmp_path / "config" / "pod-tldr" / "keys.env"
    path.parent.mkdir(parents=True)
    path.write_text(
        "# keys\nexport GROQ_API_KEY='gsk_file'\nDASHSCOPE_API_KEY=sk-file\n"
    )
    os.chmod(path, 0o600)
    assert fat.api_key("GROQ_API_KEY") == "gsk_file"
    assert fat.api_key("DASHSCOPE_API_KEY") == "sk-file"
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env")
    assert fat.api_key("GROQ_API_KEY") == "gsk_env"


def test_untimed_feed_transcript_when_there_is_no_key(net, capsys):
    net(
        {
            FEED_URL: (
                200,
                feed_xml(transcript=("https://example.com/t.html", "text/html")),
            ),
            "https://example.com/t.html": (200, b"<p>One.</p><p>Two.</p><p>Three.</p>"),
        }
    )
    code, out, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None) and "GROQ_API_KEY" in err
    assert "Timestamps: none" in out and body_lines(out) == ["One.", "Two.", "Three."]


def test_a_feed_url_lists_episodes(net, capsys):
    net({FEED_URL: (200, feed_xml())})
    code, out, _ = run([FEED_URL], capsys)
    assert code == 2
    assert FEED_URL + "#guid=ep-1" in out and "Episode one" in out


def test_unknown_episode(net, capsys):
    net({FEED_URL: (200, feed_xml())})
    code, _, err = run([FEED_URL + "#guid=nope"], capsys)
    assert code == 1 and "no episode" in err


def test_long_transcript_goes_to_the_cache(net, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    segs = [{"start": i * 21.0, "text": "word " * 40} for i in range(200)]
    net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x"),
            "https://api.groq.com/openai/v1/audio/transcriptions": groq_answer(segs),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    m = re.search(r"saved to: (\S+)", out)
    assert m and m.group(1).startswith(
        str(tmp_path / ".cache" / "pod-tldr" / "transcripts")
    )
    saved = Path(m.group(1)).read_text().split("\n\n", 1)[1].splitlines()
    assert len(saved) == 100 and all(LINE.match(ln) for ln in saved)


def test_not_a_link(net, capsys):
    fake = net({})
    code, _, err = run(["hello"], capsys)
    assert code == 1 and "not a YouTube link or a podcast" in err
    assert fake.calls == []
