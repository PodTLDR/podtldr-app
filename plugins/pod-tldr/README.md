# Pod TLDR — Claude Code plugin

Paste a YouTube URL or a podcast episode and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video or the audio), built from the transcript. Summaries and the queue are kept in your Pod TLDR library, which you browse in claude.ai and the Claude apps: ask Claude to open your Pod TLDR library.

## Install

### In claude.ai or the Claude desktop app (recommended)

1. Open **Customize**, then **Plugins**. Choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`.
2. Install **pod-tldr**.
3. On the plugin's page, under **Connectors**, connect **Pod TLDR** and sign in to your Pod TLDR account (email or Google), or create one. Then choose Allow.

The plugin and its connector are saved to your Claude account, so you have them wherever you sign in: chat on the web, desktop and mobile, your library, and Claude Code with the same account. On a Team or Enterprise plan, an Owner first adds the plugin's connector under **Organization settings**, then **Connectors**.

### In Claude Code only

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

From a local clone, use the clone's path instead: `/plugin marketplace add ./podtldr-app`. Then run `/mcp`, choose `plugin:pod-tldr:Pod TLDR` and authenticate, or in a terminal:

```
claude mcp login "plugin:pod-tldr:Pod TLDR"
```

A plugin installed this way stays on this computer, and so does its sign-in: your library, which opens in claude.ai and the Claude apps, can't use it. For the library, also install the plugin in claude.ai as above, or add a custom connector there (**Settings**, then **Connectors**) named exactly `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`.

### Transcripts

Summarizing a video fetches its transcript on your own computer, because YouTube blocks cloud servers. So `/summarize` and `/run-queue` run in Claude Code (in a terminal, or the desktop app's Code tab). Chat on the web or your phone can browse your library and queue links there. Fetching needs one of these:

- [`uv`](https://docs.astral.sh/uv/) on your PATH (recommended). The script then installs `youtube-transcript-api` by itself on its first run.
- `youtube-transcript-api` importable by `python3`: `python3 -m pip install --user youtube-transcript-api`. Some systems block this install; use uv there.
- `yt-dlp` on your PATH, as a fallback.

### Podcasts

Paste a podcast's RSS feed URL in the library to pick an episode, or give `/summarize` the feed URL, an episode link (`<feed URL>#guid=<guid>`, which the library's picker uses) or the episode's audio file link (`.mp3`, `.m4a`, …). The server reads the feed only to name and describe the episode; everything else happens on your computer, in `skills/summarize/scripts/fetch_audio_transcript.py` (standard library only), which `fetch_transcript.py` hands podcast links to.

1. **The feed's own transcript first.** If the episode has a `<podcast:transcript>` in SRT, WebVTT or JSON, it is used as is: free, with the publisher's timestamps.
2. **Otherwise speech-to-text, with your own key.** The audio goes to Groq Whisper (`whisper-large-v3-turbo`, about $0.04 per audio hour) for English and most languages, or to Alibaba Cloud Model Studio's `fun-asr` (about $0.11 per hour) when the feed's language is Chinese (`zh…`). Pod TLDR never sees the key and pays for nothing.
3. **Otherwise** a plain-text or HTML transcript from the feed, without timestamps, if there is one.

Set up a key once, in a file only you can read. The queue watcher's runs see only this file, not your shell's variables:

```bash
mkdir -p ~/.config/pod-tldr
printf 'GROQ_API_KEY=%s\n' 'gsk_…' >> ~/.config/pod-tldr/keys.env        # https://console.groq.com/keys
printf 'DASHSCOPE_API_KEY=%s\n' 'sk-…' >> ~/.config/pod-tldr/keys.env    # Chinese podcasts; Model Studio API key
chmod 600 ~/.config/pod-tldr/keys.env
```

