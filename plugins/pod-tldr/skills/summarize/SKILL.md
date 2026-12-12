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
  JSON). Otherwise it runs Whisper on this computer, if the user has set that
  up (`--lang zh` names the language, useful for an audio link that has no
  feed). It is slow (about 10 minutes for a 1-hour episode on a laptop CPU);
  say so before running it. Run podcast commands with the Bash tool's longest
  timeout (600000 ms).
- **A speech-to-text connector** the user added in Claude can do it instead,
  in about a minute: see "Speech-to-text connectors" below. Look for one
  before the first podcast command; if there is one, follow that part, and
  come back here only if it does not work out.
- **Exit code 5** means speech-to-text is not finished: one run stops
  after 8 minutes and keeps its progress. Run the same command again, as it
  is; it carries on where it stopped. Repeat up to 5 runs in all, then tell
  the user it is still going and that running `/summarize` again continues.
- **Exit code 4** means speech-to-text is not ready. If the message says
  faster-whisper is missing, the user installs `uv`
  (https://docs.astral.sh/uv/). Otherwise ask: "This episode has no
  transcript, so it needs speech-to-text on this computer. Set it up now? It
  is free and private, and downloads a speech model once (about 0.5 GB, or
  1.6 GB with an NVIDIA GPU)." Only if they say yes, run
  `python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" --prepare-local`
  (600000 ms timeout; exit 5 means run it again), then the episode again. If
  they say no, stop there.
- The header says `Show`, `Show URL` and `Feed URL` instead of the channel
  lines, and `Transcript source` instead of `Captions`. With
  `Timestamps: none` (an untimed feed transcript) leave every `time` empty.

### Speech-to-text connectors

A connector is a speech-to-text service the user connected in Claude with
their own account: it reads the episode's public audio link and bills their
credit with that service. The script never calls it; you do, and then hand
its result back to the script.

**Which one.** These are known (match by what the tools do; their names
carry a prefix that differs per user and per app, such as `mcp__<id>__`):

| `--via` | Start | Wait | Result to save |
|---|---|---|---|
| `assemblyai` | `submit_transcript` with `audio_url`, `speaker_labels: true` and `language_code` (the `Language` line in AssemblyAI's codes: `en`/`en-us` → `en_us`, `zh-cn`/`zh-tw` → `zh`), or `language_detection: true` when it is unknown | `get_transcript` with the id, until `completed` or `error`; never `include_words` | the completed `get_transcript` result |
| `scriptivox` | `transcribe_url` with the link | `transcribe_status` | `export_transcript` as SRT or WebVTT |
| `transcribe.so` | `transcribe` with the link as its external URL | `waitForTranscription` | the result with its segments (`getTranscriptionResult`); if it says there are more pages, every page, each saved file kept in order |

For Scriptivox and transcribe.so, use each tool's own parameter names as its
schema gives them; turn on speaker labels when the tool offers it. Any other
connector that transcribes a public audio link and can give timed segments,
SRT or WebVTT may be used too, with its service's name as `--via` (letters,
digits, dots, dashes), but only when the user is in this chat.

**Ask first.** Before the first episode in this conversation that needs one,
ask: "This episode has no transcript. Transcribe it with <service> (about a
minute, uses your <service> credit) or <with Whisper on this computer (about
10 minutes, free) | not at all>?" Use their answer for the rest of the
conversation. With several connectors, offer them all. Skip the question when
the user already said which to use.

**Steps.**
1. Run the script with `--no-local`. With a usable feed transcript it
   prints it as usual and you are done. Exit code 6 means the episode needs
   speech-to-text: the output has `Audio URL` and `Language` lines.
2. Start the job with that exact `Audio URL` and wait for it as the table
   says, a few seconds between checks. Give up after 15 minutes.
3. The result is usually too big for the chat, so Claude Code saves it to a
   file and gives the path (it ends in `tool-results/<name>`). Do not read
   that file yourself. Run the script again with it:
   `python3 "${CLAUDE_PLUGIN_ROOT}/skills/summarize/scripts/fetch_transcript.py" "<episode>" --import "<saved file>" --via <service>`.
   For a result in pages, give `--import "<file>"` once per page, in page
   order, in the same command; the script joins them. Never import only
   some of the pages. It prints the header and transcript like any other run. If the result
   came back inline instead (a short episode), write it with the Write tool
   to `~/.cache/pod-tldr/imports/<service>-<transcript id>.json` (or `.srt`,
   `.vtt`) and import that file.
4. If the connector fails (no credit, the file is too long for the user's
   plan, an error status, or an import the script cannot read), say so in one
   line and fall back to the steps above: the same command without
   `--no-local`.

Never call a connector's delete, upload, billing or account tools.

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
