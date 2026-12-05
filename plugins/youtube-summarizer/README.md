# YouTube Summarizer — Claude Code plugin

Paste a YouTube URL and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video), built from the video's transcript. Summaries and the queue are kept in your Pod TLDR library, which you can browse on your own library page in claude.ai.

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

## Set up

The library lives on the Pod TLDR server. The plugin reaches it through a connector you add once in claude.ai; it ships no server entry of its own.

1. In claude.ai, open Settings, then Connectors, and add a custom connector named exactly `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`. Connect and sign in.
2. Start a new Claude Code session, signed in with your Claude account (claude.ai connectors don't reach Claude Code when it uses an API key).
3. Run `/yt-setup`. It checks the connector, publishes your own private library page, saves its link in your Pod TLDR settings, and offers to schedule a regular queue run.

The page finds the connector by its name, so the name must be exactly `Pod TLDR`.

## Use

| Skill | What it does |
|---|---|
| `/yt-summary <link>` | Summarizes one video and saves it to your library. Also triggers when you paste a YouTube link and ask for a summary. |
| `/yt-queue` | Summarizes the links waiting in your queue, up to 5 per run. Links you paste on the library page wait there until this runs. |
| `/yt-setup` | Sets up or repairs the connector, the library page and the schedule. |
| `/yt-migrate` | One-off: copies the summaries saved on an old summary page (from an earlier version of this plugin) into your Pod TLDR library. Asks before writing. |

Transcripts are always fetched on your own computer: YouTube blocks cloud servers. That is also why a queue run has to happen here, by hand or on a local schedule, and not in a cloud routine.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.

## The library page

The page source is [`page/index.html`](page/index.html) (`summary-page/index.html` at the root of the repository links to it). It holds no data of its own: it lists your library and queue through the Pod TLDR connector, polling the queue every 30 seconds, and adds, retries and deletes through the same tools. It can also summarize a transcript you paste, with Claude, and save it to the library. The first time it calls Pod TLDR, claude.ai asks you once to allow it.

## License

[MIT](../../LICENSE).
