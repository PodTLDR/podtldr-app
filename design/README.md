# Pod TLDR design system

One look for every Pod TLDR surface: the library view (`server/src/summarizer_mcp/view/library.html`), the old library page (`plugins/pod-tldr/page/index.html`), the server's sign-in and consent page, and its privacy and terms pages (`server/src/summarizer_mcp/static/`), and the podtldr.app homepage (`site/`). The library redesign canvas these rules come from is [Pod TLDR library redesign](https://claude.ai/artifact/4MdgZaMUtaSyN1Kd2AbFT1).

| File | What it is |
|---|---|
| [`tokens.css`](tokens.css) | Every color and font token, light and dark. The source of truth. |
| [`logo.svg`](logo.svg) | The mark: the mint ring. |

Each surface keeps its own copy of the tokens it uses, because none of them can load this folder: the library view and the old page are single files, and the server pages may only load files the server serves. [`tests/plugin/test_design_tokens.py`](../tests/plugin/test_design_tokens.py) fails when a copy drifts from `tokens.css`. To change a color, change it here first, then in each copy.

## Voice

A calm reading tool, not a control panel. Name things by what people do ("Paste a YouTube link", "Summarize now"), not by how the system works. No plumbing talk on screen: queues, leases and tokens stay in the docs.

## Color

Forest green on warm paper in light mode, mint on near-black in dark mode. Neutrals lean slightly green toward the accent, never pure grey.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#f6f5f0` | `#111412` | Page ground |
| `--surface` | `#fffefa` | `#181c19` | Cards, inputs, the add bar |
| `--sunken` | `#eceae3` | `#262b27` | Thumbnail ground, pressed segments, count badges |
| `--hero` | `#e1ebe4` | `#17251d` | Top of the summary hero's gradient (fades into `--bg`) |
| `--line` | `#e3e1d8` | `#272c28` | Borders, dividers |
| `--ink` | `#1b1f1c` | `#e8ebe6` | Text |
| `--muted` | `#5e655f` | `#9da59f` | Secondary text, labels, metadata |
| `--accent` | `#2a6f51` | `#5cc493` | Primary buttons, selected marks, spinners |
| `--accent-ink` | `#ffffff` | `#08180f` | Text on `--accent` |
| `--accent-text` | `#21573f` | `#7fd6ab` | Links and accent text on `--bg` or `--surface` |
| `--accent-soft` | `#e3f1e9` | `#173025` | "Worth watching" pill, inline code |
| `--warn-bg` / `--warn-ink` | `#f6ead2` / `#6b4a0e` | `#33290f` / `#e9c37a` | Heads-up flags, notices |
| `--err` / `--err-soft` | `#b42318` / `#fbe7e4` | `#ff8a7d` / `#3a1a17` | Failures, Delete, form errors |
| `--skim` / `--skim-soft` | `#7a5310` / `#f6ead2` | `#e9c37a` / `#33290f` | "Skim it" pill |
| `--skip` / `--skip-soft` | `#5e655f` / `#eceae3` | `#9da59f` / `#262b27` | "Skip it" pill |

Every text pair passes WCAG AA (4.5:1) in both themes. Ratings are told apart by label and lightness, not hue alone.

**Theme switching.** Bare `:root` holds the light values; `@media (prefers-color-scheme: dark)` redefines them under `:root:not([data-theme="light"])`, and `:root[data-theme="dark"]` repeats the dark values so an explicit choice wins either way. Components use tokens only, never literal colors. The one exception is the logo, which keeps its own colors on both themes.

## Type

**Geist** for everything, **Geist Mono** for counts, clock times, durations and keyboard keys (`font-variant-numeric: tabular-nums`). The old library page loads both from Google Fonts. The server pages can't, because their security policy allows no outside fonts, so the server serves its own copies (`server/src/summarizer_mcp/static/vendor/geist-*.woff2`, Latin, variable weight, SIL Open Font License); the library view loads the same files from `/view/fonts/`. Anything outside Latin falls back to the system UI font.

