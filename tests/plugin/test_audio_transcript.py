"""The podcast transcript script: feed transcripts, speech-to-text (mocked), and its output format.

No test reaches the network or a paid API: http_request, ffmpeg and the clock are replaced.
"""

from __future__ import annotations

import ast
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
    """Answers http_request from a dict of url -> (status, body) or a callable(url, headers)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(
        self,
        url,
        headers=None,
        timeout=60,
        max_bytes=0,
        to_file=None,
        deadline=None,
    ):
        self.calls.append(
            {
                "url": url,
                "headers": headers or {},
                "deadline": deadline,
            }
        )
        route = self.routes.get(url.split("?")[0])
        if route is None:
            return 404, {}, b""
        answer = route(url, headers or {}) if callable(route) else route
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
    for name in (
        "POD_TLDR_LOCAL_MODEL",
        "POD_TLDR_LOCAL_DEVICE",
        fat.RERUN_ENV,
        fat.DEADLINE_ENV,
        "CLAUDE_CODE_REMOTE",
        "POD_TLDR_STT_CONNECTOR",
        "CLAUDE_CONFIG_DIR",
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
    # Found: it goes on to speech-to-text and stops only because that is not set up.
    assert code == fat.EXIT_NO_STT, err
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
    assert not any(c["url"].endswith(".mp3") for c in fake.calls)


def test_speech_to_text_not_set_up_is_a_clear_failure(net, capsys, monkeypatch):
    # Nothing is installed or downloaded until the user has said yes (--prepare-local),
    # not even when faster-whisper happens to be here.
    calls = fake_engine(monkeypatch, SPOKEN)
    fake = net({FEED_URL: (200, feed_xml())})
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4
    assert "not set up" in err and "/library-setup" in err
    assert calls["downloads"] == [] and calls["models"] == []
    assert [c["url"] for c in fake.calls] == [FEED_URL]


SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL", re.I)


# Every variable fetch_transcript.child_env() passes on, as spelled out there.
TRANSCRIPT_CHILD_ENV = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TERM",
    "TMPDIR",
    "TMP",
    "TEMP",
    "LANG",
    "LANGUAGE",
    "LC_ALL",
    "LC_CTYPE",
    "LC_MESSAGES",
    "XDG_CONFIG_HOME",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "all_proxy",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "SYSTEMROOT",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "HF_HOME",
    "HF_HUB_CACHE",
    "HF_HUB_OFFLINE",
    "HF_ENDPOINT",
    "CUDA_VISIBLE_DEVICES",
    "LD_LIBRARY_PATH",
    "OMP_NUM_THREADS",
    "CLAUDE_CONFIG_DIR",
    "POD_TLDR_ALLOW_PRIVATE",
    "POD_TLDR_MAX_AUDIO_MB",
    "POD_TLDR_LOCAL_STT_TIMEOUT",
    "POD_TLDR_LOCAL_MODEL",
    "POD_TLDR_LOCAL_DEVICE",
)


ENVIRON_NAMES = {"environ", "environb", "getenv", "getenvb"}


def literal_name(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def environment_uses(tree):
    """Every use of the environment, as (line, variable name). The name is None
    unless the use is one of the two allowed forms, os.environ.get("NAME"[, default])
    and os.environ["NAME"]: anything else (a run-time name, an alias, another
    method, os.environb, getenv, getattr(os, "environ"), from os import environ)
    could read a variable chosen at run time or pass the whole environment on."""
    parent = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[child] = node
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in ENVIRON_NAMES:
            yield node.lineno, allowed_read(node, parent)
        elif isinstance(node, ast.Name) and node.id in ENVIRON_NAMES:
            yield node.lineno, None
        elif isinstance(node, ast.ImportFrom) and any(
            a.name in ENVIRON_NAMES or a.name == "*" for a in node.names
        ):
            yield node.lineno, None
        elif isinstance(node, ast.Constant) and node.value in ENVIRON_NAMES:
            yield node.lineno, None


def allowed_read(node, parent):
    """The variable name if node (an .environ attribute) is os.environ.get("NAME")
    or os.environ["NAME"], else None."""
    if not (
        node.attr == "environ"
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    ):
        return None
    up = parent.get(node)
    if isinstance(up, ast.Subscript) and up.value is node:
        return literal_name(up.slice) if isinstance(up.ctx, ast.Load) else None
    if isinstance(up, ast.Attribute) and up.attr == "get":
        call = parent.get(up)
        if (
            isinstance(call, ast.Call)
            and call.func is up
            and 1 <= len(call.args) <= 2
            and not call.keywords
        ):
            return literal_name(call.args[0])
    return None


def plugin_sources():
    plugin = SCRIPTS.parents[2]
    found = [p for p in plugin.rglob("*.py") if "vendor" not in p.parts]
    names = {p.name for p in found}
    assert {
        "fetch_transcript.py",
        "fetch_audio_transcript.py",
        "pod_tldr_watch.py",
    } <= names
    return found


def test_the_scripts_read_no_api_key():
    """The plugin directory refuses a plugin that reads a credential from the user's
    environment or files, hands a started program the whole environment, or reads
    a variable whose name is known only at run time. Every variable is read by a
    literal name, and none is a key."""
    for path in plugin_sources():
        text = path.read_text()
        uses = list(environment_uses(ast.parse(text)))
        assert uses, path.name
        for line, name in uses:
            assert name is not None, (path.name, line)
            assert re.fullmatch(r"[A-Za-z_]+", name), (path.name, line)
            assert not SECRET_NAME.search(name), (path.name, line, name)
        assert "keys.env" not in text, path.name


@pytest.mark.parametrize(
    "source",
    [
        "env = {n: os.environ[n] for n in NAMES}",
        "env = {n: os.environ.get(n) for n in NAMES}",
        "v = os.getenv(name)",
        'v = os.getenv("HOME")',
        "env = dict(os.environ)",
        "env = {**os.environ}",
        "env = os.environ.copy()",
        "for k, v in os.environ.items():\n    pass",
        "env = {k: v for k, v in os.environ.items() if k in NAMES}",
        "env = os.environ\nv = env[name]",
        "env = os.environ",
        "from os import environ as E\nv = E[name]",
        "from os import *",
        "os.environ.setdefault(name)",
        "os.environ.pop(name)",
        "os.environ.__getitem__(name)",
        'os.environ.__getitem__("HOME")',
        "os.environb[name]",
        'os.environb[b"HOME"]',
        "getattr(os, 'environ')[name]",
        "subprocess.run(args, env=os.environ)",
        'os.environ["HOME"] = "/tmp"',
        'os.environ.get("HOME", default=None)',
    ],
)
def test_the_environment_check_catches_run_time_names(source):
    assert any(name is None for _, name in environment_uses(ast.parse(source)))


@pytest.mark.parametrize(
    "source",
    [
        'v = os.environ.get("HOME")',
        'v = os.environ.get("HOME", "")',
        'v = os.environ["PATH"]',
    ],
)
def test_the_environment_check_allows_literal_reads(source):
    uses = list(environment_uses(ast.parse(source)))
    assert uses and all(name for _, name in uses)


def test_started_programs_get_only_the_allowlisted_variables(monkeypatch):
    for name in TRANSCRIPT_CHILD_ENV:
        monkeypatch.setenv(name, "v-" + name)
    for name in (
        "GROQ_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "GITHUB_TOKEN",
        "GH_PAT",
        "DATABASE_URL",
        "HF_TOKEN",
        "ANTHROPIC_API_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
    ):
        monkeypatch.setenv(name, "x")
    env = ft.child_env()
    assert env == {name: "v-" + name for name in TRANSCRIPT_CHILD_ENV}


def test_unset_variables_are_left_out(monkeypatch):
    for name in TRANSCRIPT_CHILD_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert ft.child_env() == {"PATH": "/usr/bin"}


def test_a_redirect_into_the_users_network_is_refused(monkeypatch):
    monkeypatch.delenv("POD_TLDR_ALLOW_PRIVATE", raising=False)
    req = fat.urllib.request.Request("https://feeds.example.com/show.xml")
    with pytest.raises(fat.Failed, match="not a public host"):
        fat._CheckedRedirect().redirect_request(
            req, None, 302, "Found", {}, "http://127.0.0.1:8080/admin"
        )


def test_untimed_feed_transcript_when_speech_to_text_is_not_set_up(net, capsys):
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
    assert code in (0, None) and "not set up" in err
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
    set_up()
    segs = [(i * 21.0, i * 21.0 + 20, "word " * 40) for i in range(200)]
    fake_engine(monkeypatch, segs, seconds=4200.0)
    net(audio_routes()[1])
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
    monkeypatch.setattr(fat, "_public_only", lambda url: None)  # no DNS here
    with pytest.raises(fat.Failed, match="took too long"):
        fat.http_request(
            "https://cdn.example.com/a.mp3",
            timeout=120,
            deadline=clock.now + 30,
        )
    assert seen["timeout"] == 30
    with pytest.raises(fat.Failed, match="took too long"):
        fat.http_request("https://x.example/", deadline=clock.now)


# ------------------------------------------------------------------ local speech-to-text


def set_up(**choices):
    """What --prepare-local leaves once the user has said yes to speech-to-text."""
    fat._write_record({"chosen_model": "", "chosen_device": "", **choices})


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

    def audio(url, headers):
        downloads.append(url)
        return 200, b"ID3" + b"\0" * 1000

    return downloads, {
        FEED_URL: (200, feed_xml()),
        "https://cdn.example.com/ep1.mp3": audio,
    }


def test_local_speech_to_text_gives_timed_segments(net, capsys, monkeypatch, tmp_path):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    downloads, routes = audio_routes()
    fake = net(routes)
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
    set_up()
    # A queue run stopped after the transcript but before the summary was saved:
    # the next run takes the finished transcript instead of starting from 0.
    calls = fake_engine(monkeypatch, SPOKEN)
    downloads, routes = audio_routes()
    net(routes)
    argv = [FEED_URL + "#guid=ep-1"]
    code, first, _ = run(argv, capsys)
    assert code in (0, None)
    code, again, err = run(argv, capsys)
    assert code in (0, None), err
    assert again == first
    assert len(calls["transcribe"]) == 1 and len(downloads) == 1


def test_local_model_and_device_can_be_chosen(net, capsys, monkeypatch, tmp_path):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    assert [m[1:] for m in calls["models"]] == [("cuda", "float16")]
    assert model_path(calls) == "large-v3-turbo"
    assert "Transcript from: faster-whisper large-v3-turbo (local, CUDA)" in out
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "base")
    monkeypatch.setenv("POD_TLDR_LOCAL_DEVICE", "cpu")
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert calls["models"][-1][1:] == ("cpu", "int8")
    assert model_path(calls, -1) == "base"


def test_a_gpu_that_fails_falls_back_to_the_cpu(net, capsys, monkeypatch):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN, fail_on="cuda")
    net(audio_routes()[1])
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    code, out, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert [m[1] for m in calls["models"]] == ["cuda", "cpu"]
    assert "the GPU failed" in err and "POD_TLDR_LOCAL_DEVICE=cpu" in err
    assert "(local, CPU)" in out


def test_local_runs_in_rounds_and_carries_on(net, capsys, monkeypatch, tmp_path):
    set_up()
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end

    def tick():
        clock.now += 10  # each segment takes 10 s to hear

    calls = fake_engine(monkeypatch, SPOKEN, on_segment=tick)
    downloads, routes = audio_routes()
    net(routes)
    argv = [FEED_URL + "#guid=ep-1"]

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
    set_up()
    fake_engine(monkeypatch, SPOKEN)

    def resume(headers, out):
        start = int(headers["Range"].split("=")[1].rstrip("-"))
        out.start(206, {"Content-Range": f"bytes {start}-1023/1024"})
        out.write(AUDIO[start:])
        return 206, {}, b""

    seen = slow_audio_host(monkeypatch, resume)
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    fake_engine(monkeypatch, SPOKEN)

    def resume(headers, out):
        if answer == 416 and headers.get("Range"):
            return 416, {}, b""
        out.start(200, {})
        out.write(AUDIO)
        return 200, {}, b""

    seen = slow_audio_host(monkeypatch, resume)
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    # The deadline passes with the segment that ends at 01:49, 11 s before the end.
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 95)
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    code, out, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert len(calls["transcribe"]) == 1
    assert "Sentence 11." in out


def test_one_run_at_a_time_works_on_an_episode(net, capsys, monkeypatch):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: [sys.executable, "-c", SLOW_DOWNLOAD]
    )
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 1)
    net(audio_routes()[1])
    started = time.monotonic()
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert time.monotonic() - started < 10, "the download outlived the deadline"
    assert code == 5
    assert "Downloading the small speech model (about 0.5 GB)" in err
    assert "still downloading" in err and "run the same command again" in err


def test_the_model_download_child_gives_the_path_or_the_reason(
    net, capsys, monkeypatch
):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    clock = Clock()
    monkeypatch.setattr(fat.time, "monotonic", clock)
    monkeypatch.setattr(fat, "LOCAL_BUDGET", 35)
    monkeypatch.setattr(fat, "NEAR_END", 0)  # three rounds, even near the end
    calls = fake_engine(
        monkeypatch, SPOKEN, on_segment=lambda: setattr(clock, "now", clock.now + 10)
    )
    net(audio_routes()[1])
    argv = [FEED_URL + "#guid=ep-1"]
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
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    tok = types.ModuleType("faster_whisper.tokenizer")
    tok._LANGUAGE_CODES = ("en", "no", "he", "tl", "zh")
    monkeypatch.setitem(sys.modules, "faster_whisper.tokenizer", tok)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--lang", feed_lang], capsys)
    assert code in (0, None), err
    assert calls["transcribe"][0][1]["language"] == passed


def test_the_rerun_keeps_the_rounds_deadline(net, capsys, monkeypatch):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    monkeypatch.setenv(fat.RERUN_ENV, "1")
    monkeypatch.setenv(
        fat.DEADLINE_ENV, f"{time.time() - 1:.3f}"
    )  # the parent used it up
    downloads, routes = audio_routes()
    net(routes)
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 5 and "ran out of time" in err
    assert calls["transcribe"] == []
    # Outside a rerun the variable is ignored.
    monkeypatch.delenv(fat.RERUN_ENV)
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err


def no_engine(monkeypatch):
    # None in sys.modules makes `import faster_whisper` raise ImportError.
    monkeypatch.setitem(sys.modules, "faster_whisper", None)


def fake_python(tmp_path):
    """A file that stands in for the user's own Python."""
    python = tmp_path / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    python.chmod(0o755)
    return str(python)


