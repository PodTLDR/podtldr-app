---
name: library-setup
description: Set up the Pod TLDR plugin - sign in to the plugin's Pod TLDR connector, check that Pod TLDR is connected where the library view opens (claude.ai and the Claude apps), and turn on the queue watcher that runs the queue on this computer. Use when the user asks to set up, install, configure or repair Pod TLDR, its sign-in, its library, its connector or its queue watcher, or when another skill of this plugin says Pod TLDR is not signed in.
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
>   choose `plugin:pod-tldr:Pod TLDR` and authenticate (or run
>   `claude mcp login "plugin:pod-tldr:Pod TLDR"` in a terminal, then start a
>   new session). Your library opens in claude.ai and the Claude apps, which
>   can't use this sign-in, so also install the plugin in claude.ai, or add a
>   custom connector there (Settings, then Connectors) named exactly
>   `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`.
>
> Then run `/library-setup` again.

If the tools are there, call `get_settings`. If it fails with a sign-in
error, give the same steps (or, if the tools in use are the claude.ai
connector's, `mcp__claude_ai_Pod_TLDR__…` or `mcp__<id>__…`, tell them to
reconnect Pod TLDR in claude.ai: on the plugin's page under Customize,
Plugins, or in Settings, Connectors) and stop.

## 2. Check the connector for the library

The library is a view that the Pod TLDR server sends with its `open_library`
tool. claude.ai, the Claude desktop and mobile apps, ChatGPT and the Codex
app show it; Claude Code shows the same tool's answer as a plain-text list.
So the user browses the library in claude.ai or a Claude app, which reach the
server only through Pod TLDR on their claude.ai account: the plugin's own
connector when the plugin is installed in claude.ai, or a custom connector
named exactly `Pod TLDR`. A Claude Code-only sign-in does not count.

If the session has `mcp__claude_ai_Pod_TLDR__…` tools, or the Pod TLDR tools
under a second, id-named server (`mcp__<id>__…`, as the Claude desktop app
shows connectors), it is there. Otherwise you cannot tell from here (Claude
Code hides the connector when the plugin's own entry points at the same
address), so tell the user:

> Your library opens in claude.ai and the Claude apps, so it needs Pod TLDR
> connected there. If the plugin is installed in claude.ai, check that Pod
> TLDR is connected on its page (Customize, Plugins, pod-tldr). If you
> installed the plugin only in Claude Code, install it in claude.ai too, or
> add a custom connector in Settings, Connectors named exactly `Pod TLDR`
> with the address `https://mcp.podtldr.app/mcp`.

Then go on. There is nothing to publish: the server sends the view each time
it is opened, so it is always the latest one.

## 3. Turn on the queue watcher

Links added in the library wait in the queue until `/run-queue` runs on the
user's own computer. Transcripts must be fetched there: YouTube blocks cloud
servers, so a cloud routine cannot do it. The plugin's watcher checks the
queue every 2 minutes with one small request and starts a headless
`/run-queue` only when something is waiting, so an empty queue costs no Claude
usage. The watcher is `${CLAUDE_PLUGIN_ROOT}/watcher/pod_tldr_watch.py`
(Python 3.9+, standard library only); below, `WATCH` stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/watcher/pod_tldr_watch.py"`.

### 3a. Check where this runs

If this session has no shell tool (Bash), it is a claude.ai chat and cannot
install anything on the user's computer. A Claude Code cloud session has a
shell but is not the user's computer either: run
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --check`,
which exits 3 there. In either case say: "The queue runs on your own
computer. Run `/library-setup` once in Claude Code there to turn on the queue
watcher." Then go to step 4, without creating a device token.

Otherwise run `WATCH status --json`. If `installed` is true, tell the user
the watcher is already on (its `timer` and `last_result`), and ask whether to
keep it, reinstall it or remove it. Keep: go to step 4. Reinstall: go on
with 3b (it replaces the token). Remove: do 3d.

### 3b. Ask

Ask: "Summarize queued links automatically on this computer? It checks every
2 minutes and only starts Claude when something is waiting." If they say no,
offer the schedule in 3c instead, or nothing.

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
     3c.
   - `7`: a Claude Code cloud session. Revoke only the new token and say
     what 3a says.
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
sign-in described in 3c. Its log is `~/.local/state/pod-tldr/watch.log`.

### 3c. A fixed schedule instead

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
  0 * * * * cd <folder> && claude -p "/pod-tldr:run-queue" --allowedTools "Read(~/.claude/plugins/**),Read(~/.cache/pod-tldr/transcripts/**),Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py:*),mcp__claude_ai_Pod_TLDR__get_settings,mcp__claude_ai_Pod_TLDR__claim_next,mcp__claude_ai_Pod_TLDR__save_summary,mcp__claude_ai_Pod_TLDR__fail_job,mcp__plugin_pod-tldr_Pod_TLDR__get_settings,mcp__plugin_pod-tldr_Pod_TLDR__claim_next,mcp__plugin_pod-tldr_Pod_TLDR__save_summary,mcp__plugin_pod-tldr_Pod_TLDR__fail_job"
  ```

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

### 3d. Remove the watcher

Run `WATCH uninstall`. It removes the timer, the token file and the
watcher's state, and prints the `token_id` it used. Call
`revoke_device_token` with that id. If it printed none, call
`list_device_tokens` and revoke the live token named for this computer.

## 4. Reply

Say, in a few lines:

- To open the library, ask in claude.ai or a Claude app (with Pod TLDR
  connected there): "Open my Pod TLDR library". It shows the queue and the
  summaries, and links can be added there. In Claude Code the same request
  gives a plain-text list.
- Paste a YouTube link in the library to queue it. With the watcher on, this
  computer summarizes it within a few minutes while it is awake; otherwise
  `/run-queue` (or the schedule) does. The library shows whether the watcher
  has checked in recently.
- Podcasts work too: paste a feed URL to pick an episode, or an episode's
  audio link. An episode whose feed has no transcript is transcribed on this
  computer with the user's own speech-to-text key (Groq for English, Alibaba
  DashScope for Chinese), read from `~/.config/pod-tldr/keys.env`; the
  plugin README says how to set it up. Without a key those episodes fail with
  a message saying so.
- If they published a library page with an earlier version of the plugin (a
  private claude.ai artifact), it is no longer updated and can be deleted.
