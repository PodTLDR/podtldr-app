# Hosted speech-to-text APIs for full podcast episodes (as of 2026-12-08)

Method note for the report writer: research done 2026-12-08. In this cloud session WebFetch could not reach vendor sites (DNS blocked for assemblyai.com, deepgram.com, developers.openai.com, gladia.io, elevenlabs.io), so every figure below comes from web-search result pages (a mix of vendor pages and third-party pricing blogs dated Sep-Dec 2026). Where a vendor's own page was among the results it is cited directly; otherwise the citation is a third-party page and is marked "(3rd party)". Prices are "seen 2026-12-08" unless noted. Items I know only from model training knowledge (cut-off mid-2026) are NOT stated as findings; they are listed under Gaps as "unverified, to check".

## Q1. Pricing plans per vendor (batch per-hour price, tiers, free credit, add-ons, commitments, cost of a 1-hour episode)

### Takeaway
Batch STT for a 1-hour episode now costs between about $0.03 and $0.36 at list price. Among the vendors that also read a public URL, the cheapest are Soniox (~$0.10/h), Microsoft MAI-Transcribe-2.5 (promo $0.10/h, ends 2026-12-31), Alibaba fun-asr / qwen3-asr (~$0.126/h), AssemblyAI Universal-2 ($0.15/h) and Gladia Solaria-3 (~€0.16/h). Groq whisper-turbo ($0.04/h), Cloudflare Workers AI whisper-turbo (~$0.03/h) and Gemini Flash audio (~$0.09/h) are cheaper still, but they do not do async URL jobs in the "no chunking" sense. Many vendor model names changed in Nov-Dec 2026 (AssemblyAI STT-3.7, OpenAI gpt-transcribe, ElevenLabs Scribe v3, Mistral Voxtral Transcribe 3, MAI-Transcribe-2.5), and third-party pages conflict on several prices.

### Cited Findings

