# Pod TLDR — home page copy

Value proposition copy for the brochure site (`site/index.html`). US spelling throughout ("summarize").

Product claims were first checked against the repo on 2026-12-06 and reviewed again on 2026-12-08 for the homepage (issue #6): YouTube links only, a plugin for Claude in claude.ai, the desktop app and Claude Code. Podcast feeds are an open pull request (#10), not shipped, so the page says "Podcasts are next" and nothing more. Nothing for ChatGPT is planned on the page.

Changes in the 2026-12-08 review:

- Headline: option 1 only. Options 2 and 3 promised podcasts or leaned on clickbait.
- The watch / skim / skip verdict is featured. Every summary has one, and it is the "Read, then decide" payoff.
- The hero rotates three sample summaries (HTML/CSS, generic made-up channels), one per verdict. The first shows a clickbait title struck through, then what Pod TLDR says it's really about; the other two have plain titles. "See a sample summary" scrolls to them.
- Under the headline there is no blurb, just two highlights: it's free (it runs on the user's own Claude plan; Pod TLDR charges nothing) and it works inside Claude.
- Page order: hero, What you get, How it works, Install, then Why I built this last.
- "No new subscription" applies to YouTube only. Podcast episodes without a feed transcript will need the user's own speech-to-text key, so the page doesn't claim it for podcasts.
- "Works wherever you use Claude" became "claude.ai, the desktop app and Claude Code", with the exact install steps.
- The coming-soon strip drops ChatGPT.

Changes later on 2026-12-08, to cut repetition:

- "Why I built this" (the maker's own note, first person) replaced the Why Pod TLDR cards, and took in the problem paragraph and Who it's for. It stays last: visitors deciding whether to try it see what it does and how to install first.
- The page is likely to be shared from the maker's own posts, so the hero has one line under the coming-soon strip, "A weekend project I built for myself", linking to the note.
- What you get (the four parts of a summary) moved up to sit right under the sample card it explains.
- Where each part runs is said once, at the top of Install. The hero just says "Works inside Claude", and How it works step 1 links to Install instead of repeating it.
- How it works step 3 no longer lists the summary's parts again.
- Pod TLDR is open source, and people arriving from a shared post often look for the repository first, so the top bar links to GitHub next to Install, and Why I built this says it's open source and points feedback to GitHub issues instead of email. The footer keeps its GitHub link too.

The name is **Pod TLDR**, exactly as on the consent page and the Google sign-in app. The footer must link to the privacy policy (`https://mcp.podtldr.app/privacy`), the terms (`https://mcp.podtldr.app/terms`), the GitHub repository and the contact address (`info@podtldr.app`). Google checks these.

---

## Headline

**Know what's in it before you give it an hour.**

Rejected: "Three hours of podcast. Three minutes to the point." (podcasts aren't shipped) and "Skip the clickbait. Keep the ideas." (leans on clickbait).

## Under the headline

No subheadline paragraph. Two highlights with check marks:

- **Free.** It runs on your own Claude plan.
- **Works inside Claude.** No new app to learn.

Under the coming-soon strip, a muted line: *A weekend project I built for myself.* **Read why** (links to Why I built this).

---

## What you get

Pod TLDR reads the transcript for you. In a couple of minutes you get:

- **A verdict: watch, skim or skip.** Whether the full video is worth your time.
- **The bottom line:** what the video actually argues, in a sentence or two.
- **Key ideas, ranked:** the points worth remembering, most important first.
- **Linked chapters:** timestamps that open the video at that moment, so you watch only the part you care about.

Every summary is saved to your own library, so you can come back to it later.

## Sample summaries (hero)

Three made-up videos, one per verdict, rotating every 8 seconds. Only the first card shows a clickbait title ("The title says", struck through); the others have plain titles. Every card has "Pod TLDR says" with the verdict, the bottom line, three key ideas and four chapters.

1. *Example Finance Podcast* · 2:04:18 · **Skim it**
   - Title says: *The Fed Just BROKE Everything (Nobody Is Talking About This)*
   - Bottom line: nothing broke; a friendly 2-hour primer on how rate decisions ripple into bonds, stocks and mortgages. The second hour is mostly listener Q&A.
2. *Example Dev Channel* · 1:18:42 · **Watch it**
   - Title: *Six months of building with coding agents: what worked*
   - Bottom line: a careful log of building with coding agents; agents help with tests and refactors and need a human for design and review.
3. *Example Self-Help Show* · 48:15 · **Skip it**
   - Title: *My weekly review, and ten years of trying habits*
   - Bottom line: the habit is a 20-minute weekly review, explained in three minutes at 31:10; the rest is anecdotes and sponsor reads.

## How it works

1. **Install the plugin.** Add Pod TLDR to Claude and sign in. The steps are below (links to Install).
2. **Paste a link.** Drop a YouTube link into Claude Code, or queue a batch on your library page and Claude Code works through it.
3. **Read, then decide.** Go by the verdict: watch it, jump to the one chapter that matters, or skip it with no regrets.

---

## Install

Opens with: **Summarizing runs in Claude Code**, which reads transcripts on your own computer, so install Pod TLDR there. Add it to claude.ai or the desktop app too, to browse your library and queue links. The README has the details.

**claude.ai or the Claude desktop app:** open **Customize**, then **Plugins**. Choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`. Install **pod-tldr**, then under **Connectors** connect **Pod TLDR** and sign in.

**Claude Code:**

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

---

## Why I built this

The maker's own note, in the first person. It also carries the problem (long talks, clickbait titles) and who it's for, which no longer have sections of their own.

YouTube and podcasts have always been one of the main ways I keep learning about AI, markets and engineering. In the age of AI, there's more to keep up with than ever: new episodes come out every day, sometimes every hour. I no longer have time for every one- or two-hour talk, and too often I've given that time to a clickbait title that didn't deliver.

So I built Pod TLDR for myself, to know what's in an episode before I give it an hour. If you also follow more long talks than you have time for, I hope you find it useful too.

It's a weekend project, still very experimental, and open source on GitHub (links to the repository). Have feedback? Open an issue (links to the repository's issues). The footer keeps the contact address, which Google checks.

---

## Short versions

- **One line:** Long videos, summarized into what matters, inside Claude.
- **Two lines:** Pod TLDR turns hour-long videos into a verdict, a bottom line, ranked key ideas and linked chapters. It lives in Claude, so there's nothing new to learn.
- **Elevator pitch:** You subscribe to more channels than you could ever watch, and the titles don't tell you which episodes are worth it. Pod TLDR reads the transcript and tells you whether to watch, skim or skip, with the bottom line, the key ideas and chapters that jump to the right moment, all inside Claude. Spend your hour on the episode that deserves it.

The one-line version is the page's meta description and Open Graph description.

---

## Calls to action

- **Primary:** Add Pod TLDR to Claude (goes to the install section)
- **Secondary:** See a sample summary (scrolls to the sample card)
- **Footer:** Stop guessing. Start skimming.

## Coming soon (strip)

> **Podcasts are next.** YouTube works today.
