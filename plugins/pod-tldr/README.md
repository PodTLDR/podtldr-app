# Pod TLDR — Claude Code plugin

Paste a YouTube URL or a podcast episode and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video or the audio), built from the transcript. Summaries and the queue are kept in your Pod TLDR library, which you can browse on your own library page in claude.ai.

## What this plugin runs, sends and fetches

**Runs on your computer**

- **The transcript scripts** (`skills/summarize/scripts/fetch_transcript.py`, and `fetch_audio_transcript.py` for podcasts), when you summarize or run the queue in Claude Code. If `youtube-transcript-api` is missing and `uv` is on your PATH, the script reruns itself with `uv run --script`, which downloads `youtube-transcript-api==1.2.6` from PyPI into uv's cache.
- **Local speech-to-text**, for podcasts, only if you set it up (`/library-setup` asks, or run the script with `--prepare-local`). `fetch_audio_transcript.py` reruns itself with `uv run --script`, which downloads `faster-whisper==1.2.1` and `av==18.1.1` (`av==17.1.0` on Python 3.10, `av==15.1.0` on 3.9) from PyPI into uv's cache, and transcribes the audio on your computer. It keeps its progress in `~/.cache/pod-tldr/stt/`.
- **The queue watcher** (`watcher/pod_tldr_watch.py`), only if you turn it on in `/library-setup`. It installs a timer that runs every 2 minutes: a systemd user timer (`~/.config/systemd/user/pod-tldr-watch.timer`) on Linux, a LaunchAgent (`~/Library/LaunchAgents/app.podtldr.watch.plist`) on macOS, or a crontab line it prints for you to add. When links are waiting, the timer starts a headless `claude -p "/pod-tldr:run-queue"` run. Its `--allowedTools` lets it use, without asking, only the transcript script, the plugin's files, `~/.cache/pod-tldr/transcripts/` and the four queue tools; anything your own Claude Code settings already allow is allowed there too. It changes no Claude Code settings. Remove it with `/library-setup` or `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py uninstall`.
- **A fixed schedule instead of the watcher**, only if you choose it in `/library-setup` (for example on Windows). Claude either creates a scheduled task in the Claude desktop app that runs `/run-queue`, or gives you a crontab line to add yourself that runs the same headless `claude -p "/pod-tldr:run-queue"` with the same `--allowedTools`. Each run is a full Claude session even when the queue is empty. Remove it in the desktop app's scheduled tasks, or delete the crontab line.

**Sends**

