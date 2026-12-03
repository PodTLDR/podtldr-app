---
name: youtube-summary
description: Summarize a YouTube video into highlights and key takeaways. Use whenever the user pastes a YouTube link (youtube.com/watch, youtu.be, /shorts/, /live/, /embed/) or a bare 11-character video ID and wants a summary, highlights, takeaways, notes, or a TL;DR of the video.
---

# YouTube video summary

## 1. Get the transcript

Run the bundled script (it handles every YouTube URL form and bare IDs):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/youtube-summary/scripts/fetch_transcript.py" "<url>"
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
plainly — do not invent a summary from the title alone.

For very long transcripts the output is saved to a file; read it in chunks
and summarize each part before combining.

## 2. Write the summary

Write in the transcript's language unless the user asks otherwise. Use this
format, linking each timestamp to `https://youtu.be/<id>?t=<seconds>`:

```markdown
## <Video title>
*<Channel> · <duration>*

**TL;DR** — 1–2 sentences on what the video is about and its main point.

### Highlights
- **[mm:ss](https://youtu.be/<id>?t=<s>) — Short headline.** One or two sentences on what is said or shown here.
- ... (5–10 items, in video order, covering the whole video, not just the start)

### Key takeaways
1. An actionable or memorable lesson, stated as a complete idea.
2. ... (3–7 items, ranked by importance)

### Notable quotes *(optional, only if there are strong ones)*
> "Exact quote from the transcript" — [mm:ss](link)
```

Guidelines:
- Highlights are *what happens* (chronological); takeaways are *what to
  remember or do* (ranked). Don't just repeat the highlights.
- Be specific: keep the numbers, names, tools, and examples the speaker uses.
- Skip sponsor reads, intros/outros, and "like and subscribe" segments.
- Quotes must be verbatim from the transcript (auto-captions may need light
  punctuation fixes only).
- If the user asks for a different length or focus, adapt the format.

## 3. Save it to the summary page

After you write the summary, save it to the YouTube Summarizer page as
`${CLAUDE_PLUGIN_ROOT}/skills/youtube-summary/summary-page.md` describes.
The page needs the same content as structured fields (plain text, timestamps
as seconds). If the page is not set up, say so in one line and stop. Then tell
the user in one line that the summary is on the page.
