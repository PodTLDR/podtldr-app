# Hosted YouTube transcript APIs that work from cloud servers (as of 2026-12-08)

> **Method note (read first).** This session's network blocked direct page fetches (WebFetch failed DNS for supadata.ai, youtube-transcript.io, transcriptapi.com, scrapecreators.com). All figures below come from web-search result excerpts of vendor pages/docs and third-party comparisons, **seen 2026-12-08**. Where the excerpt came from the vendor's own page/docs it is marked "(vendor)". Third-party comparison sites in this niche are often written by competing vendors (TranscriptAPI, Supadata, ScrapeCreators, TranscriptFetch all publish "best API" lists), so treat them as biased. Every price should be re-checked on the live pricing page before it is written into PodTLDR docs.
>
> "Cost per 1,000" = plan price / included transcripts, computed by me, assuming 1 caption-based transcript = 1 request/credit unless stated.

## Q1. Which services exist, and what are their full pricing plans?

### Takeaway
At least nine credible hosted options exist. The cheapest dedicated, BYOK-friendly transcript APIs at hobby scale are TranscriptAPI.com ($5/mo for 1,000 = $5/1k; top-ups $1.50–$2.50/1k) and Supadata (free 100/mo; $17/mo for 3,000 = $5.67/1k; AI fallback for caption-less videos). At volume, ScrapeCreators (~$1.88/1k prepaid, never expires), SearchAPI.io (~$1.80–$4/1k), Bright Data (~$1.30–$1.50/1k) and the cheapest Apify actors ($0.09–$2/1k) are lower, but with more caveats.

### Cited Findings

#### Summary price table (seen 2026-12-08; computed $/1k)
| Service | Free tier | Plans (price → included) | Overage / PAYG | Effective $/1k transcripts |
|---|---|---|---|---|
| Supadata | 100 credits/mo, 1 req/s | Basic $5/mo (billed annually; one source: $60/yr) → 300; Pro $17 → 3,000; Mega $47 → 30,000; Giga $297 → 300,000; Supa $897 → 1,000,000; Enterprise custom | Auto Recharge (paid plans only); credits don't roll over | Basic $16.67; Pro $5.67; Mega $1.57; Giga $0.99; Supa $0.90 |
| youtube-transcript.io | $0/mo, 25 transcripts/mo, no API on free (per one listing) | Plus $9.99/mo → 1,000 (API, MCP); Pro $24.99/mo → 3,000 (comparison table says 3,000–10,000) ; third parties also list Pro+ $47.99 → 6,000 and Pro Max $79.99 → 10,000 | Token packs that never expire: 100 for $9.99, 250 for $19.99 | Plus $9.99; Pro $8.33; Pro+ $8.00; Pro Max $8.00; tokens $80–$100 |
| TranscriptAPI.com | 100 free credits on signup, no card (vendor) — one third party says 50/mo (conflict) | Starter Monthly $5/mo → 1,000; Starter Annual $54/yr → 1,000/mo | Top-ups $2.50/1k (monthly) or $1.50/1k (annual) | $5.00 (monthly) / $4.50 (annual); top-ups $1.50–$2.50 |
| ScrapeCreators | 100 free credits, no card (vendor page; another page says 1,000 starter credits — conflict) | Prepaid credits, no subscription: $47 → 25,000 credits; another page: $10 → 5k requests; one page lists a "Pro" $29.99/mo → 10,000 (unclear) | Credits never expire; cached responses 0 credits | ~$1.88 ($47 pack); $2.00 ($10 pack); $3.00 (Pro) |
| SearchAPI.io (`youtube_transcripts`) | 100 free requests | Developer $40/mo → 10,000 searches; Production $100 → 35,000; BigData $250 → 100,000; Scale $500 → 250,000; Octo 500K $900 → 500,000 | Max 20% of plan credits per hour; failed requests not billed | $4.00; $2.86; $2.50; $2.00; $1.80 (assuming 1 search per transcript – not confirmed) |
| SerpApi (`youtube_video_transcript`) | 250 searches/mo | Developer $75/mo → 5,000 (1,000/hr); Production $150 → 15,000 (conflicting third-party: $130/$250); Big Data $275 → 30,000 (6,000/hr). One comparison also lists $25 → 1,000 Starter, $725 → 100k, $3,750 → 1M | Only successful searches billed | Starter $25; Developer $15; Production $10; Big Data $9.17 |
| Apify Store actors | Apify Free plan: $5 platform usage/mo | Platform: Starter $29/mo (one snippet $19), Scale $199, Business $999 (prepaid usage = fee); actors priced per result | Per-result pricing by actor | $0.09 – $10 per 1k depending on actor; common $0.65–$2 |
| Dumpling AI | 250 free credits (n8n template page) | Annual-billed: Starter $40/mo → 1.2M credits/yr; Pro $124/mo → 4.2M/yr; Business $249/mo → 9.6M/yr. Monthly billing seen Oct 2026: $49/$149/$299 | Auto-recharge packs; credits never expire | Transcript = 20 credits → Starter ~$8.00; Pro ~$7.09; Business ~$6.23 |
| Bright Data (YouTube Scraper API) | 5,000 records/mo free, no card | PAYG $1.50/1k records; Scale $499/mo → 384,000 records | $1.30/1k beyond Scale allotment; only successful records billed | $1.30–$1.50 (transcript field not confirmed) |
| Oxylabs (Web Scraper API) | $5 welcome credit / limited trial | From $49/mo; "from $0.50 per 1,000 results"; Enterprise from $2,500/mo | — | Unclear; dedicated transcript source disputed |

