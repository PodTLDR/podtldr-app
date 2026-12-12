#!/usr/bin/env python3
"""Fetch a podcast episode's transcript as timestamped text.

Usage: fetch_audio_transcript.py <episode> [--lang zh] [--stt auto|groq|dashscope|local] [--max-chars N]
                                 [--no-model-download]
       fetch_audio_transcript.py <feed URL>             (lists the feed's episodes)
       fetch_audio_transcript.py --prepare-local        (gets local speech-to-text ready now)

<episode> is an episode link, <feed URL>#guid=<guid> (the Pod TLDR library page
and list_feed_episodes give these), or the episode's audio file link.
fetch_transcript.py hands every link that is not YouTube to this script, so the
summarize and run-queue skills run one command for both.

Prints the same shape as the YouTube script: a header, then
`[mm:ss|<seconds>s] text` lines, about 20 seconds each. Long transcripts are
written to ~/.cache/pod-tldr/transcripts/ instead of stdout.

Where the transcript comes from, in order:
  1. The feed's own <podcast:transcript> (SRT, WebVTT or JSON, which have
     timestamps). Free, and about 1 episode in 20 has one.
  2. Speech-to-text, one of:
       - Groq Whisper (whisper-large-v3-turbo) for English and most languages,
         key GROQ_API_KEY;
       - Alibaba Cloud Model Studio fun-asr for Chinese (feed language zh*,
         or --lang zh), key DASHSCOPE_API_KEY;
       - local: faster-whisper on this computer, no key and no cost
         (--stt local, or POD_TLDR_STT=local). See "Local speech-to-text".
     Keys and settings come from the environment, or from a KEY=value line in
     ~/.config/pod-tldr/keys.env (POD_TLDR_KEYS_FILE overrides the path). The
     queue watcher's runs see only the file. POD_TLDR_STT=groq|dashscope|local
     there makes `--stt auto` (the default) always use that one.
  3. A plain-text or HTML transcript from the feed, without timestamps, when
     there is no key for speech-to-text.

Groq takes files up to 25 MB. A larger file is cut with ffmpeg into 20-minute
mono 16 kHz 32 kbit/s MP3 chunks (about 5 MB each), each transcribed alone,
and every chunk's timestamps are shifted by its start. Without ffmpeg a file
over the limit is refused with a message saying so. fun-asr reads the audio
from its public link itself, so nothing is downloaded or split for it.

Local speech-to-text runs faster-whisper (CTranslate2): the model
`large-v3-turbo` on an NVIDIA GPU with CUDA 12 libraries, `small` on the CPU
(POD_TLDR_LOCAL_MODEL overrides it, e.g. base or medium;
POD_TLDR_LOCAL_DEVICE=cpu|cuda forces the device). The first run downloads the
model into the Hugging Face cache (about 0.5 GB for small, 1.6 GB for
large-v3-turbo). It reads the audio itself, so ffmpeg is not needed. One run
works for at most POD_TLDR_LOCAL_STT_TIMEOUT seconds (480), so it fits in one
shell command; if the episode is not done by then, it keeps what it has under
~/.cache/pod-tldr/stt/ and exits with code 5, and running the same command
again carries on from there. A finished transcript stays there for 3 days (the
audio does not), so running the episode again soon takes it from there.
--prepare-local checks faster-whisper and downloads the model ahead (library
setup runs it), checks that the model loads, and records it in
~/.cache/pod-tldr/local-stt.json; exit 5 means the download is not finished
and running it again carries on. With --no-model-download a run that would
have to download the model fails with code 4 instead (queue runs use it, so an
unattended run never starts a 0.5-1.6 GB download).

Exit codes: 0 done, 1 failed, 2 a feed URL without an episode (the episodes
are listed), 4 no speech-to-text set up (no key, or faster-whisper missing),
5 local speech-to-text not finished yet: run the same command again.

The cloud paths use only the standard library, so they run on any Python 3.9+.
Local speech-to-text needs faster-whisper, which the user installs; this script
never installs it. If this Python cannot import it, the script reruns itself with
the Python that POD_TLDR_LOCAL_PYTHON names (in the environment or keys.env), for
example the one in a virtual environment that has it.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_transcript import merge, transcript_dir, ts  # noqa: E402

EXIT_FAILED, EXIT_PICK, EXIT_NO_KEY, EXIT_AGAIN = 1, 2, 4, 5
USER_AGENT = "pod-tldr/1.0 (+https://podtldr.app)"
FEED_MAX = 32 * 1024 * 1024
TRANSCRIPT_MAX = 10 * 1024 * 1024
AUDIO_MAX = int(os.environ.get("POD_TLDR_MAX_AUDIO_MB", "1024")) * 1024 * 1024
GROQ_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
GROQ_MODEL = os.environ.get("POD_TLDR_GROQ_MODEL", "whisper-large-v3-turbo")
GROQ_MAX_BYTES = int(os.environ.get("POD_TLDR_GROQ_MAX_MB", "24")) * 1024 * 1024
DASHSCOPE_URL = os.environ.get(
    "DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/api/v1"
)
DASHSCOPE_MODEL = os.environ.get("POD_TLDR_DASHSCOPE_MODEL", "fun-asr")
CHUNK_SECONDS = int(os.environ.get("POD_TLDR_CHUNK_SECONDS", "1200"))
# A queue run holds its claim for 15 minutes; stop well before that. The limit
# covers the whole run (feed, download, every upload, retry and poll), not just
# the gaps between them, so no single slow call can outlast the claim.
STT_DEADLINE = int(os.environ.get("POD_TLDR_STT_TIMEOUT", "780"))
# Local speech-to-text is slower than the clouds, so it works in rounds: each
# run stops after this many seconds and the next run carries on. Kept under the
# shell tool's 10-minute limit for one command.
LOCAL_BUDGET = int(os.environ.get("POD_TLDR_LOCAL_STT_TIMEOUT", "480"))
LOCAL_VERSION = "1.2.1"
LOCAL_PIN = f"faster-whisper=={LOCAL_VERSION}"
# --prepare-local downloads the model ahead, in one shell command (10 minutes at
# most); a download it cannot finish carries on when it is run again.
PREPARE_BUDGET = 540
# PyAV 19 dropped an argument faster-whisper 1.2.1 passes when it opens audio.
# These are the releases tested with it for each Python.
AV_PINS = {(3, 9): "15.1.0", (3, 10): "17.1.0"}
AV_PIN = "av==" + AV_PINS.get(sys.version_info[:2], "18.1.1")
LOCAL_DEPS = f"{LOCAL_PIN} {AV_PIN}"
# The install hint is for a separate virtual environment, which may run another
# Python than this one, so it names every pin.
LOCAL_DEPS_HINT = (
    f"{LOCAL_PIN} with av==18.1.1 ("
    + ", ".join(
        f"av=={pin} on Python {major}.{minor}"
        for (major, minor), pin in sorted(AV_PINS.items(), reverse=True)
    )
    + ")"
)
# Run with the user's Python before handing a run to it: exit 3 (and its version)
# if it is too old for this script, 1 if it cannot import faster-whisper.
ENGINE_PROBE = (
    "import sys\n"
    "if sys.version_info < (3, 9):\n"
    "    print('%d.%d' % sys.version_info[:2]); sys.exit(3)\n"
    "import faster_whisper\n"
)
RERUN_ENV = "POD_TLDR_LOCAL_RERUN"
# A round past its deadline still finishes an episode with less than this many
# seconds of audio left.
NEAR_END = 30
# A rerun with POD_TLDR_LOCAL_PYTHON is part of the same round: the parent passes
# on its deadline (a time.time() value) so the child does not start a fresh budget.
DEADLINE_ENV = "POD_TLDR_LOCAL_DEADLINE"
STT_CHOICES = ("auto", "groq", "dashscope", "local")
# Download sizes, said before the first download.
MODEL_GB = {
    "tiny": 0.08,
    "base": 0.15,
    "small": 0.5,
    "medium": 1.5,
    "large-v3-turbo": 1.6,
    "turbo": 1.6,
    "large-v3": 3.1,
    "distil-large-v3": 1.5,
}
AUDIO_EXT = (
    ".mp3",
    ".m4a",
    ".m4b",
    ".aac",
    ".ogg",
    ".oga",
    ".opus",
    ".wav",
    ".flac",
    ".mp4",
)
TIMED_TYPES = ("srt", "subrip", "vtt", "json")
# Language codes feeds use that Whisper knows by another code.
WHISPER_ALIASES = {"nb": "no", "iw": "he", "in": "id", "ji": "yi", "fil": "tl"}
CHINESE = re.compile(r"^(zh|yue|cmn|wuu|nan)(-|$)", re.I)
WHISPER_LANG = {
    "english": "en",
    "chinese": "zh",
    "mandarin": "zh",
    "cantonese": "yue",
    "japanese": "ja",
    "korean": "ko",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "italian": "it",
    "portuguese": "pt",
    "russian": "ru",
    "dutch": "nl",
    "arabic": "ar",
    "hindi": "hi",
    "turkish": "tr",
}


TOO_LONG = "speech-to-text took too long; try again later"


def remaining(deadline):
    """Seconds left before deadline (a time.monotonic() value); Failed once it has passed."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise Failed(TOO_LONG)
    return left


