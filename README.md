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

The plugin can save every summary to a YouTube Summarizer page: a claude.ai artifact that keeps the history of summaries and has its own queue. The page source is in `summary-page/index.html` in this repository.

1. Ask Claude Code to publish `summary-page/index.html` as an artifact with the `db` and `user` capabilities.
2. Put the page URL in `~/.config/youtube-summarizer/config.json`:

   ```json
   {"summary_page_url": "https://claude.ai/artifact/..."}
   ```

Then:

- `/yt-summary <link>` also saves the summary to the page.
- Paste links on the page to queue them. Run `/yt-queue` in Claude Code to summarize the queue, up to 5 videos per run.

Without the config file, the plugin does not save anything and works as before.

## Server (in progress)

The queue and the library are moving out of the page and behind a remote MCP server. The server is in [`server/`](server/README.md) and its database in `supabase/`. The plugin and the page do not use it yet.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The vendored supabase-js in `server/src/summarizer_mcp/static/vendor/` keeps its own MIT license.