- **To `mcp.podtldr.app` (Pod TLDR's server):** the plugin's connector (`https://mcp.podtldr.app/mcp`) sends your links, the summaries Claude writes and your settings, after you sign in. If the watcher is on, it also sends `GET https://mcp.podtldr.app/watch/pending` every 2 minutes with this computer's device token (stored in `~/.config/pod-tldr/token`, readable only by you), and gets back only how many links are waiting.
- **Nothing to a speech-to-text service.** Podcasts are transcribed on your computer. The plugin asks for no API key and reads none.

**Fetches**

- **From YouTube:** the video's transcript (captions), its title and channel (oEmbed), and its watch page for the channel ID and publish date.
- **For podcasts:** the feed, its transcript file, or the episode's audio, from the podcast's own hosts.
- **For speech-to-text only:** a Whisper model from Hugging Face into its cache (about 0.5 GB, or 1.6 GB on an NVIDIA GPU), once. Queue runs never start this download.

See the [privacy policy](https://mcp.podtldr.app/privacy) for what Pod TLDR keeps.

## Install

### In claude.ai or the Claude desktop app (recommended)

1. Open **Customize**, then **Plugins**. Choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`.
2. Install **pod-tldr**.
3. On the plugin's page, under **Connectors**, connect Pod TLDR (its connector is named `Pod_TLDR`) and sign in to your Pod TLDR account (email or Google), or create one. Then choose Allow.

The plugin and its connector are saved to your Claude account, so you have them wherever you sign in: chat on the web, desktop and mobile, your library page, and Claude Code with the same account. On a Team or Enterprise plan, an Owner first adds the plugin's connector under **Organization settings**, then **Connectors**.

### In Claude Code only

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

From a local clone, use the clone's path instead: `/plugin marketplace add ./podtldr-app`. Then run `/mcp`, choose `plugin:pod-tldr:Pod_TLDR` and authenticate, or in a terminal:

```
claude mcp login "plugin:pod-tldr:Pod_TLDR"
```

A plugin installed this way stays on this computer, and so does its sign-in: your library page in claude.ai can't use it. For the page, also install the plugin in claude.ai as above, or add a custom connector there (**Settings**, then **Connectors**) named exactly `Pod_TLDR` with the address `https://mcp.podtldr.app/mcp`.

### Transcripts

Summarizing a video fetches its transcript on your own computer, because YouTube blocks cloud servers. So `/summarize` and `/run-queue` run in Claude Code (in a terminal, or the desktop app's Code tab). Chat on the web or your phone can browse your library and queue links on the library page. Fetching needs one of these:

- [`uv`](https://docs.astral.sh/uv/) on your PATH (recommended). The script then installs `youtube-transcript-api` by itself on its first run.
- `youtube-transcript-api` importable by `python3`: `python3 -m pip install --user youtube-transcript-api==1.2.6`. Some systems block this install; use uv there.
- `yt-dlp` on your PATH, as a fallback.

### Podcasts

Paste a podcast's RSS feed URL on the library page to pick an episode, or give `/summarize` the feed URL, an episode link (`<feed URL>#guid=<guid>`, which the page's picker uses), the episode's audio file link (`.mp3`, `.m4a`, …) or its Apple Podcasts link (`podcasts.apple.com/…/id<show>?i=<episode>`). An Apple link is stored as the same episode of the show's public feed, so it is summarized like any feed episode; an Apple show link opens the feed's episode picker. Episodes whose audio is only inside Apple Podcasts cannot be summarized. The server reads the feed only to name and describe the episode; everything else happens on your computer, in `skills/summarize/scripts/fetch_audio_transcript.py` (standard library only, except for speech-to-text), which `fetch_transcript.py` hands podcast links to.

1. **The feed's own transcript first.** If the episode has a `<podcast:transcript>` in SRT, WebVTT or JSON, it is used as is: free, with the publisher's timestamps.
2. **Otherwise speech-to-text on your own computer**, if you have set it up: Whisper, with no key and no cost. Most episodes need it.
3. **Otherwise** a plain-text or HTML transcript from the feed, without timestamps, if there is one. With neither, the episode fails with a message saying how to set speech-to-text up.

**Set up speech-to-text.** `/library-setup` asks whether you'll summarize podcasts, and `/summarize` offers it the first time an episode needs it. By hand, run:

```bash
python3 <plugin folder>/skills/summarize/scripts/fetch_transcript.py --prepare-local
```

It installs [faster-whisper](https://github.com/SYSTRAN/faster-whisper), downloads the speech model, checks that it loads, and prints the device and model it will use. It stops after 9 minutes; if the download isn't finished by then, run it again and it carries on. Queue runs don't download the model themselves: until it is there, they fail podcast episodes that need speech-to-text with a message to run `/library-setup`.

- **Needs [`uv`](https://docs.astral.sh/uv/).** The script reruns itself with `uv run`, which installs `faster-whisper` 1.2.1 (about 150 MB with its libraries) on the first run. Without uv: `python3 -m pip install --user faster-whisper==1.2.1 av==18.1.1` (on Python 3.10 use `av==17.1.0`, on 3.9 `av==15.1.0`).
- **Downloads a model once**, into the Hugging Face cache (`~/.cache/huggingface`): `small` (about 0.5 GB) on the CPU, or `large-v3-turbo` (about 1.6 GB) on an NVIDIA GPU whose CUDA 12 and cuDNN 9 libraries are installed. To pick another, set `POD_TLDR_LOCAL_MODEL` (`base` is faster and rougher, `medium` slower and better) or `POD_TLDR_LOCAL_DEVICE=cpu` in the shell when you run `--prepare-local`. It remembers both for later runs, the watcher's included; running it without them goes back to the defaults.
- **Speed.** On a 6-core laptop CPU, `small` hears about 7 minutes of audio per minute: a 1-hour episode takes about 9 minutes, plus loading the model. Older or smaller CPUs are slower; a GPU is much faster. The script prints its progress while it works.
- **Long episodes run in rounds.** One run of the script stops after 8 minutes (`POD_TLDR_LOCAL_STT_TIMEOUT`, 480 seconds), so it fits in one Claude Code shell command. It keeps the audio and what it has heard so far under `~/.cache/pod-tldr/stt/`, exits with code 5, and the skill runs the same command again (up to 5 runs), which carries on where it stopped. A finished transcript stays there for 3 days (the audio is removed), so if a run stops before it saves the summary, the next one doesn't transcribe the episode again. Only one run at a time works on an episode: a second one (say, `/summarize` while the watcher is on the same link) stops at once and says so. Once speech-to-text is set up, the queue holds a podcast for an hour (instead of 15 minutes), a queue run does at most one podcast episode, and the watcher gives a run 55 minutes instead of 30.
- If a GPU looks usable but fails, the script carries on with the CPU and skips the GPU for the next 3 days.
- It works for every language Whisper knows, Chinese included.

Other settings, all optional environment variables: `POD_TLDR_MAX_AUDIO_MB` (1024) and `POD_TLDR_LOCAL_STT_TIMEOUT` (480 seconds). The script reads feeds, transcripts and audio from public hosts only; `POD_TLDR_ALLOW_PRIVATE=1` allows a feed on your own network.

## Set up

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected, publishes your own private library page, saves its link in your Pod TLDR settings, offers to turn on the queue watcher, and asks whether to set up podcasts.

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

### Upgrading to 0.8.0

Podcasts are now transcribed only on your computer. Groq and Alibaba Cloud keys are no longer supported, and the plugin no longer reads `~/.config/pod-tldr/keys.env`.

- **You used a key:** run `/library-setup` and say yes to podcasts. Until then, episodes whose feed has no transcript fail with a message. You can delete `keys.env`, and revoke the key if nothing else uses it.
- **You already used local speech-to-text:** it keeps working. If `keys.env` set `POD_TLDR_LOCAL_MODEL` or `POD_TLDR_LOCAL_DEVICE`, run `--prepare-local` once with them set in your shell (see [Podcasts](#podcasts)).
- **The queue watcher:** choose Reinstall in `/library-setup`. An older copy can stop a long podcast run after 30 minutes.
- The `--stt` option is gone.

### Upgrading to 0.7.1

The plugin's server is now named `Pod_TLDR`; it was `Pod TLDR`. Its address, its tools and your library are the same, and the queue watcher needs no change.

- **Sign-in:** Claude Code keeps a sign-in under the server's name, so a Claude Code-only install may have to sign in once more: run `/mcp` and choose `plugin:pod-tldr:Pod_TLDR`. In claude.ai, check that the connector on the plugin's page is still connected.
- **Library page:** run `/library-setup` again and choose to update the page in place. A page published before 0.7.1 looks only for a connector named `Pod TLDR`, so it stops loading if yours becomes `Pod_TLDR`. The updated page works with either name.
- **A connector you added yourself** can keep the name `Pod TLDR`.

### Upgrading from 0.3

The plugin was called `youtube-summarizer`, in the `youtube-tools` marketplace, before 0.4. Remove both and add them under the new names:

```
/plugin uninstall youtube-summarizer@youtube-tools
/plugin marketplace remove youtube-tools
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

Or install it in claude.ai as above. The skills are renamed: `/yt-summary` is now `/summarize`, `/yt-queue` is `/run-queue`, `/yt-setup` is `/library-setup`, and `/yt-migrate` is gone. A crontab line that runs `/youtube-summarizer:yt-queue` needs the new name, `/pod-tldr:run-queue` (run `/library-setup` for the new line). A Claude Code install also needs its own sign-in once (`/mcp`, then `plugin:pod-tldr:Pod_TLDR`): until then it hides the `Pod TLDR` connector you added in 0.3 from Claude Code. Keep that connector if you don't install the plugin in claude.ai; the library page uses it.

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

The page source is [`page/index.html`](page/index.html) (`summary-page/index.html` at the root of the repository links to it). It holds no data of its own: it lists your library and queue through Pod TLDR on your claude.ai account (the plugin's connector when the plugin is installed in claude.ai, or a custom connector named exactly `Pod_TLDR`; one named `Pod TLDR`, the name before 0.7.1, works too; a Claude Code-only install can't serve it), polling the queue every 30 seconds, and adds, retries and deletes through the same tools. It can also summarize a transcript you paste, with Claude, and save it to the library. The first time it calls Pod TLDR, claude.ai asks you once to allow it.

## License

[MIT](../../LICENSE).
