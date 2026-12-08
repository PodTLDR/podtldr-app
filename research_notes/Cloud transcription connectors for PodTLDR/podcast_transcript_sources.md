# Podcast transcript providers (ready-made transcripts, usable from cloud servers): research notes, as of 2026-12-08

**How this was researched (read first):** This cloud session's network blocked direct fetches of taddy.org, spoken.md, podengine.ai and listennotes.com (DNS refused: "outside the session's allowed network domains"). Most vendor facts below therefore come from **search-engine excerpts of vendor pages**, seen on 2026-12-08, not from full page reads. Where excerpts conflicted, both values are given. Every price below says "seen 2026-12-08 via search excerpt" unless marked otherwise. Before committing money, check the live pricing pages. To let a later session verify them, allow these hosts in the session's network settings: taddy.org, spoken.md, www.podengine.ai, www.listennotes.com, podscan.fm, supadata.ai, api-docs.podchaser.com, podcastindex.org.

## Q1. Provider inventory: coverage, lookup keys, timestamps, pricing plans, auth, ToS

### Takeaway
Two kinds of provider return a transcript for an arbitrary episode with no STT on PodTLDR's side. (a) **Taddy** and **Pod Engine** generate one on demand when none exists (Taddy: ~10 s per hour of audio, credit-metered, Taddy Pro/Business only). (b) Large pre-transcribed catalogs: **Podchaser** (150K+ podcasts, 5-year backfill), **Podscan** (4M+ podcasts via Firehose on top tier) and Pod Engine (8M+ transcripts). Directory APIs (**Podcast Index, Listen Notes, Apple, Spotify**) give little or nothing beyond the creator-supplied `<podcast:transcript>` link PodTLDR already reads (Listen Notes: <1% of episodes). For a per-episode summarizer, the best value is Taddy at about $0.05 per transcript after the plan allowance, or Spoken.md at $0.08–$0.15 per transcript with no subscription (retrieval only). I found no provider with confirmed coverage of Chinese podcasts (Xiaoyuzhou, Ximalaya).

### Cited Findings