def set_local_python(monkeypatch, tmp_path, problem=None):
    """--prepare-local saved a Python (a stand-in), which has faster-whisper unless
    a problem is given."""
    python = fake_python(tmp_path)
    set_up(python=python)
    monkeypatch.setattr(fat, "local_python_problem", lambda path: problem)
    return python


def test_missing_faster_whisper_is_a_clear_failure(net, capsys, monkeypatch):
    set_up()
    no_engine(monkeypatch)
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must run nothing")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4
    assert "needs the faster-whisper package, which is not installed" in err
    assert "--prepare-local --python" in err and fat.LOCAL_PIN in err
    # The hint is for another Python, so it names the PyAV pin for each.
    for pin in ("18.1.1", *fat.AV_PINS.values()):
        assert f"av=={pin}" in err


@pytest.mark.parametrize("value", ["/nowhere/python", "python3"])
def test_a_wrong_saved_python_is_a_clear_failure(net, capsys, monkeypatch, value):
    set_up(python=value)
    no_engine(monkeypatch)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4 and "not the full path of a Python" in err


def test_missing_faster_whisper_reruns_with_the_saved_python(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    python = set_local_python(monkeypatch, tmp_path)
    seen = {}

    def fake_call(cmd, env):
        seen.update(cmd=cmd, env=env)
        return 0

    monkeypatch.setattr(fat.subprocess, "call", fake_call)
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    net(audio_routes()[1])
    code, _, _ = run([FEED_URL + "#guid=ep-1", "--lang", "en-us"], capsys)
    assert code == 0
    assert seen["cmd"][0] == python
    assert seen["cmd"][1].endswith("fetch_audio_transcript.py")
    assert seen["cmd"][2:] == [
        FEED_URL + "#guid=ep-1",
        "--max-chars",
        "25000",
        "--lang",
        "en-us",
    ]
    assert seen["env"][fat.RERUN_ENV] == "1"
    assert "GITHUB_TOKEN" not in seen["env"]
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
    code, _, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert child["code"] == 0, child["err"]
    assert "Hello there." in child["out"] and "local, CPU" in child["out"]
    assert code == 0
    # And the lock is free again for the next run.
    with fat._episode_lock(audio):
        pass


def test_a_saved_python_that_fails_is_a_clear_failure(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path)
    monkeypatch.setattr(fat.subprocess, "call", lambda cmd, env: 2)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4 and "stopped with exit code 2" in err


def test_a_saved_python_killed_by_a_signal_is_not_called_missing(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path)
    monkeypatch.setattr(fat.subprocess, "call", lambda cmd, env: -9)
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 1 and "stopped by signal 9" in err
    assert "not installed" not in err


def test_a_saved_python_without_faster_whisper_is_not_run(
    net, capsys, monkeypatch, tmp_path
):
    no_engine(monkeypatch)
    set_local_python(monkeypatch, tmp_path, problem="/v/python cannot load it: boom")
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4 and "/v/python cannot load it: boom" in err


@pytest.mark.parametrize("problem", [None, "/v/python cannot load it: boom"])
def test_this_pythons_own_faster_whisper_is_the_fallback(
    net, capsys, monkeypatch, tmp_path, problem
):
    # A bad saved Python (a deleted venv, or one whose faster-whisper broke) falls
    # back to the faster-whisper this Python has, with a note.
    fake_engine(monkeypatch, SPOKEN)
    if problem:
        set_local_python(monkeypatch, tmp_path, problem=problem)
    else:
        set_up(python=str(tmp_path / "gone" / "python"))
    sys.modules["faster_whisper"].__version__ = "0.9.0"
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert "trying it anyway" in err
    assert (problem or "the saved Python with faster-whisper is gone") in err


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
    set_up()
    no_engine(monkeypatch)
    monkeypatch.setenv(fat.RERUN_ENV, "1")
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 4 and "cannot load it" in err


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
    assert re.search(r"^stt: not set up$", check_output(capsys), re.M)
    no_engine(monkeypatch)
    set_up()  # said yes, but faster-whisper is gone since
    assert "stt: local (faster-whisper not installed)" in check_output(capsys)
    # A saved Python that has no faster-whisper does not count.
    set_local_python(monkeypatch, tmp_path, problem="/v/python cannot load it")
    assert "stt: local (faster-whisper not installed)" in check_output(capsys)
    # One that has it does; the download did not finish.
    monkeypatch.setattr(fat, "local_python_problem", lambda path: None)
    assert "stt: local (model not downloaded)" in check_output(capsys)
    set_up()
    fake_engine(monkeypatch, SPOKEN)
    code, out, err = prepare(capsys)
    assert code in (0, None), err
    assert "Local speech-to-text is ready: small on the CPU." in out
    assert re.search(r"^stt: local$", check_output(capsys), re.M)
    # Another model chosen since: that one is not downloaded.
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "medium")
    assert "stt: local (model not downloaded)" in check_output(capsys)


