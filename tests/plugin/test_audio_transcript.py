"""The podcast transcript script: feed transcripts, speech-to-text (mocked), and its output format.

No test reaches the network or a paid API: http_request, ffmpeg and the clock are replaced.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import types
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
        deadline=None,
    ):
        self.calls.append(
            {
                "url": url,
                "data": data,
                "headers": headers or {},
                "public": public_only,
                "deadline": deadline,
            }
        )
        route = self.routes.get(url.split("?")[0])
        if route is None:
            return 404, {}, b""
        answer = route(url, data, headers or {}) if callable(route) else route
        status, body = answer[:2]
        resp_headers = answer[2] if len(answer) > 2 else {}
        if to_file is not None:
            if status < 300 and hasattr(to_file, "start"):
                to_file.start(status, resp_headers)
            if status < 300:
                to_file.write(body)
            return status, resp_headers, b""
        return status, resp_headers, body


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
    for name in (
        "POD_TLDR_STT",
        "POD_TLDR_LOCAL_MODEL",
        "POD_TLDR_LOCAL_DEVICE",
        "POD_TLDR_LOCAL_PYTHON",
        fat.RERUN_ENV,
        fat.DEADLINE_ENV,
        "CLAUDE_CODE_REMOTE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(fat.time, "sleep", lambda s: None)
    # No test looks for a real GPU.
    monkeypatch.setattr(fat, "_cuda_ready", lambda: False)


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


def test_a_missing_guid_falls_back_to_the_enclosure_as_the_server_names_it():
    # The server (feed._http_url) lower-cases the host, drops a default port and keeps
    # the query; the plugin must build the same guid to find the episode again.
    xml = feed_xml(audio="https://CDN.Example.com:443/ep1.mp3?src=rss").replace(
        b"<guid>ep-1</guid>", b""
    )
    (ep,) = fat.parse_feed(xml)["episodes"]
    assert ep["guid"] == "https://cdn.example.com/ep1.mp3?src=rss"
    assert ep["audio"] == "https://CDN.Example.com:443/ep1.mp3?src=rss"
    for raw, want in [
        ("http://Host.example.:80", "http://host.example/"),
        ("https://h.example:8443/a.mp3#x", "https://h.example:8443/a.mp3#x"),
        ("https://user:pw@h.example/a.mp3", None),
        ("ftp://h.example/a.mp3", None),
        ("https://h.example/a b.mp3", None),
    ]:
        assert fat.normalize_link(raw) == want, raw


def test_an_episode_without_a_guid_is_found_by_its_server_link(net, capsys):
    xml = feed_xml(audio="https://CDN.Example.com:443/ep1.mp3").replace(
        b"<guid>ep-1</guid>", b""
    )
    net({FEED_URL: (200, xml)})
    code, _, err = run(
        [fat.episode_link(FEED_URL, "https://cdn.example.com/ep1.mp3")], capsys
    )
    # Found: it goes on to speech-to-text and stops only for the missing key.
    assert code == fat.EXIT_NO_KEY, err
    assert "no episode with guid" not in err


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


# ------------------------------------------------------------------ the claim's time limit


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_every_speech_to_text_request_carries_the_run_deadline(
    net, capsys, monkeypatch
):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    fake = net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x" * 100),
            "https://api.groq.com/openai/v1/audio/transcriptions": groq_answer(
                [{"start": float(i), "text": f"w{i}"} for i in range(5)]
            ),
        }
    )
    code, _, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    deadline = 1000.0 + fat.STT_DEADLINE
    stt = [c for c in fake.calls if c["url"] != FEED_URL]
    assert stt and all(c["deadline"] == deadline for c in stt)


def test_http_request_cuts_its_timeout_to_the_time_left(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    seen = {}

    class Resp:
        status, headers = 200, {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            clock.now += 50  # each read is slow
            return b"x" * 10

    def fake_open(req, timeout):
        seen["timeout"] = timeout
        return Resp()

    monkeypatch.setattr(fat._opener, "open", fake_open)
    with pytest.raises(fat.Failed, match="took too long"):
        fat.http_request(
            "https://cdn.example.com/a.mp3",
            timeout=120,
            public_only=False,
            deadline=clock.now + 30,
        )
    assert seen["timeout"] == 30
    with pytest.raises(fat.Failed, match="took too long"):
        fat.http_request("https://x.example/", public_only=False, deadline=clock.now)


def test_groq_retries_stop_at_the_deadline(net, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "STT_DEADLINE", 60)
    tries = []

    def busy(url, data, headers):
        tries.append(1)
        clock.now += 40  # each upload takes 40 s, and the answer is "try later"
        return 503, b"{}"

    net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x" * 100),
            "https://api.groq.com/openai/v1/audio/transcriptions": busy,
        }
    )
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 1 and "took too long" in err
    # The second try fits in the 20 s left (http_request cuts its timeout to that);
    # after it the deadline has passed, so there is no third.
    assert len(tries) == 2


def test_long_audio_chunks_stop_at_the_deadline(net, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(fat, "GROQ_MAX_BYTES", 100)
    monkeypatch.setattr(fat.shutil, "which", lambda name: "/usr/bin/" + name)
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "STT_DEADLINE", 100)
    timeouts = []

    class Done:
        returncode, stderr = 0, ""

    def fake_ffmpeg(cmd, **kw):
        timeouts.append(kw["timeout"])
        clock.now += 30
        with open(cmd[-1], "wb") as fh:
            fh.write(b"x" * 5000)
        return Done()

    monkeypatch.setattr(fat.subprocess, "run", fake_ffmpeg)
    net(
        {
            FEED_URL: (200, feed_xml()),
            "https://cdn.example.com/ep1.mp3": (200, b"x" * 1000),
        }
    )
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 1 and "took too long" in err
    # Each ffmpeg run gets only the time left, never the full 900 s.
    assert timeouts == [100, 70, 40, 10]


# ------------------------------------------------------------------ local speech-to-text


def write_keys(tmp_path, text):
    path = tmp_path / "config" / "pod-tldr" / "keys.env"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, 0o600)


def test_choose_stt_with_local(tmp_path, monkeypatch):
    assert fat.choose_stt("local", "zh-cn") == "local"
    assert fat.choose_stt("local", None) == "local"
    # auto, with nothing chosen: as before.
    assert fat.choose_stt("auto", "en") == "groq"
    assert fat.choose_stt("auto", "zh-cn") == "dashscope"
    # POD_TLDR_STT in the keys file makes auto local, Chinese included.
    write_keys(tmp_path, "POD_TLDR_STT=local\n")
    assert fat.choose_stt("auto", "en") == "local"
    assert fat.choose_stt("auto", "zh-cn") == "local"
    # An explicit --stt still wins over it.
    assert fat.choose_stt("groq", "en") == "groq"
    # The environment wins over the file; an unknown value is ignored.
    monkeypatch.setenv("POD_TLDR_STT", "Groq")
    assert fat.choose_stt("auto", "zh") == "groq"
    monkeypatch.setenv("POD_TLDR_STT", "whisper")
    assert fat.choose_stt("auto", "zh") == "dashscope"


class FakeAudio:
    """Stands in for decode_audio's 16 kHz array: a length, and slices that remember where they start."""

    def __init__(self, seconds, start=0):
        self.seconds, self.start = seconds, start

    def __len__(self):
        return int(self.seconds * 16000) - self.start

    def __getitem__(self, sl):
        return FakeAudio(self.seconds, self.start + (sl.start or 0))


