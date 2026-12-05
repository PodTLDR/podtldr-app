---
name: yt-setup
description: Set up Pod TLDR for the YouTube summarizer plugin - check the Pod TLDR connector, publish the user's own library page as a private artifact, save its link, and offer a regular queue run. Use when the user asks to set up, install, configure or repair the summarizer, its library page or its connector, or when another skill of this plugin says the connector is missing.
---

# Set up Pod TLDR

Do these steps in order. Stop where a step says to.

## 1. Check the connector

Read `${CLAUDE_PLUGIN_ROOT}/reference/pod-tldr.md` and look for the Pod TLDR
tools as it describes.

If they are not in the session, Claude cannot add the connector. Tell the user
exactly this, then stop:

> Pod TLDR isn't connected yet. In claude.ai, open Settings, then Connectors,
> and add a custom connector:
>
> - Name: `Pod TLDR` (exactly this; the library page finds the connector by
>   this name)
> - Remote MCP server URL: `https://mcp.podtldr.app/mcp`
>
> Choose Connect and sign in. Then start a new Claude Code session and run
> `/yt-setup` again.
>
> Claude Code only sees claude.ai connectors when you are signed in to it with
> your Claude account, not with an API key.

If the tools are there, call `get_settings`. If it fails with a sign-in
error, tell the user to reconnect Pod TLDR in claude.ai (Settings,
Connectors) and stop.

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
connector's name in claude.ai exactly. The artifact starts private to the
user.

## 3. Save the link

Call `update_settings` with `page_url` set to the published artifact's URL.
Other skills read it from there.

## 4. Offer a regular queue run

Links added on the page wait in the queue until `/yt-queue` runs on this
machine. Transcripts must be fetched here: YouTube blocks cloud servers, so a
cloud routine cannot do it. Ask whether to schedule a run, for example every
hour. A schedule belongs to the user's account, so the plugin cannot ship one.

If they say yes:

- If a `create_scheduled_task` tool is available (the Claude desktop app's
  scheduled tasks), create a task in this folder that runs `/yt-queue` at the
  interval they chose.
- Otherwise give them a crontab line that runs Claude Code headless. A
  headless run asks no questions, so everything the run needs must be allowed
  up front: reading the plugin's own instruction files, the transcript script,
  and the four Pod TLDR tools. In a headless run the connector's tools are
  named `mcp__claude_ai_Pod_TLDR__<tool>`, whatever names this session shows:

  ```
  0 * * * * cd <folder> && claude -p "/youtube-summarizer:yt-queue" --allowedTools "Read(~/.claude/plugins/**),Bash(python3:*),mcp__claude_ai_Pod_TLDR__get_settings,mcp__claude_ai_Pod_TLDR__claim_next,mcp__claude_ai_Pod_TLDR__save_summary,mcp__claude_ai_Pod_TLDR__fail_job"
  ```

  The run uses the Claude Code sign-in on this machine. When that sign-in
  expires, runs stop until they sign in again with `claude auth login`.

  Do not edit their crontab yourself.

## 5. Reply

Give the page link and say:

- The first time the page calls Pod TLDR, claude.ai asks once to allow it.
- Paste a YouTube link on the page to queue it; `/yt-queue` (or the schedule)
  summarizes it here, and it appears on the page within a minute.
- If they used an older version of this plugin with its own page, `/yt-migrate`
  moves those summaries into the new library.
