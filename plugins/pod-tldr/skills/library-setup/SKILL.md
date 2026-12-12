---
name: library-setup
description: Set up the Pod TLDR plugin - sign in to the plugin's Pod TLDR connector, check that the library page can reach Pod TLDR through claude.ai, publish the user's own library page as a private artifact, save its link, and turn on the queue watcher that runs the queue on this computer. Use when the user asks to set up, install, configure or repair Pod TLDR, its sign-in, its library page, its connector or its queue watcher, or when another skill of this plugin says Pod TLDR is not signed in.
---

# Set up Pod TLDR

Do these steps in order. Stop where a step says to.

## 1. Check the sign-in

Read `${CLAUDE_PLUGIN_ROOT}/reference/pod-tldr.md` and look for the Pod TLDR
tools as it describes.

If they are not in the session, Pod TLDR is not connected yet. Claude cannot
sign in for the user. Tell them exactly this, then stop:

> Pod TLDR isn't connected yet. Connect it once, with your Pod TLDR account:
>
> - **Plugin installed in claude.ai or the desktop app:** open Customize, then
>   Plugins, then pod-tldr. Under Connectors, connect Pod TLDR and sign in or
>   create an account, then choose Allow. Start a new session.
> - **Plugin installed only in Claude Code (`/plugin install`):** run `/mcp`,
>   choose `plugin:pod-tldr:Pod_TLDR` and authenticate (or run
>   `claude mcp login "plugin:pod-tldr:Pod_TLDR"` in a terminal, then start a
>   new session). Your library page in claude.ai can't use this sign-in, so
>   also install the plugin in claude.ai, or add a custom connector there
>   (Settings, then Connectors) named exactly `Pod_TLDR` with the address
>   `https://mcp.podtldr.app/mcp`.
>
> Then run `/library-setup` again.

If the tools are there, call `get_settings`. If it fails with a sign-in
error, give the same steps (or, if the tools in use are the claude.ai
connector's, `mcp__claude_ai_Pod_TLDR__…` or `mcp__<id>__…`, tell them to
reconnect Pod TLDR in claude.ai: on the plugin's page under Customize,
Plugins, or in Settings, Connectors) and stop.

## 1b. Check the connector for the library page

The library page runs in claude.ai, so it reaches the server only through
Pod TLDR on the user's claude.ai account: the plugin's own connector when the
plugin is installed in claude.ai, or a custom connector named exactly
`Pod_TLDR`. One named `Pod TLDR`, the name before 0.7.1, works too. A Claude
Code-only sign-in does not count.

If the session has `mcp__claude_ai_Pod_TLDR__…` tools, or the Pod TLDR tools
under a second, id-named server (`mcp__<id>__…`, as the Claude desktop app
shows connectors), it is there. Otherwise you cannot tell from here (Claude
Code hides the connector when the plugin's own entry points at the same
address), so tell the user:

> Your library page needs Pod TLDR connected in claude.ai. If the plugin is
> installed there, check that Pod TLDR is connected on its page (Customize,
> Plugins, pod-tldr). If you installed the plugin only in Claude Code, install
> it in claude.ai too, or add a custom connector in Settings, Connectors named
> exactly `Pod_TLDR` with the address `https://mcp.podtldr.app/mcp`.

Then go on: the page can be published before the connector exists.

## 2. Publish the library page

If `get_settings` returned a `page_url`, the user already has a library page.
Ask what to do with it, offering these options in this order:

1. **Update existing library page in place (Recommended)**: republish the
   page that goes with this plugin version to the same link, so bookmarks and links already sent keep
   working.
2. **Keep existing as is**: leave the page unchanged. Skip to step 4.
3. **Publish a new one**: a new page with a new link, saved in step 3. The
   old page stays until the user deletes it.

To update in place, first read the existing artifact with the Artifact tool
(`action: "read"`, `url` set to `page_url`): a republish is refused without
that read. If the read fails (the page was deleted, or this account cannot
edit it), tell the user and offer to publish a new one instead. Otherwise
follow the rest of this step, publishing with `url` set to `page_url` and
the same `capabilities`, and leave out `icon` so the page keeps its own. The
link does not change, so skip step 3.

The page is not part of the plugin. It lives in the plugin's public
repository, and each plugin version has a Git tag that fixes the page this
version goes with, so the page always matches the tools declared below. Fetch
that exact copy into a file, because the Artifact tool only publishes files
under the working directory or your scratchpad directory:

```bash
curl -fsSL --proto '=https' -o "<scratchpad>/pod-tldr-library.html" \
  "https://raw.githubusercontent.com/PodTLDR/podtldr-app/pod-tldr-v0.9.1/summary-page/index.html"
```

