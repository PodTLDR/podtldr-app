# Pod TLDR — home page copy

Value proposition copy for the brochure site (`site/index.html`). US spelling throughout ("summarize").

Product claims were first checked against the repo on 2026-12-06 and reviewed again on 2026-12-08 for the homepage (issue #6): YouTube links only, a plugin for Claude in claude.ai, the desktop app and Claude Code. Podcast feeds are an open pull request (#10), not shipped, so the page says "Podcasts are next" and nothing more. Nothing for ChatGPT is planned on the page.

Changes in the 2026-12-08 review:

- Headline: option 1 only. Options 2 and 3 promised podcasts or leaned on clickbait.
- The watch / skim / skip verdict is featured. Every summary has one, and it is the "Read, then decide" payoff.
- The hero rotates three sample summaries (HTML/CSS, generic made-up channels), one per verdict. The first shows a clickbait title struck through, then what Pod TLDR says it's really about; the other two have plain titles. "See a sample summary" scrolls to them.
- The hero says it's free, in one line under the subheadline: "**Free.** It runs on your own Claude plan, so there's nothing extra to pay." Pod TLDR charges nothing; the summaries use the user's own Claude plan.
- Page order: hero, How it works, Install, the problem, Who it's for, then Why Pod TLDR last.
- "No new subscription" applies to YouTube only. Podcast episodes without a feed transcript will need the user's own speech-to-text key, so the page doesn't claim it for podcasts.
- "Works wherever you use Claude" became "claude.ai, the desktop app and Claude Code", with the exact install steps.
- The coming-soon strip drops ChatGPT.

The name is **Pod TLDR**, exactly as on the consent page and the Google sign-in app. The footer must link to the privacy policy (`https://mcp.podtldr.app/privacy`), the terms (`https://mcp.podtldr.app/terms`), the GitHub repository and the contact address (`info@podtldr.app`). Google checks these.

---

## Headline

**Know what's in it before you give it an hour.**

Rejected: "Three hours of podcast. Three minutes to the point." (podcasts aren't shipped) and "Skip the clickbait. Keep the ideas." (leans on clickbait).

## Subheadline

Pod TLDR turns long YouTube videos into a verdict, a bottom line, the key ideas ranked, and chapters that jump to the exact moment, right inside Claude.

**Free.** It runs on your own Claude plan, so there's nothing extra to pay.

---

## The problem

The best interviews on AI, markets and engineering run 40 minutes to three hours. The titles are built to make you click, not to tell you what's inside. So you either lose an evening to the wrong episode, or you skip the one that mattered.

## The solution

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

1. **Add Pod TLDR to Claude.** Install the plugin and sign in, in claude.ai, the desktop app or Claude Code.
2. **Paste a link.** Drop a YouTube link into Claude, or queue a batch on your library page.
3. **Read, then decide.** Check the verdict, skim the summary, jump to the chapters you want, or skip the video with no regrets.

---

## Why Pod TLDR

**Works in the Claude you already use.**
There's no new app and no new subscription to manage for YouTube. Pod TLDR runs inside Claude, alongside the chats you're already having: claude.ai, the desktop app and Claude Code.

**Built for skimming.**
Verdict and bottom line first, then ideas ranked, then chapters. You can get the gist in about 30 seconds and the detail in three minutes.

**Every chapter links to the moment.**
A summary isn't meant to replace the video. It's how you find the 12 minutes worth watching.

**Your library, your way.**
Summaries pile up in a private library you can browse and search. The library page is your own page in claude.ai: ask Claude to change the layout or what each summary covers, and it will.

**Take it further.**
A summary is a starting point. Claude can read your library, so ask it to turn this week's summaries into a Friday reading digest, compare what three guests said about interest rates, or pull every book that got recommended into a list.

---

## Who it's for

People who use Claude every day and follow more than they have time to watch: long-form podcasts and interviews on the economy, finance, AI, tech, programming and engineering.

---

## Install

**claude.ai or the Claude desktop app:** open **Customize**, then **Plugins**. Choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`. Install **pod-tldr**, then under **Connectors** connect **Pod TLDR** and sign in.

**Claude Code:**

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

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