**AssemblyAI**
- Pre-recorded: AssemblyAI-STT-3.7 (most accurate) $0.21/h; Universal-2 $0.15/h, per the AssemblyAI pricing page as summarized in search results. 1-hour episode: $0.21 or $0.15. — [AssemblyAI pricing](https://www.assemblyai.com/pricing); [AssemblyAI blog: STT API pricing guide 2026](https://www.assemblyai.com/blog/speech-to-text-api-pricing)
- Universal-3.5 Pro was deprecated on 2026-11-17. STT-3.7 replaces it at the same $0.21/h, and accounts that do not set `speech_models` move to it automatically from 2026-12-08 (today). — [AssemblyAI blog](https://www.assemblyai.com/blog/speech-to-text-api-pricing)
- Streaming: STT-3.7-Realtime $0.30/h, Realtime-Agent $0.45/h. Universal-Streaming is deprecated, with tentative retirement on 2027-02-01. Third-party sites still show older figures (Universal-Streaming $0.15/h). — [AssemblyAI blog](https://www.assemblyai.com/blog/speech-to-text-api-pricing); [Cartesia (3rd party)](https://www.cartesia.ai/learn/assemblyai-pricing)
- Add-ons (3rd party): speaker diarization about +$0.02/h, PII redaction about +$0.08/h. Free tier: $50 credit, no card (3rd party). — [Cartesia](https://www.cartesia.ai/learn/assemblyai-pricing); [Dupple](https://dupple.com/learn/assemblyai-pricing)
- 1-hour episode with diarization: about $0.17 (Universal-2) or about $0.23 (STT-3.7), by my arithmetic from the figures above.

**Deepgram (Nova-3)**
- Pre-recorded Nova-3 Monolingual, pay-as-you-go: most sources say $0.0043/min ($0.26/h). Others say the list price is $0.0077/min with a $0.0048 promo. The sources conflict, and the official page could not be fetched. — [BrassTranscripts (3rd party)](https://brasstranscripts.com/blog/deepgram-pricing-per-minute-2025-real-time-vs-batch); [Toolchase (3rd party)](https://toolchase.com/tool/deepgram/); [Cekura (3rd party)](https://www.cekura.ai/blogs/deepgram-pricing)
- Growth plan: $0.0036/min Nova-3 mono pre-recorded per most sources (others: $0.0042, $0.0065). One source says Growth needs a $4,000/year minimum spend. Nova-3 Multilingual pre-recorded: $0.0052/min PAYG, $0.0043/min Growth. — [Deepgram pricing articles summarized via search: diyai.io](https://diyai.io/ai-tools/speech-to-text/deepgram-pricing-2026/); [scored.tools](https://scored.tools/blog/deepgram-pricing-plans-2026/)
- Diarization is included in the pre-recorded base rate per most sources. The $0.0020/min add-on applies to streaming. — [Cekura (3rd party)](https://www.cekura.ai/blogs/deepgram-pricing)
- 1-hour episode: about $0.26 (PAYG mono), about $0.31 (multilingual, needed for code-switching or zh). This is my arithmetic.
- Free credit: not confirmed in this research (see Gaps).

**OpenAI**
- whisper-1 $0.006/min ($0.36/h). gpt-4o-transcribe about $0.006/min (token-billed estimate). gpt-4o-mini-transcribe about $0.003/min ($0.18/h). — [diyai.io (3rd party)](https://diyai.io/ai-tools/speech-to-text/openai-whisper-api-pricing-2026/); [transcribe.so (3rd party)](https://transcribe.so/blog/whisper-api-pricing-2026)
- Newer gpt-transcribe: $0.0045/min ($0.27/h, $4.50 per 1,000 min), 25% below gpt-4o-transcribe. AA-WER 3.31% (#9 when released). Reported to have no word-level timestamps and no diarization. — [Artificial Analysis on X](https://x.com/ArtificialAnlys/status/2082285338509418727); [digitalapplied (3rd party)](https://www.digitalapplied.com/blog/openai-gpt-transcribe-stt-model-comparison-2026)
- Several sources report that whisper-1 and the gpt-4o transcription models shut down on 2027-02-26. — [transcribe.so (3rd party)](https://transcribe.so/blog/whisper-api-pricing-2026); [amical.ai (3rd party)](https://amical.ai/blog/gpt-transcribe-vs-whisper)
- whisper-1 is the only OpenAI model with word-level timestamps via `timestamp_granularities[]`. — [diyai.io](https://diyai.io/ai-tools/speech-to-text/openai-whisper-api-pricing-2026/)

**Groq**
- whisper-large-v3-turbo $0.04/audio hour (10-second minimum per request). whisper-large-v3 $0.111/h. — [developersdigest (3rd party, dated 2026-10-18)](https://www.developersdigest.tech/models/speech/groq); [Groq docs models](https://console.groq.com/docs/models); [eesel (3rd party)](https://www.eesel.ai/blog/groq-pricing)
- Max file size 100 MB per Groq's model listing and a 2026 pricing guide. One listing shows no limit. Rate limits on the Developer plan: Turbo at 400,000 audio-seconds/hour and 4M/day (sources conflict). — [Groq docs](https://console.groq.com/docs/models); [maximem (3rd party)](https://www.maximem.ai/blog/groq-api-pricing-2026)
- Input can be "either a URL or a direct file upload" per one developer page, but the parameter name was not confirmed. — [apio.sh (3rd party)](https://apio.sh/apis/groq-speech-to-text)
- 1-hour episode: $0.04.

**Gladia**
- Async per hour: €0.27 on Solaria-1 and €0.16 on Solaria-3. The rate falls with monthly volume, down to €0.21 and €0.12. One source lists a Growth tier at $0.20/h async that needs an upfront annual commitment. — [Gladia blog (vendor)](https://www.gladia.io/blog/deepgram-alternatives); [aivoicebase (3rd party)](https://www.aivoicebase.com/blog/best-speech-to-text-apis)
- 1-hour episode: about €0.16 (Solaria-3).

**Speechmatics**
- Batch prices conflict by source: Melia 1 $0.12/h, Oak 1 $0.15/h, Standard $0.23/h, Enhanced $0.38/h (one review); $0.80/h Standard and $1.04/h Enhanced (another, likely an older price card); Melia 1 $0.24/h base (a third). — [stork.ai / vexascribe / aireiter (3rd party), summarized via search](https://vexascribe.com/compare/best-transcription-api-for-developers)
- Free tier: 2 h/month. Paid limit: 6,000 h/month. — [Speechmatics docs: batch limits](https://docs.speechmatics.com/speech-to-text/batch/limits)

**Soniox**
- Async file transcription is about $0.10/h, billed per token, per Soniox's own pricing page. BenchLM lists Soniox v5 Async at $1.66 per 1,000 min (about $0.10/h). — [Soniox pricing](https://soniox.com/pricing); [BenchLM](https://benchlm.ai/voice-benchmarks/artificial-analysis-speech-to-text)
- 1-hour episode: about $0.10.

**ElevenLabs Scribe**
- Scribe v2 about $0.22/h ($0.0037/min) per one source. A meeting-bot reseller lists $0.55/h, which probably includes add-ons. Scribe v3 has launched, with a batch rate reported at $0.20/h and add-ons such as keyterm prompting billed extra. Plan-tier included hours were not found. — [weneedai.net (3rd party)](https://weneedai.net/elevenlabs-scribe-v3-pricing/); [skribby (3rd party)](https://skribby.io/pricing)
- BenchLM lists Scribe v3 at $3.33 per 1,000 min (= $0.20/h). — [BenchLM](https://benchlm.ai/voice-benchmarks/artificial-analysis-speech-to-text)

**Mistral Voxtral**
- Voxtral Transcribe 3: Mini $0.0035/min (~$0.21/h), Small $0.004/min (~$0.24/h), realtime $0.008/min. — [eesel (3rd party)](https://www.eesel.ai/blog/voxtral-3-pricing)

**Rev.ai**
- The only price found is $0.83/h with diarization, from a reseller. No official Rev.ai rate was found. — [skribby (3rd party)](https://skribby.io/pricing)

**Google Cloud Speech-to-Text v2 / Chirp**
- Standard recognition $0.016/min for the first 500k min/month, with volume tiers below that. Dynamic batch $0.003/min ($0.18/h). The "chirp" model family is included. Several third-party sites cite $0.004/min dynamic batch, which conflicts. — [Google Cloud STT pricing](https://cloud.google.com/speech-to-text/pricing?authuser=1); [costbench (3rd party)](https://costbench.com/software/ai-transcription-apis/google-speech-to-text/)
- 1-hour episode: $0.18 (dynamic batch) or $0.96 (standard).

**Gemini API (audio via File API)**
- Gemini 3 Flash audio input is $1.00 per 1M tokens, versus $0.50 for text/image/video. Google's page says audio is 25 tokens per second of audio (older docs said 32; no current source supports 32). — [Gemini Developer API pricing](https://aistudio.google.com/docs/pricing); [aipricing.guru (3rd party, verified 2026-11-02)](https://www.aipricing.guru/models/gemini-3-flash/)
- Cost of 1 h of audio input at 25 tok/s = 90,000 tokens, about $0.09 (about $0.115 at 32 tok/s), plus output tokens for the transcript text. This is my arithmetic. Newer gemini-3.8-flash lists $0.75/1M input, with no separate audio rate found. — [morphllm (3rd party)](https://www.morphllm.com/gemini-api-pricing)

**AWS Transcribe**
- Standard batch $0.006/min ($0.36/h) in us-east-1. Tiers per one listing: $0.006 for the first 250k min/month, $0.0042 for the next 750k, $0.0029 above 1M. Another source says batch is not tiered. Older sources cite $0.024/min, likely outdated. — [costgoat (3rd party, Dec 2026)](https://costgoat.com/pricing/amazon-transcribe); [apis.io](https://apis.io/plans/amazon-transcribe/amazon-transcribe-plans-pricing/); [developersdigest](https://www.developersdigest.tech/models/speech/amazon)

**Azure AI Speech / Microsoft MAI-Transcribe**
- MAI-Transcribe-2.5: $0.10 per audio hour, public preview in Azure Speech in Microsoft Foundry, also on OpenRouter and Vercel. Microsoft says it is #1 on multilingual accuracy and transcribes an hour of audio in under 6 seconds. The rate is a limited-time promo ending 2026-12-31, with no 2027 price published. — [Microsoft Tech Community: MAI-Transcribe-2.5](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/mai-transcribe-2-5-1-on-multilingual-accuracy-and-speed-at-0-10-per-hour-of-audi/4578746); [pasqualepillitteri (3rd party)](https://pasqualepillitteri.it/en/news/39307/microsoft-launches-mai-transcribe-2-5-an-hour)
- MAI-Transcribe-2: the Azure page footnote reads "Limited-time promotional offer till 12/31/2026". AA-WER v2 2.04% at $1.67 per 1,000 min. — [Microsoft Tech Community: MAI-Transcribe-2](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/mai-transcribe-2-highest-quality-transcription-at-the-fastest-speed-and-lowest-c/4550972); [iadecider (3rd party)](https://iadecider.com/articles/speech-to-text-reference-2026)
- Classic Azure Speech: batch transcription $0.18/h. Fast transcription $0.36/h, from the Retail Prices API; the official page showed N/A for that meter, so it is unconfirmed. — [developersdigest (3rd party)](https://www.developersdigest.tech/models/speech/azure)

**Alibaba Model Studio (DashScope), international / Singapore**
- fun-asr and qwen3-asr-flash (incl. qwen3-asr-flash-filetrans): $0.000035/s (= $0.126/h), with a 36,000 s (10 h) free quota in Singapore only. paraformer-v2: $0.000012/s (= $0.043/h); China region 0.00008 CNY/s. — [Alibaba Cloud Model Studio pricing](https://www.alibabacloud.com/help/en/model-studio/model-pricing); [Model Studio docs pricing](https://docs.modelstudio.console.alibabacloud.com/en/model-studio/model-pricing)
- Dated snapshots such as qwen3-asr-flash-2025-09-08 and fun-asr-2025-11-07 were retired on 2026-10-10. Pinned IDs need migrating. — [Alibaba retirement notice](https://www.alibabacloud.com/en/notice/model_studio_notice_of_retirement_for_selected_legacy_models_7d9?_p_lc=1)

**Whisper hosts (Fireworks, Together, Cloudflare, fal/Replicate)**
- Cloudflare Workers AI whisper-large-v3-turbo: $0.000513 per audio minute ($0.031/h), billed in Neurons, with 10,000 free Neurons/day. — [Cloudflare model page](https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo/); [imisofts (3rd party)](https://imisofts.com/blog/cloudflare-workers-ai-pricing/)
- Fireworks whisper-v3-turbo: $0.0009/audio min ($0.054/h), from a guide about 45 days old and an older Fireworks page (possibly stale). — [infoBAG (3rd party)](https://ib.bsb.br/fireworks-ai-whisper-api/)
- Lowest whisper-turbo aggregator price: ResetData $0.0002027/min. — [LiteLLM model catalog](https://models.litellm.ai/models/whisper-large-v3-turbo)
- Together AI and fal.ai/Replicate Whisper prices: not found (see Gaps).

**Other notable**
- StepFun StepAudio 3 ASR ranks #1 on AA-WER non-streaming (1.7%) at $0.40/h ($6.67/1,000 min), via the StepFun API. — [Artificial Analysis on X](https://x.com/ArtificialAnlys/status/2102485740248842710)

### Inferences
- Approximate cost of one 1-hour episode at list price (Dec 2026), cheapest first: Cloudflare whisper-turbo ~$0.03, Groq turbo $0.04, Alibaba paraformer-v2 ~$0.04, Fireworks ~$0.05, Gemini Flash audio ~$0.09 + output, Soniox ~$0.10, MAI-Transcribe-2.5 $0.10 (promo), Alibaba fun-asr/qwen3-asr ~$0.13, AssemblyAI Universal-2 $0.15 (+$0.02 diarization), Gladia Solaria-3 ~€0.16, Google dynamic batch $0.18, Azure batch $0.18, ElevenLabs Scribe v3 ~$0.20, AssemblyAI STT-3.7 / Voxtral Mini ~$0.21, Deepgram Nova-3 ~$0.26, OpenAI gpt-transcribe $0.27, AWS / whisper-1 $0.36, StepAudio 3 $0.40, Rev.ai ~$0.83.
- At PodTLDR's scale (BYO key, a few episodes per user per day), all of these come to cents per episode. The deciding factors are URL ingestion, long-file support, Chinese support and operational simplicity, not price.
- Moving from Groq ($0.04/h) to a URL-ingesting async vendor (Soniox / AssemblyAI / Gladia) costs 2.5-5x more per hour but removes the chunking code entirely.

### Gaps
- Official vendor pricing pages could not be fetched (network policy). Deepgram's official PAYG Nova-3 rate ($0.0043 vs $0.0077 list / $0.0048 promo) and its free credit (historically $200, unverified) remain unconfirmed.
- Not found: ElevenLabs per-plan included STT hours and overages; Speechmatics' current official batch card; Rev.ai official price; Together AI and fal.ai/Replicate Whisper prices; OpenAI's token-level audio prices for gpt-transcribe.
- MAI-Transcribe pricing after 2026-12-31 is unpublished.

## Q2. Capabilities per vendor: URL ingestion, max file size/duration, async/webhook, timestamps, diarization, Mandarin, accuracy, Python SDK, official MCP server

### Takeaway
Confirmed in this research: AssemblyAI (`audio_url`, up to 5 GB / 10 h, webhook), Speechmatics (fetch URL for files over 1 GB) and Alibaba (public URL, per the project context) ingest a public URL for long files. Several others very likely do but were not confirmed here (see Gaps). OpenAI requires uploads. Voxtral limits per request conflict across sources (30 min vs 3 h). AssemblyAI is the only vendor with an official MCP server found.

### Cited Findings
- AssemblyAI: `/v2/transcript` accepts files up to 5 GB and 10 hours. Error docs give a hard cap of 5.5 GB, checked against `Content-Length` before download. Local uploads via `/v2/upload` are capped at 2.2 GB. A `webhook_url` gets a POST with status and transcript_id on completion. — [AssemblyAI FAQ: limits](https://www.assemblyai.com/docs/faq/are-there-any-limits-on-file-size-or-file-duration-for-files-submitted-to-the-api); [AssemblyAI common errors](https://www.assemblyai.com/docs/guides/common_errors_and_solutions.md); [AssemblyAI blog](https://www.assemblyai.com/blog/speech-to-text-ai)
- AssemblyAI support has a page titled "What types of audio URLs can I use with the API?" (content not retrieved). — [AssemblyAI support](https://support.assemblyai.com/articles/2616689400-what-types-of-audio-urls-can-i-use-with-the-api)
- AssemblyAI: an official MCP server lets Claude Code and other MCP agents call transcription, transcript search and LLM Gateway workflows. This is from a competitor's blog, not a primary source. — [Sonix blog](https://sonix.ai/resources/mcp-servers-speech-to-text-transcription/)
- Speechmatics: in-body uploads must be under 1 GB. Larger files go via a Fetch URL in the job config. — [Speechmatics batch limits](https://docs.speechmatics.com/speech-to-text/batch/limits)
- Mistral Voxtral: the original launch said up to 30 min for transcription (32k context). Later Voxtral Transcribe 2 coverage says the batch model handles up to 3 h per request, with built-in diarization and word-level timestamps. Realtime has no diarization. — [Mistral: Voxtral](https://mistral.ai/news/voxtral/); [Cloud Tech Report](https://cloudtechreport.com/mistral-ai-launches-voxtral-transcribe-2-pairing-batch-diarization-and-open-realtime-asr-for-multilingual-production-workloads-at-scale/); [raisetalk](https://www.raisetalk.com/en/blog/voxtral-transcribe-2-mistral-ai-speech-to-text-diarization-raisetalk)
- OpenAI gpt-transcribe: no word timestamps, no diarization. whisper-1 has word/segment timestamps. — [digitalapplied](https://www.digitalapplied.com/blog/openai-gpt-transcribe-stt-model-comparison-2026); [diyai.io](https://diyai.io/ai-tools/speech-to-text/openai-whisper-api-pricing-2026/)
- Microsoft MAI-Transcribe-2.5: 65 languages, 4.5% FLEURS WER. — [beri.net](https://www.beri.net/article/microsoft-mai-transcribe-2-5-speech-to-text-0-10-per-hour-promo-fleurs-4-5-wer-65-languages-azure-speech-foundry-vs-scribe-gemini-gpt-transcribe); [emergent.sh](https://emergent.sh/news/mai-transcribe-2-5-hits-4-5-fleurs-wer-0-10)
- Azure batch transcription reads audio "from multiple URLs or an Azure container". — [Microsoft Learn: REST speech to text](https://learn.microsoft.com/da-dk/azure/ai-services/speech-service/rest-speech-to-text)
- Accuracy (Artificial Analysis AA-WER, non-streaming): StepAudio 3 ASR 1.7% (#1); MAI-Transcribe-2 2.04% (best among list-priced at release); MAI-Transcribe-2.5 and ElevenLabs Scribe v3 1.95 on a BenchLM snapshot; Soniox v5 Async 3.81 per BenchLM; OpenAI gpt-transcribe 3.31% (#9). Aggregator snapshots are inconsistent and their ordering is unclear. — [AA on X (StepAudio)](https://x.com/ArtificialAnlys/status/2102485740248842710); [AA on X (GPT Transcribe)](https://x.com/ArtificialAnlys/status/2082285338509418727); [BenchLM](https://benchlm.ai/voice-benchmarks/artificial-analysis-speech-to-text); [iadecider](https://iadecider.com/articles/speech-to-text-reference-2026)

### Inferences
- For PodTLDR's ideal profile (public URL, 1-3 h+, timestamped segments, en + zh, async with webhook or polling), the best-documented fits are AssemblyAI (URL, 10 h, webhook, $0.15-0.21/h) and Alibaba fun-asr (already used for zh). Soniox, Gladia, Speechmatics and Deepgram are likely fits pending confirmation of their URL limits.
- Google Chirp (v2 batch) and AWS Transcribe are poor fits if they require the audio to sit in GCS/S3 first (unverified, see Gaps). That would bring back a download/upload step.
- Gemini via the File API also needs an upload, and LLM-style transcription of 1-3 h is prone to truncation and timestamp drift (not verified here).

### Gaps (unverified, from model knowledge up to mid-2026; check vendor docs)
- Deepgram pre-recorded accepts `{"url": ...}` with a callback parameter, a 2 GB limit, and sync processing under a timeout. Not confirmed here.
- Gladia accepts `audio_url` (pre-recorded v2) with a callback. Soniox async accepts `audio_url` with a webhook. Rev.ai accepts `media_url` with `notification_config`. ElevenLabs Scribe has a `cloud_storage_url` plus webhook option. Mistral may accept `file_url`. fal.ai and Replicate whisper accept a URL input. Groq may accept a `url` form field. None of these was confirmed in this research.
- Google STT v2 BatchRecognize likely needs `gs://` URIs. AWS Transcribe needs S3 URIs. Azure fast transcription needs an upload (about 2 h / 300 MB caps). Cloudflare Workers AI takes the audio in the request body (base64/bytes) with size limits. OpenAI has a 25 MB upload limit. Gemini File API takes files up to 2 GB, with about 9.5 h of audio per prompt. All unverified.
- Mandarin quality per vendor, Python SDK availability, and official MCP servers for ElevenLabs, Deepgram and Speechmatics were not confirmed (only AssemblyAI's MCP was found, via a secondary source).
- Hugging Face Open ASR leaderboard: not retrieved.

## Q3. Redirecting podcast enclosure URLs (podtrac / chartable / op3) and processing time for a 1-hour file

### Takeaway
Tracking-redirect chains (OP3 → Podtrac → host CDN) are a known failure point. Some fetchers refuse Chartable, Magellan and OP3 hops by robots.txt, and others return "Could not fetch the audio file". The robust pattern is to resolve the redirect chain server-side (HEAD / GET with redirects followed) and send the final CDN URL. Processing-time data is sparse. Microsoft claims under 6 s per audio hour for MAI-Transcribe-2.5; most async APIs should finish well inside a 15-minute claim window, but no vendor SLA was found.

### Cited Findings
- An Apify transcription actor accepts Podtrac and Podscribe redirects but refuses Chartable, Magellan and OP3 redirects based on each host's robots.txt. It also refuses Libsyn and ART19 hosts while allowing Megaphone, Simplecast and Buzzsprout. — [Apify: audio-to-text transcription](https://apify.com/glidepath/audio-to-text-transcription)
- Real-world failure: a transcribe endpoint returned HTTP 400 "Could not fetch the audio file" for a podcast-host / CDN URL. — [GitHub recoupable/app issue #2040](https://github.com/recoupable/app/issues/2040)
- Example chain: a Buzzsprout episode's audioUrl is an op3.dev link wrapping a dts.podtrac.com redirect to the Buzzsprout MP3. — [podcaststotext docs: sources](https://podcaststotext.com/docs/sources)
- Recommended workaround: send the resolved direct audio URL as `audio_url`. — [podcaststotext docs: create transcription](https://podcaststotext.com/docs/transcriptions/create); [Gladia blog: podcast transcription at scale](https://www.gladia.io/blog/podcast-transcription-at-scale-an-api-workflow-for-media-platforms)
- AssemblyAI checks file size from `Content-Length` before download, so a redirect target without a proper Content-Length, or one serving HTML (e.g. a consent or geo-block page), can produce early errors. — [AssemblyAI common errors](https://www.assemblyai.com/docs/guides/common_errors_and_solutions.md)
- MAI-Transcribe-2.5: an hour of audio in under 6 seconds (vendor claim). — [pasqualepillitteri](https://pasqualepillitteri.it/en/news/39307/microsoft-launches-mai-transcribe-2-5-an-hour); [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/mai-transcribe-2-5-1-on-multilingual-accuracy-and-speed-at-0-10-per-hour-of-audi/4578746)

### Inferences
- PodTLDR should resolve the enclosure URL itself (follow redirects with a normal browser User-Agent, record the final URL, confirm `Content-Type: audio/*`) and pass the final URL to the STT vendor. That is cheap: no audio download beyond a HEAD or ranged GET. Signed CDN URLs that expire quickly (some hosts sign the final hop) could still fail if the vendor fetches late. Submitting immediately after resolving reduces this risk.
- For a 15-minute queue claim, use the webhook (or store the job ID and poll from a later claim) instead of blocking. This makes processing time matter less.

### Gaps
- No vendor-published turnaround times were found for AssemblyAI, Deepgram, Soniox, Gladia, Speechmatics or Alibaba on a 1-hour file. Background knowledge (unverified) suggests most finish a 1-hour file in about 15 s to a few minutes; Alibaba file transcription can queue longer.
- No vendor documentation was found stating explicitly how each one handles 3xx redirects. Most HTTP fetchers follow redirects, but behaviour with OP3/Chartable and user-agent filtering is undocumented.