def model_folder(name):
    """A downloaded model in the test's Hugging Face cache (HOME is the test's folder)."""
    d = Path(os.environ["HOME"]) / "models" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "model.bin").touch()
    return str(d)


def model_path(calls, i=0):
    return calls["models"][i][0].split(os.sep + "models" + os.sep)[-1]


def fake_engine(monkeypatch, segments, seconds=120.0, on_segment=None, fail_on=None):
    """Install a fake faster_whisper whose model 'hears' segments [(start, end, text)] of the episode."""
    calls = {"models": [], "transcribe": [], "downloads": []}

    class Model:
        def __init__(self, path, device, compute_type, cpu_threads):
            calls["models"].append((path, device, compute_type))
            self.device = device

        def transcribe(self, audio, **kw):
            calls["transcribe"].append((audio.start / 16000, kw))
            offset = audio.start / 16000

            def gen():
                if fail_on == self.device:
                    raise RuntimeError("Library libcublas.so.12 is not found")
                for start, end, text in segments:
                    if start < offset:
                        continue
                    yield types.SimpleNamespace(
                        start=start - offset, end=end - offset, text=text
                    )
                    if on_segment:
                        on_segment()

            return gen(), types.SimpleNamespace(language="en")

    def download_model(name, local_files_only=False):
        calls["downloads"].append((name, local_files_only))
        return model_folder(name)

    engine = types.SimpleNamespace(
        WhisperModel=Model,
        decode_audio=lambda path, sampling_rate: FakeAudio(seconds),
        download_model=download_model,
    )
    monkeypatch.setitem(sys.modules, "faster_whisper", engine)
    return calls


SPOKEN = [(i * 10.0, i * 10.0 + 9.5, f" Sentence {i}.") for i in range(12)]


