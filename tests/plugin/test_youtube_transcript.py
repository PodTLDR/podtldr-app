"""The YouTube transcript script and its bundled youtube-transcript-api.

No test reaches YouTube: a local HTTP server stands in for it.
"""

from __future__ import annotations

import ast
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugins" / "pod-tldr" / "skills" / "summarize" / "scripts"
VENDOR = SCRIPTS / "vendor"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(VENDOR))

import fetch_transcript as ft  # noqa: E402
import youtube_transcript_api as yta  # noqa: E402
from youtube_transcript_api import _http, _transcripts  # noqa: E402

VIDEO = "abcdefghijk"
CAPTIONS = '<transcript><text start="1.5" dur="2">Tom &amp;amp; Ann</text></transcript>'


@pytest.fixture
def youtube(monkeypatch):
    """A stand-in YouTube. Tests change `state`; it records the requests it got."""
    state = {"langs": [("en", "asr")], "captions": CAPTIONS, "watch": None, "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body, status=200):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self):
            state["seen"].append((self.path, dict(self.headers)))
            if self.path.startswith("/watch"):
                page = state["watch"] and state["watch"](self.headers)
                self.answer(*(page or ('"INNERTUBE_API_KEY": "key-1"',)))
            else:
                self.answer(state["captions"])

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            state["seen"].append((self.path, json.loads(body)))
            tracks = [
                {
                    "baseUrl": f"{base}/captions?lang={code}",
                    "name": {"runs": [{"text": code}]},
                    "languageCode": code,
                    "kind": kind,
                }
                for code, kind in state["langs"]
            ]
            answer = {"playabilityStatus": {"status": "OK"}}
            if tracks:
                answer["captions"] = {
                    "playerCaptionsTracklistRenderer": {"captionTracks": tracks}
                }
            self.answer(json.dumps(answer))

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(_transcripts, "WATCH_URL", base + "/watch?v={video_id}")
    monkeypatch.setattr(
        _transcripts, "INNERTUBE_API_URL", base + "/player?key={api_key}"
    )
    yield state
    server.shutdown()
    server.server_close()


def test_captions_are_fetched_with_the_bundled_library(youtube):
    assert Path(yta.__file__).is_relative_to(VENDOR)
    assert ft.via_transcript_api(VIDEO, ["en"]) == ([(1.5, "Tom & Ann")], "en", "auto")
    (watch, headers), (player, body), _ = youtube["seen"]
    assert watch == f"/watch?v={VIDEO}" and headers["Accept-Language"] == "en-US"
    assert player == "/player?key=key-1" and body["videoId"] == VIDEO


def test_the_asked_language_wins_and_any_other_is_the_fallback(youtube):
    youtube["langs"] = [("de", ""), ("fr", "")]
    assert ft.via_transcript_api(VIDEO, ["fr"])[1:] == ("fr", "manual")
    assert ft.via_transcript_api(VIDEO, ["en"])[1:] == ("de", "manual")


def test_the_consent_page_is_answered_with_a_cookie(monkeypatch, youtube):
    # The cookie is for .youtube.com; here it has to reach the local server.
    real = _http._Cookies.set
    monkeypatch.setattr(
        _http._Cookies,
        "set",
        lambda self, name, value, domain: real(self, name, value, "127.0.0.1"),
    )
    consent = (
        '<form action="https://consent.youtube.com/s"><input name="v" value="cb.1">'
    )
    youtube["watch"] = lambda headers: (
        None if "CONSENT=YES+cb.1" in headers.get("Cookie", "") else (consent,)
    )
    assert ft.via_transcript_api(VIDEO, ["en"])[1] == "en"


def test_the_consent_cookie_is_sent_to_youtube():
    import urllib.request

    cookies = _http._Cookies()
    cookies.set("CONSENT", "YES+cb.1", domain=".youtube.com")
    sent = {}
    for url in ("https://www.youtube.com/watch?v=x", "https://example.com/"):
        request = urllib.request.Request(url)
        cookies.add_cookie_header(request)
        sent[url] = request.get_header("Cookie")
    assert list(sent.values()) == ["CONSENT=YES+cb.1", None]


@pytest.mark.parametrize(
    "status, error", [(429, yta.IpBlocked), (500, yta.YouTubeRequestFailed)]
)
def test_http_errors_become_the_librarys_errors(youtube, status, error):
    youtube["watch"] = lambda headers: ("no", status)
    with pytest.raises(error):
        ft.via_transcript_api(VIDEO, ["en"])


def test_a_video_without_captions(youtube):
    youtube["langs"] = []
    with pytest.raises(yta.TranscriptsDisabled):
        ft.via_transcript_api(VIDEO, ["en"])


def test_captions_that_declare_entities_are_refused(youtube):
    youtube["captions"] = '<!DOCTYPE t [<!ENTITY a "b">]><transcript/>'
    with pytest.raises(ValueError, match="entities"):
        ft.via_transcript_api(VIDEO, ["en"])


def test_a_certificate_problem_gets_a_hint(monkeypatch):
    def fail(vid, langs):
        raise OSError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")

    monkeypatch.setattr(ft, "via_transcript_api", fail)
    monkeypatch.setattr(ft, "via_ytdlp", lambda vid, langs: None)
    fail.__name__ = "via_transcript_api"
    monkeypatch.setattr(sys, "argv", ["fetch_transcript.py", VIDEO])
    with pytest.raises(SystemExit) as e:
        ft.main()
    assert "Install Certificates.command" in str(e.value.code)


def test_an_empty_caption_track_falls_back_to_ytdlp(monkeypatch, capsys):
    tried = []

    def empty(vid, langs):
        tried.append("api")
        return [], "en", "manual"

    def ytdlp(vid, langs):
        tried.append("yt-dlp")
        return [(0.0, "Hello from yt-dlp.")], "en", "manual"

    monkeypatch.setattr(ft, "via_transcript_api", empty)
    monkeypatch.setattr(ft, "via_ytdlp", ytdlp)
    monkeypatch.setattr(ft, "fetch_metadata", lambda vid: {})
    monkeypatch.setattr(ft, "fetch_page_facts", lambda vid: {})
    monkeypatch.setattr(sys, "argv", ["fetch_transcript.py", VIDEO])
    ft.main()
    assert tried == ["api", "yt-dlp"]
    assert "Hello from yt-dlp." in capsys.readouterr().out


def test_empty_caption_tracks_everywhere_are_a_failure(monkeypatch):
    def empty(vid, langs):
        return [], "en", "manual"

    empty.__name__ = "via_transcript_api"
    monkeypatch.setattr(ft, "via_transcript_api", empty)
    monkeypatch.setattr(ft, "via_ytdlp", lambda vid, langs: None)
    monkeypatch.setattr(sys, "argv", ["fetch_transcript.py", VIDEO])
    with pytest.raises(SystemExit) as e:
        ft.main()
    assert "via_transcript_api: the caption track has no text" in str(e.value.code)


@pytest.mark.skipif(not hasattr(sys, "stdlib_module_names"), reason="needs Python 3.10")
def test_the_scripts_import_only_the_standard_library():
    own = {"fetch_transcript", "fetch_audio_transcript", "youtube_transcript_api"}
    optional = {"faster_whisper", "ctranslate2"}  # local speech-to-text only
    for path in SCRIPTS.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in sys.stdlib_module_names | own | optional, (path, name)


def test_the_bundled_library_keeps_its_license():
    folder = VENDOR / "youtube_transcript_api"
    assert "Jonas Depoix" in (folder / "LICENSE").read_text()
    assert "1.2.6" in (folder / "README.md").read_text()
