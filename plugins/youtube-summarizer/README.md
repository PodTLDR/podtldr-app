# YouTube Summarizer — Claude Code plugin

Paste a YouTube URL and get a TL;DR, timestamped highlights (linked to the moment in the video) and ranked key takeaways, built from the video's transcript.

## Install

```
/plugin marketplace add /path/to/youtube-summarizer
/plugin install youtube-summarizer@youtube-tools
```

One-time dependency for fetching transcripts:

```
pip install --user youtube-transcript-api
```

(`yt-dlp` on your PATH also works as a fallback.)

## Use

- `/yt-summary https://www.youtube.com/watch?v=VIDEO_ID`
- Or just paste a YouTube link and ask "summarize this" — the `youtube-summary` skill triggers on its own.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.