def audio_routes():
    downloads = []

    def audio(url, data, headers):
        downloads.append(url)
        return 200, b"ID3" + b"\0" * 1000

    return downloads, {
        FEED_URL: (200, feed_xml()),
        "https://cdn.example.com/ep1.mp3": audio,
    }


def test_local_speech_to_text_gives_timed_segments(net, capsys, monkeypatch, tmp_path):
    calls = fake_engine(monkeypatch, SPOKEN)
    downloads, routes = audio_routes()
    fake = net(routes)
    write_keys(tmp_path, "POD_TLDR_STT=local\n")  # auto picks it; no cloud key anywhere
    code, out, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert "Transcript source: speech_to_text" in out
    assert "Transcript from: faster-whisper small (local, CPU)" in out
    assert "Transcript language: en" in out
    lines = body_lines(out)
    assert all(LINE.match(ln) for ln in lines)
    assert lines[0] == "[00:00|0s] Sentence 0. Sentence 1. Sentence 2."
    assert lines[-1].startswith("[01:30|90s] Sentence 9.")
    # CPU defaults: the small model, int8; the feed's language is passed on.
    assert [m[1:] for m in calls["models"]] == [("cpu", "int8")]
    assert model_path(calls) == "small"
    ((_, kw),) = calls["transcribe"]
    assert kw["language"] == "en" and kw["vad_filter"] is True
    assert downloads == ["https://cdn.example.com/ep1.mp3"]
    (dl,) = [c for c in fake.calls if c["url"].endswith(".mp3")]
    assert dl["deadline"] is not None
    # The audio is removed once the episode is done; the finished transcript is kept.
    (kept,) = [
        f
        for f in os.listdir(tmp_path / ".cache" / "pod-tldr" / "stt")
        if not f.endswith(".lock")
    ]
    assert kept.endswith(".jsonl")


def test_a_finished_transcript_is_not_transcribed_again(net, capsys, monkeypatch):
    # A queue run stopped after the transcript but before the summary was saved:
    # the next run takes the finished transcript instead of starting from 0.
    calls = fake_engine(monkeypatch, SPOKEN)
    downloads, routes = audio_routes()
    net(routes)
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    code, first, _ = run(argv, capsys)
    assert code in (0, None)
    code, again, err = run(argv, capsys)
    assert code in (0, None), err
    assert again == first
    assert len(calls["transcribe"]) == 1 and len(downloads) == 1


def test_local_model_and_device_can_be_chosen(net, capsys, monkeypatch, tmp_path):
    calls = fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    code, out, _ = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None)
    assert [m[1:] for m in calls["models"]] == [("cuda", "float16")]
    assert model_path(calls) == "large-v3-turbo"
    assert "Transcript from: faster-whisper large-v3-turbo (local, CUDA)" in out
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "base")
    monkeypatch.setenv("POD_TLDR_LOCAL_DEVICE", "cpu")
    code, out, _ = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert calls["models"][-1][1:] == ("cpu", "int8")
    assert model_path(calls, -1) == "base"


def test_a_gpu_that_fails_falls_back_to_the_cpu(net, capsys, monkeypatch):
    calls = fake_engine(monkeypatch, SPOKEN, fail_on="cuda")
    net(audio_routes()[1])
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    code, out, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err
    assert [m[1] for m in calls["models"]] == ["cuda", "cpu"]
    assert "the GPU failed" in err and "POD_TLDR_LOCAL_DEVICE=cpu" in err
    assert "(local, CPU)" in out


def test_local_runs_in_rounds_and_carries_on(net, capsys, monkeypatch, tmp_path):
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end

    def tick():
        clock.now += 10  # each segment takes 10 s to hear

    calls = fake_engine(monkeypatch, SPOKEN, on_segment=tick)
    downloads, routes = audio_routes()
    net(routes)
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]

    code, out, err = run(argv, capsys)
    assert code == 5 and out == ""
    assert "not finished: transcribed 00:49 of 02:00" in err
    assert "Run the same command again" in err

    code, out, err = run(argv, capsys)
    assert code == 5 and "Carrying on from 00:49" in err

    code, out, err = run(argv, capsys)
    assert code in (0, None), err
    # Each round starts where the last saved segment ended; nothing is heard twice.
    assert [round(c[0], 1) for c in calls["transcribe"]] == [0, 49.5, 99.5]
    text = " ".join(body_lines(out))
    assert text.count("Sentence 4.") == 1
    assert re.findall(r"Sentence (\d+)", text) == [str(i) for i in range(12)]
    # The audio was downloaded once, kept between rounds, and removed at the end.
    assert len(downloads) == 1
    assert not [
        f
        for f in os.listdir(tmp_path / ".cache" / "pod-tldr" / "stt")
        if not f.endswith((".jsonl", ".lock"))
    ]


