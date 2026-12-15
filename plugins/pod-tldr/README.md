# Pod TLDR — Claude Code plugin

Paste a YouTube URL or a podcast episode and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video or the audio), built from the transcript. Summaries and the queue are kept in your Pod TLDR library, which you can browse on your own library page in claude.ai.

## What this plugin runs, sends and fetches

**Runs on your computer**

- **The transcript scripts** (`skills/summarize/scripts/fetch_transcript.py`, and `fetch_audio_transcript.py` for podcasts), when you summarize or run the queue in Claude Code. They install nothing: the library that reads YouTube captions, [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) 1.2.6 (MIT), is bundled as source in `skills/summarize/scripts/vendor/`. If it fails and `yt-dlp` is on your PATH, the script runs that.
- **Local speech-to-text**, for podcasts, only if you set it up (`/library-setup` asks, or run the script with `--prepare-local`). It uses the faster-whisper you installed yourself, through the Python that `--prepare-local --python` saved in `~/.cache/pod-tldr/local-stt.json`, and transcribes the audio on your computer. It keeps its progress in `~/.cache/pod-tldr/stt/`.
- **The queue watcher** (`watcher/pod_tldr_watch.py`), only if you turn it on in `/library-setup`. It installs a timer that runs every 2 minutes: a systemd user timer (`~/.config/systemd/user/pod-tldr-watch.timer`) on Linux, a LaunchAgent (`~/Library/LaunchAgents/app.podtldr.watch.plist`) on macOS, or a crontab line it prints for you to add. When links are waiting, the timer starts a headless `claude -p "/pod-tldr:run-queue"` run. Its `--allowedTools` lets it use, without asking, only the transcript script, the plugin's files, `~/.cache/pod-tldr/transcripts/`, saving into `~/.cache/pod-tldr/imports/`, the four queue tools, and, if you chose one, a speech-to-text connector's transcription tools; anything your own Claude Code settings already allow is allowed there too. It changes no Claude Code settings. Remove it with `/library-setup` or `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py uninstall`.
- **A fixed schedule instead of the watcher**, only if you choose it in `/library-setup` (for example on Windows). Claude either creates a scheduled task in the Claude desktop app that runs `/run-queue`, or gives you a crontab line to add yourself that runs the same headless `claude -p "/pod-tldr:run-queue"` with the same `--allowedTools`. Each run is a full Claude session even when the queue is empty. Remove it in the desktop app's scheduled tasks, or delete the crontab line.

**Sends**

