---
name: summarize
description: Summarize a video from its link (YouTube today) into a bottom line, key ideas and linked chapters, and save it to the user's Pod TLDR library. Use whenever the user pastes a YouTube link (youtube.com/watch, youtu.be, /shorts/, /live/, /embed/) or a bare 11-character video ID and wants a summary, highlights, takeaways, notes, or a TL;DR of the video.
---

# YouTube video summary

Summarize the video the user gave, in the arguments ($ARGUMENTS) or in their
message. If they gave no link or video ID, ask for one.

## 1. Get the transcript

Transcripts are always fetched here, on the user's machine. Run the bundled
script (it handles every YouTube URL form and bare IDs):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" "<url>"
```

Options: `--lang en,es` to prefer languages (default `en`, then anything available).

The script prints a header (title, channel, video ID, language) and then the
transcript as `[mm:ss|<seconds>s] text` lines (the seconds value is what goes in `?t=` links).

If `uv` is on PATH and `youtube-transcript-api` is not installed, the script
reruns itself with `uv run`, which installs the package. The first such run
takes a few seconds longer.

**If it exits with "no transcript backend installed"**, the machine has none of
`uv`, `youtube-transcript-api` or `yt-dlp`. Try this install, then retry:

```bash
python3 -m pip install --user youtube-transcript-api
```

If pip is missing or the install fails with "externally-managed-environment",
do not force it with `--break-system-packages`. Tell the user to install `uv`
(https://docs.astral.sh/uv/), then retry.

**If the video has no captions** or is private/age-restricted, tell the user
plainly. Do not invent a summary from the title alone.

For very long transcripts the output is saved to a file; read it in chunks
and summarize each part before combining.

## 2. Write the summary

Read `${CLAUDE_PLUGIN_ROOT}/reference/pod-tldr.md`. Write the summary once, as
the `summary` object that file describes. If the Pod TLDR tools are in the
session, call `get_settings` first and write in its `summary_language`, unless
the user asked for another language.

Guidelines:
- Key ideas are *what to remember or do* (ranked); the timeline is *what
  happens* (in order). Don't just repeat the timeline in the key ideas.
- Be specific: keep the numbers, names, tools, and examples the speaker uses.
- Skip sponsor reads, intros/outros, and "like and subscribe" segments.
- Auto-captions mishear names and terms; quietly correct the obvious ones.
- If the user asks for a different length or focus, adapt.

## 3. Show it

Show the summary in chat as Markdown, built from the same fields. Link each
chapter time to `https://youtu.be/<id>?t=<seconds>`:

```markdown
## <title>
*<creator> · <duration>* · **Worth watching** | **Skim it** | **Skip it**

<bottomLine>

**Who it's for:** <verdict>

> ⚠️ <each flag, if any>

### Key ideas
1. **<idea>.** <detail>

### Chapters
- [<time>](https://youtu.be/<id>?t=<seconds>) <topic>
```

## 4. Save it to the library

If the Pod TLDR tools are in the session (see `pod-tldr.md`), call
`save_summary` with `item` set to `https://www.youtube.com/watch?v=<id>`, the
`summary` object and `origin: "skill:summarize"`. Then say in one line that
it is in the library. If `get_settings` has a `page_url`, give that link.

If the tools are not in the session, say in one line: "Not saved: Pod TLDR isn't
connected. Run /library-setup to connect it." Do not try another way
to save.
