# YouTube Summarizer — Claude Code plugin

Paste a YouTube URL and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video), built from the video's transcript and kept in your Pod TLDR library.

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

## Set up and use

The queue and the summary library live on the Pod TLDR server (`https://mcp.podtldr.app/mcp`). Add it in claude.ai as a custom connector named exactly `Pod TLDR`, start a new Claude Code session, then run `/yt-setup`. It publishes your own library page and saves its link.

- `/yt-summary <link>`, or paste a YouTube link and ask for a summary: summarizes the video and saves it to your library.
- Paste links on the library page to queue them, then run `/yt-queue` in Claude Code (or let `/yt-setup` schedule it) to summarize the queue, up to 5 videos per run. Transcripts are fetched on your own computer.
- `/yt-migrate` copies the summaries from an old summary page into the library.

Details are in the [plugin README](plugins/youtube-summarizer/README.md).

## Server

The server is in [`server/`](server/README.md) and its database in `supabase/`. The plugin skills and the library page both use it through the Pod TLDR connector.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The vendored supabase-js in `server/src/summarizer_mcp/static/vendor/` keeps its own MIT license.
