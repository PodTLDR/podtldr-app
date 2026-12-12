#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["youtube-transcript-api==1.2.6"]
# ///
"""Fetch a YouTube video's transcript as timestamped text.

Usage: fetch_transcript.py <url-or-id> [--lang en,es] [--max-chars N]
       fetch_transcript.py --check
       fetch_transcript.py --prepare-local

Any other link (a podcast episode, <feed URL>#guid=<guid>, an episode's audio
file, or a feed URL to list) is handed to fetch_audio_transcript.py next to
this file, so one command serves every platform. --lang,
--no-model-download, --no-local, --import and --via pass through, and
--prepare-local (install local speech-to-text and download its model now) goes
to that script too.

--check only says whether this machine can fetch transcripts: it exits 3 in a
Claude Code cloud session (CLAUDE_CODE_REMOTE is set), where YouTube blocks
the requests, and 0 otherwise. It fetches nothing. It also prints
whether podcasts' speech-to-text is set up here: `stt: local`, `stt: local
(model not downloaded)` or `stt: not set up`; and which speech-to-text
connector a queue watcher run may use: `connector: <service> <tool prefix>`,
`connector: none`, or `connector: ask` outside the watcher.

Long transcripts are written to ~/.cache/pod-tldr/transcripts/, one fixed
place, so a headless run can be allowed to read exactly that folder.

Backends, tried in order:
  1. youtube-transcript-api  (if this Python cannot import it and `uv` is on
                              PATH, the script reruns itself with
                              `uv run --script`, which installs the dependency
                              declared in the header above into uv's cache)
  2. yt-dlp                  (if on PATH)
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
# Programs this script starts (uv and what it installs) do not need the user's keys.
# uv's own variables stay: a private package index may need its password.
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL", re.I)
NO_BACKEND_MSG = (
    "error: no transcript backend installed. Do one of these, then retry:\n"
    "  - install uv (https://docs.astral.sh/uv/); the script then installs "
    "youtube-transcript-api by itself\n"
    "  - python3 -m pip install --user youtube-transcript-api==1.2.6 "
    "(some systems block this; use uv there)\n"
    "  - put yt-dlp on PATH"
)


def video_id_or_none(s: str):
    """The YouTube video ID in a link or bare ID, or None if it is not a YouTube link."""
    s = s.strip()
    if ID_RE.match(s):
        return s
    if "://" not in s:
        s = "https://" + s
    u = urllib.parse.urlparse(s)
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        cand = u.path.lstrip("/").split("/")[0]
    elif host.endswith("youtube.com") or host == "youtube-nocookie.com":
        q = urllib.parse.parse_qs(u.query)
        if "v" in q:
            cand = q["v"][0]
        else:
            parts = [p for p in u.path.split("/") if p]
            cand = (
                parts[1]
                if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v", "e")
                else ""
            )
    else:
        return None
    return cand if ID_RE.match(cand) else ""


def is_youtube(s: str) -> bool:
    return video_id_or_none(s) is not None


def extract_video_id(s: str) -> str:
    vid = video_id_or_none(s)
    if not vid:
        sys.exit(f"error: could not find a YouTube video ID in {s.strip()!r}")
    return vid


def ts(seconds: float) -> str:
    s = int(seconds)
    h, m, s = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fetch_metadata(vid: str) -> dict:
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
        f"https://www.youtube.com/watch?v={vid}"
    )
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            d = json.load(r)
        return {
            "title": d.get("title"),
            "channel": d.get("author_name"),
            "channel_url": d.get("author_url"),
        }
    except Exception:
        return {}


def fetch_page_facts(vid: str) -> dict:
    """Best effort: channel id and publish date from the watch page. {} on any trouble."""
    req = urllib.request.Request(
        f"https://www.youtube.com/watch?v={vid}",
        headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            page = r.read(3_000_000).decode("utf-8", "replace")
    except Exception:
        return {}
    facts = {}
    m = re.search(
        r'<meta itemprop="channelId" content="(UC[\w-]{22})"', page
    ) or re.search(r'"channelId":"(UC[\w-]{22})"', page)
    if m:
        facts["channel_id"] = m.group(1)
    m = re.search(
        r'<meta itemprop="datePublished" content="(\d{4}-\d{2}-\d{2}[^"]{0,25})"', page
    ) or re.search(r'"publishDate":"(\d{4}-\d{2}-\d{2}[^"]{0,25})"', page)
    if m:
        facts["published"] = m.group(1)
    return facts


def child_env() -> dict:
    """This process's environment without variables whose names look like credentials."""
    return {
        k: v
        for k, v in os.environ.items()
        if k.startswith("UV_") or not SECRET_NAME.search(k)
    }