class Failed(Exception):
    """A reason to stop, said in one line the user can act on."""

    def __init__(self, message, code=EXIT_FAILED):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- network


def _public_only(url):
    """Feeds name links on any host. Refuse ones that point into this computer or its network."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Failed(f"only http and https links can be read: {url[:200]}")
    if os.environ.get("POD_TLDR_ALLOW_PRIVATE") == "1":
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise Failed(f"the host {u.hostname} could not be found") from None
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise Failed(f"{u.hostname} is not a public host; it is not read")


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_full_url().startswith(("http://", "https://")) and getattr(
            req, "public_only", False
        ):
            _public_only(newurl)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.public_only = getattr(req, "public_only", False)
        return new


_opener = urllib.request.build_opener(_CheckedRedirect)


def http_request(
    url,
    data=None,
    headers=None,
    method=None,
    timeout=60,
    max_bytes=FEED_MAX,
    public_only=True,
    to_file=None,
    deadline=None,
):
    """(status, headers, body bytes). Body goes to to_file instead when given. HTTP errors are answers, not exceptions.

    With a deadline (a time.monotonic() value), every socket wait is cut to the time left and
    the body stops being read once it passes, so the whole request ends by then."""
    if deadline is not None:
        timeout = min(timeout, remaining(deadline))
    if public_only:
        _public_only(url)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", USER_AGENT)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    req.public_only = public_only
    try:
        resp = _opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(65536)
    except (urllib.error.URLError, OSError) as e:
        if deadline is not None:
            remaining(deadline)  # a wait cut short by the deadline is "out of time"
        reason = getattr(e, "reason", e)
        raise Failed(
            f"could not reach {urllib.parse.urlsplit(url).hostname}: {reason}"
        ) from None
    with resp:
        if to_file is not None and hasattr(to_file, "start"):
            to_file.start(resp.status, resp.headers)
        length = resp.headers.get("Content-Length")
        if length and length.isdigit() and int(length) > max_bytes:
            raise Failed(f"{url[:120]} is too large ({int(length) // 1048576} MB)")
        total, chunks = 0, []
        while True:
            try:
                chunk = resp.read(1 << 16)
            except OSError as e:  # a socket timeout mid-body
                if deadline is not None:
                    remaining(deadline)
                raise Failed(
                    f"{urllib.parse.urlsplit(url).hostname} stopped answering: {e}"
                ) from None
            if not chunk:
                break
            total += len(chunk)
            if deadline is not None:
                remaining(deadline)
            if total > max_bytes:
                raise Failed(
                    f"{url[:120]} is too large (over {max_bytes // 1048576} MB)"
                )
            if to_file is not None:
                to_file.write(chunk)
            else:
                chunks.append(chunk)
        return resp.status, resp.headers, b"".join(chunks)


# ---------------------------------------------------------------- the feed


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _ns(tag):
    return (
        tag[1:].split("}", 1)[0].lower()
        if isinstance(tag, str) and tag.startswith("{")
        else ""
    )


def _clean(s, limit=500):
    if not isinstance(s, str):
        return None
    s = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", s).split())[:limit]
    return s or None


def normalize_link(v):
    """An http(s) link normalised exactly as the server's feed._http_url does, or None.

    The server names an episode with no <guid> by its enclosure link in this form, so the
    plugin must build the same string to find that episode again."""
    if not isinstance(v, str):
        return None
    v = v.strip()
    if len(v) > 2048 or re.search(r"[\x00-\x1f\x7f]", v) or " " in v:
        return None
    try:
        u = urllib.parse.urlsplit(v)
        port = u.port
    except ValueError:
        return None
    scheme = u.scheme.lower()
    host = (u.hostname or "").lower().rstrip(".")
    if scheme not in ("http", "https") or not host or u.username or u.password:
        return None
    if ":" in host:
        host = f"[{host}]"
    default = 80 if scheme == "http" else 443
    netloc = host if port in (None, default) else f"{host}:{port}"
    return urllib.parse.urlunsplit((scheme, netloc, u.path or "/", u.query, u.fragment))


def parse_duration(v):
    v = (v or "").strip()
    if re.fullmatch(r"\d{1,7}(\.\d+)?", v):
        return int(float(v)) or None
    if re.fullmatch(r"\d{1,4}(:\d{1,2}){1,2}(\.\d+)?", v):
        s = 0
        for p in v.split(".", 1)[0].split(":"):
            s = s * 60 + int(p)
        return s or None
    return None


def parse_date(v):
    try:
        d = parsedate_to_datetime((v or "").strip())
    except (TypeError, ValueError, IndexError):
        return None
    if d is None:
        return None
    if d.tzinfo is None:
        from datetime import timezone

        d = d.replace(tzinfo=timezone.utc)
    return d.replace(microsecond=0).isoformat()


def parse_feed(data):
    """{'title','author','link','language','episodes':[{guid,title,published,duration,audio,link,transcripts}]}."""
    if re.search(rb"<!ENTITY", data, re.I):
        raise Failed("the feed declares XML entities, which are not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise Failed("the feed is not well-formed XML") from None
    if _local(root.tag) != "rss" or root.find("channel") is None:
        raise Failed("that link is not an RSS podcast feed")
    ch = root.find("channel")
    feed = {
        "title": None,
        "author": None,
        "link": None,
        "language": None,
        "episodes": [],
    }
    for el in ch:
        name, ns = _local(el.tag), _ns(el.tag)
        if name == "title" and not ns:
            feed["title"] = _clean("".join(el.itertext()), 300)
        elif name == "link" and not ns:
            feed["link"] = _clean(el.text, 2048)
        elif name == "language":
            feed["language"] = _clean(el.text, 35)
            if feed["language"]:
                feed["language"] = feed["language"].replace("_", "-")
        elif name == "author" and "itunes" in ns:
            feed["author"] = _clean("".join(el.itertext()), 300)
        elif name == "item":
            ep = {
                "guid": None,
                "title": None,
                "published": None,
                "duration": None,
                "audio": None,
                "link": None,
                "transcripts": [],
            }
            for c in el:
                n, cns = _local(c.tag), _ns(c.tag)
                if n == "title" and not cns:
                    ep["title"] = _clean("".join(c.itertext()), 500)
                elif n == "guid" and not cns:
                    ep["guid"] = (c.text or "").strip() or None
                elif n == "pubDate":
                    ep["published"] = parse_date(c.text)
                elif n == "link" and not cns:
                    ep["link"] = _clean(c.text, 2048)
                elif n == "enclosure" and not ep["audio"]:
                    ep["audio"] = _clean(c.get("url"), 2048)
                elif n == "duration" and "itunes" in cns:
                    ep["duration"] = parse_duration(c.text)
                elif n == "transcript" and (
                    "podcastindex" in cns or "podcast-namespace" in cns
                ):
                    if c.get("url"):
                        ep["transcripts"].append(
                            {
                                "url": c.get("url").strip(),
                                "type": (c.get("type") or "").strip().lower(),
                                "language": (c.get("language") or "").strip() or None,
                            }
                        )
            # As on the server: with no <guid>, the normalised enclosure link stands in.
            ep["guid"] = ep["guid"] or normalize_link(ep["audio"])
            if ep["guid"]:
                feed["episodes"].append(ep)
    return feed


def split_episode_link(s):
    feed, sep, frag = s.partition("#")
    if not sep or not frag.startswith("guid="):
        return None
    return feed, urllib.parse.unquote(frag[5:])


def episode_link(feed_url, guid):
    return f"{feed_url}#guid={urllib.parse.quote(guid, safe='!$()*+,;:@/?-._~')}"


def is_audio_link(s):
    return urllib.parse.urlsplit(s).path.lower().endswith(AUDIO_EXT)


def fetch_feed(feed_url):
    status, _, body = http_request(
        feed_url,
        headers={"Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.5"},
        timeout=30,
        max_bytes=FEED_MAX,
    )
    if status != 200:
        raise Failed(f"the feed answered HTTP {status}: {feed_url[:200]}")
    return parse_feed(body)


# ---------------------------------------------------------------- feed transcripts


_CUE_TIME = re.compile(r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?")


def _seconds(m):
    h, mi, s, frac = m.group(1), m.group(2), m.group(3), m.group(4) or "0"
    return (
        int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(frac.ljust(3, "0")[:3]) / 1000
    )


def parse_cues(text):
    """SRT and WebVTT: [(start seconds, text)]. Speaker tags <v Name> become 'Name: '."""
    out, last_speaker = [], None
    blocks = re.split(
        r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    )
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        m = _CUE_TIME.search(lines[idx].split("-->")[0])
        if not m:
            continue
        body = " ".join(lines[idx + 1 :])
        speaker = re.search(r"<v(?:\.[\w.-]+)?\s+([^>]+)>", body)
        body = html.unescape(re.sub(r"<[^>]+>", "", body)).strip()
        if not body:
            continue
        if speaker:
            name = speaker.group(1).strip()
            if name != last_speaker:
                body = f"{name}: {body}"
                last_speaker = name
        out.append((_seconds(m), body))
    return out


def parse_json_transcript(data):
    """The Podcasting 2.0 JSON transcript: {"segments": [{"startTime", "body", "speaker"}]}."""
    segs = data.get("segments") if isinstance(data, dict) else None
    if not isinstance(segs, list):
        return []
    out, last_speaker = [], None
    for s in segs:
        if not isinstance(s, dict) or not isinstance(s.get("body"), str):
            continue
        try:
            start = float(s.get("startTime"))
        except (TypeError, ValueError):
            continue
        body = s["body"].strip()
        speaker = s.get("speaker") if isinstance(s.get("speaker"), str) else None
        if speaker and speaker != last_speaker:
            body = f"{speaker}: {body}"
            last_speaker = speaker
        if body:
            out.append((start, body))
    return out


def plain_text(text, is_html):
    if is_html:
        text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
        text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n", text)]
    return [p for p in paras if p]


def _kind(t):
    s = (t.get("type") or "") + " " + urllib.parse.urlsplit(t["url"]).path.lower()
    for k in ("srt", "subrip", "vtt", "json", "html", "plain", ".txt"):
        if k in s:
            return {"subrip": "srt", ".txt": "plain"}.get(k, k)
    return "plain"


def feed_transcript(transcripts, timed):
    """(segments, kind, language) from the first feed transcript of the wanted sort that parses, else None."""
    for t in transcripts:
        kind = _kind(t)
        if (kind in TIMED_TYPES) != timed:
            continue
        try:
            status, _, body = http_request(
                t["url"], timeout=30, max_bytes=TRANSCRIPT_MAX
            )
        except Failed as e:
            print(
                f"note: the feed's {kind} transcript could not be read: {e}",
                file=sys.stderr,
            )
            continue
        if status != 200:
            continue
        text = body.decode("utf-8", "replace")
        if kind == "json":
            try:
                segs = parse_json_transcript(json.loads(text))
            except ValueError:
                segs = []
        elif kind in ("srt", "vtt"):
            segs = parse_cues(text)
        else:
            segs = [(None, p) for p in plain_text(text, kind == "html")]
        if len(segs) >= 3:
            return segs, kind, t.get("language")
    return None


# ---------------------------------------------------------------- speech-to-text


def keys_file():
    if os.environ.get("POD_TLDR_KEYS_FILE"):
        return os.path.expanduser(os.environ["POD_TLDR_KEYS_FILE"])
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, "pod-tldr", "keys.env")


def api_key(name):
    """A key or setting: from the environment, else a NAME=value line in the keys file."""
    if os.environ.get(name, "").strip():
        return os.environ[name].strip()
    path = keys_file()
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return None
    if hasattr(os, "stat") and os.name == "posix" and os.stat(path).st_mode & 0o077:
        print(
            f"note: {path} can be read by other users; run: chmod 600 {path}",
            file=sys.stderr,
        )
    for line in lines:
        k, sep, v = line.strip().removeprefix("export ").partition("=")
        if sep and k.strip() == name:
            return v.strip().strip("'\"") or None
    return None


def no_key(name, provider, signup):
    return Failed(
        f"speech-to-text needs a {provider} API key and none is set up. Get one at {signup}, "
        f"then put the line {name}=<your key> in {keys_file()} (then chmod 600 it), "
        f"or export {name} in the shell that runs Claude Code. The queue watcher reads only the file. "
        f"Or, with no key, run speech-to-text on this computer: add POD_TLDR_STT=local to that file "
        f"(slower; the first run downloads a 0.5 GB model).",
        EXIT_NO_KEY,
    )


def multipart(fields, file_field, filename, content, content_type):
    boundary = "----podtldr" + uuid.uuid4().hex
    out = []
    for k, v in fields:
        out.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    out.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode()
    )
    out.append(content)
    out.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def _api_error(provider, status, body):
    try:
        msg = json.loads(body.decode("utf-8", "replace"))
        msg = (
            (msg.get("error") or {}).get("message")
            if isinstance(msg.get("error"), dict)
            else msg.get("message")
        )
    except (ValueError, AttributeError):
        msg = None
    hint = {
        401: " Check the API key.",
        403: " Check the API key and that the model is enabled for it.",
        413: " The audio chunk is too large.",
        429: " The account's rate limit was reached; try later.",
    }.get(status, "")
    return Failed(
        f"{provider} answered HTTP {status}{': ' + str(msg)[:200] if msg else ''}.{hint}"
    )


def groq_transcribe(path, key, language=None, deadline=None):
    """One file (at most GROQ_MAX_BYTES) to [(start, text)] and the detected language code."""
    with open(path, "rb") as fh:
        content = fh.read()
    fields = [
        ("model", GROQ_MODEL),
        ("response_format", "verbose_json"),
        ("temperature", "0"),
    ]
    if language:
        fields.append(("language", language))
    body, ctype = multipart(
        fields, "file", os.path.basename(path), content, "application/octet-stream"
    )
    for attempt in range(3):
        status, headers, answer = http_request(
            GROQ_URL.rstrip("/") + "/audio/transcriptions",
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {key}", "Content-Type": ctype},
            timeout=300,
            max_bytes=TRANSCRIPT_MAX,
            public_only=False,
            deadline=deadline,
        )
        if (status == 429 or status >= 500) and attempt < 2:
            wait = headers.get("Retry-After") if headers else None
            wait = min(
                float(wait)
                if wait and wait.replace(".", "", 1).isdigit()
                else 5 * (attempt + 1),
                60,
            )
            if deadline is not None and wait >= remaining(deadline):
                raise Failed(TOO_LONG)
            time.sleep(wait)
            continue
        break
    if status != 200:
        raise _api_error("Groq", status, answer)
    data = json.loads(answer.decode("utf-8"))
    segs = [
        (float(s.get("start") or 0), str(s.get("text") or "").strip())
        for s in data.get("segments") or []
        if isinstance(s, dict)
    ]
    lang = data.get("language")
    lang = WHISPER_LANG.get(
        str(lang).lower(), lang if isinstance(lang, str) and len(lang) <= 3 else None
    )
    return [s for s in segs if s[1]], lang


def split_audio(src, workdir, deadline=None):
    """[(offset seconds, chunk path)] of CHUNK_SECONDS-long mono MP3 chunks, cut by ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        size = os.path.getsize(src) // 1048576
        raise Failed(
            f"the audio file is {size} MB, over Groq's {GROQ_MAX_BYTES // 1048576} MB upload limit, and ffmpeg "
            "is not installed to split it. Install ffmpeg (https://ffmpeg.org/download.html), "
            "then retry."
        )
    chunks, start = [], 0
    while start < 864000:
        out = os.path.join(workdir, f"chunk{len(chunks):03d}.mp3")
        try:
            r = subprocess.run(
                [
                    ffmpeg,
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    str(start),
                    "-t",
                    str(CHUNK_SECONDS),
                    "-i",
                    src,
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-b:a",
                    "32k",
                    "-f",
                    "mp3",
                    "-y",
                    out,
                ],
                capture_output=True,
                text=True,
                timeout=900 if deadline is None else min(900, remaining(deadline)),
            )
        except subprocess.TimeoutExpired:
            raise Failed(TOO_LONG) from None
        if r.returncode != 0:
            raise Failed(
                "ffmpeg could not read the audio: "
                + (r.stderr.strip().splitlines() or ["?"])[-1][:200]
            )
        # Past the end ffmpeg writes a header and no audio.
        if not os.path.exists(out) or os.path.getsize(out) < 4096:
            break
        chunks.append((start, out))
        start += CHUNK_SECONDS
    if not chunks:
        raise Failed("ffmpeg found no audio in the file")
    return chunks