Use your scratchpad directory for `<scratchpad>`, or the working directory if
you have none. Use this URL as written: not `main`, and not another tag. If
the download fails (no network, or GitHub refuses), tell the user the library
page could not be fetched, say why, and stop this step; do not write a page of
your own instead.

Then check that the download is exactly the page this version was tested
with. Its SHA-256 must be:

```text
b08b401d7faafaa8dabab6d2454472cd451d903814315cde9c106e6bc0698bfa
```

Compute it with `sha256sum "<scratchpad>/pod-tldr-library.html"` (on macOS,
`shasum -a 256 "<scratchpad>/pod-tldr-library.html"`) and compare the whole
value. If it differs, do not publish: delete the download, tell the user the
page on GitHub does not match this plugin version, and stop this step. Then
read the whole downloaded file before publishing it.

If the Artifact tool's quickstart has not run in this session, call it with
`intent: "other"` first. Then publish the copy with the Artifact tool:

- `file_path`: the copy
- `icon`: `library`
- `capabilities`, exactly:

  ```json
  {"mcp": {"servers": [{"server": "Pod_TLDR", "tools": ["list_queue", "list_library", "get_summary", "enqueue", "delete_summary", "save_summary", "list_feed_episodes"]}, {"server": "Pod TLDR", "tools": ["list_queue", "list_library", "get_summary", "enqueue", "delete_summary", "save_summary", "list_feed_episodes"]}]}, "sample": {}, "room": {}}
  ```

`list_feed_episodes` lets the page read a podcast feed the viewer pastes and
offer its episodes to pick from. An existing page needs this republish (option
1 above) before its feed picker works.

`room` is only for the page's Summarize now button: it hands a `run_queue`
request to the Claude conversation open beside the page, after the viewer
confirms in claude.ai's own dialog. The page never gets device tokens.

The page finds the connector by its exact name in claude.ai. Both entries are
the same server: `Pod_TLDR` is the plugin's name for it, and what a custom
connector must be called; `Pod TLDR` is the name before 0.7.1, which some
accounts still have. Declare both, even if the user has only one: the page
uses whichever is connected. The artifact starts private to the user.

A page published before 0.7.1 knows only the old name. It needs this republish
(option 1 above), with both entries, to work with a connector named
`Pod_TLDR`.

## 3. Save the link

Call `update_settings` with `page_url` set to the published artifact's URL.
Other skills read it from there.

## 4. Turn on the queue watcher

Links added on the page wait in the queue until `/run-queue` runs on the
user's own computer. Transcripts must be fetched there: YouTube blocks cloud
servers, so a cloud routine cannot do it. The plugin's watcher checks the
queue every 2 minutes with one small request and starts a headless
`/run-queue` only when something is waiting, so an empty queue costs no Claude
usage. The watcher is `${CLAUDE_PLUGIN_ROOT}/watcher/pod_tldr_watch.py`
(Python 3.9+, standard library only); below, `WATCH` stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/watcher/pod_tldr_watch.py"`.

### 4a. Check where this runs