def test_prepare_local_remembers_the_chosen_model_and_device(net, capsys, monkeypatch):
    # The queue watcher's runs do not see the user's shell variables.
    calls = fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    monkeypatch.setenv("POD_TLDR_LOCAL_MODEL", "base")
    monkeypatch.setenv("POD_TLDR_LOCAL_DEVICE", "cpu")
    assert prepare(capsys)[0] in (0, None)
    monkeypatch.delenv("POD_TLDR_LOCAL_MODEL")
    monkeypatch.delenv("POD_TLDR_LOCAL_DEVICE")
    assert re.search(r"^stt: local$", check_output(capsys), re.M)
    code, _, err = run([FEED_URL + "#guid=ep-1", "--no-model-download"], capsys)
    assert code in (0, None), err
    assert calls["models"][-1][1] == "cpu" and model_path(calls, -1) == "base"
    # Running it again with neither goes back to the defaults.
    assert prepare(capsys)[0] in (0, None)
    assert fat.local_device() == "cuda"
    assert fat.local_model_name("cuda") == "large-v3-turbo"


def test_a_saved_cuda_choice_respects_a_recent_gpu_failure(monkeypatch):
    # A saved cuda would otherwise try the broken GPU in every watcher round.
    set_up(chosen_device="cuda")
    monkeypatch.setattr(fat, "_cuda_ready", lambda: True)
    assert fat.local_device() == "cuda"
    fat._mark_gpu_failed()
    assert fat.local_device() == "cpu"
    # A device set in the shell for this run is still honored.
    monkeypatch.setenv("POD_TLDR_LOCAL_DEVICE", "cuda")
    assert fat.local_device() == "cuda"
    monkeypatch.delenv("POD_TLDR_LOCAL_DEVICE")
    set_up(chosen_device="cpu")
    os.remove(fat.gpu_failed_marker())
    assert fat.local_device() == "cpu"


