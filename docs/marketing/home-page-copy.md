# Pod TLDR — home page copy

Value proposition copy for the brochure site (`site/index.html`). US spelling throughout ("summarize").

Product claims were first checked against the repo on 2026-12-06, reviewed again on 2026-12-08 for the homepage (issue #6), and again on 2026-12-11: a plugin for Claude in claude.ai, the desktop app and Claude Code that summarizes YouTube videos and podcast episodes (RSS feeds, episode audio links and Apple Podcasts episode links; #18, #20, #21). Nothing for ChatGPT is planned on the page.

Changes on 2026-12-11, so answer engines (ChatGPT, Claude, Gemini, Perplexity, Google's AI answers) describe Pod TLDR correctly. They follow steps 5 and 6 of OpenSEO's AEO playbook (openseo.so/library/ai-visibility/aeo-playbook): answer what it is, who it's for, what it costs and how it compares near the top, keep the facts in plain text, and let AI search crawlers in.

- Podcasts shipped, so the "Podcasts are next" strip is gone, and every "video" claim that holds for podcasts too now says so. The strip now announces podcasts.
- "Free" now holds for podcasts too. An episode whose feed has no transcript is transcribed on the user's own computer at no cost, or with their own speech-to-text key.
- The hero has a one-sentence definition under the headline: what Pod TLDR is, what it gives you and who it's for. This reverses the 2026-12-08 "no blurb" choice. The headline is a promise and doesn't say what the product is, and answer engines quote the opening text of a page.
- The page title, meta description and Open Graph tags say what Pod TLDR is, and name YouTube, podcasts and Claude.
- A new section, "Why not paste the transcript into Claude yourself?", makes the case against the obvious alternative. It names no other product.
- A new Questions section, just before Why I built this, answers three questions people ask about Pod TLDR itself: is it free, which links work, and what it keeps.
- The site now has `robots.txt` (every crawler allowed), `sitemap.xml` and `404.html`. Without a top-level `404.html`, Cloudflare Pages served the home page for every unknown path, `/robots.txt` included.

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

One sentence that says what Pod TLDR is and who it's for:

Pod TLDR is a free, open-source plugin for Claude that summarizes YouTube videos and podcast episodes into a watch, skim or skip verdict, the bottom line, ranked key ideas and linked chapters. It's for anyone who follows more long talks than they have time for.

Then two highlights with check marks:

- **Free.** It runs on your own Claude plan.
- **Works inside Claude.** No new app to learn.

Under the podcasts strip, a muted line: *A weekend project I built for myself.* **Read why** (links to Why I built this).

---

## What you get

Pod TLDR reads the transcript for you. In a couple of minutes you get:

- **A verdict: watch, skim or skip.** Whether the full video or episode is worth your time.
- **The bottom line:** what it actually argues, in a sentence or two.
- **Key ideas, ranked:** the points worth remembering, most important first.
- **Linked chapters:** timestamps that open the video or the audio at that moment, so you play only the part you care about.

Every summary is saved to your own library, so you can come back to it later.

## Why not paste the transcript into Claude yourself?

Right under What you get, so the case for Pod TLDR sits next to what it gives you. It names no other product.

You can. Pod TLDR does the work around it:

- **It gets the transcript.** YouTube captions, the podcast feed's own transcript, or speech-to-text when an episode has none.
- **Every summary has the same shape.** A verdict, the bottom line, ranked ideas and chapters, so you can compare episodes at a glance.
- **It works through a queue.** Paste a batch of links on your library page, and Claude Code summarizes them while you do something else.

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
2. **Paste a link.** Drop a YouTube link or a podcast episode into Claude Code, or queue a batch on your library page and Claude Code works through it.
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

## Questions

Just before Why I built this. Plain answers to what people (and AI assistants) ask about Pod TLDR itself. Where each part runs is not repeated here; Install says it.

**Is Pod TLDR free?**
Yes. Pod TLDR charges nothing. Claude writes each summary, so it counts toward your own Claude plan's usage. A podcast episode whose feed has no transcript needs speech-to-text. That runs free on your own computer, but more slowly (about 9 minutes for an hour of audio on a laptop CPU). Or you can use your own Groq API key, at about $0.04 per hour of audio.

**Which links work?**
YouTube videos (including youtu.be links, Shorts and live streams), podcast RSS feeds, episode audio links (.mp3, .m4a and the like) and Apple Podcasts episode links. An Apple Podcasts link works when the show has a public feed. Episodes that exist only inside Apple Podcasts can't be summarized.

**What does Pod TLDR keep?**
Your sign-in email, the links you add, the summaries Claude saves and your settings. It doesn't store the videos or audio, can't see your YouTube history, and doesn't use your data to train AI. Your summaries are visible only to you. The privacy policy (links to it) has the details.

---

## Why I built this

The maker's own note, in the first person. It also carries the problem (long talks, clickbait titles) and who it's for, which no longer have sections of their own.

YouTube and podcasts have always been one of the main ways I keep learning about AI, markets and engineering. In the age of AI, there's more to keep up with than ever: new episodes come out every day, sometimes every hour. I no longer have time for every one- or two-hour talk, and too often I've given that time to a clickbait title that didn't deliver.

So I built Pod TLDR for myself, to know what's in an episode before I give it an hour. If you also follow more long talks than you have time for, I hope you find it useful too.

It's a weekend project, still very experimental, and open source on GitHub (links to the repository). Have feedback? Open an issue (links to the repository's issues). The footer keeps the contact address, which Google checks.

---

## Short versions

- **One line:** Long videos and podcasts, summarized into what matters, inside Claude.
- **Definition:** Pod TLDR is a free, open-source plugin for Claude that summarizes YouTube videos and podcast episodes into a watch, skim or skip verdict, the bottom line, ranked key ideas and linked chapters.
- **Two lines:** Pod TLDR turns hour-long videos and podcast episodes into a verdict, a bottom line, ranked key ideas and linked chapters. It lives in Claude, so there's nothing new to learn.
- **Elevator pitch:** You subscribe to more channels and shows than you could ever get through, and the titles don't tell you which episodes are worth it. Pod TLDR reads the transcript and tells you whether to watch, skim or skip, with the bottom line, the key ideas and chapters that jump to the right moment, all inside Claude. Spend your hour on the episode that deserves it.

The definition is the page's meta description and Open Graph description. The page title and Open Graph title are **Pod TLDR: free YouTube and podcast summaries in Claude**.

---

## Calls to action

- **Primary:** Add Pod TLDR to Claude (goes to the install section)
- **Secondary:** See a sample summary (scrolls to the sample card)
- **Footer:** Stop guessing. Start skimming.

## Podcasts (strip)

> **Now with podcasts.** Paste a feed or an episode.

Short enough to stay on one line. Which links work, Apple Podcasts included, is in Questions.
