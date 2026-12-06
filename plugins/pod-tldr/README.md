# Pod TLDR — Claude Code plugin

Paste a YouTube URL and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video), built from the video's transcript. Summaries and the queue are kept in your Pod TLDR library, which you can browse on your own library page in claude.ai.

## Install

### In claude.ai or the Claude desktop app (recommended)

1. Open **Customize**, then **Plugins**. Choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`.
2. Install **pod-tldr**.
3. On the plugin's page, under **Connectors**, connect **Pod TLDR** and sign in to your Pod TLDR account (email or Google), or create one. Then choose Allow.

The plugin and its connector are saved to your Claude account, so you have them wherever you sign in: chat on the web, desktop and mobile, your library page, and Claude Code with the same account. On a Team or Enterprise plan, an Owner first adds the plugin's connector under **Organization settings**, then **Connectors**.

### In Claude Code only

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

From a local clone, use the clone's path instead: `/plugin marketplace add ./podtldr-app`. Then run `/mcp`, choose `plugin:pod-tldr:Pod TLDR` and authenticate, or in a terminal:

```
claude mcp login "plugin:pod-tldr:Pod TLDR"
```

A plugin installed this way stays on this computer, and so does its sign-in: your library page in claude.ai can't use it. For the page, also install the plugin in claude.ai as above, or add a custom connector there (**Settings**, then **Connectors**) named exactly `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`.

### Transcripts

Summarizing a video fetches its transcript on your own computer, because YouTube blocks cloud servers. So `/summarize` and `/run-queue` run in Claude Code (in a terminal, or the desktop app's Code tab). Chat on the web or your phone can browse your library and queue links on the library page. Fetching needs one of these:

- [`uv`](https://docs.astral.sh/uv/) on your PATH (recommended). The script then installs `youtube-transcript-api` by itself on its first run.
- `youtube-transcript-api` importable by `python3`: `python3 -m pip install --user youtube-transcript-api`. Some systems block this install; use uv there.
- `yt-dlp` on your PATH, as a fallback.

## Set up

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected, publishes your own private library page, saves its link in your Pod TLDR settings, and offers to turn on the queue watcher.

### The queue watcher

Links you paste on the library page wait until `/run-queue` runs on your computer. The watcher (`watcher/pod_tldr_watch.py`, Python 3.9+, standard library only) runs it for you: a timer checks every 2 minutes with one small request to `https://mcp.podtldr.app/watch/pending`, and starts `claude -p "/pod-tldr:run-queue"` only when something is waiting. An empty queue costs no Claude usage. A run that fails, or leaves the queue no shorter (a lapsed sign-in, say), makes the next tries wait 2, 4, 8 … up to 60 minutes.

- **Timer:** a systemd user timer on Linux, a LaunchAgent on macOS. Windows is not supported yet; `/library-setup` offers a scheduled run instead. Without a systemd user session, the installer prints a crontab line.
- **Token:** `/library-setup` makes a device token for this computer (`create_device_token`) and stores it in `~/.config/pod-tldr/token`, readable only by you. It can do nothing but read how many of your links are waiting. Only its hash is kept on the server.
- **Where it runs:** `~/.local/state/pod-tldr/`, which also holds its log (`watch.log`) and state. Headless runs skip Claude Code's folder trust prompt, but load only plugins installed for your user, not for one project.
- **What a run may do:** it reads transcripts, which are untrusted text, with nobody watching. So it may run only the plugin's transcript script (no other shell command), read only the plugin's files and `~/.cache/pod-tldr/transcripts/`, and call the four queue tools. It also refuses to install in a Claude Code cloud session.
- **Check or remove it:** `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py status`, or run `/library-setup` again to keep, reinstall or remove it. Removing it also revokes its token.

The watcher only runs while your computer is on and you are signed in; links wait in the queue until then.

### Summarize now

With the library page open beside a Claude Code session (for example in the Claude desktop app), the queue's **Summarize now** button asks that session to run `/run-queue` right away. claude.ai asks you to confirm first. The button only shows while links are waiting and a Claude conversation is open beside the page. If that conversation is a claude.ai chat rather than Claude Code on your computer, `/run-queue` claims nothing and tells you where to run it, since transcripts can't be fetched there.

### Upgrading from 0.3

The plugin was called `youtube-summarizer`, in the `youtube-tools` marketplace, before 0.4. Remove both and add them under the new names:

```
/plugin uninstall youtube-summarizer@youtube-tools
/plugin marketplace remove youtube-tools
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

Or install it in claude.ai as above. The skills are renamed: `/yt-summary` is now `/summarize`, `/yt-queue` is `/run-queue`, `/yt-setup` is `/library-setup`, and `/yt-migrate` is gone. A crontab line that runs `/youtube-summarizer:yt-queue` needs the new name, `/pod-tldr:run-queue` (run `/library-setup` for the new line). A Claude Code install also needs its own sign-in once (`/mcp`, then `plugin:pod-tldr:Pod TLDR`): until then it hides the `Pod TLDR` connector you added in 0.3 from Claude Code. Keep that connector if you don't install the plugin in claude.ai; the library page uses it.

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
| `/run-queue` | Summarizes the links waiting in your queue, up to 5 per run. Links you paste on the library page wait there until this runs: by hand, from the watcher, or from the page's Summarize now button. |
| `/library-setup` | Sets up or repairs the sign-in, the connector, the library page and the queue watcher. |

Transcripts are always fetched on your own computer: YouTube blocks cloud servers. That is also why a queue run has to happen here, by hand, from the watcher or on a local schedule, and not in a cloud routine.

Works with `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`, `/embed/` links and bare video IDs. Videos without captions can't be summarized.

## The library page

The page source is [`page/index.html`](page/index.html) (`summary-page/index.html` at the root of the repository links to it). It holds no data of its own: it lists your library and queue through Pod TLDR on your claude.ai account (the plugin's connector when the plugin is installed in claude.ai, or a custom connector named exactly `Pod TLDR`; a Claude Code-only install can't serve it), polling the queue every 30 seconds, and adds, retries and deletes through the same tools. It can also summarize a transcript you paste, with Claude, and save it to the library. The first time it calls Pod TLDR, claude.ai asks you once to allow it.

## License

[MIT](../../LICENSE).