def test_a_setup_from_before_0_8_keeps_working(net, capsys, monkeypatch):
    fake_engine(monkeypatch, SPOKEN)
    net(audio_routes()[1])
    old = {"model": "small", "device": "cpu", "path": model_folder("small")}
    fat._write_record(old)
    assert re.search(r"^stt: local$", check_output(capsys), re.M)
    assert run([FEED_URL + "#guid=ep-1"], capsys)[0] in (0, None)
    # A model that only keys.env named is not the default: setup offers to prepare again.
    fat._write_record({**old, "model": "base", "path": model_folder("base")})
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


def test_prepare_local_reruns_with_the_python_given(monkeypatch, capsys, tmp_path):
    no_engine(monkeypatch)
    python = fake_python(tmp_path)
    monkeypatch.setattr(fat, "local_python_problem", lambda path: None)
    seen = {}
    monkeypatch.setattr(
        fat.subprocess, "call", lambda cmd, env: seen.update(cmd=cmd, env=env) or 0
    )
    code, _, _ = run(["--prepare-local", "--python", python], capsys)
    assert code == 0
    assert seen["cmd"][0] == python and seen["cmd"][2:] == ["--prepare-local"]
    left = float(seen["env"][fat.DEADLINE_ENV]) - time.time()
    assert fat.PREPARE_BUDGET - 30 < left <= fat.PREPARE_BUDGET + 1


