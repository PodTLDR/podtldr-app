---
name: library-setup
description: Set up the Pod TLDR plugin - sign in to the plugin's Pod TLDR connector, check that the library page can reach Pod TLDR through claude.ai, publish the user's own library page as a private artifact, save its link, and offer a regular queue run. Use when the user asks to set up, install, configure or repair Pod TLDR, its sign-in, its library page or its connector, or when another skill of this plugin says Pod TLDR is not signed in.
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
>   new session). Your library page in claude.ai can't use this sign-in, so
>   also install the plugin in claude.ai, or add a custom connector there
>   (Settings, then Connectors) named exactly `Pod TLDR` with the address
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
`Pod TLDR`. A Claude Code-only sign-in does not count.

If the session has `mcp__claude_ai_Pod_TLDR__…` tools, or the Pod TLDR tools
under a second, id-named server (`mcp__<id>__…`, as the Claude desktop app
shows connectors), it is there. Otherwise you cannot tell from here (Claude
Code hides the connector when the plugin's own entry points at the same
address), so tell the user:

> Your library page needs Pod TLDR connected in claude.ai. If the plugin is
> installed there, check that Pod TLDR is connected on its page (Customize,
> Plugins, pod-tldr). If you installed the plugin only in Claude Code, install
> it in claude.ai too, or add a custom connector in Settings, Connectors named
> exactly `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`.

Then go on: the page can be published before the connector exists.

## 2. Publish the library page

If `get_settings` returned a `page_url`, ask whether to keep that page or
publish a new one. If they keep it, skip to step 4.

The page is bundled with the plugin. The Artifact tool only publishes files
under the working directory or your scratchpad directory, so copy it first:

```bash
cp "${CLAUDE_PLUGIN_ROOT}/page/index.html" "<scratchpad>/pod-tldr-library.html"
```

Use your scratchpad directory for `<scratchpad>`, or the working directory if
you have none. Read the whole copied file before publishing it.

If the Artifact tool's quickstart has not run in this session, call it with
`intent: "other"` first. Then publish the copy with the Artifact tool:

- `file_path`: the copy
- `icon`: `library`
- `capabilities`, exactly:

  ```json
  {"mcp": {"servers": [{"server": "Pod TLDR", "tools": ["list_queue", "list_library", "get_summary", "enqueue", "delete_summary", "save_summary"]}]}, "sample": {}}
  ```

The page calls the connector by the name `Pod TLDR`, so it must match the
connector's name in claude.ai exactly: the plugin's connector has that name,
and a custom one must be given it. The artifact starts private to the
user.

## 3. Save the link

Call `update_settings` with `page_url` set to the published artifact's URL.
Other skills read it from there.

## 4. Offer a regular queue run

Links added on the page wait in the queue until `/run-queue` runs on this
machine. Transcripts must be fetched here: YouTube blocks cloud servers, so a
cloud routine cannot do it. Ask whether to schedule a run, for example every
hour. A schedule belongs to the user's account, so the plugin cannot ship one.

If they say yes:

- If a `create_scheduled_task` tool is available (the Claude desktop app's
  scheduled tasks), create a task in this folder that runs `/run-queue` at the
  interval they chose.
- Otherwise give them a crontab line that runs Claude Code headless. A
  headless run asks no questions, so everything the run needs must be allowed
  up front: reading the plugin's own instruction files, the transcript script,
  and the four Pod TLDR tools. A headless run uses the claude.ai connector's
  tools (`mcp__claude_ai_Pod_TLDR__<tool>`) when the account has the
  connector, and the plugin's (`mcp__plugin_pod-tldr_Pod_TLDR__<tool>`)
  otherwise, whatever names this session shows. Allow both:

  ```
  0 * * * * cd <folder> && claude -p "/pod-tldr:run-queue" --allowedTools "Read(~/.claude/plugins/**),Bash(python3:*),mcp__claude_ai_Pod_TLDR__get_settings,mcp__claude_ai_Pod_TLDR__claim_next,mcp__claude_ai_Pod_TLDR__save_summary,mcp__claude_ai_Pod_TLDR__fail_job,mcp__plugin_pod-tldr_Pod_TLDR__get_settings,mcp__plugin_pod-tldr_Pod_TLDR__claim_next,mcp__plugin_pod-tldr_Pod_TLDR__save_summary,mcp__plugin_pod-tldr_Pod_TLDR__fail_job"
  ```

  If the tools in this session have another prefix (the user added the server
  by hand under another name, which replaces the plugin's entry in that
  folder), add the same four tools with that prefix too.

  The run needs the Claude Code sign-in on this machine (renew it with
  `claude auth login`) and a Pod TLDR sign-in. With the claude.ai connector
  added, the run uses the connector, so when its sign-in lapses runs fail
  until they reconnect Pod TLDR in claude.ai, Settings, Connectors; the
  step 1 sign-in does not help there. Only without a connector does the run
  use the step 1 sign-in.

  Do not edit their crontab yourself.

## 5. Reply

Give the page link and say:

- The first time the page calls Pod TLDR, claude.ai asks once to allow it.
- The page needs Pod TLDR connected in claude.ai (step 1b); a Claude
  Code-only sign-in does not cover it.
- Paste a YouTube link on the page to queue it; `/run-queue` (or the schedule)
  summarizes it here, and it appears on the page within a minute.
