# YouTube Summarizer — Claude Code plugin

Paste a YouTube URL and get a TL;DR, timestamped highlights (linked to the moment in the video) and ranked key takeaways, built from the video's transcript.

## Install

```
/plugin marketplace add /path/to/youtube-summarizer
/plugin install youtube-summarizer@youtube-tools
```

Fetching transcripts needs one of these:

- [`uv`](https://docs.astral.sh/uv/) on your PATH (recommended). The script then installs `youtube-transcript-api` by itself on its first run.
- `youtube-transcript-api` importable by `python3`: `python3 -m pip install --user youtube-transcript-api`. Some systems block this install; use uv there.
- `yt-dlp` on your PATH, as a fallback.

## Use

- `/yt-summary https://www.youtube.com/watch?v=VIDEO_ID`
- Or just paste a YouTube link and ask "summarize this" — the `youtube-summary` skill triggers on its own.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.