AUDIO = bytes(range(256)) * 4  # 1024 bytes, each position recognisable


def slow_audio_host(monkeypatch, on_resume):
    """The first audio request runs out of time after 600 bytes; on_resume(headers, out)
    answers the next ones. Returns the Range headers seen and the audio Whisper read."""
    seen = {"ranges": [], "heard": []}
    feed = FakeNet({FEED_URL: (200, feed_xml())})

    def http(url, headers=None, to_file=None, deadline=None, **kw):
        if not url.endswith(".mp3"):
            return feed(url, headers=headers, to_file=to_file, deadline=deadline, **kw)
        seen["ranges"].append((headers or {}).get("Range"))
        if len(seen["ranges"]) == 1:
            to_file.start(200, {})
            to_file.write(AUDIO[:600])
            raise fat.Failed(fat.TOO_LONG)
        return on_resume(headers or {}, to_file)

    monkeypatch.setattr(fat, "http_request", http)
    engine = sys.modules["faster_whisper"]
    decode = engine.decode_audio

    def decode_audio(path, sampling_rate):
        seen["heard"].append(Path(path).read_bytes())
        return decode(path, sampling_rate)

    engine.decode_audio = decode_audio
    return seen


def test_a_slow_audio_download_carries_on_where_it_stopped(capsys, monkeypatch):
    fake_engine(monkeypatch, SPOKEN)

    def resume(headers, out):
        start = int(headers["Range"].split("=")[1].rstrip("-"))
        out.start(206, {"Content-Range": f"bytes {start}-1023/1024"})
        out.write(AUDIO[start:])
        return 206, {}, b""

    seen = slow_audio_host(monkeypatch, resume)
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    code, _, err = run(argv, capsys)
    assert code == 5 and "ran out of time" in err
    code, out, err = run(argv, capsys)
    assert code in (0, None), err
    assert "Carrying on with the audio download" in err
    assert seen["ranges"] == [None, "bytes=600-"]
    assert seen["heard"] == [AUDIO]


@pytest.mark.parametrize("answer", [200, 416])
def test_a_host_that_does_not_resume_starts_the_audio_again(
    capsys, monkeypatch, answer
):
    fake_engine(monkeypatch, SPOKEN)

    def resume(headers, out):
        if answer == 416 and headers.get("Range"):
            return 416, {}, b""
        out.start(200, {})
        out.write(AUDIO)
        return 200, {}, b""

    seen = slow_audio_host(monkeypatch, resume)
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    assert run(argv, capsys)[0] == 5
    code, _, err = run(argv, capsys)
    assert code in (0, None), err
    assert seen["heard"] == [AUDIO]  # the whole file once, not appended to the part


def not_cached(monkeypatch):
    engine = sys.modules["faster_whisper"]

    def download_model(name, local_files_only=False):
        assert local_files_only, "the download itself runs in a child process"
        raise FileNotFoundError("not cached")

    engine.download_model = download_model


# Like huggingface_hub's snapshot_download: files come down on pool threads that
# Python waits for at exit, so only killing the process stops them.
SLOW_DOWNLOAD = (
    "import time\n"
    "from concurrent.futures import ThreadPoolExecutor\n"
    "ThreadPoolExecutor(2).submit(time.sleep, 30)\n"
)


def test_a_round_that_reaches_its_deadline_near_the_end_finishes(
    net, capsys, monkeypatch
):
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    # The deadline passes with the segment that ends at 01:49, 11 s before the end.
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 95)
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    code, out, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err
    assert len(calls["transcribe"]) == 1
    assert "Sentence 11." in out


def test_one_run_at_a_time_works_on_an_episode(net, capsys, monkeypatch):
    calls = fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    # Another process (the watcher, say) is transcribing the same episode.
    with fat._episode_lock("https://cdn.example.com/ep1.mp3"):
        code, _, err = run(argv, capsys)
    assert code == 1
    assert "another run on this computer is transcribing this episode" in err
    assert calls["transcribe"] == []
    # Once it is done, the lock is free again.
    code, _, err = run(argv, capsys)
    assert code in (0, None), err


def test_a_model_download_that_runs_out_of_time_says_so(net, capsys, monkeypatch):
    fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", SLOW_DOWNLOAD]
    )
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 1)
    net(audio_routes()[1])
    started = time.monotonic()
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert time.monotonic() - started < 10, "the download outlived the deadline"
    assert code == 5
    assert "Downloading the small speech model (about 0.5 GB)" in err
    assert "still downloading" in err and "run the same command again" in err


