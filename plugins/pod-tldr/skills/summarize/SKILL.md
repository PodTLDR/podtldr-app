---
name: summarize
description: Summarize a YouTube video or a podcast episode from its link into a bottom line, key ideas and linked chapters, and save it to the user's Pod TLDR library. Use whenever the user pastes a YouTube link (youtube.com/watch, youtu.be, /shorts/, /live/, /embed/), a bare 11-character video ID, a podcast RSS feed URL, a podcast episode link (<feed URL>#guid=…) an episode's audio file link (.mp3, .m4a, …) or an Apple Podcasts episode link (podcasts.apple.com/…?i=…) and wants a summary, highlights, takeaways, notes, or a TL;DR.
---

# Video and podcast summary

Summarize the video or podcast episode the user gave, in the arguments
($ARGUMENTS) or in their message. If they gave no link, ask for one.

## 1. Get the transcript

Transcripts are always fetched here, on the user's machine. Run the bundled
script (it handles every YouTube URL form and bare IDs, and hands podcast links
to `fetch_audio_transcript.py` next to it):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" "<url>"
```

Options: `--lang en,es` to prefer languages (default `en`, then anything available).

The script prints a header (title, channel, channel URL and ID, publish date,
video ID, language, caption type) and then the
transcript as `[mm:ss|<seconds>s] text` lines (the seconds value is what goes in `?t=` links).

If `uv` is on PATH and `youtube-transcript-api` is not installed, the script
reruns itself with `uv run`, which installs the package. The first such run
takes a few seconds longer.

**If it exits with "no transcript backend installed"**, the machine has none of
`uv`, `youtube-transcript-api` or `yt-dlp`. Try this install, then retry:

```bash
python3 -m pip install --user youtube-transcript-api==1.2.6
```

If pip is missing or the install fails with "externally-managed-environment",
do not force it with `--break-system-packages`. Tell the user to install `uv`
(https://docs.astral.sh/uv/), then retry.

**If the video has no captions** or is private/age-restricted, tell the user
plainly. Do not invent a summary from the title alone.

### Podcast episodes

A podcast episode is named by `<feed URL>#guid=<guid>` (the library page's
episode picker and `list_feed_episodes` give these) or by its audio file link.
Pass either to the same script.

- **An Apple Podcasts episode link** (`podcasts.apple.com/…/id<show>?i=<episode>`):
  call Pod TLDR's `resolve_link` with it first. Its `item.platform_id` is the
  same episode in the show's public feed (an episode link or audio link); pass
  that to the script. If `resolve_link` refuses the link (the audio is only
  available inside Apple Podcasts, or the show's feed cannot be read), tell
  the user why and stop.

- **A feed URL alone** makes the script list the latest episodes, each with
  its link, and exit with code 2. Show the list and ask which one; then run
  the script again with that episode's link.
- The script uses the feed's own transcript when it has one (SRT, WebVTT or
  JSON). Otherwise it runs speech-to-text with the user's own key: Groq
  Whisper for English and most languages, Alibaba fun-asr for Chinese (chosen
  from the feed's language; `--lang zh` forces it, useful for an audio link
  that has no feed). This takes a minute or more for a long episode; say so
  before running it.
- **Local speech-to-text** (no key): when `POD_TLDR_STT=local` is set in
  `~/.config/pod-tldr/keys.env`, or the user asks for it (`--stt local`), the
  script runs Whisper on this computer. It is much slower than the cloud
  (about 10 minutes for a 1-hour episode on a laptop CPU), and the first run
  installs faster-whisper with `uv` and downloads a speech model (about
  0.5 GB); say so before running it. Run podcast commands with the Bash tool's longest
  timeout (600000 ms).
- **Exit code 5** means local speech-to-text is not finished: one run stops
  after 8 minutes and keeps its progress. Run the same command again, as it
  is; it carries on where it stopped. Repeat up to 5 runs in all, then tell
  the user it is still going and that running `/summarize` again continues.
- **Exit code 4** means no speech-to-text is set up. Show the script's
  message: the user puts `GROQ_API_KEY=…` (or `DASHSCOPE_API_KEY=…`) in
  `~/.config/pod-tldr/keys.env` and runs `chmod 600` on it, or exports the
  variable; or, with no key, adds `POD_TLDR_STT=local` there. Never ask the
  user to paste a key into the chat. If the message says faster-whisper is
  missing, the user installs `uv` (https://docs.astral.sh/uv/). If it says the
  speech model is not downloaded, say its size and run
  `python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --prepare-local`
  (600000 ms timeout; exit 5 means run it again), then the episode again.
- The header says `Show`, `Show URL` and `Feed URL` instead of the channel
  lines, and `Transcript source` instead of `Captions`. With
  `Timestamps: none` (an untimed feed transcript) leave every `time` empty.

### Long transcripts

Over 25,000 characters (roughly 25 minutes of talk), the script prints only
the header and saves the transcript to a file, giving its path and line count.
Read that file with the Read tool in parts of 150 lines (about an hour of
video each), in order.

- **Up to 300 lines:** read both parts, then write the summary as usual.
- **Over 300 lines:** after each part, and before reading the next, write short
  notes on that part (at most about 2,000 characters):
  - its time range (first and last markers);
  - 2 to 5 `{time, topic}` timeline candidates, using markers from the part;
  - the ideas it covers, with the concrete tools, methods, numbers or examples
    behind each;
  - anything that belongs in `flags` (repeated or out-of-order sections,
    sales pitches, claims that look wrong);
  - whether it continues something left unfinished in the previous part.

  Then write the summary from the notes, going back to the file for exact
  details. Spread timeline rows across all parts in proportion to their
  length, and draw key ideas from the whole video, not just its start and end.

The notes keep the middle of a long video from getting less weight than its
start and end.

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
- Copy `publishedAt`, `creatorId`, `creatorUrl` and `transcriptSource` from
  the header as `pod-tldr.md` says; leave out any the header gives as unknown.
- `people`, `resources` and `quotes` are only what the transcript supports.
  Leave a list empty rather than guess.
- Auto-captions mishear names and terms; quietly correct the obvious ones.
- If the user asks for a different length or focus, adapt.

## 3. Show it

Show the summary in chat as Markdown, built from the same fields. Link each
chapter time to `https://youtu.be/<id>?t=<seconds>`; for a podcast, to the
header's `URL` plus `#t=<seconds>` (most browsers start the audio there), or
leave times unlinked when the header's `URL` is unknown:

```markdown
## <title>
*<creator> · <duration>* · **Worth watching** | **Skim it** | **Skip it**

<bottomLine>

**Who it's for:** <verdict>

> ⚠️ <each flag, if any>

### Key ideas
1. **<idea>.** <detail>

*Topics: <topics, comma separated>*

### Chapters
- [<time>](https://youtu.be/<id>?t=<seconds>) <topic>

### Mentioned
- [<time>](https://youtu.be/<id>?t=<seconds>) <resource name>
```

Leave out the Mentioned section when `resources` is empty.

## 4. Save it to the library

If the Pod TLDR tools are in the session (see `pod-tldr.md`), call
`save_summary` with `item` set to `https://www.youtube.com/watch?v=<id>` (for
a podcast, the header's `Episode` value), the `summary` object and
`origin: "skill:summarize"`. Then say in one line that
it is in the library. If `get_settings` has a `page_url`, give that link.

If the tools are not in the session, say in one line: "Not saved: Pod TLDR isn't
connected. Run /library-setup to connect it." Do not try another way
to save.
