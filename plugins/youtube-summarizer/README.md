# YouTube Summarizer — Claude Code plugin

Paste a YouTube URL and get a TL;DR, timestamped highlights (linked to the moment in the video) and ranked key takeaways, built from the video's transcript.

## Install

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install youtube-summarizer@youtube-tools
```

From a local clone, use the clone's path instead: `/plugin marketplace add ./podtldr-app`.

Fetching transcripts needs one of these:

- [`uv`](https://docs.astral.sh/uv/) on your PATH (recommended). The script then installs `youtube-transcript-api` by itself on its first run.
- `youtube-transcript-api` importable by `python3`: `python3 -m pip install --user youtube-transcript-api`. Some systems block this install; use uv there.
- `yt-dlp` on your PATH, as a fallback.

## Use

- `/yt-summary https://www.youtube.com/watch?v=VIDEO_ID`
- Or just paste a YouTube link and ask "summarize this" — the `youtube-summary` skill triggers on its own.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.

## Summary page

The plugin can save every summary to a YouTube Summarizer page: a claude.ai artifact that keeps the history of summaries and has its own queue. The page source is in `summary-page/index.html` at the root of the repository.

1. Ask Claude Code to publish `summary-page/index.html` as an artifact with the `db` and `user` capabilities.
2. Put the page URL in `~/.config/youtube-summarizer/config.json`:

   ```json
   {"summary_page_url": "https://claude.ai/artifact/..."}
   ```

Then:

- `/yt-summary <link>` also saves the summary to the page.
- Paste links on the page to queue them. Run `/yt-queue` in Claude Code to summarize the queue, up to 5 videos per run.

Without the config file, the plugin does not save anything and works as before.

## License

[MIT](../../LICENSE).