| Role | Size / weight | Notes |
|---|---|---|
| Summary title | 34px (clamp 24–34) / 650 | `letter-spacing: -0.02em`, line-height 1.1 |
| Section heading (Library) | 22px / 600 | `-0.015em` |
| Bottom line | 20px / 400 | line-height 1.5, max 66ch |
| Subsection heading (Key ideas) | 19px / 600 | `-0.01em` |
| Brand name | 18px / 650 | `-0.015em` |
| Row title | 17px / 600 | clamp to 2 lines |
| Body | 16px / 400 | line-height 1.55, max 68–74ch |
| Group label, secondary | 15px / 600, 14–15px / 400 | `--muted` |
| Metadata, captions | 13px / 400–500 | `--muted` |
| Pills, badges | 12px / 600 | |

Headings use `text-wrap: balance`.

## Shape and space

- **Radii:** 4px for keyboard keys and timestamps, 7–8px for small thumbnails, 9px for small buttons, 10px for buttons, inputs and thumbnails, 12px for idea cards, 13–14px for cards and the add bar, 22px for the bottom of the summary hero, 999px for pills.
- **Spacing:** steps of 4, 6, 8, 10, 12, 14, 16, 20, 26 and 32px. Lay out siblings with flex or grid and `gap`.
- **Width:** content column max 980px with a 20px gutter (14px under 600px). Running text max about 70ch.
- **Touch targets:** 44px tall controls by default, 36px for small buttons inside rows.
- **Elevation:** borders, not shadows. Shadows only on things that float: menus, toasts, the summary poster.

## Logo

The mint ring: a `#5fd39c` disc with a `#2f7d5b` disc inset (radius 13.6 of 16), and two white rounded lines, one long and one short, read as "the gist". It sits on light and dark grounds unchanged. Show it at 28–30px beside the name "Pod TLDR" (18px, weight 650) and at 16px or larger elsewhere. Inline the SVG from [`logo.svg`](logo.svg) so it needs no image request. The server pages use the same file as their favicon (`server/src/summarizer_mcp/static/favicon.svg`, a byte-for-byte copy checked by the server's tests), and the server also answers `/favicon.ico` with a 16, 32 and 48px icon drawn by [`make_favicon.py`](make_favicon.py). Rerun that script after changing the logo.

## Components

**Button.** 44px tall, radius 10, weight 500, `1px solid var(--line)` on `--surface`; hover darkens the border to `--muted`.
- **Primary:** `--accent` fill, `--accent-ink` text, weight 600. One per view.
- **Ghost:** transparent until hover.
- **Danger:** `--err` text, no fill.
- **Small:** 36px tall, radius 9, 14px text.

**Input.** 44px tall, radius 10, `--surface` fill and `--line` border; the focused field or its wrapper takes an `--accent` border. Labels sit above in 14–15px weight 600. The add bar is one rounded 14px box holding the input and the primary button.

**Focus.** `outline: 2px solid var(--accent); outline-offset: 2px` on `:focus-visible`, everywhere.

**Card.** `--surface`, `1px solid var(--line)`, radius 13–14; hover darkens the border to `--muted`. Lists of rows inside one card divide with `--line` rules instead of separate cards.

**Pill.** Radius 999, 2px 9px padding, 12px weight 600: `watch` on `--accent-soft`/`--accent-text`, `skim` on `--skim-soft`/`--skim`, `skip` on `--skip-soft`/`--skip`. Count badges use Geist Mono 12px on `--sunken`, or on `--accent` for "New".

**Tabs.** Text buttons 44px tall on a `--line` baseline; the selected tab gets `--ink` text and a 2px `--ink` underline; the rest use `--muted`.

**Status marks** (queue rows, 14px):
- **Working:** a ring in `--accent` with a half-filled conic sweep, spinning 1.4s. It stops when the viewer asks for reduced motion.
- **Waiting:** a hollow `--muted` ring.
- **Failed:** a filled `--err` disc with "!".

**Notice and flag.** `--warn-bg` fill, `--warn-ink` text, radius 10, 8px 12px padding. Errors in forms use `--err` text without a fill.

**Toast.** Inverted (`--ink` fill, `--bg` text), radius 12, bottom center, one optional action.

**Thumbnail.** 16:9, radius 10, on `--sunken`. When there's no image, it shows a two-stop gradient picked from the channel name, with the channel's initials.

## Motion

Short transitions (0.12s) on border and background color only. The working spinner is the only looping animation. Everything that moves respects `prefers-reduced-motion`.
