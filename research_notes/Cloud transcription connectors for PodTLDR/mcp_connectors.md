# Transcription-capable MCP connectors usable by Claude from cloud environments (as of 2026-12-08)

Research date: 2026-12-08. Method note: the research session's own network allowlist blocked direct fetches of most vendor sites (supadata.ai, assemblyai.com, the MCP endpoints themselves), so vendor pricing below comes mostly from search-engine summaries of vendor pages and third-party price trackers. Prices are marked "seen 2026-12-08 via search" and should be checked on the vendor page before relying on them. The official MCP Registry API (registry.modelcontextprotocol.io) and Anthropic's connector docs (claude.com/docs) were read directly.

## Which transcription connectors are in Anthropic's claude.ai Connectors Directory and the official MCP Registry?

### Takeaway
The claude.ai directory (searched with the SearchMcpRegistry tool) has almost no general-purpose "give me the transcript of this YouTube video / podcast audio URL" connector: hits are meeting-note tools (Read AI, tl;dv, Wispr Flow, Webex), the transcription service Scriptivox, the voice platform Speko, and scraping platforms (Apify, Firecrawl). Supadata says on GitHub that it is in the Claude directory, but our directory search did not return it. The official MCP Registry, by contrast, lists dozens of remote (streamable-HTTP) YouTube-transcript and audio-transcription servers, including vendor-official AssemblyAI, Supadata, Apify, ElevenLabs and Listen Notes servers, plus many small single-purpose services.

### Cited Findings