def test_the_model_download_child_gives_the_path_or_the_reason(
    net, capsys, monkeypatch
):
    calls = fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    folder = model_folder("downloaded")
    script = f"print('fetching…'); print({folder!r})"
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", script, name]
    )
    code, _, err = run(argv, capsys)
    assert code in (0, None), err
    assert calls["models"][0][0] == folder

    script = "import sys; sys.exit('OSError: no space left on device')"
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", script, name]
    )
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "base")  # not finished before
    code, _, err = run(argv, capsys)
    assert code == 1
    assert "base speech model could not be downloaded: OSError: no space left" in err


def stt_files(tmp_path):
    return sorted(os.listdir(tmp_path / ".cache" / "pod-tldr" / "stt"))


def test_running_out_of_time_before_transcribing_keeps_the_progress(
    net, capsys, monkeypatch, tmp_path
):
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    assert run(argv, capsys)[0] == 5
    saved = stt_files(tmp_path)
    # The next round spends its whole budget loading the model.
    Model = sys.modules["faster_whisper"].WhisperModel

    class SlowModel(Model):
        def __init__(self, *a, **k):
            clock.now += 40
            super().__init__(*a, **k)

    sys.modules["faster_whisper"].WhisperModel = SlowModel
    code, _, err = run(argv, capsys)
    assert code == 5, err
    assert "ran out of time" in err and "run the same command again" in err
    assert stt_files(tmp_path) == saved
    sys.modules["faster_whisper"].WhisperModel = Model
    while code == 5:
        code, out, err = run(argv, capsys)
    assert code in (0, None), err
    assert [round(c[0], 1) for c in calls["transcribe"]] == [0, 49.5, 99.5]


def test_a_cut_off_progress_line_is_dropped(net, capsys, monkeypatch, tmp_path):
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1", "--stt", "local"]
    assert run(argv, capsys)[0] == 5
    (progress,) = [f for f in stt_files(tmp_path) if f.endswith(".jsonl")]
    with open(tmp_path / ".cache" / "pod-tldr" / "stt" / progress, "a") as fh:
        fh.write('{"s": 49.5, "e": 5')  # the run was killed mid-write
    code, _, err = run(argv, capsys)
    assert code == 5 and "Carrying on from 00:49" in err
    code, _, err = run(argv, capsys)
    assert code in (0, None) and "Carrying on from 01:39" in err, (
        "the third round lost round 2"
    )
    assert [round(c[0], 1) for c in calls["transcribe"]] == [0, 49.5, 99.5]


@pytest.mark.parametrize(
    "feed_lang, passed",
    [("en-us", "en"), ("nb-no", "no"), ("iw", "he"), ("fil", "tl"), ("xx", None)],
)
def test_feed_languages_whisper_does_not_know_are_detected(
    net, capsys, monkeypatch, feed_lang, passed
):
    calls = fake_engine(monkeypatch, SPOKEN)
    tok = types.ModuleType("faster_whisper.tokenizer")
    tok._LANGUAGE_CODES = ("en", "no", "he", "tl", "zh")
    monkeypatch.setitem(sys.modules, "faster_whisper.tokenizer", tok)
    net(audio_routes()[1])
    code, _, err = run(
        [FEED_URL + "#guid=ep-1", "--stt", "local", "--lang", feed_lang], capsys
    )
    assert code in (0, None), err
    assert calls["transcribe"][0][1]["language"] == passed


def test_the_rerun_keeps_the_rounds_deadline(net, capsys, monkeypatch):
    calls = fake_engine(monkeypatch, SPOKEN)
    monkeypatch.setenv(fat.RERUN_ENV, "1")
    monkeypatch.setenv(
        fat.DEADLINE_ENV, f"{time.time() - 1:.3f}"
    )  # the parent used it up
    downloads, routes = audio_routes()
    net(routes)
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 5 and "ran out of time" in err
    assert calls["transcribe"] == []
    # Outside a rerun the variable is ignored.
    monkeypatch.delenv(fat.RERUN_ENV)
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err


def no_engine(monkeypatch):
    # None in sys.modules makes `import faster_whisper` raise ImportError.
    monkeypatch.setitem(sys.modules, "faster_whisper", None)


def set_local_python(monkeypatch, tmp_path, problem=None):
    """POD_TLDR_LOCAL_PYTHON names a file that stands in for the user's own Python,
    which has faster-whisper unless a problem is given."""
    python = tmp_path / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    python.chmod(0o755)
    monkeypatch.setenv("POD_TLDR_LOCAL_PYTHON", str(python))
    monkeypatch.setattr(fat, "local_python_problem", lambda path: problem)
    return str(python)


