# Pod TLDR — home page copy

Value proposition copy for the brochure site (`site/index.html`). US spelling throughout ("summarize").

Product claims were first checked against the repo on 2026-12-06 and reviewed again on 2026-12-08 for the homepage (issue #6): YouTube links only, a plugin for Claude in claude.ai, the desktop app and Claude Code. Podcast feeds are an open pull request (#10), not shipped, so the page says "Podcasts are next" and nothing more. Nothing for ChatGPT is planned on the page.

Changes in the 2026-12-08 review:

- Headline: option 1 only. Options 2 and 3 promised podcasts or leaned on clickbait.
- The watch / skim / skip verdict is featured. Every summary has one, and it is the "Read, then decide" payoff.
- The hero shows a static sample summary card (HTML/CSS, a generic example), and "See a sample summary" scrolls to it.
- "No new subscription" applies to YouTube only. Podcast episodes without a feed transcript will need the user's own speech-to-text key, so the page doesn't claim it for podcasts.
- "Works wherever you use Claude" became "claude.ai, the desktop app and Claude Code", with the exact install steps.
- The coming-soon strip drops ChatGPT.

The name is **Pod TLDR**, exactly as on the consent page and the Google sign-in app. The footer must link to the privacy policy (`https://mcp.podtldr.app/privacy`), the terms (`https://mcp.podtldr.app/terms`), the GitHub repository and the contact address (`info@podtldr.app`). Google checks these.

---

## Headline

**Know what's in it before you give it an hour.**

Rejected: "Three hours of podcast. Three minutes to the point." (podcasts aren't shipped) and "Skip the clickbait. Keep the ideas." (leans on clickbait).

## Subheadline

Pod TLDR turns long YouTube videos into a verdict, a bottom line, the key ideas ranked, and chapters that jump to the exact moment, right inside the Claude you already pay for.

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

## Sample summary (hero)

A static card built in HTML/CSS, modeled on the library page's summary view. A generic example, not a real creator or real quotes:

- Title: *Why interest rates move markets: a 2-hour primer*
- Creator: *Example Finance Podcast* · 2 h 04 min
- Verdict: **Skim it**
- Bottom line: a long, friendly explainer of how central-bank rate decisions ripple into bonds, stocks and mortgages; the first hour covers the mechanics, the second is mostly listener Q&A.
- Key ideas: (1) rates set the price of time; (2) markets move on surprises, not on the decision itself; (3) long-term rates follow expectations more than the central bank.
- Chapters: 0:00 Intro, 6:12 What a rate decision changes, 38:40 Why markets react to surprises, 1:12:05 Listener Q&A.

---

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