Or export `GROQ_API_KEY` / `DASHSCOPE_API_KEY` in the shell that runs Claude Code. `POD_TLDR_KEYS_FILE` points at another file. Outside mainland China, set `DASHSCOPE_BASE_URL=https://dashscope-intl.aliyuncs.com/api/v1` if your key is for the international region. Without a key, an episode with no feed transcript fails with a message saying which key to add.

**Long episodes.** Groq takes files up to 25 MB, about 25 minutes of typical podcast audio. A bigger file is cut with [ffmpeg](https://ffmpeg.org/) into 20-minute mono 16 kHz MP3 chunks (about 5 MB each); each chunk is transcribed on its own and its timestamps are shifted by the chunk's start, so the lines read as one transcript. A word on a chunk boundary may be split. Without ffmpeg, a file over the limit fails with a message to install it. `fun-asr` reads the audio from its public link itself (files up to 2 GB / 12 hours), so nothing is downloaded or split for Chinese episodes. Speech-to-text stops after 13 minutes so a queue run's 15-minute claim does not run out.

Settings, all optional: `POD_TLDR_CHUNK_SECONDS` (1200), `POD_TLDR_GROQ_MAX_MB` (24; raise it on a paid Groq tier), `POD_TLDR_MAX_AUDIO_MB` (1024), `POD_TLDR_STT_TIMEOUT` (780 seconds), `POD_TLDR_GROQ_MODEL`, `POD_TLDR_DASHSCOPE_MODEL`. The script reads feeds, transcripts and audio from public hosts only; `POD_TLDR_ALLOW_PRIVATE=1` allows a feed on your own network.

## Set up

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected, here and in claude.ai where the library opens, and offers to turn on the queue watcher.

### The queue watcher

Links you paste in the library wait until `/run-queue` runs on your computer. The watcher (`watcher/pod_tldr_watch.py`, Python 3.9+, standard library only) runs it for you: a timer checks every 2 minutes with one small request to `https://mcp.podtldr.app/watch/pending`, and starts `claude -p "/pod-tldr:run-queue"` only when something is waiting. An empty queue costs no Claude usage. A run that fails, or leaves the queue no shorter (a lapsed sign-in, say), makes the next tries wait 2, 4, 8 … up to 60 minutes.

- **Timer:** a systemd user timer on Linux, a LaunchAgent on macOS. Windows is not supported yet; `/library-setup` offers a scheduled run instead. Without a systemd user session, the installer prints a crontab line.
- **Token:** `/library-setup` makes a device token for this computer (`create_device_token`) and stores it in `~/.config/pod-tldr/token`, readable only by you. It can do nothing but read how many of your links are waiting. Only its hash is kept on the server.
- **Where it runs:** `~/.local/state/pod-tldr/`, which also holds its log (`watch.log`) and state. Headless runs skip Claude Code's folder trust prompt, but load only plugins installed for your user, not for one project.
- **What a run may do:** it reads transcripts, which are untrusted text, with nobody watching. So it may run only the plugin's transcript script (no other shell command), read only the plugin's files and `~/.cache/pod-tldr/transcripts/`, and call the four queue tools. It also refuses to install in a Claude Code cloud session.
- **Check or remove it:** `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py status`, or run `/library-setup` again to keep, reinstall or remove it. Removing it also revokes its token.

The watcher only runs while your computer is on and you are signed in; links wait in the queue until then.

### Summarize now

In the Codex app, the library's queue shows a **Summarize now** button while links are waiting: it asks that Codex chat to run the queue right away. claude.ai, the Claude apps and ChatGPT can't fetch transcripts, so the button doesn't show there; the watcher or `/run-queue` summarizes the queue instead, and the library shows whether the watcher has checked in lately.

### Upgrading from 0.7 or earlier

The library page, a private claude.ai artifact that `/library-setup` published, is retired. The library is now a view that the Pod TLDR server sends, always the latest version, with nothing to publish: in claude.ai or a Claude app with Pod TLDR connected, ask "Open my Pod TLDR library". Your summaries and queue are unchanged.

- Your old page keeps working for now but gets no more updates. Delete it from your artifacts in claude.ai when you like.
- The `page_url` setting is gone: `get_settings` no longer returns it and `update_settings` refuses it. Update the plugin before running `/library-setup` again.
- The queue watcher is unchanged; no need to reinstall it.
- The page's box for summarizing a transcript you paste is gone, because it relied on a claude.ai-only feature. A video without captions can't be summarized for now.

### Upgrading from 0.3

The plugin was called `youtube-summarizer`, in the `youtube-tools` marketplace, before 0.4. Remove both and add them under the new names:

```
/plugin uninstall youtube-summarizer@youtube-tools
/plugin marketplace remove youtube-tools
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

Or install it in claude.ai as above. The skills are renamed: `/yt-summary` is now `/summarize`, `/yt-queue` is `/run-queue`, `/yt-setup` is `/library-setup`, and `/yt-migrate` is gone. A crontab line that runs `/youtube-summarizer:yt-queue` needs the new name, `/pod-tldr:run-queue` (run `/library-setup` for the new line). A Claude Code install also needs its own sign-in once (`/mcp`, then `plugin:pod-tldr:Pod TLDR`): until then it hides the `Pod TLDR` connector you added in 0.3 from Claude Code. Keep that connector if you don't install the plugin in claude.ai; the library uses it.

### Tool names

The same server can appear under several names. Claude Code keeps only one when several point at the same address; the Claude desktop app keeps the connector next to the plugin's entry.

| Tool names | Where |
|---|---|
| `mcp__plugin_pod-tldr_Pod_TLDR__<tool>` | The plugin's entry when the plugin is installed only in Claude Code (`/plugin install`). Interactive sessions then use it and hide the connector, even before this entry is signed in. |
| `mcp__claude_ai_Pod_TLDR__<tool>` | Pod TLDR connected on your claude.ai account. Used in every Claude Code session when the plugin is installed in claude.ai, and by headless `claude -p` runs whenever your account has it. |
| `mcp__<id>__<tool>` | The same connector in a Claude desktop app session. |
| `mcp__<name>__<tool>` | A server you added yourself at the same address. Where it is configured, it hides both the plugin's entry and the connector. |

The skills find the tools by their last part, so any of these works, and prefer the plugin's entry when more than one is there. A scheduled `claude -p` run must allow the tools by full name; `/library-setup` gives a crontab line that allows both the connector's and the plugin's names.

## Use

| Skill | What it does |
|---|---|
| `/summarize <link>` | Summarizes one video and saves it to your library. Also triggers when you paste a YouTube link and ask for a summary. |
| `/run-queue` | Summarizes the links waiting in your queue, up to 5 per run. Links you paste in the library wait there until this runs: by hand, or from the watcher. |
| `/library-setup` | Sets up or repairs the sign-in, the connector and the queue watcher. |

Transcripts are always fetched on your own computer: YouTube blocks cloud servers. That is also why a queue run has to happen here, by hand, from the watcher or on a local schedule, and not in a cloud routine.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.

## The library

The library is an [MCP Apps](https://modelcontextprotocol.io/extensions/apps/overview) view served by the Pod TLDR server ([`server/src/summarizer_mcp/view/library.html`](../../server/src/summarizer_mcp/view/library.html)); its `open_library` tool opens it. It shows in claude.ai, the Claude desktop and mobile apps, ChatGPT and the Codex app. Claude Code and the Codex CLI don't show views yet, so there the same tool answers with a plain-text list of your queue and latest summaries.

The view holds no data of its own: it lists your library and queue, polls the queue while links are waiting, and adds, retries and deletes through Pod TLDR's tools, all through the chat app it opens in. In claude.ai that means Pod TLDR on your claude.ai account (the plugin's connector when the plugin is installed in claude.ai, or a custom connector named exactly `Pod TLDR`; a Claude Code-only install can't serve it).

## License

[MIT](../../LICENSE).