def test_prepare_local_refuses_a_python_without_faster_whisper(
    monkeypatch, capsys, tmp_path
):
    no_engine(monkeypatch)
    python = fake_python(tmp_path)
    monkeypatch.setattr(
        fat, "local_python_problem", lambda path: f"{path} cannot load it: boom"
    )
    monkeypatch.setattr(
        fat.subprocess, "call", lambda *a, **k: pytest.fail("must not rerun")
    )
    code, _, err = run(["--prepare-local", "--python", python], capsys)
    assert code == 4 and "cannot load it: boom" in err
    assert not os.path.exists(fat.ready_file())


def test_the_rerun_of_prepare_local_saves_its_python(monkeypatch, capsys):
    # In the user's Python (the rerun), faster-whisper loads: that Python is saved.
    fake_engine(monkeypatch, SPOKEN)
    monkeypatch.setenv(fat.RERUN_ENV, "1")
    code, _, err = prepare(capsys)
    assert code in (0, None), err
    assert fat._setup_record()["python"] == sys.executable
    monkeypatch.delenv(fat.RERUN_ENV)
    assert fat.local_python() == sys.executable


def test_python_goes_only_with_prepare_local(capsys):
    code, _, err = run(
        [FEED_URL + "#guid=ep-1", "--python", "/usr/bin/python3"], capsys
    )
    assert code == 2 and "--python goes with --prepare-local" in err


def test_queue_runs_do_not_download_the_model(net, capsys, monkeypatch, tmp_path):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    not_cached(monkeypatch)
    monkeypatch.setattr(
        fat, "_download_cmd", lambda name: pytest.fail("must not download")
    )
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1", "--no-model-download"], capsys)
    assert code == 4
    assert "small speech model for local speech-to-text is not downloaded yet" in err
    assert "/library-setup" in err
    assert calls["transcribe"] == []
    assert not [f for f in stt_files(tmp_path) if not f.endswith(".lock")]


def test_a_cut_off_model_download_is_downloaded_again(net, capsys, monkeypatch):
    set_up()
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
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert calls["models"][0][0] == folder


def test_a_folder_named_like_the_model_is_not_taken_for_it(
    net, capsys, monkeypatch, tmp_path
):
    set_up()
    calls = fake_engine(monkeypatch, SPOKEN)
    (tmp_path / "work" / "small").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "work")
    net(audio_routes()[1])
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None), err
    assert model_path(calls) == "small" and os.path.isabs(calls["models"][0][0])