def transcribe_groq(audio_url, language, deadline):
    key = api_key("GROQ_API_KEY")
    if not key:
        raise no_key("GROQ_API_KEY", "Groq", "https://console.groq.com/keys")
    whisper_lang = (
        language.split("-")[0].lower()
        if language and re.fullmatch(r"[A-Za-z]{2}(-.*)?", language)
        else None
    )
    with tempfile.TemporaryDirectory(prefix="pod-tldr-audio-") as work:
        src = os.path.join(
            work,
            "episode"
            + (
                os.path.splitext(urllib.parse.urlsplit(audio_url).path)[1][:6] or ".mp3"
            ),
        )
        print("Downloading the audio…", file=sys.stderr)
        with open(src, "wb") as fh:
            status, _, _ = http_request(
                audio_url,
                timeout=120,
                max_bytes=AUDIO_MAX,
                to_file=fh,
                deadline=deadline,
            )
        if status != 200:
            raise Failed(f"the audio file answered HTTP {status}")
        parts = (
            [(0, src)]
            if os.path.getsize(src) <= GROQ_MAX_BYTES
            else split_audio(src, work, deadline)
        )
        segs, detected = [], None
        for i, (offset, path) in enumerate(parts):
            remaining(deadline)
            if len(parts) > 1:
                print(f"Transcribing part {i + 1} of {len(parts)}…", file=sys.stderr)
            got, lang = groq_transcribe(path, key, whisper_lang, deadline)
            detected = detected or lang
            segs += [(offset + t, text) for t, text in got]
    return segs, whisper_lang or detected, f"Groq {GROQ_MODEL}"