- **To `mcp.podtldr.app` (Pod TLDR's server):** the plugin's connector (`https://mcp.podtldr.app/mcp`) sends your links, the summaries Claude writes and your settings, after you sign in. If the watcher is on, it also sends `GET https://mcp.podtldr.app/watch/pending` every 2 minutes with this computer's device token (stored in `~/.config/pod-tldr/token`, readable only by you), and gets back only how many links are waiting.
- **Nothing to a speech-to-text service by itself.** The plugin asks for no API key and reads none. If you added a speech-to-text connector in Claude (AssemblyAI, Scriptivox, transcribe.so) and say yes when asked, Claude gives that connector the episode's public audio link, under your account with that service and its terms. The plugin's scripts never call it.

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

Summarizing a video fetches its transcript on your own computer, because YouTube blocks cloud servers. So `/summarize` and `/run-queue` run in Claude Code (in a terminal, or the desktop app's Code tab). Chat on the web or your phone can browse your library and queue links on the library page. Fetching needs only Python 3.9 or later; there is nothing to install. If you have `yt-dlp` on your PATH, it is the fallback.

### Podcasts

Paste a podcast's RSS feed URL on the library page to pick an episode, or give `/summarize` the feed URL, an episode link (`<feed URL>#guid=<guid>`, which the page's picker uses), the episode's audio file link (`.mp3`, `.m4a`, …) or its Apple Podcasts link (`podcasts.apple.com/…/id<show>?i=<episode>`). An Apple link is stored as the same episode of the show's public feed, so it is summarized like any feed episode; an Apple show link opens the feed's episode picker. Episodes whose audio is only inside Apple Podcasts cannot be summarized. The server reads the feed only to name and describe the episode; everything else happens on your computer, in `skills/summarize/scripts/fetch_audio_transcript.py` (standard library only, except for speech-to-text), which `fetch_transcript.py` hands podcast links to.

1. **The feed's own transcript first.** If the episode has a `<podcast:transcript>` in SRT, WebVTT or JSON, it is used as is: free, with the publisher's timestamps.
2. **Otherwise a speech-to-text connector**, if you added one in Claude and chose it: fast, on your own account with that service. See [Speech-to-text connectors](#speech-to-text-connectors).
3. **Otherwise speech-to-text on your own computer**, if you have set it up: Whisper, with no key and no cost. Most episodes need step 2 or 3.
4. **Otherwise** a plain-text or HTML transcript from the feed, without timestamps, if there is one. With none of these, the episode fails with a message saying how to set speech-to-text up.

**Set up speech-to-text.** `/library-setup` asks whether you'll summarize podcasts, and `/summarize` offers it the first time an episode needs it. By hand, run:

```bash
python3 <plugin folder>/skills/summarize/scripts/fetch_transcript.py --prepare-local --python <path>
```

First install [faster-whisper](https://github.com/SYSTRAN/faster-whisper) yourself (see the first point below); `<path>` is the full path of the `python` that has it. The script checks it, downloads the speech model, checks that it loads, and prints the device and model it will use. It stops after 9 minutes; if the download isn't finished by then, run it again and it carries on. Queue runs don't download the model themselves: until it is there, they fail podcast episodes that need speech-to-text with a message to run `/library-setup`.

- **Needs faster-whisper, which you install.** Make a [Python virtual environment](https://docs.python.org/3/library/venv.html) and install [faster-whisper](https://github.com/SYSTRAN/faster-whisper#installation) 1.2.1 and [PyAV](https://pypi.org/project/av/) 18.1.1 in it (PyAV 17.1.0 on Python 3.10, 15.1.0 on 3.9; PyAV 19 does not work with it). It takes about 150 MB. Then run `--prepare-local --python <full path of that environment's python>` once; it checks that Python and remembers it. If the `python3` that runs the script already has faster-whisper, leave out `--python`. ffmpeg is not needed.
- **Downloads a model once**, into the Hugging Face cache (`~/.cache/huggingface`): `small` (about 0.5 GB) on the CPU, or `large-v3-turbo` (about 1.6 GB) on an NVIDIA GPU whose CUDA 12 and cuDNN 9 libraries are installed. To pick another, set `POD_TLDR_LOCAL_MODEL` (`base` is faster and rougher, `medium` slower and better) or `POD_TLDR_LOCAL_DEVICE=cpu` in the shell when you run `--prepare-local`. It remembers both for later runs, the watcher's included; running it without them goes back to the defaults.
- **Speed.** On a 6-core laptop CPU, `small` hears about 7 minutes of audio per minute: a 1-hour episode takes about 9 minutes, plus loading the model. Older or smaller CPUs are slower; a GPU is much faster. The script prints its progress while it works.
- **Long episodes run in rounds.** One run of the script stops after 8 minutes (`POD_TLDR_LOCAL_STT_TIMEOUT`, 480 seconds), so it fits in one Claude Code shell command. It keeps the audio and what it has heard so far under `~/.cache/pod-tldr/stt/`, exits with code 5, and the skill runs the same command again (up to 5 runs), which carries on where it stopped. A finished transcript stays there for 3 days (the audio is removed), so if a run stops before it saves the summary, the next one doesn't transcribe the episode again. Only one run at a time works on an episode: a second one (say, `/summarize` while the watcher is on the same link) stops at once and says so. Once speech-to-text is set up, the queue holds a podcast for an hour (instead of 15 minutes), a queue run does at most one podcast episode, and the watcher gives a run 55 minutes instead of 30.
- If a GPU looks usable but fails, the script carries on with the CPU and skips the GPU for the next 3 days.
- It works for every language Whisper knows, Chinese included.

#### Speech-to-text connectors

A speech-to-text service you connect in Claude can transcribe episodes instead of your computer, in about a minute an hour. The plugin knows three, by their connector address:

| Service | Connector address | Tools a queue run may use |
|---|---|---|
| [AssemblyAI](https://www.assemblyai.com/docs/mcp-server) | `https://mcp.assemblyai.com/mcp` | `submit_transcript`, `get_transcript` |
| [Scriptivox](https://platform.scriptivox.com/docs/mcp) | `https://platform.scriptivox.com/mcp` | `transcribe_url`, `transcribe_status`, `get_transcript`, `export_transcript` |
| [transcribe.so](https://transcribe.so/transcribe-audio-in-claude) | `https://transcribe.so/mcp` | `transcribe`, `waitForTranscription`, `getTranscriptionResult`, `getTranscript`, `getSubtitles` |

Add one in claude.ai under **Settings**, then **Connectors** (Scriptivox is also in the connector directory), and sign in with your account there.

- **In `/summarize` or `/run-queue`,** Claude asks before the first episode that needs it, since it uses your credit with that service. Another connector that transcribes a public audio link may be used too, only in these interactive runs.
- **For the queue watcher,** `/library-setup` asks whether it should use one, or run `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py stt --use assemblyai` (`stt` alone lists what it finds with `claude mcp list`; `stt --off` stops it). Runs may then call only that connector's tools in the table, never its delete or account tools. A crontab schedule never uses one.
- **How the transcript comes back:** Claude runs the transcript script with `--no-local`, which prints the episode's `Audio URL` and exits with code 6 when the feed has no timed transcript. Claude starts the job with that link and waits for it. Claude Code saves the result to a file, and the script reads it with `--import <file> --via <service>`. It reads only files in Claude Code's `tool-results` folders or `~/.cache/pod-tldr/imports/`. It accepts JSON with timed segments (AssemblyAI's `speakers` or `utterances`, transcribe.so's `segments`, and the like), SRT and WebVTT, and prints the usual timestamped transcript.
- **Timestamps** follow the service's segments. AssemblyAI gives one per speaker turn, so a long monologue is one line with one time.
- **If the connector fails** (no credit, a file too long for your plan), the run falls back to Whisper on your computer, if set up.
- Tested with AssemblyAI on a 52-minute English episode and a 64-minute Chinese one (about a minute each, through the feeds' tracking redirects). Scriptivox and transcribe.so follow their docs and are untested.

Other settings, all optional environment variables: `POD_TLDR_MAX_AUDIO_MB` (1024) and `POD_TLDR_LOCAL_STT_TIMEOUT` (480 seconds). The script reads feeds, transcripts and audio from public hosts only; `POD_TLDR_ALLOW_PRIVATE=1` allows a feed on your own network.

## Set up

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected, publishes your own private library page, saves its link in your Pod TLDR settings, offers to turn on the queue watcher, and asks whether to set up podcasts.

### The queue watcher

Links you paste on the library page wait until `/run-queue` runs on your computer. The watcher (`watcher/pod_tldr_watch.py`, Python 3.9+, standard library only) runs it for you: a timer checks every 2 minutes with one small request to `https://mcp.podtldr.app/watch/pending`, and starts `claude -p "/pod-tldr:run-queue"` only when something is waiting. An empty queue costs no Claude usage. A run that fails, or leaves the queue no shorter (a lapsed sign-in, say), makes the next tries wait 2, 4, 8 … up to 60 minutes.

- **Timer:** a systemd user timer on Linux, a LaunchAgent on macOS. Windows is not supported yet; `/library-setup` offers a scheduled run instead. Without a systemd user session, the installer prints a crontab line.
- **Token:** `/library-setup` makes a device token for this computer (`create_device_token`) and stores it in `~/.config/pod-tldr/token`, readable only by you. It can do nothing but read how many of your links are waiting. Only its hash is kept on the server.
- **Where it runs:** `~/.local/state/pod-tldr/`, which also holds its log (`watch.log`) and state. Headless runs skip Claude Code's folder trust prompt, but load only plugins installed for your user, not for one project.
- **What a run may do:** it reads transcripts, which are untrusted text, with nobody watching. So it may run only the plugin's transcript script (no other shell command), read only the plugin's files and `~/.cache/pod-tldr/transcripts/`, save only into `~/.cache/pod-tldr/imports/`, and call the four queue tools, plus the transcription tools of the speech-to-text connector you chose with `stt --use`, if any. It also refuses to install in a Claude Code cloud session.
- **Sign-in:** a run uses Claude Code's own sign-in on this computer. It gets no key or sign-in variable from your shell, only paths, language, proxy and certificate settings, the speech model cache and the plugin's `POD_TLDR_*` settings. If you sign Claude Code in through environment variables (an API key, Bedrock, Vertex or Foundry), put them in the `env` block of `~/.claude/settings.json`.
- **Check or remove it:** `python3 ~/.local/state/pod-tldr/pod_tldr_watch.py status`, or run `/library-setup` again to keep, reinstall or remove it. Removing it also revokes its token.

The watcher only runs while your computer is on and you are signed in; links wait in the queue until then.

### Summarize now

With the library page open beside a Claude Code session (for example in the Claude desktop app), the queue's **Summarize now** button asks that session to run `/run-queue` right away. claude.ai asks you to confirm first. The button only shows while links are waiting and a Claude conversation is open beside the page. If that conversation is a claude.ai chat rather than Claude Code on your computer, `/run-queue` claims nothing and tells you where to run it, since transcripts can't be fetched there.

### Upgrading to 0.9.0

The plugin no longer installs anything from PyPI, and no longer uses `uv`.

- **YouTube:** nothing to do.
- **Local speech-to-text:** if you used it through `uv`, it stops until you install faster-whisper yourself and run `--prepare-local --python <path>`, as the first point under [Podcasts](#podcasts) says. The speech model you downloaded is still used.

### Upgrading to 0.8.0

Groq and Alibaba Cloud keys are no longer supported, and the plugin no longer reads `~/.config/pod-tldr/keys.env`. Podcasts are transcribed on your computer, or by a speech-to-text connector you add in Claude (see [Speech-to-text connectors](#speech-to-text-connectors)).

- **You used a key:** run `/library-setup` and say yes to podcasts. Until then, episodes whose feed has no transcript fail with a message. You can delete `keys.env`, and revoke the key if nothing else uses it.
- **You already used local speech-to-text:** it keeps working. If `keys.env` set `POD_TLDR_LOCAL_MODEL` or `POD_TLDR_LOCAL_DEVICE`, run `--prepare-local` once with them set in your shell (see [Podcasts](#podcasts)).
- **The queue watcher:** choose Reinstall in `/library-setup`. An older copy can stop a long podcast run after 30 minutes.
- The `--stt` option is gone.
- **New: speech-to-text connectors.** If you have an AssemblyAI, Scriptivox or transcribe.so account, connect it in Claude and run `/library-setup` to let the watcher use it. See [Speech-to-text connectors](#speech-to-text-connectors).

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

The page source is [`summary-page/index.html`](../../summary-page/index.html) at the root of the repository, outside the plugin: the plugin ships no HTML. `/library-setup` downloads the copy tagged `pod-tldr-v<version>` for the installed plugin version from GitHub and publishes it, so the page always matches the tools that version declares. It holds no data of its own: it lists your library and queue through Pod TLDR on your claude.ai account (the plugin's connector when the plugin is installed in claude.ai, or a custom connector named exactly `Pod_TLDR`; one named `Pod TLDR`, the name before 0.7.1, works too; a Claude Code-only install can't serve it), polling the queue every 30 seconds, and adds, retries and deletes through the same tools. It can also summarize a transcript you paste, with Claude, and save it to the library. The first time it calls Pod TLDR, claude.ai asks you once to allow it.

## License

[MIT](../../LICENSE).