def test_missing_faster_whisper_is_a_clear_failure(net, capsys, monkeypatch):
    no_engine(monkeypatch)
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must run nothing")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 4
    assert "needs the faster-whisper package, which is not installed" in err
    assert "POD_TLDR_LOCAL_PYTHON=" in err and fat.LOCAL_PIN in err
    # The hint is for another Python, so it names the PyAV pin for each.
    for pin in ("18.1.1", *fat.AV_PINS.values()):
        assert f"av=={pin}" in err


@pytest.mark.parametrize("value", ["/nowhere/python", "python3"])
def test_a_wrong_local_python_is_a_clear_failure(net, capsys, monkeypatch, value):
    no_engine(monkeypatch)
    monkeypatch.setenv("POD_TLDR_LOCAL_PYTHON", value)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 4 and "not the full path of a Python" in err


def test_missing_faster_whisper_reruns_with_the_users_python(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    python = set_local_python(monkeypatch, tmp_path)
    seen = {}

    def fake_call(cmd, env):
        seen.update(cmd=cmd, env=env)
        return 0

    monkeypatch.setattr(fat.subprocess, "call", fake_call)
    net(audio_routes()[1])
    monkeypatch.setenv("POD_TLDR_STT", "local")
    code, _, _ = run([FEED_URL + "#guid=ep-1", "--lang", "en-us"], capsys)
    assert code == 0
    assert seen["cmd"][0] == python
    assert seen["cmd"][1].endswith("fetch_audio_transcript.py")
    assert seen["cmd"][2:] == [
        FEED_URL + "#guid=ep-1",
        "--stt",
        "local",
        "--max-chars",
        "25000",
        "--lang",
        "en-us",
    ]
    assert seen["env"][fat.RERUN_ENV] == "1"
    # The child gets what is left of this round, not a fresh budget.
    left = float(seen["env"][fat.DEADLINE_ENV]) - time.time()
    assert fat.LOCAL_BUDGET - 30 < left <= fat.LOCAL_BUDGET + 1


# The rerun, as a real second process: faster-whisper "loads" there (a stand-in
# module), and it goes through transcribe_local, lock included, to the transcript an
# earlier run finished. Its argv: this scripts folder and the audio link.
RERUN_CHILD = """
import sys, time, types
sys.modules["faster_whisper"] = types.ModuleType("faster_whisper")
sys.path.insert(0, sys.argv[1])
import fetch_audio_transcript as fat
segs, lang, detail = fat.transcribe_local(sys.argv[2], "en", time.monotonic() + 60, [])
print(segs, lang, detail)
"""


def test_the_rerun_gets_the_episode_lock(net, capsys, monkeypatch, tmp_path):
    # Regression: the parent took the episode's lock and then reran, so the child
    # found it held and every rerun failed with exit 1.
    import subprocess

    no_engine(monkeypatch)
    python = set_local_python(monkeypatch, tmp_path)
    monkeypatch.setenv("POD_TLDR_LOCAL_DEVICE", "cpu")
    audio = "https://cdn.example.com/ep1.mp3"
    key = fat.hashlib.sha256(audio.encode()).hexdigest()[:16]
    model_key = fat.hashlib.sha256(b"small").hexdigest()[:8]
    progress = Path(fat.stt_cache_dir()) / f"{key}-{model_key}.jsonl"
    progress.write_text(
        '{"lang": "en"}\n{"s": 0.0, "e": 4.5, "t": " Hello there."}\n{"done": true}\n'
    )
    child = {}

    def real_child(cmd, env):
        assert cmd[0] == python
        done = subprocess.run(
            [sys.executable, "-c", RERUN_CHILD, str(SCRIPTS), audio],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        child.update(code=done.returncode, out=done.stdout, err=done.stderr)
        return done.returncode

    monkeypatch.setattr(fat.subprocess, "call", real_child)
    net(audio_routes()[1])
    code, _, _ = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert child["code"] == 0, child["err"]
    assert "Hello there." in child["out"] and "local, CPU" in child["out"]
    assert code == 0
    # And the lock is free again for the next run.
    with fat._episode_lock(audio):
        pass


def test_a_local_python_that_fails_is_a_clear_failure(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path)
    monkeypatch.setattr(fat.subprocess, "call", lambda cmd, env: 2)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 4 and "stopped with exit code 2" in err


def test_a_local_python_killed_by_a_signal_is_not_called_missing(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path)
    monkeypatch.setattr(fat.subprocess, "call", lambda cmd, env: -9)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 1 and "stopped by signal 9" in err
    assert "not installed" not in err


def test_a_local_python_without_faster_whisper_is_not_run(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path, problem="/v/python cannot load it: boom")
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 4 and "/v/python cannot load it: boom" in err


@pytest.mark.parametrize("problem", [None, "/v/python cannot load it: boom"])
def test_this_pythons_own_faster_whisper_is_the_fallback(
    net, capsys, monkeypatch, tmp_path, problem
):
    # A bad POD_TLDR_LOCAL_PYTHON (a deleted venv, or one whose install failed)
    # falls back to the faster-whisper this Python has, with a note.
    fake_engine(monkeypatch, SPOKEN)
    if problem:
        set_local_python(monkeypatch, tmp_path, problem=problem)
    else:
        monkeypatch.setenv("POD_TLDR_LOCAL_PYTHON", str(tmp_path / "gone" / "python"))
    sys.modules["faster_whisper"].__version__ = "0.9.0"
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err
    assert "trying it anyway" in err
    assert (problem or "not the full path of a Python") in err


def test_the_probe_reports_a_python_without_faster_whisper():
    problem = fat.local_python_problem(sys.executable)
    assert problem.startswith(f"{sys.executable} cannot load it: ")
    assert "faster_whisper" in problem


def test_the_probe_reports_a_python_too_old(monkeypatch):
    done = fat.subprocess.CompletedProcess([], 3, stdout="3.8\n", stderr="")
    monkeypatch.setattr(fat.subprocess, "run", lambda *a, **k: done)
    assert "is Python 3.8, and this needs 3.9 or later" in fat.local_python_problem("p")


def test_the_probe_reports_a_python_that_cannot_run(tmp_path):
    assert "could not be run" in fat.local_python_problem(str(tmp_path / "none"))


def test_in_a_rerun_a_missing_faster_whisper_does_not_loop(net, capsys, monkeypatch):
    no_engine(monkeypatch)
    monkeypatch.setenv(fat.RERUN_ENV, "1")
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 4 and "cannot load it" in err


def test_no_key_message_mentions_local(net, capsys):
    net({FEED_URL: (200, feed_xml())})
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4 and "POD_TLDR_STT=local" in err


def check_output(capsys):
    with pytest.raises(SystemExit) as e:
        ft.check()
    assert e.value.code == 0
    return capsys.readouterr().out


def prepare(capsys):
    return run(["--prepare-local"], capsys)


def test_check_reports_local_and_whether_the_model_is_there(
    monkeypatch, capsys, tmp_path
):
    monkeypatch.setenv("POD_TLDR_STT", "local")
    no_engine(monkeypatch)
    assert "stt: local (faster-whisper not installed)" in check_output(capsys)
    # A Python the user set that has no faster-whisper does not count.
    set_local_python(monkeypatch, tmp_path, problem="/v/python cannot load it")
    assert "stt: local (faster-whisper not installed)" in check_output(capsys)
    monkeypatch.setattr(fat, "local_python_problem", lambda path: None)
    assert "stt: local (model not downloaded)" in check_output(capsys)
    monkeypatch.delenv("POD_TLDR_LOCAL_PYTHON")
    fake_engine(monkeypatch, SPOKEN)
    assert "stt: local (model not downloaded)" in check_output(capsys)
    code, out, err = prepare(capsys)
    assert code in (0, None), err
    assert "Local speech-to-text is ready: small on the CPU." in out
    assert re.search(r"^stt: local$", check_output(capsys), re.M)
    # Another model chosen since: that one is not downloaded.
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "medium")
    assert "stt: local (model not downloaded)" in check_output(capsys)


def test_prepare_local_downloads_the_model(monkeypatch, capsys):
    calls = fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    folder = model_folder("fetched")
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", f"print({folder!r})"]
    )
    code, out, err = prepare(capsys)
    assert code in (0, None), err
    assert "Downloading the small speech model (about 0.5 GB)" in err
    assert f"Model: {folder}" in out
    assert calls["models"] == [
        (folder, "cpu", "int8")
    ]  # it was loaded once to check it