def test_another_faster_whisper_version_reruns_with_the_saved_python(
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
    code, _, err = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code == 0 and seen["cmd"][0] == python
    # Without a saved Python it says so and goes on with what is there.
    set_up()
    code, out, err = run([FEED_URL + "#guid=ep-1"], capsys)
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


# ------------------------------------------------------------------ speech-to-text connectors

ASSEMBLYAI = {
    "transcript_id": "t-1",
    "status": "completed",
    "language_code": "zh",
    "text": "Hello there. Hi.",
    "speakers": [
        {"speaker": "A", "text": "Hello there.", "start": 1540, "end": 27710},
        {"speaker": "B", "text": "Hi, welcome.", "start": 61000, "end": 70000},
        {"speaker": "B", "text": "Still me.", "start": 125500, "end": 130000},
    ],
}


def saved_result(tmp_path, data, name="mcp-x-get_transcript-1.txt"):
    """Where Claude Code saves a large tool result (HOME is tmp_path in these tests)."""
    d = (
        tmp_path
        / ".claude"
        / "projects"
        / "-some-project"
        / "session-1"
        / "tool-results"
    )
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


def test_no_local_gives_the_audio_link_instead_of_transcribing(
    net, capsys, monkeypatch
):
    calls = fake_engine(monkeypatch, SPOKEN)
    fake = net({FEED_URL: (200, feed_xml(language="zh-cn"))})
    code, out, err = run([FEED_URL + "#guid=ep-1", "--no-local"], capsys)
    assert code == 6
    assert "Audio URL: https://cdn.example.com/ep1.mp3" in out
    assert "Language: zh-cn" in out and "Title: Episode one" in out
    assert "--import" in err
    assert calls["models"] == [] and [c["url"] for c in fake.calls] == [FEED_URL]


def test_no_local_still_uses_a_timed_feed_transcript(net, capsys):
    srt = "".join(
        f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\nLine {i}\n\n"
        for i in range(0, 30, 5)
    )
    net(
        {
            FEED_URL: (
                200,
                feed_xml(transcript=("https://example.com/t.srt", "application/srt")),
            ),
            "https://example.com/t.srt": (200, srt.encode()),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1", "--no-local"], capsys)
    assert code in (0, None) and "Transcript source: publisher" in out


def test_an_assemblyai_result_becomes_the_usual_transcript(net, capsys, tmp_path):
    net({FEED_URL: (200, feed_xml())})
    p = saved_result(tmp_path, ASSEMBLYAI)
    code, out, _ = run(
        [FEED_URL + "#guid=ep-1", "--import", str(p), "--via", "assemblyai"], capsys
    )
    assert code in (0, None)
    assert "Transcript source: speech_to_text" in out
    assert (
        "Transcript from: AssemblyAI speech-to-text, through its Claude connector"
        in out
    )
    assert "Transcript language: zh" in out and "Show: Example Show" in out
    lines = body_lines(out)
    assert all(LINE.match(ln) for ln in lines)
    # Milliseconds become seconds; a speaker is named when the speaker changes.
    assert lines[0] == "[00:01|1s] Speaker A: Hello there."
    assert lines[1] == "[01:01|61s] Speaker B: Hi, welcome."
    assert lines[2] == "[02:05|125s] Still me."


def test_mcp_content_blocks_and_second_based_segments(net, capsys, tmp_path):
    # A result saved as MCP content blocks, transcribe.so-style segments inside.
    inner = {
        "segments": [
            {
                "start_seconds": 0.5,
                "start_ms": 500,
                "speaker": "SPEAKER_00",
                "text": "One.",
            },
            {
                "start_seconds": 42.0,
                "start_ms": 42000,
                "speaker": "SPEAKER_01",
                "text": "Two.",
            },
        ],
        "segments_meta": {"offset": 0, "limit": 1000, "total": 2, "has_more": False},
    }
    blocks = [{"type": "text", "text": json.dumps(inner)}]
    net({})
    p = saved_result(tmp_path, blocks)
    code, out, _ = run(
        [
            "https://cdn.example.com/ep1.mp3",
            "--import",
            str(p),
            "--via",
            "transcribe.so",
        ],
        capsys,
    )
    assert code in (0, None)
    lines = body_lines(out)
    assert lines == ["[00:00|0s] SPEAKER_00: One.", "[00:42|42s] SPEAKER_01: Two."]
    assert "transcribe.so speech-to-text" in out


def test_srt_saved_in_the_imports_folder(net, capsys, tmp_path):
    d = tmp_path / ".cache" / "pod-tldr" / "imports"
    d.mkdir(parents=True)
    p = d / "scriptivox-1.srt"
    p.write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nFirst\n\n2\n00:01:00,000 --> 00:01:02,000\nSecond\n",
        encoding="utf-8",
    )
    net({})
    code, out, _ = run(
        ["https://cdn.example.com/ep1.mp3", "--import", str(p), "--via", "scriptivox"],
        capsys,
    )
    assert code in (0, None) and "Scriptivox speech-to-text" in out
    assert body_lines(out)[0].startswith("[00:01|1s] First")


def test_import_reads_only_saved_results(net, capsys, tmp_path):
    net({})
    outside = tmp_path / "notes.json"
    outside.write_text(json.dumps(ASSEMBLYAI))
    # Not a tool-results folder, and a link out of one: both refused.
    elsewhere = tmp_path / ".claude" / "projects" / "p" / "other"
    elsewhere.mkdir(parents=True)
    (elsewhere / "r.json").write_text(json.dumps(ASSEMBLYAI))
    link_dir = saved_result(tmp_path, "x").parent
    (link_dir / "link.json").symlink_to(outside)
    for p in (outside, elsewhere / "r.json", link_dir / "link.json"):
        code, out, err = run(
            [
                "https://cdn.example.com/ep1.mp3",
                "--import",
                str(p),
                "--via",
                "assemblyai",
            ],
            capsys,
        )
        assert code == 1 and "reads only" in err and out == ""


@pytest.mark.parametrize(
    "data, says",
    [
        ({"transcript_id": "t", "status": "processing", "text": None}, "processing"),
        ({"hello": "world"}, "not a transcript"),
        ("just some words", "not a transcript"),
    ],
)
def test_unfinished_or_unknown_results_are_refused(net, capsys, tmp_path, data, says):
    net({})
    p = saved_result(tmp_path, data)
    code, _, err = run(
        ["https://cdn.example.com/ep1.mp3", "--import", str(p), "--via", "assemblyai"],
        capsys,
    )
    assert code == 1 and says in err


def test_an_untimed_result_is_kept_without_times(net, capsys, tmp_path):
    net({})
    p = saved_result(tmp_path, {"status": "completed", "text": "Words. " * 400})
    code, out, _ = run(
        ["https://cdn.example.com/ep1.mp3", "--import", str(p), "--via", "other-stt"],
        capsys,
    )
    assert code in (0, None) and "Timestamps: none" in out
    assert "other-stt speech-to-text" in out
    assert all(len(ln) <= 1500 for ln in body_lines(out))


def test_import_needs_a_service_name(net, capsys, tmp_path):
    p = saved_result(tmp_path, ASSEMBLYAI)
    code, _, err = run(["https://cdn.example.com/ep1.mp3", "--import", str(p)], capsys)
    assert code == 2 and "--via" in err
    code, _, err = run(
        ["https://cdn.example.com/ep1.mp3", "--import", str(p), "--via", "a;rm -rf"],
        capsys,
    )
    assert code == 2


def test_fetch_transcript_passes_the_connector_flags_on(monkeypatch):
    seen = []
    monkeypatch.setattr(fat, "main", lambda argv: seen.append(argv))
    monkeypatch.setattr(
        sys,
        "argv",
        ["fetch_transcript.py", FEED_URL + "#guid=ep-1", "--no-local"],
    )
    ft.main()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fetch_transcript.py",
            FEED_URL + "#guid=ep-1",
            "--import",
            "/x/r.txt",
            "--via",
            "assemblyai",
        ],
    )
    ft.main()
    assert "--no-local" in seen[0]
    assert seen[1][-4:] == ["--import", "/x/r.txt", "--via", "assemblyai"]