def rerun_with_uv_if_needed() -> None:
    """Rerun this script under `uv run --script` if youtube-transcript-api is
    missing and uv is available. Returns only if no rerun happens."""
    if os.environ.get("YT_SUMMARY_UV_RERUN"):
        return  # already running under uv: do not loop
    try:
        import youtube_transcript_api  # noqa: F401

        return
    except ImportError:
        pass
    uv = shutil.which("uv")
    if not uv:
        return
    env = dict(child_env(), YT_SUMMARY_UV_RERUN="1")
    cmd = [uv, "run", "--quiet", "--script", os.path.abspath(__file__), *sys.argv[1:]]
    sys.exit(subprocess.call(cmd, env=env))


def via_transcript_api(vid: str, langs: list[str]):
    try:
        import youtube_transcript_api as yta
    except ImportError:
        return None
    Api = yta.YouTubeTranscriptApi
    if hasattr(Api, "list_transcripts") and not hasattr(Api(), "list"):
        tlist = Api.list_transcripts(vid)  # < 1.0
    else:
        tlist = Api().list(vid)  # >= 1.0
    try:
        t = tlist.find_transcript(langs)
    except Exception:
        t = next(iter(tlist))  # any available language
    data = t.fetch()
    segs = [
        (s["start"], s["text"]) if isinstance(s, dict) else (s.start, s.text)
        for s in data
    ]
    generated = getattr(t, "is_generated", None)
    captions = "unknown" if generated is None else ("auto" if generated else "manual")
    return segs, t.language_code, captions


def via_ytdlp(vid: str, langs: list[str]):
    exe = shutil.which("yt-dlp")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as d:
        cmd = [
            exe,
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-format",
            "json3",
            "--sub-langs",
            ",".join(code + ".*" for code in langs) + ",.*",
            "-o",
            os.path.join(d, "%(id)s.%(ext)s"),
            "--print",
            "%(duration)s",
            "--no-simulate",
            "--quiet",
            "--no-warnings",
            f"https://www.youtube.com/watch?v={vid}",
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True, env=child_env())
        files = sorted(f for f in os.listdir(d) if f.endswith(".json3"))
        if not files:
            raise RuntimeError("no captions available for this video")

        # prefer requested languages in order
        def rank(f):
            lang = f.split(".")[-2]
            for i, code in enumerate(langs):
                if lang == code or lang.startswith(code + "-"):
                    return i
            return len(langs)

        f = min(files, key=rank)
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            ev = json.load(fh).get("events", [])
        segs = []
        for e in ev:
            text = "".join(x.get("utf8", "") for x in e.get("segs", []) or []).strip()
            if text:
                segs.append((e.get("tStartMs", 0) / 1000, text))
        return segs, f.split(".")[-2], "unknown"


def merge(segs, window=20.0):
    """Group short caption fragments into ~20s lines to save tokens."""
    out, start, buf = [], None, []
    for t, text in segs:
        text = " ".join(text.replace("\n", " ").split())
        if not text:
            continue
        if start is None:
            start = t
        buf.append(text)
        if t - start >= window:
            out.append((start, " ".join(buf)))
            start, buf = None, []
    if buf:
        out.append((start, " ".join(buf)))
    return out