def test_prepare_local_that_runs_out_of_time_says_to_run_it_again(monkeypatch, capsys):
    fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", SLOW_DOWNLOAD]
    )
    monkeypatch.setattr(fat, "PREPARE_BUDGET", 1)
    code, _, err = prepare(capsys)
    assert code == 5 and "still downloading" in err


def test_prepare_local_falls_back_to_the_cpu_and_remembers(monkeypatch, capsys):
    calls = fake_engine(monkeypatch, SPOKEN)
    Model = sys.modules["faster_whisper"].WhisperModel

    class GpuFails(Model):
        def __init__(self, path, device, **k):
            if device == "cuda":
                raise RuntimeError("CUDA failed with error out of memory")
            super().__init__(path, device, **k)

    sys.modules["faster_whisper"].WhisperModel = GpuFails
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    code, out, err = prepare(capsys)
    assert code in (0, None), err
    assert "the GPU failed" in err
    assert "ready: small on the CPU" in out
    assert model_path(calls) == "small"
    # Later runs go straight to the CPU instead of trying the GPU again.
    assert fat.local_device() == "cpu"


def test_prepare_local_without_faster_whisper(monkeypatch, capsys):
    no_engine(monkeypatch)
    code, _, err = prepare(capsys)
    assert code == 4 and "needs the faster-whisper package" in err