#### Taddy API (taddy.org), the strongest fit
- GraphQL API covering about 4M podcasts and 200M episodes. Its feature list includes "automatically generated episode transcripts, chapters, iTunes metadata, daily top charts" — [API Evangelist profile of Taddy (GitHub)](https://github.com/api-evangelist/taddy); [Taddy n8n node repo](https://github.com/taddyorg/n8n-nodes-taddy-podcast-api)
- **On-demand generation:** per Taddy's docs it "takes ~10 seconds to transcribe every ~1hr of audio". When no transcript exists, one is generated at request time — [Taddy: Get Episode Transcripts](https://taddy.org/developers/podcast-api/episode-transcripts) (search excerpt)
- Taddy-generated transcripts require **Pro or Business** and use **1 transcript credit per episode**. "All Taddy API users (including Free users) get access to any transcript provided by the podcast themselves." Setting `useOnlyPodcastProvidedTranscript: true` avoids spending credits — [Taddy: Get Episode Transcripts](https://taddy.org/developers/podcast-api/episode-transcripts) (search excerpt)
- **Fields and timestamps:** the `getEpisodeTranscript` query and the `transcriptWithSpeakersAndTimecodes` field return per-line text, speaker names and start/end timecodes. `getTranscriptCreditsRemaining` reports remaining credits — [API Evangelist profile (third-party)](https://github.com/api-evangelist/taddy)
- **Auth and lookup:** a single GraphQL POST endpoint at https://api.taddy.org with `X-USER-ID` and `X-API-KEY` headers. Podcasts can be looked up by UUID, iTunes ID, RSS URL or name. Transcript download URLs also need the same headers — [API Evangelist profile](https://github.com/api-evangelist/taddy); [Taddy docs excerpt](https://taddy.org/developers/podcast-api/episode-transcripts)
- **Pricing (CONFLICTING, seen 2026-12-08):**
  - taddy.org/developers/pricing (search excerpt):
    - Free: $0/mo, 500 API requests/mo
    - Pro: $50/mo, 100,000 requests/mo, priority support
    - Business: $100/mo, 350,000 requests/mo, **1,000 episode transcripts**, webhooks
    - Extra transcripts: packs of 2,000 for $100/mo, i.e. **$0.05/transcript**; you must contact Taddy to enable a pack
    - Source: [Taddy pricing](https://taddy.org/developers/pricing)
  - Older Taddy Notion pricing page:
    - Pro: $75/mo, 100k requests and **100 transcripts**/mo
    - Business: $150/mo, 350k requests and **2,000 transcripts**/mo
    - Transcript packs: 3,000 credits for $75/mo (2.5¢ each)
    - Source: [Taddy Notion pricing](https://taddy.notion.site/Pricing-06e890f8ccd04fea820e768ce51f50da)
  - The API Evangelist profile repeats the $75/$150 figures — [API Evangelist](https://github.com/api-evangelist/taddy)
  - I could not tell which version is current. The taddy.org page is probably the newer one.
- Taddy has said that Podcast Index and Listen Notes have transcripts for <1% of episodes (creator-provided only). This is a competitor's claim — [Taddy blog: Listen Notes vs Taddy](https://taddy.org/blog/listen-notes-vs-taddy-podcast-api); [Taddy blog: PodcastIndex vs Taddy](https://taddy.org/blog/podcastindex-vs-taddy-podcast-api)

#### Podcast Index (podcastindex.org): free, creator-provided transcripts only
- Free API with key and secret auth. `GET /episodes/byguid` takes a guid plus an optional feedurl or feedid — [podcastindex API wrapper docs](https://krthr.github.io/podcastindex/); free per [Taddy blog (third-party)](https://taddy.org/blog/podcastindex-vs-taddy-podcast-api)
- Transcripts come only from the creator's `<podcast:transcript>` tag. Taddy claims these cover <1% of episodes — [Taddy blog](https://taddy.org/blog/podcastindex-vs-taddy-podcast-api). I could not confirm the exact name of the transcripts field in the episode response (see Gaps).

#### Listen Notes API: creator transcripts only, PRO-gated
- `GET /episodes/{id}?show_transcript=1` returns a transcript only on **PRO/ENTERPRISE** plans and only for episodes that have one. The docs say "less than 1% of episodes have transcripts" — [Listen Notes help: transcripts](https://help.listennotes.com/article/35-how-to-get-transcripts-of-any-podcast-episodes-using-podcast-api); [Listen Notes OpenAPI](https://www.listennotes.com/api/docs/openapi.html) (search excerpts)
- **Pricing (seen 2026-12-08, third-party excerpts; official page blocked):**
  - FREE: $0, 300 requests/mo; the account is suspended on overage. Some sources say 150.
  - PRO: from **$200/mo**, including 5,000 requests. Overage is $1.60 per 1,000 up to 1M, $1.30 per 1,000 up to 5M, and $1.10 per 1,000 above that.
  - ENTERPRISE: custom annual quote, reportedly from 35,000 guaranteed requests.
  - Sources: [trendsmcp Listen Notes pricing](https://www.trendsmcp.ai/blog/listen-notes-pricing); [thegtmdirectory](https://thegtmdirectory.com/tools/listen-notes); official page: [listennotes.com/api/pricing](https://www.listennotes.com/api/pricing/)
  - Taddy's blog gives "$200/month for 5,000 requests; $352/month for 100,000" (competitor claim) — [Taddy blog](https://taddy.org/blog/listen-notes-vs-taddy-podcast-api)
- Verdict: poor value for PodTLDR. It costs $200/mo for transcripts PodTLDR can already read from the feed itself.

#### Podchaser API: speech-to-text catalog, searchable
- Transcripts are "Full-text episode transcripts powered by speech-to-text, searchable across the entire catalog". The API also has a per-episode transcript guide — [Podchaser API page](https://www.podchaser.com/api); [Podchaser docs: getting transcripts for an individual episode](https://api-docs.podchaser.com/docs/guides/getting-transcripts-individual-episode)
- Coverage: transcripts for "150K+ podcasts with a 5-year backfill" (third-party review, unverified) — [search summary of Podchaser reviews](https://www.podchaser.com/articles/api/podcast-transcript-api)
- **Pricing (seen 2026-12-08, Podchaser page excerpt):**
  - Starter: $30/mo, or $25/mo billed annually; 1,000 requests/mo
  - Professional: $300/mo, or $240/mo billed annually; 10,000 requests/mo
  - Enterprise: custom, "up to unlimited" requests; GraphQL, S3 and custom delivery
  - Every search, lookup or data retrieval counts as 1 request. Third-party reviews say transcripts are included from Starter.
  - Source: [Podchaser API](https://www.podchaser.com/api)
  - Conflict: an older "free tier, 25,000 points/month" claim appears on a comparison page. It is not on the current official plan list and is unverified — [Podchaser vs Listen Notes](https://www.podchaser.com/articles/api/podchaser-api-vs-listen-notes-api)
- Data storage terms depend on the plan ("check Podchaser's terms for your plan") — [Podseeker: Podchaser alternatives](https://www.podseeker.co/blog/podchaser-alternatives)
- Inference: at $30 for 1,000 requests, Starter works out to about $0.03–0.06 per episode, if a lookup plus a transcript fetch takes 1–2 requests. Coverage is limited to shows Podchaser has transcribed.

#### Podscan (podscan.fm): podcast-monitoring platform with a transcript API and firehose
- **Pricing (seen 2026-12-08, excerpts):**
  - Premium: **$100/mo**; 50 alerts; full API at 2,000 requests/day; overage $5 per 1,000
  - Professional: **$200/mo**; 500 alerts; API and exports; about 5,000 requests/day (per a comparison page)
  - Advanced: **$5,000/mo** on the pricing page, but **$2,500/mo** in the Firehose docs (conflict)
  - Enterprise: from $10,000/mo on the pricing page; $5,000 per a third-party article (conflict)
  - 10-day free trial with no card; a half-price first-year offer is mentioned
  - Sources: [Podscan pricing](https://podscan.fm/pricing); [Podscan Firehose docs](https://www.podscan.fm/docs/firehose-api); [Podscan vs Podchaser](https://podscan.fm/compare/podchaser)
- **Firehose coverage by tier** (streams full transcripts and metadata via webhook):
  - Lite: top 1,000 podcasts (Premium)
  - Core: top 25,000 podcasts (Professional)
  - Full: all 4M+ podcasts (Advanced only)
  - Source: [Podscan pricing](https://podscan.fm/pricing)
- Verdict: built for brand and PR monitoring. Too expensive for PodTLDR unless it moves to a shared-cost model.

#### Pod Engine (podengine.ai)
- Claims **8M+ transcripts** (22 Nov 2026). For an episode without a transcript, you can send a transcription request (on-demand). Also offers REST API, MCP server, search and charts — [Pod Engine podcast API](https://www.podengine.ai/solutions/podcast-api) (search excerpt)
- **Pricing (seen 2026-12-08, excerpt):**
  - Core Platform: **$75/mo**, with "API Starter included free in every plan"
  - Agency tier: **$1,000/mo**
  - An older press release said "from $100/month"
  - API quotas per tier were not visible in the excerpts
  - Sources: [Pod Engine pricing](https://www.podengine.ai/pricing); [Podnews press release](https://podnews.net/press-release/pod-engine-api)
- Pod Engine states that Apple's public APIs return no transcripts — [Pod Engine Apple API page](https://www.podengine.ai/solutions/podcast-api/apple-podcast-api)

#### Spoken.md: pay-per-transcript retrieval, no subscription
- Describes itself as a "transcript retrieval API, not a speech-to-text API". Returns Markdown with real speaker names. Has an MCP server — [Spoken.md](https://spoken.md/); [Spoken podcast transcript API](https://spoken.md/podcast-transcript-api); [Spoken GitHub README](https://raw.githubusercontent.com/spokenmd/spoken/HEAD/README.md)
- **Pricing (seen 2026-12-08, excerpt):** credit packs, 1 credit per episode regardless of length
  - **100 credits for $15** ($0.15 each)
  - **500 credits for $50** ($0.10 each)
  - **2,000 credits for $160** ($0.08 each)
  - Credits never expire; failed calls are free; re-fetching an episode is free; prices exclude tax/VAT
  - Source: [Spoken podcast-transcript-api](https://spoken.md/podcast-transcript-api)
- Coverage is not stated in the excerpts. Since it is retrieval-only, it will miss episodes no one has transcribed (see Gaps).

#### PodcastsToText, PodKit, Apify actors, BibiGPT (STT-as-a-service or aggregators)
- PodcastsToText launched a REST API and hosted MCP server in Sept 2026. It transcribes audio (STT), so it does not retrieve existing transcripts — [PodcastsToText news](https://podcaststotext.com/news/rest-api-and-mcp-server-for-developers-and-ai-agents)
- PodKit: "developer-friendly podcast data API: search, episode metadata, chapters, and transcripts as clean JSON", **from $15/mo**. Details are unverified — [Product Hunt: PodKit](https://www.producthunt.com/products/podkit)
- Apify actors:
  - catalyst-labs "Podcast Transcript API": takes RSS, Apple Podcasts links or audio URLs and returns text, timestamped segments, SRT or VTT. Priced **$10.00 per 1,000 publisher transcripts**; STT costs extra — [Apify catalyst-labs](https://apify.com/catalyst-labs/podcast-transcript-api)
  - Wesswipes actor: parses the `<podcast:transcript>` tag only — [Apify wesswipes](https://apify.com/wesswipes/podcast-transcript-feed)
  - Inference: these wrap what PodTLDR can already do for free.
- **BibiGPT** has an open API that transcribes podcast links, including **Xiaoyuzhou 小宇宙 and Ximalaya 喜马拉雅**, Apple and Spotify. Output is timestamped text with speaker identification. This is STT-as-a-service, not a lookup — [BibiGPT podcast transcript docs](https://docs.bibigpt.co/function-usage/platform-function/podcast-transcript-generator)

#### Apple Podcasts: no public API
- Apple has auto-generated transcripts in its app, but there is **no official developer API** for them. Unofficial routes:
  - A reverse-engineered `amp-api.podcasts.apple.com` endpoint that returns a TTML asset URL and needs a bearer token from Apple's token service — [dado3212/apple-podcast-transcript-downloader](https://github.com/dado3212/apple-podcast-transcript-downloader/blob/main/FetchTranscript.m); [Vox Silva blog](https://blog.alexbeals.com/posts/downloading-arbitrary-apple-podcast-episode-transcripts)
  - Reading TTML files from the local Podcasts app cache, for downloaded episodes only — [cvonste2/apple-podcast-transcript-tool](https://github.com/cvonste2/apple-podcast-transcript-tool)
  - A headless fetcher project — [vcjdeboer/apple-podcasts-transcript](https://github.com/vcjdeboer/apple-podcasts-transcript)
- Inference: these routes use undocumented private interfaces. They are fragile, likely against Apple's terms, and unsuitable for an MIT product's cloud path.

#### Spotify: no transcript API
- Spotify's public Web API exposes show and episode metadata only, with "no transcript endpoint" — [DEV: Spotify transcript guide](https://dev.to/aemon-cz/how-to-get-a-transcript-of-any-spotify-podcast-episode-without-touching-spotifys-audio-3178); [Spotify podcasts API announcement (2020)](https://developer.spotify.com/community/news/2020/03/20/introducing-podcasts-api/)
- An unofficial tool calls Spotify's internal "transcript-read-along" endpoint with a session cookie. It is fragile and likely a ToS violation — [trustos/spotify-transcript](https://github.com/trustos/spotify-transcript)
- Recommended workaround: map the Spotify episode to its public RSS feed — [DEV guide](https://dev.to/aemon-cz/how-to-get-a-transcript-of-any-spotify-podcast-episode-without-touching-spotifys-audio-3178)

#### YouTube captions (video podcasts)
- **Supadata pricing (seen 2026-12-08, excerpt):**
  - Free: **100 credits/mo**
  - Basic: **$5/mo** billed annually ($60/yr); 300 credits/mo
  - Pro: **$17/mo**; 3,000 credits
  - Mega: **$47/mo**; 30,000 credits
  - Existing transcript: **1 credit**. AI-generated transcript: **2 credits per minute**. Translation: 30 credits per minute.
  - "Transcript unavailable" is still charged 1 credit. Credits don't roll over. Batch jobs and translation need Pro or higher.
  - Sources: [Supadata pricing](https://supadata.ai/pricing); [Supadata YouTube transcript API](https://supadata.ai/youtube-transcript-api)
- **ScrapeCreators:** about $0.99 per 1,000 requests, or a $47 plan for 25,000 credits; 100 free credits. I could not confirm a podcast-specific endpoint — [TranscriptAPI vs Supadata](https://transcriptapi.com/blog/transcriptapi-vs-supadata); [socialcrawl comparison](https://www.socialcrawl.dev/blog/best-youtube-data-apis-2026)
- **Running your own caption fetch from cloud servers:** the youtube-transcript-api README says YouTube "has started blocking most IPs tied to cloud providers", so `RequestBlocked`/`IpBlocked` errors are likely on servers. Rotating residential proxies are recommended; Webshare's free datacenter proxies are also blocked — [jdepoix/youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api); [issue #593](https://github.com/jdepoix/youtube-transcript-api/issues/593)
- Inference: a hosted caption API such as Supadata costs about $0.0016 per transcript on Mega, or $0.0057 on Pro. That is far cheaper than the podcast APIs, but it needs a mapping from episode to YouTube video, e.g. a title search on the show's channel.

#### Consumer apps with no public API (Snipd, Metacast, Podscripts.co, Castmagic)
- **Metacast:** transcripts are AI-generated or creator-provided, shown in its app. I found no developer API — [Metacast transcripts](https://metacast.app/features/podcast-transcripts); [Metacast transcripts FAQ](https://metacast.app/faqs/transcripts)
- **Snipd:** an AI podcast player with transcripts and chapters, plus export to Notion and Readwise. I found no public API. An App Store review hints at an API but is anecdotal — [Snipd App Store](https://apps.apple.com/us/app/id1557206126)
- **Podscripts.co, Castmagic:** no API information found (see Gaps).

#### Chinese podcasts (小宇宙 Xiaoyuzhou, 喜马拉雅 Ximalaya)
- I found no official transcript API for Xiaoyuzhou or Ximalaya. Every tool found downloads the episode's audio and runs STT:
  - [xiaoyuzhou-transcript](https://github.com/dake2482/xiaoyuzhou-transcript)
  - [xiesheng-tool, FunASR-based](https://github.com/Joyyi-11/xiesheng-tool)
  - [video-transcript skill, FunASR with diarization](https://github.com/Backtthefuture/video-transcript)
  - [podcast-to-transcript](https://github.com/FLOWER-WARM/podcast-to-transcript)
  - BibiGPT API — [docs](https://docs.bibigpt.co/function-usage/platform-function/podcast-transcript-generator)

### Inferences
- For PodTLDR's per-episode, user-initiated use, **Taddy** is the closest to "lookup by RSS URL + GUID, get a transcript in seconds". It falls back to its own STT for any English-catalog episode. Cost per episode beyond the allowance is $0.025–$0.05, depending on which price sheet is current. Spoken.md suits a "no subscription" BYO-key model: each PodTLDR user could buy their own credits.
- Podchaser, Podscan and Pod Engine are built for search and monitoring. Their request quotas and prices are tuned for B2B, and they only help if the episode is already in their transcribed subset.
- Listen Notes, Podcast Index, Apple and Spotify add essentially nothing beyond the `<podcast:transcript>` tag that PodTLDR already reads.
- None of these is likely to cover Chinese podcasts, so Chinese shows will still need STT. DashScope (Paraformer/SenseVoice) or the BibiGPT API are the realistic cloud options.
- **ToS for summarization:** no vendor's terms on storing or deriving summaries were seen in full. Podchaser says storage rights are plan-dependent. Taddy transcripts must be fetched with the user's own key headers. Each vendor's ToS needs a direct read.

### Gaps
- The official Taddy, Listen Notes, Spoken, Pod Engine and Podscan pricing pages could not be fetched directly because the network was blocked. The Taddy price conflict ($50/$100 vs $75/$150; 1,000 vs 2,000 transcripts) is unresolved.
- Taddy coverage: how many episodes already have transcripts, which languages its on-demand STT supports (Chinese?), and whether a transcript can be looked up by episode GUID directly or needs the episode UUID first.
- Spoken.md coverage numbers, and where its transcripts come from.
- Podcast Index episode JSON: the exact transcript field name (believed to be a `transcripts` array of `{url, type}`, but not confirmed in this session).
- Podscripts.co, Castmagic, Deepgram and AssemblyAI podcast datasets, and a ScrapeCreators podcast endpoint: no data found within the search budget.
- No vendor ToS was read for the "use in an AI summarization product" question.

## Q2. `<podcast:transcript>` adoption in 2025-2026, and which hosts auto-generate transcripts

### Takeaway
The best 2026 samples put `<podcast:transcript>` on roughly **9–18% of active feeds/episodes**: 17.3% of active Podcast Index feeds (Feb 2026), 18.5% of 384 feeds (Sept 2026), and 8.8% of items in an 8-show AI-podcast sample (June 2026). That is higher than PodTLDR's observed ~1 in 20 and much higher than the "<1% of all episodes" figure that catalog vendors cite, because those count the whole back-catalog. The tag is the most widely supported Podcasting 2.0 tag (82 of 143 listed apps, hosts and directories). Whether a show has one depends heavily on its hosting company.

### Cited Findings
- PodRewind sampled 1,881 Podcast Index feeds with a new episode in the 90 days to 1 Feb 2026: **17.3%** carried `<podcast:transcript>` (±1.7 pts). A separate check of 384 feeds on 16 Sept 2026 found **18.5%** declared a transcript on a recent episode. The rate "runs from 60% to zero depending on which software the show publishes with" — [PodRewind: AI in podcasting statistics 2026](https://podrewind.com/blog/ai-in-podcasting-statistics-2026); [letsmakeapodcast: Do podcasts publish transcripts? (2026 data)](https://letsmakeapodcast.com/learn/do-podcasts-publish-transcripts)
- Chain of Thought benchmark of 8 AI-podcast feeds (collected 11 June 2026): **190 of 2,148 items (8.8%)** had the tag. The authors say this is not representative — [State of AI Podcast Feeds 2026](https://chainofthought.show/reports/state-of-ai-podcast-feeds-2026/)
- Secondary reporting attributes to Podnews a count of ">2.5 million episodes" exposing transcripts via the tag in early 2026. This is unverified, with no denominator — [transcriptionsoftware.com stats](https://transcriptionsoftware.com/podcast-transcription-statistics/)
- Podcast Index app directory: **82 of 143** listed apps, hosts and directories support the transcript tag, the most of any Podcasting 2.0 tag — via [search summary of podcastindex.org/apps](https://podcastnamespace.org/tag/transcript)
- Vendors claim <1% of all episodes, counting the full historical catalog — [Listen Notes help](https://help.listennotes.com/article/35-how-to-get-transcripts-of-any-podcast-episodes-using-podcast-api); [Taddy blog](https://taddy.org/blog/podcastindex-vs-taddy-podcast-api)
- The Podcast Namespace calls the tag "one of the most well-supported tags by large podcast hosts, including Buzzsprout, Captivate, Fireside and RSS.com" — [podcastnamespace.org/tag/transcript](https://podcastnamespace.org/tag/transcript)
- Buzzsprout and Omny Studio put SRT, WebVTT, JSON or HTML transcript links in feeds — [DEV: RSS transcripts for RAG](https://dev.to/hermes_820f031ccd971d4dc5/turn-podcast-rss-feeds-into-transcripts-for-rag-without-speech-to-text-2mob)
- How to count tags in a feed — [DEV: count transcript tags](https://dev.to/conorbronsdon/count-transcript-tags-in-a-podcast-rss-feed-1d94)

### Inferences
- PodTLDR's ~5% hit rate is plausible for a back-catalog-heavy mix. For new episodes of actively published shows, expect closer to 15–20%. Checking `<podcast:transcript>` on the latest episodes first will raise the hit rate.
- Apple's and Spotify's auto-transcripts do not appear in RSS, so they do not raise this number.

### Gaps
- I did not confirm from each host's own help docs which hosts **auto-generate** transcripts and publish them in the feed (Buzzsprout's paid add-on, Transistor, Captivate, RSS.com, Spotify for Creators). The search results only showed tag support.
- I found no official Podcast Index or Podnews percentage for 2026.

## Q3. Recommended fallback chain for cloud transcription

### Takeaway
Recommended order: (1) the feed's `<podcast:transcript>`, free; (2) Taddy `getEpisodeTranscript` by RSS URL and episode, using `useOnlyPodcastProvidedTranscript` first and then a paid credit; (3) YouTube captions through a hosted caption API (Supadata), if the show has a YouTube channel; (4) cloud STT with the user's Groq or DashScope key. Use DashScope directly for Chinese podcasts.

### Cited Findings
- **Step 1, feed tag:** covers about 9–18% of active feeds per 2026 samples — [PodRewind](https://podrewind.com/blog/ai-in-podcasting-statistics-2026)
- **Step 2, Taddy:**
  - Free users get creator transcripts; Pro/Business get on-demand generation at ~10 s per hour of audio, 1 credit per episode — [Taddy docs](https://taddy.org/developers/podcast-api/episode-transcripts)
  - Lookup by RSS URL or iTunes ID — [API Evangelist](https://github.com/api-evangelist/taddy)
  - Alternative with no subscription: Spoken.md at $0.08–0.15 per transcript, failed calls free — [Spoken](https://spoken.md/podcast-transcript-api)
- **Step 3, YouTube:** direct scraping from cloud IPs gets blocked — [youtube-transcript-api README](https://github.com/jdepoix/youtube-transcript-api). Supadata charges 1 credit per existing transcript, has a free tier of 100 per month and plans from $5 — [Supadata pricing](https://supadata.ai/pricing)
- **Step 4, STT:** Chinese podcasts have no transcript API, so STT is unavoidable — [BibiGPT](https://docs.bibigpt.co/function-usage/platform-function/podcast-transcript-generator); [xiaoyuzhou-transcript](https://github.com/dake2482/xiaoyuzhou-transcript)

### Inferences
- Cost per episode down the chain: about $0, then $0.025–0.15, then $0.002–0.006, then STT. Since YouTube captions are cheaper than Taddy credits, it can make sense to try YouTube (step 3) before the paid part of step 2, for shows known to publish on YouTube. The YouTube copy may differ from the audio, e.g. no ads or a different edit, so timestamps may not line up with the audio.
- Apple and Spotify private endpoints should stay out of the chain because of ToS and fragility.
- Cache transcripts per (feed URL, GUID) so each one is paid for only once, but check each vendor's storage terms first.

### Gaps
- Real hit rates for Taddy's existing transcripts versus on-demand ones, and their accuracy, could not be measured here.
- Whether Taddy's on-demand STT handles Mandarin is unknown.