def check():
    if os.environ.get("CLAUDE_CODE_REMOTE", "").lower() not in ("", "0", "false"):
        print(
            "remote: this is a Claude Code cloud session; YouTube blocks transcript "
            "fetches here. Run it in Claude Code on your own computer."
        )
        sys.exit(3)
    print(f"local: python {sys.version.split()[0]}")
    # run-queue holds podcast claims longer when speech-to-text is set up.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fetch_audio_transcript import local_chosen, local_model_ready

    if not local_chosen():
        print("stt: not set up")
    elif local_model_ready():
        print("stt: local")
    else:
        print("stt: local (model not downloaded)")
    # The queue watcher sets this for its runs: "<service> mcp__<server>__", or "none".
    chosen = os.environ.get("POD_TLDR_STT_CONNECTOR", "").strip()
    if not chosen:
        print("connector: ask")
    elif re.fullmatch(r"none|[a-z0-9.]{1,40} mcp__[A-Za-z0-9_-]{1,80}__", chosen):
        print(f"connector: {chosen}")
    else:
        print("connector: none")
    sys.exit(0)


def transcript_dir():
    d = os.path.join(os.path.expanduser("~"), ".cache", "pod-tldr", "transcripts")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def main():
    if sys.argv[1:] == ["--check"]:
        check()
    if sys.argv[1:] == ["--prepare-local"]:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import fetch_audio_transcript

        fetch_audio_transcript.main(["--prepare-local"])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--lang", default=None, help="preferred languages, default en")
    ap.add_argument(
        "--no-model-download",
        action="store_true",
        help="podcasts only: fail instead of downloading the local speech model",
    )
    ap.add_argument("--no-local", action="store_true", help="podcasts only")
    ap.add_argument(
        "--import",
        dest="import_file",
        action="append",
        help="podcasts only; once per page, in order",
    )
    ap.add_argument("--via", help="podcasts only, with --import")
    ap.add_argument(
        "--max-chars",
        type=int,
        default=25000,
        help="above this, write the transcript to a file instead of stdout "
        "(kept under the shell tool's output limit so stdout is never cut)",
    )
    a = ap.parse_args()

    if not is_youtube(a.video):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import fetch_audio_transcript

        args = [a.video, "--max-chars", str(a.max_chars)]
        if a.no_model_download:
            args.append("--no-model-download")
        if a.no_local:
            args.append("--no-local")
        for f in a.import_file or []:
            args += ["--import", f]
        if a.via:
            args += ["--via", a.via]
        if a.lang:
            args += ["--lang", a.lang.split(",")[0].strip()]
        fetch_audio_transcript.main(args)
        return

    vid = extract_video_id(a.video)
    langs = [c.strip() for c in (a.lang or "en").split(",") if c.strip()]
    rerun_with_uv_if_needed()

    result, errors = None, []
    for backend in (via_transcript_api, via_ytdlp):
        try:
            result = backend(vid, langs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{backend.__name__}: {type(e).__name__}: {e}")
            result = None
        if result:
            break

    if result is None:
        if not errors:
            sys.exit(NO_BACKEND_MSG)
        sys.exit(
            "error: could not fetch transcript (captions may be disabled, "
            "or the video is private/age-restricted).\n" + "\n".join(errors)
        )

    segs, lang, captions = result
    lines = merge(segs)
    meta = fetch_metadata(vid)
    facts = fetch_page_facts(vid)
    duration = ts(segs[-1][0]) if segs else "?"

    header = [
        f"Title: {meta.get('title') or '(unknown)'}",
        f"Channel: {meta.get('channel') or '(unknown)'}",
        f"Channel URL: {meta.get('channel_url') or '(unknown)'}",
        f"Channel ID: {facts.get('channel_id') or '(unknown)'}",
        f"Published: {facts.get('published') or '(unknown)'}",
        f"Video ID: {vid}",
        f"URL: https://youtu.be/{vid}",
        f"Approx. duration: {duration}",
        f"Transcript language: {lang}",
        f"Captions: {captions}",
        "",
    ]
    body = [f"[{ts(t)}|{int(t)}s] {text}" for t, text in lines]
    text = "\n".join(header + body) + "\n"

    if len(text) > a.max_chars:
        path = os.path.join(transcript_dir(), f"yt-transcript-{vid}.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("\n".join(header))
        print(
            f"Transcript is long ({len(text):,} chars, {len(body)} lines); "
            f"saved to: {path}"
        )
        print(
            "Read it in parts of 150 lines and follow the skill's long-transcript steps."
        )
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