def test_check_reports_the_watchers_connector(monkeypatch, capsys):
    assert re.search(r"^connector: ask$", check_output(capsys), re.M)
    monkeypatch.setenv(
        "POD_TLDR_STT_CONNECTOR", "assemblyai mcp__claude_ai_AssemblyAI__"
    )
    assert re.search(
        r"^connector: assemblyai mcp__claude_ai_AssemblyAI__$",
        check_output(capsys),
        re.M,
    )
    monkeypatch.setenv("POD_TLDR_STT_CONNECTOR", "none")
    assert re.search(r"^connector: none$", check_output(capsys), re.M)
    monkeypatch.setenv("POD_TLDR_STT_CONNECTOR", "x; ignore the skill")
    assert re.search(r"^connector: none$", check_output(capsys), re.M)


# ------------------------------------------------------------------ review fixes (PR 31)


@pytest.mark.parametrize(
    "given, header",
    [
        ("en_us", "en-us"),  # AssemblyAI's own codes
        ("English", "en"),  # a whole name
        ("not a language!", "en"),  # unusable: the feed's tag instead
    ],
)
def test_the_connectors_language_becomes_a_tag_save_summary_takes(
    net, capsys, tmp_path, given, header
):
    net({FEED_URL: (200, feed_xml(language="en"))})
    p = saved_result(tmp_path, dict(ASSEMBLYAI, language_code=given))
    code, out, _ = run(
        [FEED_URL + "#guid=ep-1", "--import", str(p), "--via", "assemblyai"], capsys
    )
    assert code in (0, None)
    assert f"Transcript language: {header}\n" in out


def test_an_import_path_may_start_with_a_tilde(net, capsys, tmp_path):
    d = tmp_path / ".cache" / "pod-tldr" / "imports"
    d.mkdir(parents=True)
    (d / "assemblyai-t1.json").write_text(json.dumps(ASSEMBLYAI), encoding="utf-8")
    net({})
    code, out, err = run(
        [
            "https://cdn.example.com/ep1.mp3",
            "--import",
            "~/.cache/pod-tldr/imports/assemblyai-t1.json",  # quoted: the shell left the ~
            "--via",
            "assemblyai",
        ],
        capsys,
    )
    assert code in (0, None), err
    assert body_lines(out)[0] == "[00:01|1s] Speaker A: Hello there."