def transcribe_dashscope(audio_url, deadline):
    key = api_key("DASHSCOPE_API_KEY")
    if not key:
        raise no_key(
            "DASHSCOPE_API_KEY",
            "Alibaba Cloud Model Studio (DashScope)",
            "https://bailian.console.aliyun.com/ (API keys)",
        )
    base = DASHSCOPE_URL.rstrip("/")
    auth = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    body = json.dumps(
        {
            "model": DASHSCOPE_MODEL,
            "input": {"file_urls": [audio_url]},
            "parameters": {},
        }
    ).encode()
    status, _, answer = http_request(
        base + "/services/audio/asr/transcription",
        data=body,
        method="POST",
        headers={**auth, "X-DashScope-Async": "enable"},
        timeout=60,
        max_bytes=1 << 20,
        public_only=False,
        deadline=deadline,
    )
    if status != 200:
        raise _api_error("DashScope", status, answer)
    task = (json.loads(answer.decode("utf-8")).get("output") or {}).get("task_id")
    if not task:
        raise Failed("DashScope did not start a transcription task")
    print("Transcribing with fun-asr (Chinese)…", file=sys.stderr)
    while True:
        if remaining(deadline) <= 3:
            raise Failed(TOO_LONG)
        time.sleep(3)
        status, _, answer = http_request(
            f"{base}/tasks/{urllib.parse.quote(task)}",
            headers=auth,
            timeout=30,
            max_bytes=1 << 20,
            public_only=False,
            deadline=deadline,
        )
        if status != 200:
            raise _api_error("DashScope", status, answer)
        out = json.loads(answer.decode("utf-8")).get("output") or {}
        state = out.get("task_status")
        if state in ("PENDING", "RUNNING"):
            continue
        if state != "SUCCEEDED":
            raise Failed(
                f"DashScope transcription {str(state).lower()}: {str(out.get('message') or '')[:200]}"
            )
        break
    results = [r for r in out.get("results") or [] if isinstance(r, dict)]
    url = next(
        (
            r.get("transcription_url")
            for r in results
            if r.get("subtask_status") in (None, "SUCCEEDED")
        ),
        None,
    )
    if not url:
        msg = next((r.get("message") for r in results if r.get("message")), "no result")
        raise Failed(f"DashScope could not transcribe the audio: {str(msg)[:200]}")
    status, _, answer = http_request(
        url, timeout=60, max_bytes=TRANSCRIPT_MAX, public_only=False, deadline=deadline
    )
    if status != 200:
        raise Failed(f"DashScope's result answered HTTP {status}")
    segs = []
    for t in json.loads(answer.decode("utf-8")).get("transcripts") or []:
        for s in t.get("sentences") or []:
            if isinstance(s, dict) and str(s.get("text") or "").strip():
                segs.append(
                    (float(s.get("begin_time") or 0) / 1000, str(s["text"]).strip())
                )
    segs.sort(key=lambda s: s[0])
    return segs, "zh", f"Alibaba {DASHSCOPE_MODEL}"