If this session has no shell tool (Bash), it is a claude.ai chat and cannot
install anything on the user's computer. A Claude Code cloud session has a
shell but is not the user's computer either: run
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --check`,
which exits 3 there. In either case say: "The queue runs on your own
computer. Run `/library-setup` once in Claude Code there to turn on the queue
watcher." Then go to step 5, without creating a device token.

Otherwise run `WATCH status --json`. If `installed` is true, tell the user
the watcher is already on (its `timer` and `last_result`), and ask whether to
keep it, reinstall it or remove it. Keep: run
`WATCH install --interval <its interval_seconds> --claude "<its claude>"`
(both from that status), which keeps its token and state and refreshes the watcher's own copy and timer (one installed by an older plugin
runs an older copy, which ignores what 5a and 5b set up), then go to step 5.
Reinstall: go on with 4b (it replaces the token). Remove: do 4d.

### 4b. Ask

Ask: "Summarize queued links automatically on this computer? It checks every
2 minutes and only starts Claude when something is waiting." If they say no,
offer the schedule in 4c instead, or nothing.

If they say yes:

0. If a watcher is already installed (a reinstall), note its `token_id` from
   `WATCH status --json` now: the install overwrites it. Call it the
   earlier token.
1. Call `create_device_token` with `name` set to this computer's hostname
   (`hostname`). The token it returns can only read how many of the user's
   links are waiting. Never repeat it in chat.
2. Pass it to the installer on standard input, with its `token_id`:

   ```bash
   printf '%s' '<token>' | WATCH install --token-stdin --token-id '<token_id>'
   ```

3. Act on the exit code. Revoke the earlier token only where it says so: on
   the other exits the earlier watcher is still installed and still uses it.
   - `0`: installed. Revoke the earlier token, if any. Run `WATCH check`,
     which asks the server once and never starts a run (the timer's first tick, about 30 seconds later, does
     that). Report what it printed and the timer from `WATCH status` in one
     line. Never run `WATCH tick` from this session: it can start a long
     queue run inside this one.
   - `3`: Claude Code (`claude`) was not found. Ask for its path and run
     the install again with `--claude <path>`, with the same new token.
     Nothing was written, so if they give up, revoke only the new token.
   - `4`: no supported timer (no systemd user session, not macOS). The
     installer printed a crontab line; give it to the user to add with
     `crontab -e`. Do not edit their crontab yourself. The new token is in
     place, so revoke the earlier token, if any.
   - `5`: Windows, not supported yet. Revoke only the new token and offer
     4c.
   - `7`: a Claude Code cloud session. Revoke only the new token and say
     what 4a says.
   - `8`: the timer could not be started; the installer removed what it had
     written, the earlier watcher's files included. Show its message and
     revoke the new token and the earlier token, if any.
   - Anything else (`6`, for one): nothing was written, and
     the earlier watcher, if any, keeps working. Show the message and revoke
     only the new token.

   `WATCH check` exits `9` when it cannot find the plugin's transcript
   script under `~/.claude/plugins`: the plugin is installed for one project
   only, so a run in the watcher's folder would not load it. Tell the user
   to install it for their user (or in claude.ai).

The watcher runs `claude -p` in `~/.local/state/pod-tldr/`. That folder needs
no trust prompt in a headless run, but only plugins installed for the user
(not for one project) load there. The run reads untrusted transcripts with
nobody watching, so it may run only the plugin's transcript script, read only
the plugin's files and `~/.cache/pod-tldr/transcripts/`, and call the four
queue tools. Headless runs use the Claude Code sign-in
on this computer (renew it with `claude auth login`) and the Pod TLDR
sign-in described in 4c. The run gets no key or sign-in variable from the
shell: if the user signs Claude Code in through variables (`ANTHROPIC_API_KEY`,
Bedrock, Vertex, Foundry), tell them to put those in the `env` block of
`~/.claude/settings.json`, where headless runs find them. Its log is
`~/.local/state/pod-tldr/watch.log`.

### 4c. A fixed schedule instead

For users who prefer it, or where the watcher cannot run (Windows): each run
is a full Claude session even when the queue is empty, so keep the interval
long, for example every hour. A schedule belongs to the user's account, so
the plugin cannot ship one.

- If a `create_scheduled_task` tool is available (the Claude desktop app's
  scheduled tasks), create a task in this folder that runs `/run-queue` at the
  interval they chose.
- Otherwise give them a crontab line that runs Claude Code headless. A
  headless run asks no questions, so everything the run needs must be allowed
  up front: reading the plugin's own instruction files and the folder long
  transcripts are saved to, running the transcript script (that one script
  only: the run reads untrusted transcripts unattended, so never allow
  `Bash(python3:*)` or any wider shell rule), and the four Pod TLDR tools.
  Write the line with `${CLAUDE_PLUGIN_ROOT}` replaced by this plugin's
  actual folder; a plugin update can move that folder, so the line must be
  renewed with `/library-setup` after updates. A headless run uses the claude.ai connector's
  tools (`mcp__claude_ai_Pod_TLDR__<tool>`) when the account has the
  connector, and the plugin's (`mcp__plugin_pod-tldr_Pod_TLDR__<tool>`)
  otherwise, whatever names this session shows. Allow both:

  ```
  0 * * * * cd <folder> && POD_TLDR_STT_CONNECTOR=none claude -p "/pod-tldr:run-queue" --allowedTools "Read(~/.claude/plugins/**),Read(~/.cache/pod-tldr/transcripts/**),Edit(~/.cache/pod-tldr/imports/**),Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py:*),mcp__claude_ai_Pod_TLDR__get_settings,mcp__claude_ai_Pod_TLDR__claim_next,mcp__claude_ai_Pod_TLDR__save_summary,mcp__claude_ai_Pod_TLDR__fail_job,mcp__plugin_pod-tldr_Pod_TLDR__get_settings,mcp__plugin_pod-tldr_Pod_TLDR__claim_next,mcp__plugin_pod-tldr_Pod_TLDR__save_summary,mcp__plugin_pod-tldr_Pod_TLDR__fail_job"
  ```

  `POD_TLDR_STT_CONNECTOR=none` keeps these runs off any speech-to-text
  connector: only the watcher can be allowed one (5a).

  If the tools in this session have another prefix (the user added the server
  by hand under another name, which replaces the plugin's entry in that
  folder), add the same four tools with that prefix too.

  Do not edit their crontab yourself.

The watcher and the schedule both need the Claude Code sign-in on this machine
(renew it with `claude auth login`) and a Pod TLDR sign-in. With the claude.ai
connector added, headless runs use the connector, so when its sign-in lapses
runs fail until they reconnect Pod TLDR in claude.ai, Settings, Connectors;
the step 1 sign-in does not help there. Only without a connector does the run
use the step 1 sign-in. The watcher notices failed runs and waits longer
between tries (up to an hour) rather than starting Claude every 2 minutes.

### 4d. Remove the watcher

Run `WATCH uninstall`. It removes the timer, the token file and the
watcher's state, and prints the `token_id` it used. Call
`revoke_device_token` with that id. If it printed none, call
`list_device_tokens` and revoke the live token named for this computer.

## 5. Speech-to-text for podcasts

Skip this step when 4a found that this session is not on the user's computer.

This step is optional. A podcast episode whose feed has no transcript (most of
them) needs speech-to-text. YouTube videos don't. There are two ways, and the
user may set up either, both or neither: a speech-to-text connector (5a),
fast and paid with their own account, or Whisper on this computer (5b), free
and slow.

### 5a. A speech-to-text connector

Skip this when step 4 did not install the watcher: interactive runs ask
about connectors themselves. Run `WATCH stt` (with the Bash tool's 2-minute
timeout; it asks Claude Code which connectors are connected). It prints
`chosen` (the service queue runs use now, or null) and `connectors`, the known
ones the user added in claude.ai (AssemblyAI, Scriptivox, transcribe.so),
each with `connected`.

- None listed: say in one line that an AssemblyAI, Scriptivox or
  transcribe.so connector, added in claude.ai under Settings > Connectors,
  can transcribe episodes in about a minute on the user's own account, and
  that `/library-setup` lets the watcher use it. Go on to 5b.
- One or more connected, and `chosen` is null: ask: "Should the queue
  watcher use <name> for podcast episodes with no transcript? It transcribes
  an hour in about a minute, and uses your <name> credit with each one." With
  several, offer each. Yes: run `WATCH stt --use <service>` and report its
  line (it also updates the copy of the watcher the timer runs). No: leave
  it.
- `chosen` is set: say in one line which one the watcher uses, and that
  `WATCH stt --off` stops it.

With a connector chosen, Whisper is still worth setting up as the fallback
when the connector fails (no credit, a file too long for the user's plan),
but say it is optional.

### 5b. Whisper on this computer

Run
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --check`
and act on its `stt:` line:

- `stt: local`: it is set up. Go to step 6.
- `stt: local (model not downloaded)` or `stt: local (faster-whisper not
  installed)`: the user chose it before, but it is not ready. Do "Prepare
  local" below.
- `stt: not set up`: ask: "Will you summarize podcasts? Most episodes have no
  transcript, so this computer has to transcribe them. It is free and
  private, but takes about 10 minutes for a 1-hour episode on a laptop CPU,
  needs faster-whisper, which you install yourself, and downloads a speech
  model once (about 0.5 GB, or 1.6 GB with an NVIDIA GPU). You can also set
  it up later."
  - Yes: do "Prepare local".
  - No: go to step 6. Queued episodes that need it then fail with a message
    to run `/library-setup`, and `/summarize` offers to set it up.

It stays a choice the user makes; never run "Prepare local" without asking.

**Prepare local.** Say that it now checks faster-whisper and downloads the
speech model (the size above) and may take a few minutes. Run, with the Bash
tool's longest timeout (600000 ms):
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --prepare-local`.

- `0`: report its "ready" line (the model and the CPU or GPU) in one line.
- `5`: the download is not finished; run the same command again, up to 3 runs
  in all. If it is still not done, say that the download continues the next
  time `/library-setup` runs, and that until then queue runs fail podcast
  episodes that need speech-to-text.
- `4`: faster-whisper is not set up. The plugin does not install it. Show the
  script's message, which names the versions; point to "Local speech-to-text"
  in the plugin's README. Ask for the full path of the `python` in the virtual
  environment where they installed it (or say to run `/library-setup` again
  once they have). With a path, run the same command with `--python <path>`
  added; the script checks that Python and remembers it.
- Anything else: report its message in one line.

## 6. Reply

Give the page link and say:

- The first time the page calls Pod TLDR, claude.ai asks once to allow it.
- The page needs Pod TLDR connected in claude.ai (step 1b); a Claude
  Code-only sign-in does not cover it.
- Paste a YouTube link on the page to queue it. With the watcher on, this
  computer summarizes it within a few minutes while it is awake; otherwise
  `/run-queue` (or the schedule) does. It appears on the page within a minute
  of being saved.
- Podcasts work too: paste a feed URL to pick an episode, or an episode's
  audio link. An episode whose feed has no transcript is transcribed with
  the connector from 5a or on this computer (5b). If step 5 set up neither,
  say in one line that those episodes fail in queue runs until
  `/library-setup` does.
- With the page open beside a Claude Code session (for example in the Claude
  desktop app), the queue's Summarize now button asks that session to run
  the queue right away, after claude.ai asks to confirm.