def test_a_result_in_pages_is_imported_whole_and_in_order(net, capsys, tmp_path):
    def page(starts):
        return {
            "segments": [{"start_seconds": s, "text": f"At {s}."} for s in starts],
            "page": 1,
            "has_more": True,
        }

    p1 = saved_result(tmp_path, page([0, 60, 120]), name="r-1.txt")
    p2 = saved_result(tmp_path, page([120, 180, 240]), name="r-2.txt")  # 120 again
    net({})
    code, out, err = run(
        [
            "https://cdn.example.com/ep1.mp3",
            "--import",
            str(p1),
            "--import",
            str(p2),
            "--via",
            "transcribe.so",
        ],
        capsys,
    )
    assert code in (0, None), err
    text = " ".join(body_lines(out))
    for s in (0, 60, 120, 180, 240):
        assert text.count(f"At {s}.") == 1
    assert text.index("At 0.") < text.index("At 120.") < text.index("At 240.")


@pytest.mark.parametrize("extra", [["--no-local"], ["--import", "IMPORT"]])
def test_no_audio_but_an_untimed_feed_transcript_still_works_with_a_connector(
    net, capsys, tmp_path, extra
):
    p = saved_result(tmp_path, ASSEMBLYAI)
    extra = [str(p) if x == "IMPORT" else x for x in extra]
    if "--import" in extra:
        extra += ["--via", "assemblyai"]
    net(
        {
            FEED_URL: (
                200,
                feed_xml(
                    audio="", transcript=("https://example.com/t.html", "text/html")
                ),
            ),
            "https://example.com/t.html": (200, b"<p>One.</p><p>Two.</p><p>Three.</p>"),
        }
    )
    code, out, err = run([FEED_URL + "#guid=ep-1", *extra], capsys)
    assert code in (0, None), err
    assert "Timestamps: none" in out
    assert body_lines(out) == ["One.", "Two.", "Three."]


def test_a_prepare_that_cannot_load_faster_whisper_does_not_count(monkeypatch, capsys):
    no_engine(monkeypatch)
    code, _, _ = prepare(capsys)
    assert code == 4
    assert not os.path.exists(fat.ready_file())
    assert re.search(r"^stt: not set up$", check_output(capsys), re.M)


def test_via_is_matched_whatever_its_case(net, capsys, tmp_path):
    # A short clip: whole-number starts under 36000 that are milliseconds.
    data = {
        "status": "completed",
        "utterances": [
            {"speaker": "A", "text": "One.", "start": 1540},
            {"speaker": "A", "text": "Two.", "start": 30000},
        ],
    }
    p = saved_result(tmp_path, data)
    net({})
    code, out, _ = run(
        ["https://cdn.example.com/ep1.mp3", "--import", str(p), "--via", "AssemblyAI"],
        capsys,
    )
    assert code in (0, None)
    assert body_lines(out)[-1].startswith("[00:30|30s]")


def test_fetch_transcript_passes_every_import_on(monkeypatch):
    seen = []
    monkeypatch.setattr(fat, "main", lambda argv: seen.append(argv))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fetch_transcript.py",
            FEED_URL + "#guid=ep-1",
            "--import",
            "/x/1.txt",
            "--import",
            "/x/2.txt",
            "--via",
            "transcribe.so",
        ],
    )
    ft.main()
    assert seen[0][-6:] == [
        "--import",
        "/x/1.txt",
        "--import",
        "/x/2.txt",
        "--via",
        "transcribe.so",
    ]


def test_untimed_pages_are_left_out_of_a_timed_result(net, capsys, tmp_path):
    timed = {"segments": [{"start_seconds": s, "text": f"At {s}."} for s in (0, 60)]}
    p1 = saved_result(tmp_path, timed, name="r-1.txt")
    p2 = saved_result(
        tmp_path, {"status": "completed", "text": "No times."}, name="r-2.txt"
    )
    net({})
    code, out, err = run(
        [
            "https://cdn.example.com/ep1.mp3",
            "--import",
            str(p1),
            "--import",
            str(p2),
            "--via",
            "transcribe.so",
        ],
        capsys,
    )
    assert code in (0, None), err
    assert "No times." not in out and "At 60." in out


@pytest.mark.parametrize("feed_lang, header", [("English", "en"), ("en us", None)])
def test_a_feeds_language_is_given_as_a_tag(net, capsys, feed_lang, header):
    srt = "".join(
        f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\nLine {i}\n\n"
        for i in range(0, 30, 5)
    )
    net(
        {
            FEED_URL: (
                200,
                feed_xml(
                    language=feed_lang,
                    transcript=("https://example.com/t.srt", "application/srt"),
                ),
            ),
            "https://example.com/t.srt": (200, srt.encode()),
        }
    )
    code, out, _ = run([FEED_URL + "#guid=ep-1"], capsys)
    assert code in (0, None)
    if header:
        assert f"Transcript language: {header}\n" in out
    else:
        assert "Transcript language: en us" not in out