def stt_preference():
    """POD_TLDR_STT (groq, dashscope or local) from the environment or the keys file, or None."""
    pref = (api_key("POD_TLDR_STT") or "").strip().lower()
    return pref if pref in STT_CHOICES[1:] else None


def choose_stt(choice, language):
    """--stt wins; then POD_TLDR_STT; then fun-asr for Chinese and Groq for the rest.

    Local is used only when asked for, never as a guess: it downloads a model and is
    much slower, so the user turns it on once and every run is then predictable."""
    if choice != "auto":
        return choice
    pref = stt_preference()
    if pref:
        return pref
    return "dashscope" if language and CHINESE.match(language) else "groq"


# ---------------------------------------------------------------- local speech-to-text


def local_python():
    """The Python that has faster-whisper (POD_TLDR_LOCAL_PYTHON), or None if not set."""
    path = api_key("POD_TLDR_LOCAL_PYTHON")
    if not path:
        return None
    path = os.path.expanduser(path)
    if not (os.path.isabs(path) and os.path.isfile(path) and os.access(path, os.X_OK)):
        raise missing_engine(
            f"POD_TLDR_LOCAL_PYTHON is {path!r}, which is not the full path of a Python"
        )
    return path


def local_python_problem(python):
    """None if that Python can run this script with faster-whisper, else why not."""
    try:
        done = subprocess.run(
            [python, "-c", ENGINE_PROBE], capture_output=True, text=True, timeout=120
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"{python} could not be run: {e}"
    if done.returncode == 3:
        return f"{python} is Python {done.stdout.strip()}, and this needs 3.9 or later"
    if done.returncode:
        lines = done.stderr.strip().splitlines()
        return f"{python} cannot load it: {lines[-1] if lines else done.returncode}"
    return None


def engine_installed():
    """Whether the user's Python (POD_TLDR_LOCAL_PYTHON) or this one has faster-whisper."""
    try:
        python = local_python()
    except Failed:
        python = None
    if python and local_python_problem(python) is None:
        return True
    try:
        return importlib.util.find_spec("faster_whisper") is not None
    except ValueError:  # already loaded, without a spec
        return True


def missing_engine(detail=""):
    return Failed(
        "local speech-to-text needs the faster-whisper package, which is not installed"
        + (f" ({detail})" if detail else "")
        + f". Install {LOCAL_DEPS_HINT} in a Python virtual environment, as "
        "https://github.com/SYSTRAN/faster-whisper#installation says, and put "
        "POD_TLDR_LOCAL_PYTHON=<full path of that environment's python> in "
        f"{keys_file()}",
        EXIT_NO_KEY,
    )


def _engine_matches(fw):
    """False when this Python has another faster-whisper, or a PyAV it cannot open audio with."""
    version = getattr(fw, "__version__", None)
    if version not in (None, LOCAL_VERSION):
        return False
    av = sys.modules.get("av")
    try:
        return int(str(getattr(av, "__version__", "0")).split(".")[0]) < 19
    except ValueError:
        return True


def load_engine(argv, deadline=None):
    """The faster_whisper module. If it is missing (or not the tested version), rerun
    with the Python the user set in POD_TLDR_LOCAL_PYTHON (exits), or fail."""
    rerun = bool(os.environ.get(RERUN_ENV))
    try:
        import faster_whisper
    except ImportError as e:
        if rerun:
            raise missing_engine(f"{sys.executable} cannot load it: {e}") from None
        faster_whisper = None
    else:
        if rerun or _engine_matches(faster_whisper):
            return faster_whisper
    try:
        python = local_python()
        problem = python and local_python_problem(python)
    except Failed:
        if faster_whisper is None:
            raise
        python, problem = None, "POD_TLDR_LOCAL_PYTHON is not the full path of a Python"
    if not python or problem:
        if faster_whisper is not None:
            print(
                (f"note: {problem}; " if problem else "note: ")
                + "this Python's faster-whisper or PyAV is not the tested version "
                f"({LOCAL_DEPS}); trying it anyway.",
                file=sys.stderr,
            )
            return faster_whisper
        raise missing_engine(problem or "")
    sys.stderr.flush()
    env = dict(os.environ, **{RERUN_ENV: "1"})
    if deadline is not None:
        env[DEADLINE_ENV] = f"{time.time() + deadline - time.monotonic():.3f}"
    code = subprocess.call([python, os.path.abspath(__file__), *argv], env=env)
    if code < 0:
        # Stopped by a signal (out of memory, say): the setup was checked above.
        raise Failed(
            f"local speech-to-text with {python} was stopped by signal {-code}"
        )
    if code not in (0, EXIT_FAILED, EXIT_NO_KEY, EXIT_AGAIN):
        # Not one of this script's own answers, so that Python itself failed.
        raise missing_engine(f"{python} stopped with exit code {code}")
    sys.exit(code)


def _cuda_ready():
    """True if CTranslate2 sees a GPU and the CUDA 12 libraries it needs can be loaded."""
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            return False
    except Exception:  # noqa: BLE001 - any trouble means no GPU
        return False
    import ctypes

    names = (
        ("cublas64_12.dll", "cudnn64_9.dll")
        if os.name == "nt"
        else ("libcublas.so.12", "libcudnn.so.9")
    )
    try:
        for name in names:
            ctypes.CDLL(name)
    except OSError:
        print(
            "note: a GPU is present but its CUDA 12 / cuDNN 9 libraries are not, so "
            "speech-to-text runs on the CPU.",
            file=sys.stderr,
        )
        return False
    return True


def local_device():
    forced = (api_key("POD_TLDR_LOCAL_DEVICE") or "").strip().lower()
    if forced in ("cpu", "cuda"):
        return forced
    if os.path.exists(gpu_failed_marker()):
        return "cpu"  # the GPU failed in the last 3 days: do not try it every run
    return "cuda" if _cuda_ready() else "cpu"


def gpu_failed_marker():
    return os.path.join(stt_cache_dir(), "gpu-failed")


def ready_file():
    """Which model was last loaded here, so --check can tell whether one is downloaded."""
    return os.path.join(os.path.expanduser("~"), ".cache", "pod-tldr", "local-stt.json")


def _remember_model(name, device, path):
    try:
        os.makedirs(os.path.dirname(ready_file()), exist_ok=True)
        with open(ready_file(), "w", encoding="utf-8") as fh:
            json.dump({"model": name, "device": device, "path": path}, fh)
    except OSError:
        pass


def local_model_ready():
    """True when a model for local speech-to-text has been downloaded and loaded here."""
    try:
        with open(ready_file(), encoding="utf-8") as fh:
            rec = json.load(fh)
        path, name = str(rec["path"]), str(rec["model"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    wanted = (api_key("POD_TLDR_LOCAL_MODEL") or "").strip()
    if wanted and wanted != name:
        return False
    return os.path.isfile(os.path.join(path, "model.bin"))


def _model_dir(path):
    """path if it is a complete model folder (a cut-off download has no model.bin yet)."""
    return path if path and os.path.isfile(os.path.join(path, "model.bin")) else None


def local_model_name(device):
    return (api_key("POD_TLDR_LOCAL_MODEL") or "").strip() or (
        "large-v3-turbo" if device == "cuda" else "small"
    )


def stt_cache_dir():
    d = os.path.join(os.path.expanduser("~"), ".cache", "pod-tldr", "stt")
    os.makedirs(d, mode=0o700, exist_ok=True)
    # Leftovers of episodes that were never finished.
    cutoff = time.time() - 3 * 86400
    for name in os.listdir(d):
        path = os.path.join(d, name)
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
        except OSError:
            pass
    return d


def fetch_model(fw, name, deadline, allow_download=True):
    """The model's local folder, downloading it first if needed. Stops at the deadline, not hangs."""
    if os.sep in name or (os.altsep and os.altsep in name):
        return name  # a folder the user gave (POD_TLDR_LOCAL_MODEL=/path/to/model)
    try:
        found = _model_dir(fw.download_model(name, local_files_only=True))
    except Exception:  # noqa: BLE001 - not in the cache yet
        found = None
    if found:
        return found
    size = MODEL_GB.get(name)
    if not allow_download:
        raise Failed(
            f"the {name} speech model for local speech-to-text is not downloaded yet"
            + (f" (about {size} GB)" if size else "")
            + ". Run /library-setup, or `python3 fetch_transcript.py --prepare-local`, "
            "to download it, then try again",
            EXIT_NO_KEY,
        )
    print(
        f"Downloading the {name} speech model"
        + (f" (about {size} GB)" if size else "")
        + " into the Hugging Face cache. This happens once…",
        file=sys.stderr,
    )
    # In a child process that is killed at the deadline: huggingface_hub downloads on
    # worker threads that Python waits for at exit, so a thread here would not stop.
    proc = subprocess.Popen(
        _download_cmd(name),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=dict(os.environ, HF_HUB_DISABLE_PROGRESS_BARS="1"),
        cwd=stt_cache_dir(),
    )
    try:
        out, err = proc.communicate(
            timeout=None if deadline is None else max(0.0, deadline - time.monotonic())
        )
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise Failed(
            f"the {name} speech model is still downloading; run the same command again "
            "to carry on (what has been downloaded is kept)",
            EXIT_AGAIN,
        ) from None
    if proc.returncode != 0:
        lines = err.decode("utf-8", "replace").strip().splitlines()
        reason = lines[-1] if lines else f"exit code {proc.returncode}"
        raise Failed(f"the {name} speech model could not be downloaded: {reason[:200]}")
    lines = out.decode("utf-8", "replace").strip().splitlines()
    if not lines:
        raise Failed(f"the {name} speech model could not be downloaded")
    return lines[-1]


_DOWNLOAD_CHILD = (
    "import sys\n"
    "from faster_whisper import download_model\n"
    "print(download_model(sys.argv[1]))\n"
)


def _download_cmd(name):
    return [sys.executable, "-c", _DOWNLOAD_CHILD, name]


def _read_progress(path):
    """(language or None, [(start, end, text)]) saved by earlier runs, and whether the episode is done.

    A line cut off when a run was stopped is removed, with anything after it, so the
    next round's lines are appended to a clean file."""
    lang, segs, done = None, [], False
    try:
        with open(path, "rb+") as fh:
            good = 0
            for line in fh:
                try:
                    if not line.endswith(b"\n"):
                        raise ValueError("cut off")
                    rec = json.loads(line.decode("utf-8"))
                    if not isinstance(rec, dict):
                        raise ValueError("not a record")
                    seg = (
                        (float(rec["s"]), float(rec["e"]), str(rec["t"]))
                        if "s" in rec
                        else None
                    )
                except (ValueError, KeyError, TypeError):
                    fh.truncate(good)
                    break
                good += len(line)
                if "lang" in rec:
                    lang = rec["lang"] or lang
                if rec.get("done"):
                    done = True
                if seg:
                    segs.append(seg)
    except OSError:
        pass
    return lang, segs, done


def whisper_language(fw, language):
    """The Whisper code for a feed or --lang language, or None to let Whisper detect it."""
    if not language or not re.fullmatch(r"[A-Za-z]{2,3}(-.*)?", language):
        return None
    code = language.split("-")[0].lower()
    code = WHISPER_ALIASES.get(code, code)
    try:
        from faster_whisper.tokenizer import _LANGUAGE_CODES
    except ImportError:  # another faster-whisper layout: trust the code
        return code
    return code if code in _LANGUAGE_CODES else None


def _save(fh, rec):
    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    fh.flush()


def transcribe_local(
    audio_url, language, deadline, argv, device=None, allow_download=True
):
    """Whisper on this computer, in rounds that each end by the deadline.

    Returns ([(start, text)], language, description), like the cloud paths. The audio
    and the segments found so far are kept under ~/.cache/pod-tldr/stt/ between rounds,
    so a run that stops at the deadline (exit code 5) loses nothing. Any other failure
    removes them, so a retry starts clean. A finished transcript is kept (the audio is
    not), so running the episode again within 3 days, for example after a queue run was
    stopped before it saved the summary, takes it from there instead of transcribing again.

    One process at a time works on an episode: a second one (say /summarize while the
    queue watcher is on the same link) stops at once instead of writing the same files.
    The engine is loaded first: when that reruns this script with another Python, the lock is taken
    by the process that transcribes, not by the one waiting for it."""
    fw = load_engine(argv, deadline)
    with _episode_lock(audio_url):
        return _transcribe_locked(
            fw, audio_url, language, deadline, device, allow_download
        )


def _transcribe_locked(fw, audio_url, language, deadline, device, allow_download):
    device = device or local_device()
    model_name = local_model_name(device)
    whisper_lang = whisper_language(fw, language)
    work = stt_cache_dir()
    key = hashlib.sha256(audio_url.encode()).hexdigest()[:16]
    ext = os.path.splitext(urllib.parse.urlsplit(audio_url).path)[1][:6] or ".mp3"
    audio_path = os.path.join(work, key + ext)
    # The segments depend on the model too: another model starts again.
    model_key = hashlib.sha256(model_name.encode()).hexdigest()[:8]
    progress = os.path.join(work, f"{key}-{model_key}.jsonl")

    def clean_up(*paths):
        for p in paths or (audio_path, audio_path + ".part", progress):
            try:
                os.remove(p)
            except OSError:
                pass

    lang, segs, done = _read_progress(progress)
    try:
        if not done:
            if not os.path.exists(audio_path):
                _download_audio(audio_url, audio_path, deadline)
            path = fetch_model(fw, model_name, deadline, allow_download)
            lang, segs = _whisper(
                fw,
                path,
                model_name,
                device,
                audio_path,
                lang or whisper_lang,
                segs,
                progress,
                deadline,
            )
    except Failed as e:
        if e.code == EXIT_AGAIN:
            raise
        if str(e) == TOO_LONG:
            # Out of time before this round got going (a slow download or model load):
            # keep what is saved and let the next round carry on.
            raise Failed(
                "this round ran out of time before it could transcribe more; run the same "
                "command again to carry on",
                EXIT_AGAIN,
            ) from None
        clean_up()
        raise
    except Exception as e:  # noqa: BLE001 - the engine's own errors
        if device == "cuda":
            # The GPU looked usable but is not (missing libraries, too little memory).
            print(
                f"note: the GPU failed ({type(e).__name__}: {str(e)[:120]}); "
                "set POD_TLDR_LOCAL_DEVICE=cpu to skip it. Trying again on the CPU…",
                file=sys.stderr,
            )
            try:
                os.remove(progress)
            except OSError:
                pass
            _mark_gpu_failed()
            return _transcribe_locked(
                fw, audio_url, language, deadline, "cpu", allow_download
            )
        clean_up()
        raise Failed(
            f"local speech-to-text failed: {type(e).__name__}: {str(e)[:200]}"
        ) from None
    clean_up(audio_path)
    return (
        [(start, text) for start, _, text in segs],
        whisper_lang or lang,
        f"faster-whisper {model_name} (local, {'CUDA' if device == 'cuda' else 'CPU'})",
    )


class _episode_lock:
    """An exclusive lock on one episode's files, released when the process ends, even
    if it is killed. Failed (exit 1) if another process holds it."""

    def __init__(self, audio_url):
        key = hashlib.sha256(audio_url.encode()).hexdigest()[:16]
        self.path = os.path.join(stt_cache_dir(), key + ".lock")
        self.fh = None

    def __enter__(self):
        self.fh = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            raise Failed(
                "another run on this computer is transcribing this episode right now; "
                "try again in a few minutes"
            ) from None
        return self

    def __exit__(self, *exc):
        self.fh.close()  # closing the file releases the lock


def _load_model(fw, path, model_name, device):
    print(f"Loading {model_name} on the {device.upper()}…", file=sys.stderr)
    model = fw.WhisperModel(
        path,
        device=device,
        compute_type="float16" if device == "cuda" else "int8",
        cpu_threads=min(8, max(1, (os.cpu_count() or 4) // 2)),
    )
    _remember_model(model_name, device, path)
    return model


def _mark_gpu_failed():
    try:
        with open(gpu_failed_marker(), "w"):
            pass
    except OSError:
        pass


def prepare_local():
    """Check faster-whisper and download the model now, so queue runs find them ready."""
    deadline = local_deadline(time.monotonic(), PREPARE_BUDGET)
    fw = load_engine(["--prepare-local"], deadline)
    device = local_device()
    for attempt in [device] + (["cpu"] if device == "cuda" else []):
        model_name = local_model_name(attempt)
        path = fetch_model(fw, model_name, deadline)
        try:
            _load_model(fw, path, model_name, attempt)
        except Exception as e:  # noqa: BLE001 - the engine's own errors
            if attempt == "cuda":
                print(
                    f"note: the GPU failed ({type(e).__name__}: {str(e)[:120]}), so "
                    "speech-to-text will run on the CPU.",
                    file=sys.stderr,
                )
                _mark_gpu_failed()
                continue
            raise Failed(
                f"the {model_name} speech model does not load: "
                f"{type(e).__name__}: {str(e)[:200]}"
            ) from None
        print(
            f"Local speech-to-text is ready: {model_name} on the "
            f"{'GPU (CUDA)' if attempt == 'cuda' else 'CPU'}.\nModel: {path}"
        )
        return


class _AudioPart:
    """The audio's .part file. A 206 answer to a Range request is added to what is
    there; any other answer starts the file again."""

    def __init__(self, path, have):
        self.path, self.have, self.fh = path, have, None

    def start(self, status, headers):
        if status == 206 and self.have:
            got = re.match(r"bytes (\d+)-", headers.get("Content-Range") or "")
            if not got or int(got.group(1)) != self.have:
                raise Failed("the audio host answered the resumed download wrongly")
            self.fh = open(self.path, "ab")
        else:
            self.have = 0
            self.fh = open(self.path, "wb")

    def write(self, chunk):
        if self.fh is None:  # an answer without start(): a fresh download
            self.start(200, {})
        self.fh.write(chunk)

    def close(self):
        if self.fh is not None:
            self.fh.close()


def _download_audio(audio_url, audio_path, deadline):
    """Download the audio. A download cut off by the deadline keeps its .part file,
    and the next round asks for the rest, so a slow link gets there in rounds."""
    part = audio_path + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have:
        print(
            f"Carrying on with the audio download from {have / 1048576:.0f} MB…",
            file=sys.stderr,
        )
    else:
        print("Downloading the audio…", file=sys.stderr)
    out = _AudioPart(part, have)
    keep = False
    try:
        try:
            status, _, _ = http_request(
                audio_url,
                headers={"Range": f"bytes={have}-"} if have else None,
                timeout=120,
                max_bytes=AUDIO_MAX - have,
                to_file=out,
                deadline=deadline,
            )
        finally:
            out.close()
        if status == 416 and have:
            # The host will not resume this one: start again from the beginning.
            os.remove(part)
            return _download_audio(audio_url, audio_path, deadline)
        if status not in (200, 206):
            raise Failed(f"the audio file answered HTTP {status}")
        os.replace(part, audio_path)
    except Failed as e:
        keep = str(e) == TOO_LONG
        raise
    finally:
        if not keep and os.path.exists(part):
            os.remove(part)


def _whisper(fw, path, model_name, device, audio_path, lang, segs, progress, deadline):
    """Transcribe audio_path from the end of segs on, saving each segment to progress as it comes."""
    model = _load_model(fw, path, model_name, device)
    remaining(deadline)
    audio = fw.decode_audio(audio_path, sampling_rate=16000)
    total = len(audio) / 16000
    offset = segs[-1][1] if segs else 0.0
    if segs:
        print(f"Carrying on from {ts(offset)} of {ts(total)}…", file=sys.stderr)
    found, info = model.transcribe(
        audio[int(offset * 16000) :],
        language=lang,
        beam_size=5,
        vad_filter=True,
        condition_on_previous_text=False,
        # Whisper may write Chinese in either script; this steers it to simplified.
        initial_prompt="以下是普通话的句子。"
        if (lang or "").startswith("zh")
        else None,
    )
    lang = lang or getattr(info, "language", None)
    started, last_note = time.monotonic(), time.monotonic()
    with open(progress, "a", encoding="utf-8") as fh:
        if not segs:
            _save(fh, {"lang": lang})
        for seg in found:
            text = str(seg.text or "").strip()
            if text:
                rec = (offset + float(seg.start), offset + float(seg.end), text)
                segs.append(rec)
                _save(fh, {"s": rec[0], "e": rec[1], "t": rec[2]})
            now = time.monotonic()
            if now - last_note >= 60:
                done_s = offset + float(seg.end)
                pace = (done_s - offset) / max(1.0, now - started)
                print(
                    f"Transcribed {ts(done_s)} of {ts(total)} ({pace:.1f}x real time)…",
                    file=sys.stderr,
                )
                last_note = now
            # Close to the end, finish instead: stopping there would only leave the
            # next round to find that nothing is left.
            if now >= deadline and offset + float(seg.end) < total - NEAR_END:
                raise Failed(
                    f"transcribed {ts(offset + float(seg.end))} of {ts(total)} so far on this "
                    "computer. Run the same command again to carry on from there",
                    EXIT_AGAIN,
                )
        _save(fh, {"done": True})
    return lang, segs


# ---------------------------------------------------------------- output


def list_episodes(feed_url, feed, limit=20):
    eps = sorted(feed["episodes"], key=lambda e: e["published"] or "", reverse=True)
    print(f"Feed: {feed['title'] or '(untitled)'} ({len(eps)} episodes)")
    print("This is a feed, not an episode. Pick one and run again with its link:\n")
    for i, e in enumerate(eps[:limit], 1):
        bits = [(e["published"] or "")[:10], e["title"] or "(untitled)"]
        if e["duration"]:
            bits.append(f"({ts(e['duration'])})")
        if e["transcripts"]:
            bits.append("[has transcript]")
        print(f"{i}. " + " ".join(b for b in bits if b))
        print(f"   {episode_link(feed_url, e['guid'])}")


def render(meta, segs, max_chars, key):
    timed = segs and segs[0][0] is not None
    if timed:
        lines = merge(segs)
        body = [f"[{ts(t)}|{int(t)}s] {text}" for t, text in lines]
        duration = ts(lines[-1][0]) if lines else "?"
    else:
        body = [text for _, text in segs]
        duration = ts(meta["duration"]) if meta.get("duration") else "?"
    header = [
        f"Title: {meta.get('title') or '(unknown)'}",
        f"Show: {meta.get('show') or '(unknown)'}",
        f"Show URL: {meta.get('show_url') or '(unknown)'}",
        f"Feed URL: {meta.get('feed_url') or '(unknown)'}",
        f"Published: {meta.get('published') or '(unknown)'}",
        f"Episode: {meta['episode']}",
        f"URL: {meta.get('url') or '(unknown)'}",
        f"Approx. duration: {duration}",
        f"Transcript language: {meta.get('language') or '(unknown)'}",
        f"Transcript source: {meta['source']}",
        f"Transcript from: {meta['source_detail']}",
        f"Timestamps: {'yes' if timed else 'none (leave timeline times empty)'}",
        "",
    ]
    text = "\n".join(header + body) + "\n"
    if len(text) > max_chars:
        name = (
            "podcast-transcript-"
            + hashlib.sha256(key.encode()).hexdigest()[:16]
            + ".txt"
        )
        path = os.path.join(transcript_dir(), name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("\n".join(header))
        print(
            f"Transcript is long ({len(text):,} chars, {len(body)} lines); saved to: {path}"
        )
        print(
            "Read it in parts of 150 lines and follow the skill's long-transcript steps."
        )
    else:
        sys.stdout.write(text)


def https_link(url):
    return url if url and url.startswith("https://") else None


def local_deadline(started, budget=None):
    """This round's deadline: the budget from the start, or the parent's in a rerun."""
    passed = os.environ.get(DEADLINE_ENV) if os.environ.get(RERUN_ENV) else None
    if passed:
        try:
            return time.monotonic() + float(passed) - time.time()
        except ValueError:
            pass
    return started + (LOCAL_BUDGET if budget is None else budget)


def run(a):
    # Counted from the start, so reading the feed and its transcript use up the same budget.
    started = time.monotonic()
    deadline = started + STT_DEADLINE
    target = a.episode.strip()
    if "://" not in target:
        target = "https://" + target
    host = urllib.parse.urlsplit(target).hostname or ""
    if "." not in host or " " in target:
        raise Failed(
            f"{a.episode.strip()[:200]!r} is not a YouTube link or a podcast feed, episode or audio link"
        )
    parts = split_episode_link(target)
    meta = {"episode": target}
    transcripts, audio, language = [], None, a.lang
    if parts:
        feed_url, guid = parts
        feed = fetch_feed(feed_url)
        ep = next((e for e in feed["episodes"] if e["guid"] == guid), None)
        if ep is None:
            raise Failed(f"the feed has no episode with guid {guid[:120]!r}")
        audio, transcripts = ep["audio"], ep["transcripts"]
        language = language or feed["language"]
        meta.update(
            title=ep["title"],
            show=feed["title"] or feed["author"],
            show_url=https_link(feed["link"]),
            feed_url=feed_url,
            published=ep["published"],
            duration=ep["duration"],
            url=next(
                (u for u in (audio, ep["link"], feed["link"]) if https_link(u)), None
            ),
        )
    elif is_audio_link(target):
        audio = target
        meta.update(
            url=https_link(audio),
            title=urllib.parse.unquote(
                os.path.basename(urllib.parse.urlsplit(audio).path)
            ),
        )
    else:
        feed = fetch_feed(target)
        list_episodes(target.split("#", 1)[0], feed)
        raise Failed("", EXIT_PICK)

    got = feed_transcript(transcripts, timed=True) if transcripts else None
    if not got and not audio:
        got = feed_transcript(transcripts, timed=False) if transcripts else None
        if not got:
            raise Failed(
                "the episode has no audio file and no usable transcript in the feed"
            )
    if got:
        segs, kind, tlang = got
        timed = kind in TIMED_TYPES
        meta.update(
            source="publisher",
            language=tlang or language,
            source_detail=f"the feed's {kind.upper()} transcript"
            + ("" if timed else " (no timestamps)"),
        )
    else:
        provider = choose_stt(a.stt, language)
        try:
            if provider == "local":
                argv = [a.episode, "--stt", "local", "--max-chars", str(a.max_chars)]
                if a.lang:
                    argv += ["--lang", a.lang]
                if a.no_model_download:
                    argv += ["--no-model-download"]
                segs, lang, detail = transcribe_local(
                    audio,
                    language,
                    local_deadline(started),
                    argv,
                    allow_download=not a.no_model_download,
                )
            elif provider == "dashscope":
                segs, lang, detail = transcribe_dashscope(audio, deadline)
            else:
                segs, lang, detail = transcribe_groq(audio, language, deadline)
        except Failed as e:
            # No key, but the feed has an untimed transcript: better than nothing.
            plain = (
                feed_transcript(transcripts, timed=False)
                if e.code == EXIT_NO_KEY and transcripts
                else None
            )
            if not plain:
                raise
            print(f"note: {e}", file=sys.stderr)
            segs, kind, tlang = plain
            meta.update(
                source="publisher",
                source_detail=f"the feed's {kind} transcript (no timestamps)",
                language=tlang or language,
            )
        else:
            if not segs:
                raise Failed("speech-to-text found no speech in the audio")
            meta.update(
                source="speech_to_text", source_detail=detail, language=language or lang
            )
    render(meta, segs, a.max_chars, target)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Podcast episode transcript, from the feed or by speech-to-text."
    )
    ap.add_argument(
        "episode",
        nargs="?",
        help="<feed URL>#guid=<guid>, an audio file link, or a feed URL to list",
    )
    ap.add_argument(
        "--prepare-local",
        action="store_true",
        help="check faster-whisper and download the local speech model now",
    )
    ap.add_argument(
        "--no-model-download",
        action="store_true",
        help="local speech-to-text: fail (exit 4) instead of downloading the model",
    )
    ap.add_argument(
        "--lang",
        default=None,
        help="the episode's language, e.g. en or zh (default: the feed's)",
    )
    ap.add_argument("--stt", choices=STT_CHOICES, default="auto")
    ap.add_argument("--max-chars", type=int, default=25000)
    a = ap.parse_args(argv)
    if not a.episode and not a.prepare_local:
        ap.error("give an episode, feed or audio link, or --prepare-local")
    try:
        if a.prepare_local:
            prepare_local()
        else:
            run(a)
    except Failed as e:
        if str(e):
            label = "not finished" if e.code == EXIT_AGAIN else "error"
            print(f"{label}: {e}", file=sys.stderr)
        sys.exit(e.code)


if __name__ == "__main__":
    main()