**Claude.ai Connectors Directory (SearchMcpRegistry tool, queried 2026-12-08 with: transcript, transcription, youtube, podcast, speech to text, audio, whisper, youtube transcript, video transcript, supadata, assemblyai, deepgram, elevenlabs, apify, web scraping, bright data, firecrawl, podcast transcript, listen notes, audio transcription). Each hit, with its directoryUuid, since the tool returns no public URLs.** The tool itself warns that "This search covers only a part of the connector directory."
- **Scriptivox**: "Transcribe meetings, interviews, podcasts and videos into accurate text with speaker labels, then turn them into minutes, show notes or subtitles." 41 tools (e.g. export_transcript, find_in_transcripts). OAuth, not authless. dirUuid d4d133ce-2238-4314-99a0-b175403970c4. This is the closest directory match to PodTLDR's need (URL → transcript). — SearchMcpRegistry result
- **Speko**: "Make phone calls, transcribe audio, and narrate text." 120+ tools, mainly a voice-agent platform. dirUuid e70653f5-76ec-4712-b8d7-8454ebf955c1. — SearchMcpRegistry result
- **Apify**: "Extract data from any website with thousands of tools". Tools include call-actor and fetch-actor-details, so YouTube- and podcast-transcript Actors can be run through it. dirUuid 6ff8e4c0-eeb2-42ef-a08c-c72f838a9fde. — SearchMcpRegistry result
- **Firecrawl**: "Search and extract web data" (scrape/search). It has no dedicated transcript tool. dirUuid 8bedbd43-e074-4a82-8bc3-53ef89afc032. — SearchMcpRegistry result
- **ElevenLabs**: in the directory, but the listing is described as "Manage your ElevenAgents voice agents". The directory connector's sample tools are agents_*, with no transcription tool visible. dirUuid 4a542638-16d2-4bd1-9937-efa473d3f2f0. — SearchMcpRegistry result
- **VideoDB**: "Watch, search and edit videos with Claude. Find moments by what's said or shown" (it indexes spoken words in videos you upload). dirUuid 8eac3103-f5e2-40ad-8cb7-7b73eee364a7. — SearchMcpRegistry result
- **Descript** ("Import, edit, or create video with prompts"; import_media, prompt_project_agent) and **Riverside** ("Prep, edit, clip, and publish your videos and podcasts"): both are editing tools that transcribe internally, not transcript APIs. — SearchMcpRegistry result
- **Meeting-only** (transcripts of the user's own meetings, not arbitrary media): Read AI (f232e067-…), tl;dv (fe54565b-…), Wispr Flow (958b6948-…), Webex for Claude (vidcast-get-video-transcript for Webex Vidcast only). — SearchMcpRegistry result
- **vidIQ** (YouTube research/analytics) appeared for "youtube", but its sample tools show no transcript tool. — SearchMcpRegistry result
- **Not returned by the directory search**: Supadata, AssemblyAI, Deepgram, Bright Data, Listen Notes, Gladia, Speechmatics, or any dedicated YouTube-transcript connector. — SearchMcpRegistry results
- Supadata's README says: "Users add Supadata through the Claude directory and sign in. This works on claude.ai, Claude Desktop, and the mobile apps", and on Team/Enterprise plans an Owner must first enable it. This conflicts with our directory search, which did not return Supadata. The search tool covers only part of the directory, so Supadata may well be listed. — [supadata-ai/mcp README](https://raw.githubusercontent.com/supadata-ai/mcp/HEAD/README.md)

**Official MCP Registry (queried 2026-12-08 via `https://registry.modelcontextprotocol.io/v0/servers?search=<term>`, terms: transcript, transcri, youtube, podcast, speech, whisper, plus vendor names). Remote endpoints listed exactly as registered.**

Vendor-official or well-known vendors:
- `io.github.supadata-ai/mcp`: "Video transcripts, metadata and structured data from YouTube, TikTok, Instagram, X; web scraping." Remote: `https://api.supadata.ai/mcp` (streamable-http). — [Registry search=supadata](https://registry.modelcontextprotocol.io/v0/servers?search=supadata)
- `com.assemblyai/mcp`: "Transcribe, summarize and analyze audio with AssemblyAI speech-to-text and Speech Understanding." Remote: `https://mcp.assemblyai.com/mcp`. — [Registry search=assemblyai](https://registry.modelcontextprotocol.io/v0/servers?search=assemblyai)
- `com.apify/apify-mcp-server`: Remote `https://mcp.apify.com/`. Many third-party transcript Actors are registered as their own entries pointing at `mcp.apify.com?tools=<actor>`: `quarra/youtube-transcript-scraper`, `catalyst-labs/podcast-transcript-api` ("Podcast transcripts from RSS, Apple Podcasts or audio URLs: publisher transcript or Whisper STT"), `data_daemon/podcast-transcript-api` ("from Apple, Spotify, RSS or audio links… $0.0025/audio min"), `fguiraud/podcast-transcript-scraper`, `ctriolab/media-transcriber` (Whisper, per audio minute), `helenisapi/audio-video-transcription-speech-to-text`, `rentley/transcribe`. — [Registry search=apify](https://registry.modelcontextprotocol.io/v0/servers?search=apify); [Registry search=podcast](https://registry.modelcontextprotocol.io/v0/servers?search=podcast); [Registry search=transcri](https://registry.modelcontextprotocol.io/v0/servers?search=transcri)
- `io.elevenlabs/mcp`: "Manage ElevenLabs voice agents and generate speech, music, sound effects, images, and video." Remote `https://api.us.elevenlabs.io/v1/mcp`. The description does not mention transcription. The local `io.github.mindstone/mcp-server-elevenlabs` (npm) does list "audio transcription". — [Registry search=elevenlabs](https://registry.modelcontextprotocol.io/v0/servers?search=elevenlabs)
- `com.listennotes/mcp`: "Official podcast search, interview research, PR leads, and media monitoring from Listen Notes." Remote `https://mcp.listennotes.com/mcp/`. A third-party wrapper, `io.usefulapi/listen-notes` (`https://listen-notes.usefulapi.io/mcp`), says it can "read shows and transcripts". — [Registry search=listennotes](https://registry.modelcontextprotocol.io/v0/servers?search=listennotes); [Registry search=listen-notes](https://registry.modelcontextprotocol.io/v0/servers?search=listen-notes)
- Deepgram: the only registry entry is a third-party, local npm server (`io.github.mrfentmen/deepgram-mcp`) for projects, balances and keys. It has no transcription tool. — [Registry search=deepgram](https://registry.modelcontextprotocol.io/v0/servers?search=deepgram)
- Speechmatics: there is no vendor-official entry. A third-party remote wrapper, `io.usefulapi/speechmatics` (`https://speechmatics.usefulapi.io/mcp`), "Transcribe audio and video with Speechmatics speech-to-text". The same publisher has `io.usefulapi/assemblyai` and `io.usefulapi/groq` (chat and batch only, no Whisper STT mentioned). — [Registry search=speechmatics](https://registry.modelcontextprotocol.io/v0/servers?search=speechmatics)
- The registry had no entries for Gladia, Rev, Taddy or "openai-whisper". — Registry searches for those names returned nothing (2026-12-08)

Dedicated remote YouTube-transcript servers (selection, all streamable-http unless noted):
- `com.transcriptapi/youtube-transcript-and-youtube-search`, `https://transcriptapi.com/mcp` ("Try for free")
- `ai.youtube-transcript/youtube-transcript`, `https://youtube-transcript.ai/mcp` ("No API key, no signup")
- `com.scripthaul/transcripts`, `https://scripthaul.com/mcp` ("Free… No API key")
- `app.datatoll/youtube-transcripts`, `https://datatoll.app/mcp/free` ("Free 100 calls/day")
- `com.faceabot/youtube`, `https://youtube.faceabot.com/mcp` ("Free, no key")
- `co.bulktranscripts/youtube`, `https://bulktranscripts.co/mcp` ("No signup")
- `com.transcript-yt/transcriptyt`, `https://transcript-yt.com/mcp` ("150+ languages, AI transcription fallback")
- `com.transcriptmax/transcriptmax`, `https://api.transcriptmax.com/mcp` ("Transcribe YouTube via Whisper")
- `com.subtextapi/youtube-transcript`, `https://subtextapi.com/mcp` ("via OAuth or API key")
- `com.videodataapi/youtube-transcript-subtitles-comments-mcp`, `https://api.videodataapi.com/mcp` ("$1.00/1K"); the x402 variant charges "$0.001" in USDC
- `com.hasdata/youtube`, `https://mcp.hasdata.com/api/mcp?apis=youtube`
- `ai.wondel/youtube`, `https://mcp.wondel.ai/youtube/mcp` ("pull full transcripts")
- `com.kliptools/youtube-subtitles`, `https://kliptools.com/mcp` ("Pay per download with credits")
- `app.ytbulktranscript/transcripts`, `https://ytbulktranscript.app/mcp/{api_key}` (key in URL)
- `ai.smithery/kirbah-mcp-youtube`, `https://server.smithery.ai/@kirbah/mcp-youtube/mcp` (Smithery-hosted)
- also getyoutubetext.com, getyoutubetranscript.com, transcriptfetch.com, transcripthook.com, transcriptout.com, youtubetranscriptapi.com, youtubetranscriptdownload.com, youtubevideototranscript.com, easytranscriber.com, transcriptmagic.com (streamable-http and SSE), manyscripts.com (SSE), bibigpt.co ("summarize and transcribe YouTube, Bilibili, TikTok and podcast videos")
— [Registry search=transcript](https://registry.modelcontextprotocol.io/v0/servers?search=transcript); [Registry search=youtube](https://registry.modelcontextprotocol.io/v0/servers?search=youtube)

Remote audio/podcast STT servers (URL → speech-to-text):
- `com.podcaststotext/mcp`, `https://podcaststotext.com/api/mcp` ("Transcribe podcasts, YouTube and audio")
- `com.fieldtranscript/transcriber`, `https://mcp.fieldtranscript.com/mcp` ("public video/audio URLs")
- `cool.payload.api/video-transcript`, `https://api.payload.cool/mcp/` ("ASR built in, no captions needed")
- `co.youraitools/transcribe`, `https://api.youraitools.co/transcribe/mcp` ("Pay-per-minute… x402 or credits")
- `com.transcript1/mcp`, `https://api.transcript1.com/mcp` ("file uploads or YouTube links")
- `com.convertaudiototext/transcribe`, `com.heartotext/transcribe`, `com.getvoibe/transcription`, `ai.oruk/speech` ("trial keys built in"), `ai.giggy/speech`, `com.pyai/speech` ("browser OAuth")
- Scriptivox's registry entry is local npm (`@scriptivox/mcp-server`), even though its claude.ai directory listing is a hosted connector.
— [Registry search=transcri](https://registry.modelcontextprotocol.io/v0/servers?search=transcri); [Registry search=speech](https://registry.modelcontextprotocol.io/v0/servers?search=speech); [Registry search=podcast](https://registry.modelcontextprotocol.io/v0/servers?search=podcast)

Local-only (stdio/npm/pypi/mcpb), so not usable as a claude.ai connector: `whisper-mcp` (whisper.cpp), `whisper-transcribe-mcp` (faster-whisper or the OpenAI API), `macwhisper-mcp-server`, `local-whisper-mcp`, `fetchtranscript-mcp` (pypi), `podcastindex-mcp`, `@gera-services/mcp-gerapodcast`, mambabuilt's `mcp-media-url-transcriber` ("on your own speech to text API key"). — [Registry search=whisper](https://registry.modelcontextprotocol.io/v0/servers?search=whisper); [Registry search=transcri](https://registry.modelcontextprotocol.io/v0/servers?search=transcri)

### Inferences
- For a directory-listed option, the realistic candidates are Supadata (YouTube, from its README), Apify (any transcript Actor) and Scriptivox (URL transcription). Everything else in the directory is meeting-scoped or editing-scoped.
- The registry lists a long tail of small single-founder YouTube-transcript services with unknown longevity. Registry listing does not mean Anthropic or the MCP maintainers have reviewed them.
- For podcasts specifically (RSS/audio URL → STT), the remote options are AssemblyAI's official MCP, Apify podcast-transcript Actors through mcp.apify.com, and small services (podcaststotext, fieldtranscript, payload.cool).

### Gaps
- SearchMcpRegistry gives no public directory URLs and covers only part of the directory. I could not confirm Supadata's directory status or check for other transcript connectors. The claude.ai directory web pages were not reachable.
- I did not verify tool lists or pricing for most long-tail registry servers.

## How is each candidate hosted and authenticated, and what are its pricing plans?

### Takeaway
The vendor-backed remote servers (Supadata, AssemblyAI, Apify) are streamable-HTTP and support OAuth, a bearer API key, or both. Supadata is the cheapest for YouTube captions (1 credit per transcript, 100 free credits/month). AssemblyAI (about $0.15–0.21 per audio hour) and Apify podcast Actors (about $0.0025 per audio minute, or about $0.15/hr) are the cheapest for podcast-audio STT. All prices below were seen 2026-12-08 via search summaries of vendor and tracker pages.

### Cited Findings

**Supadata (YouTube/TikTok/Instagram/X transcripts plus web scraping)**
- Hosting: remote `https://api.supadata.ai/mcp`, streamable HTTP, served from a Cloudflare Worker. — [supadata-ai/mcp README](https://raw.githubusercontent.com/supadata-ai/mcp/HEAD/README.md)
- Auth: OAuth 2.1 (Claude, ChatGPT and Cursor use it) or an `x-api-key` header. OAuth connections expire after 30 days unused. — [README](https://raw.githubusercontent.com/supadata-ai/mcp/HEAD/README.md)
- Tools: `supadata_transcript`, `supadata_check_transcript_status`, `supadata_metadata`, `supadata_extract`, `supadata_check_extract_status`, `supadata_scrape`, `supadata_map`, `supadata_crawl`, `supadata_check_crawl_status`. Transcript jobs can run in the background, returning a job ID that is polled with the status tool, which suits the 240 s connector timeout. — [README](https://raw.githubusercontent.com/supadata-ai/mcp/HEAD/README.md)
- Pricing (seen 2026-12-08 via search): Free 100 credits/month. Basic $5/mo for 300 credits (annual-only per aisotools). Pro $17 for 3,000. Mega $47 for 30,000. Giga $297 for 300,000. Supa $897 for 1,000,000. Enterprise is custom. — [costbench](https://costbench.com/software/web-scraping/supadata/); [aisotools](https://aisotools.com/pricing/supadata); official page [supadata.ai/pricing](https://supadata.ai/pricing) not directly readable from this session
- Unit costs: a caption transcript is 1 credit. An AI-generated transcript (no captions) is 2 credits per minute, so a 2-hour episode costs 240 credits. Translation is 30 credits/min. Credits do not roll over. — [costbench](https://costbench.com/software/web-scraping/supadata/)
- Some features (batch, translation, crawl) reportedly require Pro or above. That claim comes from a competitor. — [TranscriptAPI blog](https://transcriptapi.com/blog/transcriptapi-vs-supadata)

**AssemblyAI (audio STT; can transcribe a podcast enclosure URL)**
- Hosting: official remote MCP at `https://mcp.assemblyai.com/mcp`. The docs show `claude mcp add --transport http` with the API key as `Authorization: Bearer`, and a Claude.ai custom-connector setup path. This is separate from the AssemblyAI *docs* MCP. — [AssemblyAI MCP docs](https://www.assemblyai.com/docs/mcp-server.md) (via search snippet); [Registry](https://registry.modelcontextprotocol.io/v0/servers?search=assemblyai)
- Pricing (seen 2026-12-08 via search, third-party): pre-recorded about $0.15/hr (Universal-2), about $0.21/hr (Universal-3.5 Pro). Diarization adds about $0.02/hr in batch. Billing is prepaid funds drawn down per use. — [Dupple](https://dupple.com/learn/assemblyai-pricing); [Activepieces](https://www.activepieces.com/blog/assemblyai-pricing-2026-rates-and-add-on-costs); official [assemblyai.com/pricing](https://www.assemblyai.com/pricing.md) not directly readable. A search result titled "New AssemblyAI-STT-3.7" suggests the model lineup changed recently, so the rates may have moved. — [AssemblyAI blog](https://assemblyai.com/blog/speech-to-text-api-pricing)
- Free tier: not confirmed in this research. Earlier free-credit offers (for example $50) are from memory and are not cited.
- Third-party AssemblyAI MCP routes also exist: Composio (`connect.composio.dev/mcp`), Zapier MCP, Activepieces, Truto, Scalekit and usefulapi.io. — [Composio](https://composio.dev/toolkits/assemblyai_mcp); [Zapier](https://zapier.com/mcp/assemblyai); [Activepieces](https://www.activepieces.com/mcp/assemblyai)

**Apify (platform; YouTube and podcast transcript Actors)**
- Hosting: remote `https://mcp.apify.com`. OAuth sign-in in the browser is the recommended remote connection. An Apify API token in the Authorization header is the alternative. A specific Actor can be exposed with `?tools=<actor>`. — [Apify MCP docs](https://docs.apify.com/platform/integrations/mcp); [Registry](https://registry.modelcontextprotocol.io/v0/servers?search=apify)
- Platform pricing (seen 2026-12-08 via search): Free $0 with $5/month of usage credit, no card required, no rollover, and access blocked once the credit runs out until the next cycle. Starter: sources conflict, $19/mo on the pricing page snippet vs $29/mo ($26 annual) in pricing.md and a July 2026 guide. — [Apify pricing](https://apify.com/pricing); [Apify pricing.md](https://apify.com/pricing.md)
- Residential proxy: $8/GB on Free/Starter, $7.5/GB on Scale, $7/GB on Business. — [Apify pricing](https://apify.com/pricing) (via search)
- YouTube transcript Actor prices vary widely: $0.65 per 1,000 (m_ctim, failed or caption-less videos free), about $1 per 1,000 plus platform usage, $2.50–$5 per 1,000 for others. Some bundle the residential proxy and some bill it separately (for example $0.0012 per 100 KB). — [m_ctim actor](https://apify.com/m_ctim/youtube-transcript-scraper); [apify YouTube transcript search results](https://apify.com/aurelix/youtube-transcript-scraper)
- Podcast Actor `data_daemon/podcast-transcript-api` advertises $0.0025 per audio minute (about $0.15/hr, so a 2-h episode costs about $0.30), from Apple, Spotify, RSS or audio links. — [Registry search=podcast](https://registry.modelcontextprotocol.io/v0/servers?search=podcast)

**ElevenLabs**
- The directory and registry remote MCP (`https://api.us.elevenlabs.io/v1/mcp`) is described as being for voice agents, speech, music and SFX. Transcription is not named in either description, so whether it exposes Scribe STT is unconfirmed. — [Registry](https://registry.modelcontextprotocol.io/v0/servers?search=elevenlabs); SearchMcpRegistry result
- Scribe v3 STT API price: $0.20/hr recorded and $0.22/hr realtime, as read on 2026-11-13 by a tracker, after a 2026-11-09 price cut. Older figures of $0.40/hr date from the 2025 launch. — [ElevenLabs API pricing](https://elevenlabs.io/pricing/api); [usagepricing price-cut note](https://www.usagepricing.com/blueprint/activity/elevenlabs-2026-11-09-scribe-v3-stt-price-cut)

**Deepgram**
- No official Deepgram remote MCP server was found in the registry or in search. The only registry entry is a third-party local server with no STT tool. — [Registry search=deepgram](https://registry.modelcontextprotocol.io/v0/servers?search=deepgram)
- API pricing for comparison: $200 free credit that does not expire and needs no card. Nova-3 batch is about $0.0043–0.0048/min (about $0.26–0.29/hr). Sources conflict. — [Deepgram pricing](https://deepgram.com/pricing.md); [Activepieces](https://www.activepieces.com/blog/deepgram-pricing-2026-per-minute-rates-and-add-ons.md)

**Podcast-transcript catalogs (not STT connectors themselves)**
- Listen Notes: official remote MCP at `https://mcp.listennotes.com/mcp/`, described as being for search, research and PR leads. Transcripts appear only in paid API tiers. Overage is $1.60 per 1,000 requests from 5k to 1M. — [Registry](https://registry.modelcontextprotocol.io/v0/servers?search=listennotes); [Listen Notes API pricing](https://www.listennotes.com/api/pricing/)
- Taddy: no MCP server found. Its API pricing conflicts: the current page shows Free $0 (500 req/mo) and Pro $50/mo (100k req), while an older Notion page shows Pro $75 (100 transcripts/mo) and Business $150 (2,000 transcripts/mo). Podcaster-supplied transcripts are free but exist for fewer than 1% of podcasts. — [Taddy pricing](https://taddy.org/developers/pricing); [Taddy Notion pricing](https://taddy.notion.site/Pricing-06e890f8ccd04fea820e768ce51f50da); [Taddy transcripts](https://taddy.org/developers/podcast-api/episode-transcripts)

**Long-tail YouTube-transcript MCPs (pricing claims as self-described in registry entries, 2026-12-08)**
- datatoll "Free 100 calls/day", scripthaul "Free… No API key", youtube-transcript.ai "No API key, no signup", faceabot "Free, no key", videodataapi "$1.00/1K", or $0.001 per call via x402 USDC, transcriptapi.com "Try for free", kliptools "credits". — [Registry search=transcript](https://registry.modelcontextprotocol.io/v0/servers?search=transcript); [Registry search=youtube](https://registry.modelcontextprotocol.io/v0/servers?search=youtube)

### Inferences
- Cost per 2-hour item, roughly: YouTube with captions via Supadata costs 1 credit (about $0.006 on Pro). Without captions, Supadata AI transcription costs 240 credits (about $1.36 on Pro, or 2.4× the free monthly allowance). A podcast via AssemblyAI costs about $0.30–0.42, via the Apify podcast Actor about $0.30 plus platform overhead, and via Deepgram about $0.55 (free-credit covered).
- Supadata's free 100 credits/month would cover about 100 captioned YouTube videos/month, but not a single 2-hour uncaptioned AI transcription (240 credits).

### Gaps
- The official vendor pricing pages (supadata.ai, assemblyai.com) were blocked from this session. All numbers are from search snippets or trackers and should be re-verified.
- AssemblyAI's current free tier, and whether the AssemblyAI MCP accepts a remote audio URL directly (likely, since the API does), are unconfirmed.
- TranscriptAPI.com pricing was not found.
- Whether ElevenLabs' remote MCP exposes Scribe STT is unconfirmed.
- Smithery, Composio, Pipedream and Zapier catalogs were only touched through incidental results (Composio and Zapier list AssemblyAI). I did not do a systematic check of their YouTube-transcript toolkits.

## Do remote YouTube-transcript MCP servers actually work, given YouTube blocks cloud IPs?

### Takeaway
YouTube blocks most cloud-provider IPs, so a remote transcript server only works if it routes through residential proxies or a paid backend. The serious providers (Apify Actors, Supadata, paid APIs) say they do this. "Free, no key" hosted servers are the most likely to break. None could be live-tested from this session.

### Cited Findings
- The youtube-transcript-api maintainers state YouTube "has started blocking most IPs that are known to belong to cloud providers (like AWS, Google Cloud Platform, Azure, etc.)", producing `RequestBlocked`/`IpBlocked` errors. Residential proxies (for example Webshare) are the recommended fix. — [jdepoix/youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api); [GCP proxy write-up](https://dev.to/evanlin/avoiding-youtube-blocking-on-gcp-using-a-proxy-30f1)
- `RequestBlocked` can also reflect request pattern or environment, so a proxy alone may not fix it. — [TranscriptAPI blog](https://transcriptapi.com/blog/fix-youtube-transcript-api-errors) (vendor source)
- Apify YouTube transcript Actors run through Apify residential proxy "because YouTube blocks most datacenter and cloud IPs". Some bundle the proxy in the price. User issues report partial failures (for example "about half of my attempts…" on one Actor). — [openkrill Actor](https://apify.com/openkrill/youtube-transcripts.md); [karamelo Actor issue](https://apify.com/karamelo/youtube-transcripts/issues/about-half-of-my-att-fNAEh0gayQyIHmDgA)
- Supadata has a public feedback thread titled "how is youtube transcription feature reliable", which suggests users have raised reliability questions. Contents not read. — [Supadata feedback](https://feedback.supadata.ai/p/how-is-youtube-transcription-feature-reliable)
- From this research session (a Claude Code cloud session with an egress allowlist), direct HTTP probes to scripthaul.com, youtube-transcript.ai, transcriptapi.com, api.supadata.ai and mcp.assemblyai.com all failed at the proxy (HTTP 000). Plugin-defined MCP servers in this session also failed with "Proxy refused to open a tunnel: 403", while claude.ai connectors (Pod TLDR, Supabase, Notion) were connected and usable. — observed in this session, 2026-12-08

### Inferences
- In Claude Code cloud sessions, a transcript MCP should be added as a **claude.ai connector**, not a plugin `.mcp.json` server or a script. Connector calls appear not to go through the sandbox egress allowlist, while plugin and `.mcp.json` servers and scripts do. This is consistent with the docs' advice to "Add a remote server as a connector instead" (see next section).
- Paid backends with residential proxies (Supadata, Apify Actors, videodataapi, TranscriptAPI) are more likely to work reliably than zero-signup free servers, which pay proxy costs from nothing.
- Audio STT (AssemblyAI or Apify podcast Actors given an RSS enclosure URL) avoids YouTube IP blocks entirely, because podcast CDNs generally do not block cloud IPs. YouTube audio download, by contrast, faces the same blocking.

### Gaps
- No live end-to-end test of any remote transcript MCP against a real YouTube video was possible from this session. Reliability claims are vendor statements.

## What limits of claude.ai custom connectors matter for returning a 2-hour (~100k-character) transcript?

### Takeaway
claude.ai and Desktop connectors allow about 150,000 characters per tool result and 240 seconds per tool call, so a 100k-character transcript fits in one result. Long STT jobs must be asynchronous: either start-then-poll tools, or the new MCP tasks extension, which works in cloud sessions and paid chats but not in Claude Code cloud scheduled tasks (routines) or Projects.

### Cited Findings
- Limits table: claude.ai and Desktop have a maximum tool result size of "~150,000 characters" and a tool call timeout of "240 seconds per tool call". Claude Code allows 25,000 tokens (configurable via `MAX_MCP_OUTPUT_TOKENS`) and a timeout configurable via `MCP_TOOL_TIMEOUT`. — [Claude docs: Build an MCP server](https://claude.com/docs/connectors/building.md)
- Conflicting older figures exist: a FAQ cites a 25,000-token result limit and an older doc cites a 300 s timeout. — [Connectors FAQ](https://claude.com/docs/connectors/faq) (via search); [GitHub issue](https://github.com/anthropics/claude-ai-mcp/issues/123)
- Auth: OAuth 2.0 (DCR or other client registration, callback `https://claude.ai/api/mcp/auth_callback`), "a static credential that Claude sends as a request header on every call", or no auth. Some auth types require contacting Anthropic. Transports are Streamable HTTP and legacy HTTP+SSE. — [Claude docs: Build an MCP server](https://claude.com/docs/connectors/building.md)
- Custom connectors are added by URL "with no review by Anthropic". Directory connectors are reviewed. Both run on the same infrastructure. — [Claude docs](https://claude.com/docs/connectors/building.md)
- MCP tasks: on HTTP or connector servers "the task answer has to start within the per-request timer, so accept the job and answer first, then do the work." Tasks work "in cloud sessions you start yourself" and in "new chats in the unified Claude experience on Pro, Max, Ultra, and Team plans". Access is limited on Free and Enterprise chats, Cowork and scheduled recurring work. Calls happen **without** tasks in Project threads, Incognito chats and "Claude Code's cloud scheduled tasks (routines)". — [Claude Code MCP docs](https://code.claude.com/docs/en/mcp)
- "In cloud sessions, servers from `.mcp.json` or a plugin get no tasks… Add a remote server as a connector instead." — [Claude Code MCP docs](https://code.claude.com/docs/en/mcp)
- Claude Code idle timeout for HTTP and connector servers is 5 minutes. — [Claude Code MCP docs](https://code.claude.com/docs/en/mcp)

### Inferences
- A 2-hour transcript (about 100k characters, about 25k tokens) fits under the 150k-character claude.ai limit, but it is at or over Claude Code's 25k-token default. In Claude Code cloud sessions the transcript may be truncated or spilled unless the connector paginates. Connectors with chunk/offset parameters are preferable.
- For STT of a 2-hour podcast (typically minutes of processing), a connector must offer async start and status tools (Supadata and AssemblyAI do) because routines don't get MCP tasks. A single blocking call would exceed 240 s.

### Gaps
- Whether the claude.ai 150k-character limit applies identically when a claude.ai connector is used from a Claude Code cloud session (the Claude Code 25k-token limit may apply instead) is not explicitly documented in what I read.
- Whether custom connectors can take arbitrary static API-key headers without contacting Anthropic is not settled. The docs say some auth types require contacting Anthropic, and I did not read the authentication page itself.

## Could Pod TLDR's own server call a transcription API server-side instead? (comparison point)

### Takeaway
Yes, technically. Pod TLDR on Cloud Run could call AssemblyAI, Deepgram or Supadata server-side and expose a `get_transcript` tool. That would remove the dependency on a separate connector. The cost is that PodTLDR then pays for or proxies usage, holds API keys, and takes on YouTube proxy problems, which contradicts its current design ("The server never fetches transcripts").

### Cited Findings
- The Pod TLDR MCP server's own instructions state: "The server never fetches transcripts". Claude fetches transcripts and writes summaries. — Pod TLDR connector instructions (this session)
- YouTube blocks cloud IPs, including GCP, so Cloud Run would need a residential proxy or a paid transcript API for YouTube. — [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api); [GCP proxy write-up](https://dev.to/evanlin/avoiding-youtube-blocking-on-gcp-using-a-proxy-30f1)
- The per-call 240 s connector timeout means server-side STT would need an async job model, either a queue/poll pattern or MCP tasks, the latter unavailable in routines. — [Claude docs](https://claude.com/docs/connectors/building.md); [Claude Code MCP docs](https://code.claude.com/docs/en/mcp)
- Rough API costs for a 2-h episode: AssemblyAI about $0.30–0.42, ElevenLabs Scribe v3 about $0.40, Deepgram Nova-3 about $0.52–0.58 (with a $200 free credit). — [Dupple](https://dupple.com/learn/assemblyai-pricing); [ElevenLabs API pricing](https://elevenlabs.io/pricing/api); [Deepgram pricing](https://deepgram.com/pricing.md)

### Inferences
- Pros of server-side: one connector for users to add, a consistent experience across chat, routines and cloud sessions, the ability to cache transcripts across users (same video → one fetch), and chunked delivery to fit Claude Code's 25k-token cap.
- Cons of server-side: PodTLDR bears per-minute costs or must store per-user BYO keys (Groq or DashScope today) securely; YouTube needs proxies or a paid API; the server takes on more abuse and legal surface (redistributing transcripts); and it departs from the "Claude fetches" architecture.
- Hybrid option: keep the server out of fetching, and document Supadata (YouTube) plus AssemblyAI or an Apify podcast Actor (audio) as recommended companion connectors that the plugin's skills call when present. Fall back to the local script otherwise.

### Gaps
- No cost modeling of Groq Whisper or DashScope server-side, both of which PodTLDR already supports locally. Groq Whisper pricing was not researched here.