def test_prepare_local_reruns_with_the_users_python(monkeypatch, capsys, tmp_path):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path)
    seen = {}
    monkeypatch.setattr(
        fat.subprocess, "call", lambda cmd, env: seen.update(cmd=cmd, env=env) or 0
    )
    code, _, _ = prepare(capsys)
    assert code == 0
    assert seen["cmd"][2:] == ["--prepare-local"]
    left = float(seen["env"][fat.DEADLINE_ENV]) - time.time()
    assert fat.PREPARE_BUDGET - 30 < left <= fat.PREPARE_BUDGET + 1


def test_queue_runs_do_not_download_the_model(net, capsys, monkeypatch, tmp_path):
    calls = fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: pytest.fail("must not download")
    )
    net(audio_routes()[1])
    code, _, err = run(
        [FEED_URL + "#guid=ep-1", "--stt", "local", "--no-model-download"], capsys
    )
    assert code == 4
    assert "small speech model for local speech-to-text is not downloaded yet" in err
    assert "/library-setup" in err
    assert calls["transcribe"] == []
    assert not [f for f in stt_files(tmp_path) if not f.endswith(".lock")]


def test_a_cut_off_model_download_is_downloaded_again(net, capsys, monkeypatch):
    calls = fake_engine(monkeypatch, SPOKEN)
    partial = Path(model_folder("partial"))
    (partial / "model.bin").unlink()  # config and tokenizer, but no model.bin yet
    sys.modules["faster_whisper"].download_model = lambda name, local_files_only=False: (
        str(partial)
    )
    folder = model_folder("complete")
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", f"print({folder!r})"]
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err
    assert calls["models"][0][0] == folder


def test_a_folder_named_like_the_model_is_not_taken_for_it(
    net, capsys, monkeypatch, tmp_path
):
    calls = fake_engine(monkeypatch, SPOKEN)
    (tmp_path / "work" / "small").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "work")
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None), err
    assert model_path(calls) == "small" and os.path.isabs(calls["models"][0][0])


def test_another_faster_whisper_version_reruns_with_the_users_python(
    net, capsys, monkeypatch, tmp_path
):
    fake_engine(monkeypatch, SPOKEN)
    sys.modules["faster_whisper"].__version__ = "1.0.3"
    python = set_local_python(monkeypatch, tmp_path)
    seen = {}
    monkeypatch.setattr(
        fat.subprocess, "call", lambda cmd, env: seen.update(cmd=cmd) or 0
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code == 0 and seen["cmd"][0] == python
    # Without one it says so and goes on with what is there.
    monkeypatch.delenv("POD_TLDR_LOCAL_PYTHON")
    code, out, err = run([FEED_URL + "#guid=ep-1", "--stt", "local"], capsys)
    assert code in (0, None) and "not the tested version" in err


def test_fetch_transcript_passes_prepare_local_and_no_model_download_on(monkeypatch):
    seen = []
    monkeypatch.setattr(fat, "main", lambda argv: seen.append(argv))
    monkeypatch.setattr(sys, "argv", ["fetch_transcript.py", "--prepare-local"])
    ft.main()
    monkeypatch.setattr(
        sys,
        "argv",
        ["fetch_transcript.py", FEED_URL + "#guid=ep-1", "--no-model-download"],
    )
    ft.main()
    assert seen[0] == ["--prepare-local"]
    assert seen[1][-1] == "--no-model-download"


def test_fetch_transcript_passes_stt_local_on(monkeypatch):
    seen = {}
    monkeypatch.setattr(fat, "main", lambda argv: seen.setdefault("argv", argv))
    monkeypatch.setattr(
        sys, "argv", ["fetch_transcript.py", FEED_URL + "#guid=ep-1", "--stt", "local"]
    )
    ft.main()
    assert seen["argv"][-2:] == ["--stt", "local"]