#### Supadata
- Free 100 credits/mo; Basic $5/mo billed annually for 300 credits; Pro $17 → 3,000; Mega $47 → 30,000; Giga $297 → 300,000; Supa $897 → 1,000,000; Enterprise custom; credits don't carry over; Auto Recharge only on paid plans — [thegtmdirectory / aisotools / stork search excerpts](https://thegtmdirectory.com/tools/supadata), [devhunt](https://devhunt.org/tool/youtube-transcript-api), [stork.ai](https://www.stork.ai/en/supadata)
- One source says Basic is annual-only ($60/yr for 300/mo); sources disagree on whether credits roll over vs "never expire" — [Supadata blog comparison](https://supadata.ai/blog/best-youtube-transcript-api); [stork.ai alternatives](https://www.stork.ai/alternatives/supadata)
- Rate limits: Free 1 req/s; Basic/Pro 10 req/s; Mega 50 req/s; Giga 100 req/s (third-party, sources disagree) — [aisotools](https://aisotools.com/pricing/supadata)
- Credit costs (vendor docs): native transcript = 1 credit; AI-generated transcript = 2 credits per minute; translation 30 credits/min (third party); failed/rate-limited requests 0 credits — [Supadata docs: Transcript](https://docs.supadata.ai/api-reference/endpoint/transcript/transcript), [Supadata blog](https://supadata.ai/blog/best-youtube-transcript-api)
- Batch, crawl and transcript translation require Pro ($17) or higher — [stork.ai](https://www.stork.ai/en/supadata)
- Refunds: monthly plans refundable for last period only if no API requests were made — [Supadata blog comparison](https://supadata.ai/blog/best-youtube-transcript-api)

#### youtube-transcript.io
- Official pricing page: Free $0, 25 transcripts/mo, 3-day history, 1 channel per request; Plus $9.99/mo → 1,000 transcripts incl. bulk, API, Channels API, MCP support; Pro $24.99/mo → 3,000, unlimited history, 20 watchlists; tokens (1 token = 1 transcript, never expire, used after plan allowance): 100 for $9.99, 250 for $19.99 — [youtube-transcript.io pricing](https://www.youtube-transcript.io/pricing)
- Third-party lists Pro+ $47.99 → 6,000 and Pro Max $79.99 → 10,000; free plan has no API — [youtubevideotranscript.io comparison](https://youtubevideotranscript.io/vs/youtube-transcript-io), [api.market](https://api.market/blog/magicapi/youtube-transcript/top-youtube-transcript-apis)

#### TranscriptAPI.com
- 100 free credits, no card (vendor docs); conflicting third-party claim of 50/mo — [TranscriptAPI MCP docs](https://transcriptapi.com/docs/mcp/); [Supadata comparison](https://supadata.ai/blog/best-youtube-transcript-api)
- Starter Monthly / Starter Annual, each 1,000 base credits/month, unused base credits don't roll over (vendor terms) — [TranscriptAPI terms](https://transcriptapi.com/terms/)
- $5/mo for 1,000 credits; $54/yr annual; top-ups $2.50/1k (monthly) or $1.50/1k (annual); top-up credits last ≥30 days or until period end — [mycoldleads](https://mycoldleads.com/sales-tools/transcriptapi/), [TranscriptAPI blog](https://transcriptapi.com/blog/best-youtube-transcript-apis-compared)
- Failed requests and 429s cost 0 credits; 1 credit per successful transcript; video info and latest-uploads endpoints free; search = 1 credit/page — [TranscriptAPI API reference](https://transcriptapi.com/docs/api/), [MCP docs](https://transcriptapi.com/docs/mcp/)
- Rate limit 200 req/min (monthly), possibly 300 (annual; unconfirmed); 2 concurrent requests — [TranscriptAPI developer guide](https://transcriptapi.com/blog/youtube-transcript-api-complete-developer-guide)
- Do not confuse with youtubetranscriptapi.com ($3/mo, $30/yr, 300 req/min) or transcriptapi.io — different services — [youtubetranscriptapi.com pricing](https://youtubetranscriptapi.com/pricing)

#### ScrapeCreators
- Transcript = 1 credit; no matching captions → null fields, no charge; optional AI transcript for caption-less videos = 2 credits per video minute; cached responses 0 credits with `"cached": true` and `cached_at` — [ScrapeCreators transcript page](https://scrapecreators.com/youtube-transcript-api), [free cached results](https://scrapecreators.com/free-cached-results)
- Credits never expire, no subscription required (vendor) — [ScrapeCreators credits-never-expire](https://scrapecreators.com/credits-never-expire)
- Pack prices conflict across vendor pages: $47 → 25,000 credits vs "$10 for 5k requests"; one page lists Pro $29.99/mo → 10,000; free 100 credits vs 1,000 starter credits — [ScrapeCreators blog guide](https://scrapecreators.com/blog/youtube-video-transcripts-guide), [tapline.sh comparison](https://tapline.sh/compare/best-youtube-transcript-apis), [aisotools](https://aisotools.com/pricing/scrape-creators)
- Third-party: $0.00188/call; $188 at 100,000 requests — [treg.to](https://treg.to/use-cases/youtube-transcript-api)

#### SearchAPI.io
- Official YouTube page: 100 free requests; Developer $40/mo → 10,000 searches; Production $100 → 35,000; BigData $250 → 100,000; Scale $500 → 250,000; Octo 500K $900 → 500,000; up to 20% of plan credits per hour; failed requests not billed — [SearchAPI YouTube](https://www.searchapi.io/youtube), [SearchAPI pricing](https://www.searchapi.io/pricing)
- A competitor comparison lists $50/5,000 and $150/15,000 (conflict; official page preferred) — [TranscriptAPI vs SearchAPI](https://transcriptapi.com/blog/transcriptapi-vs-searchapi)

#### SerpApi
- Free 250 searches/mo; Developer $75/mo → 5,000 (1,000/hr); Big Data $275/mo → 30,000 (6,000/hr) (official page snippets); Production $150/mo → 15,000 with US Legal Shield (SerpApi blog) vs $130 or $250 on third-party sites — [SerpApi pricing](https://serpapi.com/pricing), [SerpApi subscription breakdown](https://serpapi.com/blog/breakdown-of-serpapis-subscriptions/), [proxidize](https://proxidize.com/blog/serpapi-pricing/)
- Another comparison lists $25/1,000, $150/15,000, $725/100,000, $3,750/1M — [TranscriptAPI vs SerpApi](https://transcriptapi.com/blog/transcriptapi-vs-serpapi)
- One key covers all SerpApi engines incl. the YouTube Video Transcript API — [SerpApi blog](https://serpapi.com/blog/how-to-scrape-a-youtube-video-transcript/)

#### Apify
- No single official transcript actor; Store actors range ~$0.09 to $10 per 1,000 results; examples: $0.09/1k, $0.65/1k, $0.99/1k, $2/1k, $5/1k, $7/1k; some tiered ($2.50/1k on Free plan, $1.50/1k on Gold+); many charge nothing for videos without captions — [Apify m_ctim actor ($0.65/1K)](https://apify.com/m_ctim/youtube-transcript-scraper), [Apify search results incl. hgservices, logiover, datahamster](https://apify.com/hgservices/youtube-transcript-scraper)
- Platform plans: Free ($5 monthly usage; platform stops when exhausted); Starter $29/mo ($26 annual; one snippet shows $19); Scale $199; Business $999; Enterprise custom; 10% off annual; prepaid usage equals fee — [Apify pricing](https://apify.com/pricing), [Apify subscriptions docs](https://docs.apify.com/account/subscriptions), [automationatlas](https://automationatlas.io/answers/apify-pricing-explained-2026/)
- ScrapeCreators also publishes an Apify actor ("Best Youtube Transcripts Scraper") — [Apify scrape-creators actor](https://apify.com/scrape-creators/best-youtube-transcripts-scraper/api)

#### Dumpling AI
- Official pricing (annual billing): Starter $40/mo, 1,200,000 credits/yr, 30 req/min; Pro $124/mo, 4,200,000/yr, 60 req/min; Business $249/mo, 9,600,000/yr, 120 req/min; credits never expire — [DumplingAI pricing](https://www.dumplingai.com/pricing)
- Get YouTube Transcript = 20 credits/request; Get YouTube Video = 10 credits; on 2025-11-19 credits were redenominated (1 new credit = 1/10 legacy credit) — [DumplingAI credit costs](https://docs.dumplingai.com/api-reference/credit-costs)
- Monthly billing recorded 11 Oct 2026 at $49/$149/$299 — [DEV Community post](https://dev.to/kuponau/how-to-give-an-ai-agent-live-web-search-and-scraping-with-dumpling-ai-mcp-n8n-credits-explained-3292); 250 free credits to start — [n8n template](https://n8n.io/workflows/3531-convert-youtube-videos-into-seo-blog-posts-with-gpt-4o-dumpling-ai-and-flux/)

#### Bright Data
- YouTube Scraper API: 5,000 records/mo free (no card); PAYG $1.50/1k records; Scale $499/mo → 384,000 records, then $1.30/1k; only successful records billed — [Bright Data YouTube Scraper API](https://brightdata.com/products/web-scraper/youtube), [chatterapi Bright Data pricing](https://chatterapi.com/blog/bright-data-pricing)
- Blog claims "from $1 per 1,000 records" (conflict) — [Bright Data blog](https://brightdata.com/blog/web-data/best-youtube-scrapers)
- Two comparisons say Bright Data and Oxylabs lack dedicated transcript endpoints — [scrapebadger](https://scrapebadger.com/blog/best-youtube-scraper-apis-in-2026-compared-and-ranked)

#### Oxylabs
- One comparison says Oxylabs downloads YouTube transcripts by video ID with a language option; others say no dedicated transcript endpoint (conflict). Web Scraper API from $49/mo, "from $0.50 per 1,000 results"; Enterprise from $2,500/mo (Tornado comparison 8 Nov 2026) — [byteful](https://byteful.com/blog/best-youtube-scrapers), [scrapingbee](https://www.scrapingbee.com/blog/best-youtube-scraper/), [tornadoapi vs oxylabs](https://tornadoapi.io/vs/oxylabs)

#### RapidAPI
- No clearly identifiable dedicated YouTube-transcript listing found with tiers; a general "youtube-v2" API shows Basic free 1,000 req/mo and Pro $9.99/mo; transcript coverage not confirmed — [RapidAPI youtube-v2 pricing](https://rapidapi.com/omarmhaimdat/api/youtube-v2/pricing)

#### Others found (not priced in detail)
- DataForSEO has a YouTube Video Subtitles endpoint (task-based) — [DataForSEO YouTube subtitles overview](https://docs.dataforseo.com/v3/serp/youtube/video_subtitles/overview)
- TranscriptFetch, SocialKit, Captapi, ytapi.dev, youtubetranscript.dev, Tornado API, SocialCrawl, transcriptapi.io also sell YouTube transcript APIs (mostly via their own SEO comparison pages) — [datacircle "110+ providers"](https://datacircle.dev/best-youtube-transcript-api), [TranscriptFetch benchmark repo](https://github.com/TranscriptFetch/transcript-api-benchmark), [socialkit](https://www.socialkit.dev/blog/best-youtube-transcript-apis-2025), [ytapi.dev](https://ytapi.dev/)

### Inferences
- For PodTLDR's BYOK hobby user (a few dozen to a few hundred videos/month): Supadata free (100/mo) or TranscriptAPI ($5 for 1,000, 100 free credits) are the lowest-friction choices. Supadata's free tier gives ongoing free usage; TranscriptAPI's 100 is a one-time signup grant (per vendor docs).
- SearchAPI/SerpApi are general SERP APIs; their cheapest paid plans ($40 / $75) are poor value if transcripts are the only use. SerpApi is the most expensive per transcript ($9–$25/1k).
- Dumpling AI's 20-credit transcript cost makes it ~$6–$8/1k — mid-priced, only sensible if the user already pays for Dumpling.
- Apify actors are cheapest but are third-party code of uneven quality and longevity; a specific actor can disappear or break.

### Gaps
- Live vendor pricing pages could not be loaded directly (network restriction); all numbers are search-excerpt based and several conflict (Supadata Basic billing, ScrapeCreators pack sizes, SerpApi Production price, TranscriptAPI free credits).
- Whether SearchAPI/SerpApi bill a transcript call as exactly 1 search is not stated in sources found.
- Bright Data: no confirmation that its YouTube Scraper record includes a timestamped transcript field.

## Q2. Per-service technical details: auth, endpoint, timestamps, language, AI fallback, rate limits, other platforms

### Takeaway
Supadata, TranscriptAPI, SearchAPI and SerpApi all return timestamped segments and support language selection with simple API-key auth. Only Supadata and ScrapeCreators clearly document an AI speech-to-text fallback for caption-less videos (both 2 credits/min). Supadata is also the only one confirmed to cover TikTok/Instagram/X/Facebook and arbitrary video file URLs in the same endpoint (relevant to podcasts).

### Cited Findings
- **Supadata**: `GET https://api.supadata.ai/v1/transcript?url=...` with `x-api-key` header; `mode=native|generate|auto` (auto default: native then AI fallback; file URLs always `generate`); returns transcript directly (200) or a job ID (202) to poll at `/transcript/{jobId}`; Python SDK `supadata.transcript(url=..., mode=...)`, polling needs supadata>=1.7.0; covers YouTube, TikTok, Instagram Reels, X, Facebook and uploaded video files; old `/youtube/transcript` superseded — [Supadata docs: Transcript](https://docs.supadata.ai/api-reference/endpoint/transcript/transcript), [Supadata docs: get transcript](https://docs.supadata.ai/get-transcript), [Supadata Python docs](https://docs.supadata.ai/integrations/python)
- **TranscriptAPI.com**: `GET /api/v2/youtube/transcript?video_url=<URL or 11-char ID>` with `Authorization: Bearer`; `format=json|text`; `include_timestamp` (timestamps on by default); `send_metadata=true` adds video metadata; `language=de,en` priority list; free `/youtube/info` endpoint for metadata + available languages; 1 credit only on HTTP 200; OpenAPI spec published — [TranscriptAPI API reference](https://transcriptapi.com/docs/api/), [cURL guide](https://transcriptapi.com/docs/getting-started/curl/), [openapi.json](https://transcriptapi.com/openapi.json)
- TranscriptAPI returns 408 on ~15% of first requests (to be retried), 99.7% success after documented retries (per a competitor, ytapi.dev) — [ytapi.dev](https://ytapi.dev/)
- **youtube-transcript.io**: `POST /api/transcripts` with JSON array of up to 50 video IDs, `Authorization: Basic <token>`; rate limit 5 requests / 10 seconds, 429 with `Retry-After`; channel endpoints only on Plus/Pro — [youtube-transcript.io API docs](https://www.youtube-transcript.io/api), [TranscriptAPI vs YouTube-Transcript.io](https://transcriptapi.com/blog/transcriptapi-vs-youtube-transcript-io)
- **ScrapeCreators**: `GET https://api.scrapecreators.com/v1/youtube/video/transcript` with `x-api-key`; videos and Shorts; self-described "unofficial"; JSON output; language param not confirmed in sources — [ScrapeCreators transcript API](https://scrapecreators.com/youtube-transcript-api); AI transcript fallback 2 credits/video-minute — [ScrapeCreators blog](https://scrapecreators.com/blog/youtube-video-transcripts-guide)
- **SearchAPI.io**: `GET /api/v1/search?engine=youtube_transcripts&video_id=...&lang=..`; api_key in query or Authorization header; segments with `text`, `start`, `duration`; `available_languages` list; optional `transcript_type=auto|manual` (third-party only); also has TikTok and Facebook transcript engines — [SearchAPI YouTube Transcripts docs](https://www.searchapi.io/docs/youtube-transcripts), [SearchAPI TikTok transcripts](https://www.searchapi.io/docs/tiktok-transcripts-api), [SearchAPI Facebook transcripts](https://www.searchapi.io/docs/facebook-transcripts-api)
- **SerpApi**: `engine=youtube_video_transcript`, `v=<id>`, optional `language_code` (falls back to first available), `type=asr`, `title`; transcript array with `start_ms`/`end_ms`, plus chapters and language details; separate "YouTube Video Transcript Languages" endpoint — [SerpApi YouTube Video Transcript API](https://serpapi.com/youtube-video-transcript), [SerpApi transcript languages](https://serpapi.com/youtube-video-transcript-languages)
- **Dumpling AI**: Get YouTube Transcript endpoint (20 credits); 30–120 req/min by plan — [DumplingAI credit costs](https://docs.dumplingai.com/api-reference/credit-costs), [DumplingAI pricing](https://www.dumplingai.com/pricing)
- **Bright Data**: billed per delivered record; records ≠ requests — [Bright Data YouTube Scraper](https://brightdata.com/products/web-scraper/youtube)

### Inferences
- AI fallback cost for a 60-minute podcast-style video at 2 credits/min = 120 credits: on Supadata Pro ($5.67/1k credits) ≈ $0.68 per video; on ScrapeCreators $47 pack ($1.88/1k) ≈ $0.23 per video. This matters for PodTLDR because long-form interviews sometimes lack captions.
- Supadata's `auto` mode + file-URL support could cover both YouTube and podcast-episode audio in one BYOK key; worth verifying whether it accepts plain MP3 enclosure URLs (docs say "video files").
- TranscriptAPI's segment schema maps cleanly to PodTLDR's (start seconds + text); SerpApi uses milliseconds (convert).

### Gaps
- Whether youtube-transcript.io, TranscriptAPI, SearchAPI, SerpApi offer any AI STT fallback — no source found (likely captions-only).
- Metadata (title/channel/publish date) included in-band: confirmed for TranscriptAPI (`send_metadata`) and youtube-transcript.io (titles reported in results); not confirmed for others' transcript endpoints (Supadata has separate metadata endpoints per DeepWiki, not verified).
- ScrapeCreators language selection parameter not confirmed.

## Q3. Reliability reports 2025–2026

### Takeaway
No neutral head-to-head benchmark exists; vendor-run benchmarks show 70%–99.7% success depending on retries and caching. YouTube's 2026 PO-token gating on caption URLs (empty 200 bodies) is a new failure class that hosted services must also handle.

### Cited Findings
- TranscriptFetch (competitor) benchmark, Sept 2026: Supadata returned 108/120 transcripts on 28 Sep 2026; TranscriptAPI served 326/463 (70%) transcripts from its cache; no retries counted — [TranscriptFetch benchmark repo](https://github.com/TranscriptFetch/transcript-api-benchmark), [TranscriptFetch Supadata alternative](https://transcriptfetch.com/alternatives/supadata)
- One reviewer measured Supadata at 94% success (June 2026) — [ryandoser.com](https://ryandoser.com/youtube-transcript-api/)
- Open benchmark (tubeagentkit): youtube-transcript-api library 0/5 in one network run, 44/44 in another — i.e., network/IP determines outcome — [tubeagentkit benchmark](https://github.com/tubeagentkit/youtube-transcript-benchmark)
- A user on a cloud deployment reports managed APIs "e.g., Supadata — works reliably" vs proxies failing — [youtube-transcript-api issue #593](https://github.com/jdepoix/youtube-transcript-api/issues/593)

### Inferences
- Because cache-hit rates and retry policy dominate measured reliability, PodTLDR should implement retry-with-backoff on 408/429/5xx and possibly a second-provider fallback.

### Gaps
- No independent uptime/status data for any vendor found; no youtube-transcript.io success rate found.

## Q4. Self-host alternative: youtube-transcript-api + proxies, yt-dlp with cookies/PO tokens, YouTube anti-bot state

### Takeaway
Self-hosting from cloud IPs requires rotating residential proxies (Webshare ~$3.50/GB at 1 GB, down to ~$1.40/GB at volume) and is now also threatened by PO-token-gated caption URLs that proxies/cookies don't fix. yt-dlp on datacenter IPs needs cookies plus PO tokens plus a JS runtime, and maintainers say datacenter IPs remain a problem. For a BYOK hobby app, a hosted API is simpler and comparably priced.

### Cited Findings
- youtube-transcript-api README: YouTube blocks most cloud-provider IPs (AWS, GCP, Azure) → `RequestBlocked`/`IpBlocked`; buy Webshare "Residential" package, NOT "Proxy Server" or "Static Residential"; use `YouTubeTranscriptApi(proxy_config=WebshareProxyConfig(proxy_username=..., proxy_password=...))`; generic proxy config also supported (README Webshare links are referral links) — [youtube-transcript-api PyPI](https://pypi.org/project/youtube-transcript-api/)
- Retry defaults for WebshareProxyConfig reported differently (10 by default vs `retries_when_blocked=3` example) — [DEV guide](https://dev.to/heyitsgautham/youtube-transcript-api-requestblocked-and-ipblocked-on-cloud-servers-and-what-actually-fixes-it-41da), [Medium guide](https://medium.com/@lhc1990/fixing-youtube-transcript-api-requestblocked-error-a-developers-guide-83c77c061e7b)
- Webshare free plan only offers datacenter proxies, which were also blocked; residential needs paid tier — [youtube-transcript-api issue #593](https://github.com/jdepoix/youtube-transcript-api/issues/593)
- Webshare rotating residential (July 2026 comparison): $3.50 for 1 GB, $27.50 for 10 GB, $65 for 25 GB, $225 for 100 GB per month; volume floor ~$1.40/GB; currently 50% off promo; refund only if ≤0.1 GB used within 48h; older listings show $7/GB (outdated) — [proxidize Webshare pricing](https://proxidize.com/blog/webshare-pricing/), [hostadvice review](https://hostadvice.com/proxy-servers/webshare-review/), [fitgap (older)](https://us.fitgap.com/products/019577/webshare-proxy-servers)
- **New 2026 failure**: issue #592 (v1.2.4) — caption URLs with `&exp=xpe` return empty HTTP 200 body even with logged-in cookies; no documented way to supply a PoToken — [youtube-transcript-api issue #592](https://github.com/jdepoix/youtube-transcript-api/issues/592); a Dec 2026 write-up says residential proxies/cookies don't clear the PO-token gate — [lavx news](https://news.lavx.hu/article/subtext-details-five-youtube-transcript-failures-that-surface-after-requestblocked); DEV article attributes empty bodies to missing BotGuard Proof-of-Origin token bound to the video ID — [DEV Community](https://dev.to/jamhimself/why-your-youtube-transcript-scraper-started-returning-empty-strings-and-how-to-fix-it-in-2026-20ed)
- yt-dlp: bgutil PO-token provider README says a PO token does not bypass IP-based login restrictions; on datacenter IPs you additionally need cookies — [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider); current yt-dlp needs an external JS runtime for challenges; recommended order: update, JS runtime, IPv4, cookies, PO token, change IP — [Tunelio guide](https://tunelio.dev/blog/yt-dlp-sign-in-to-confirm-not-a-bot/), [Big Iron triage](https://www.bigiron.cc/guides/yt-dlp-breakage-triage-nsig-403-and-sign-in-to-confirm); maintainer reportedly attributes persistent blocks to speed or datacenter IPs (secondhand) — [dalvo.io](https://dalvo.io/blog/yt-dlp-sign-in-to-confirm-not-a-bot)

### Inferences
- Per-transcript proxy bandwidth was not found in any source. If a fetch (watch page + innertube + timedtext) is ~0.5–1.5 MB — my unsourced estimate — Webshare at $3.50/GB costs roughly $1.75–$5 per 1,000 transcripts, similar to hosted APIs, but with more breakage (PO tokens) and a residential-proxy minimum spend. Verify by measuring.
- Using cookies from a user's Google account in cloud jobs risks that account being flagged; not appropriate for a BYOK OSS default.

### Gaps
- Status of a fix for issue #592 in youtube-transcript-api not verified; yt-dlp wiki not read directly.

## Q5. Official route: YouTube Data API v3 captions.download

### Takeaway
Not usable for arbitrary public videos: `captions.download` requires OAuth from the owner (or someone with edit rights), so it can't power PodTLDR's general summarization.

### Cited Findings
- Official error reference: `forbidden` (403) "permissions associated with the request are not sufficient to download the caption track" — [YouTube Data API errors](https://developers.google.com/youtube/v3/docs/errors)
- Secondary sources: requires OAuth 2.0 token from the channel/owner or editor; API key alone → 401; your own OAuth token → 403 on others' videos; service accounts often fail; quota cost conflicting (50 vs 200 units) — [youtube2text](https://youtube2text.org/blog/youtube-data-api-transcripts), [transcriptfetch](https://transcriptfetch.com/blog/get-youtube-transcripts-programmatically), [tutorialpedia](https://www.tutorialpedia.org/blog/downloading-captions-always-returns-a-403/)

### Inferences
- `captions.list` (track metadata) may still be useful to detect available languages, but download is owner-only.

### Gaps
- Google's captions resource page itself was not read directly (network); the ownership rule is from secondary sources plus the official error text.

## Q6. ToS / legal risk of scraping-based transcript APIs

### Takeaway
All third-party transcript APIs rely on unofficial endpoints, which YouTube's ToS prohibits (automated access other than through the YouTube API). Legal risk to PodTLDR's users is mainly contractual/ToS (account or IP blocks, vendor shutdown), not clearly criminal; risk rises with redistribution of transcripts.

### Cited Findings
- YouTube ToS section 5.B prohibits accessing the Service "using any automated means… other than through the YouTube API"; timedtext scraping violates ToS on a strict reading — [DEV Community: 50k subtitles legal gray zones](https://dev.to/qcrao/how-i-scraped-50k-youtube-subtitles-in-2-weeks-for-7-and-the-legal-gray-zones-4b16), [scrapeops](https://scrapeops.io/websites/youtube/how-to-scrape-youtube)
- Vendors describe their own endpoints as unofficial (ScrapeCreators) — [ScrapeCreators transcript API](https://scrapecreators.com/youtube-transcript-api); youtube-transcript-api uses an undocumented endpoint — [youtube2text](https://youtube2text.org/blog/youtube-data-api-transcripts)
- Public, logged-out scraping commonly viewed as lower risk; risk higher behind login walls, with personal data or circumventing access controls; republishing transcripts without permission could create issues — [scrapeops](https://scrapeops.io/websites/youtube), [AIMultiple](https://blog.aimultiple.com/scraping-youtube/), [Oxylabs help center](https://developers.oxylabs.io/help-center/most-popular-questions/is-it-legal-to-scrape-video-data-from-youtube-using-oxylabs-products)
- YouTube API Services Terms govern official API use — [YouTube API Services ToS](https://developers.google.com/youtube/terms?hl=hi)

### Inferences
- Circumventing PO-token/BotGuard checks (as hosted vendors may now do) arguably edges toward "circumventing technical access controls," which sources flag as higher risk; BYOK shifts the vendor contract to the user, and PodTLDR's per-user, private summaries (no transcript republication) is the lower-risk use pattern.
- Vendor continuity risk: any of these services can break or disappear when YouTube changes; design PodTLDR with a pluggable provider interface.

### Gaps
- No court ruling specific to YouTube transcripts found. hiQ v. LinkedIn and Meta v. Bright Data were not surfaced by search; I did not verify them, so they are not cited here.

## Q7. MCP servers and official Python SDKs

### Takeaway
TranscriptAPI (hosted MCP at transcriptapi.com/mcp), Supadata (official hosted remote MCP + official Python SDK), youtube-transcript.io (MCP support on Plus) and SerpApi (official MCP server with a youtube_video_transcript engine) all have MCP options; Dumpling AI also advertises MCP. Supadata has the clearest official Python SDK.

### Cited Findings
- TranscriptAPI hosted MCP server at `https://transcriptapi.com/mcp`, works with Claude, ChatGPT, Cursor; same credits as REST — [TranscriptAPI MCP setup](https://transcriptapi.com/blog/youtube-mcp-server-setup-connect-claude), [TranscriptAPI MCP docs](https://transcriptapi.com/docs/mcp/)
- Supadata official MCP server, hosted remote (nothing to install) — [ai-powered.com Supadata MCP](https://ai-powered.com/mcp/supadata); official Python SDK (`supadata` package) — [Supadata Python docs](https://docs.supadata.ai/integrations/python)
- youtube-transcript.io Plus plan lists "MCP support" — [youtube-transcript.io pricing](https://www.youtube-transcript.io/pricing)
- SerpApi MCP server includes a `youtube_video_transcript` engine definition — [glama SerpApi MCP](https://glama.ai/mcp/servers/@serpapi/mcp-server/blob/bf9191d4a6c4b2f6061995c4965f4a8ca1d9339b/engines/youtube_video_transcript.json)
- Dumpling AI advertises MCP for agents — [DEV Community Dumpling MCP](https://dev.to/kuponau/how-to-give-an-ai-agent-live-web-search-and-scraping-with-dumpling-ai-mcp-n8n-credits-explained-3292)
- Bright Data has an MCP server (directory listing) — [onegtmlab Bright Data](https://www.onegtmlab.dev/tool-directory/research-and-scraping/brightdata)

### Inferences
- For Claude cloud sessions / routines, a hosted MCP (TranscriptAPI or Supadata) could let PodTLDR's skill fetch transcripts with zero code, but the user's key would have to be configured in the MCP connector rather than PodTLDR's own settings.
- Python SDKs for TranscriptAPI, SearchAPI, ScrapeCreators were not confirmed; their REST APIs are simple enough that `requests`/`httpx` suffices.

### Gaps
- Whether Supadata's MCP is listed in Anthropic's connector directory, and how BYOK auth works for each MCP, not verified.
