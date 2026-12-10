# Pod TLDR MCP server

A remote MCP server that owns the queue and the library of summaries. It stores and resolves; it never fetches a transcript or writes a summary. Those happen in the user's own Claude session, between `claim_next` and `save_summary`.

- Python, FastMCP 4, Streamable HTTP in stateless mode. No state on disk, one container.
- Supabase Postgres with row-level security. Supabase Auth is the OAuth 2.1 server; this server hosts the consent page.
- The database lives in [`../supabase`](../supabase).

## Tools

| Tool | Changes data | What it does |
|---|---|---|
| `resolve_link` | no | Identify a link: platform, id, canonical URL, title, creator, and its state in your library. Saves nothing. An item that only other users added looks exactly like one nobody has added. |
| `list_feed_episodes` | no | Read a podcast's RSS feed (or the feed behind an Apple Podcasts show link) and list its episodes, newest first, each with the episode link to pass to `enqueue`. Saves nothing. |
| `enqueue` | yes | Add a link to your queue. A failed entry goes back to `queued`; this is the retry. Adding an item someone else already summarized still queues a run of your own. |
| `list_queue` | no | Your entries that are `queued`, `processing` or `failed`, oldest first. |
| `claim_next` | yes | Take your oldest waiting entry, with a lease (15 minutes by default; `podcast_lease_seconds` holds a podcast episode longer). Returns `entry: null` when nothing waits. |
| `save_summary` | yes | Store a summary and mark the entry `done`. Also works for a link that was never queued. Nobody else receives it. |
| `fail_job` | yes | Mark a waiting or running entry `failed` with a one-line reason. |
| `list_library` | no | Your summarized items, newest first, paged, with text search and a rating filter. |
| `get_summary` | no | The full summary of one item. |
| `delete_summary` | yes, destructive | Remove an item from your library and queue. |
| `get_settings` | no | Your summary language and your library page address. |
| `update_settings` | yes | Change any of those. Only the fields passed change. |
| `create_device_token` | yes | Make a token for the queue watcher on one computer. Returned once; only its SHA-256 hash is stored. At most 10 live tokens. |
| `list_device_tokens` | no | Your device tokens, without their secrets: name, created, last used, revoked. |
| `revoke_device_token` | yes, destructive | Revoke a device token for good. |

A device token can do one thing: `GET /watch/pending` with `Authorization: Bearer ptd_…` answers `{"pending": n}`, the number of your entries that `claim_next` would hand out now (`queued`, or `processing` with an expired lease). The plugin's queue watcher asks this every couple of minutes and starts a headless `/run-queue` only when it is above zero. The route sits outside `/mcp`, so it checks the token itself: 401 for a missing, malformed, unknown or revoked token, 503 when the database does not answer, 429 after `WATCH_RATE_PER_MINUTE` calls (default 30) in a minute from one address (with `FORWARDED_ALLOW_IPS=*`, the last `X-Forwarded-For` entry, which Google's front end appends; the caller writes the first ones), `Cache-Control: no-store` always. A user's sign-in token is not accepted there. An unknown token costs one indexed read and no write; a known one records `last_used_at` at most once a minute.

Tools that take `item` accept the `item_id` from an earlier result or a link.

### Podcast feeds

`platform = "podcast"` (`resolver/feed.py`). An episode is named by either link, matched without the network:

- `<feed URL>#guid=<percent-encoded guid>`: the platform id is this link with the feed URL normalised (lower-case scheme and host, no default port). `list_feed_episodes` hands these out for the library page's episode picker.
- the episode's audio file (any http(s) link whose path ends in `.mp3`, `.m4a`, `.aac`, `.ogg`, `.opus`, `.wav`, `.flac`, …): the platform id is that link, normalised the same way.

Resolving an episode link reads the feed and stores the episode's title, the show as `creator`, `duration_seconds`, the channel `language`, `published_at`, the iTunes category, the feed URL as `creator_id`, the show's https page as `creator_url`, and the cover image as `thumbnail_url`: the episode's `<itunes:image href>`, else the channel's `<itunes:image href>`, then the channel's `<image><url>`. The first `https:` one of these is used: an `http:` image is skipped for the next one, never upgraded. The item's `url` is the audio file when it is served over https (so `#t=<seconds>` opens the audio at a moment), else the episode's or show's https page. The audio link is not stored as an alias: items are shared by every user and anyone can publish a feed whose enclosure names another show's audio file, so an audio link and a feed pick of the same episode are two items. An audio link on its own gets only a `HEAD` request; its title comes from the user's own run. Neither ever downloads audio: transcripts, and speech-to-text with the user's own key, happen in the plugin's skill.

### Apple Podcasts

`platform = "apple_podcasts"` (`resolver/apple.py`) matches `podcasts.apple.com/<cc>/podcast/<slug>/id<show>?i=<episode>`; the country code and slug may be missing and other query parameters (`&uo=4`) are ignored. The platform id is the episode id. An Apple link is never an item of its own: it is stored as that episode picked from its public feed, so the plugin needs nothing new and an episode added from Apple and from the feed is one item.

1. The iTunes lookup by show id (`itunes.apple.com/lookup?id=<show>&entity=podcastEpisode&limit=200`, in the link's storefront) finds the episode by `trackId` and gives its `feedUrl`, `episodeGuid`, `episodeUrl` (audio) and `artworkUrl600`. It lists only the latest 200 episodes; a lookup by the episode id returns nothing.
2. An older episode is read from its page's `serialized-server-data` JSON block (`guid`, the show's `feedUrl`, `streamUrl`). Only that block is read, and only as a fallback, since Apple can change the page.
3. The feed is read by the feed provider and the item is `<feed URL>#guid=<guid>`. If the feed was read and the guid is not in it (some feeds list only their latest few episodes), the item is the episode's audio link, stored the way a pasted audio link is: with no title, show, artwork or feed, because Apple's `episodeUrl` is whatever file the podcaster named and may belong to another show, whose shared item it would otherwise rename. The summary supplies the title. A feed that cannot be read (gone, not a feed, blocked, slow) refuses the link and stores nothing, so the Apple id is never tied to a stand-in. A show with no feed (Apple-only or subscriber-only audio) is refused: "This episode's audio is only available inside Apple Podcasts."

`apple_podcasts:<episode id>` is stored as an alias of that item, so the next link to the episode resolves without asking Apple or the feed. This alias is safe where a feed's enclosure is not: only Apple assigns the id, and it can only point at an item, never rename one. It is written only for a feed episode, never for the bare audio fallback. Once stored, an Apple link is not resolved again: `enqueue` with `resummarize: true` refreshes the item it stands for through that item's own key, because Apple may name another feed by then and the update would follow the alias onto this item. The feed episode is stored under the feed's own key and described by the feed alone, exactly as a feed pick of it would be; Apple only says which feed and guid. Its thumbnail is the feed's cover, else Apple's `artworkUrl600`. `resolve_link` raises the reason (an Apple-only show, an unreadable feed) instead of returning the bare Apple id. Apple's hosts are fixed, but they are fetched through `netguard` like any feed, with an 8-second deadline. `list_feed_episodes` also takes an Apple show link and reads the feed Apple lists for it.

Every fetch of a user-named link (`resolver/netguard.py`) is http or https only, without credentials; the host's addresses must all be public (no loopback, private, link-local, CGNAT, multicast, reserved, or IPv6 forms that embed one), and the request is pinned to the address that was checked, with the real host in `Host` and TLS SNI, so DNS rebinding cannot swap one in. Redirects are followed by hand, at most 5, each checked the same way. A feed is capped at 16 MB and 15 seconds, parsed item by item, and refused if it declares XML entities. RSS 2.0 only; Atom feeds are refused.

States: `queued` → `processing` → `done`, or `failed`. A `processing` entry whose lease ran out is handed out again by `claim_next`, so a run that dies frees its job.

The stored summary: `bottomLine`, `rating` (`watch`, `skim`, `skip`), `verdict`, `flags[]`, `keyIdeas[{idea, detail}]`, `timeline[{time, topic}]`, `title`, `creator`, `durationSeconds`, `language` (of the item), `summaryLanguage` (of the summary text); tags written from the transcript, the same on every platform: `topics[]`, `format`, `level`, `shelfLife`, `people[{name, role}]`, `resources[{name, kind, time}]`, `quotes[{text, speaker, time}]`; and facts the run saw at the source: `creatorId`, `creatorUrl`, `publishedAt`, `transcriptSource`, `thumbnailUrl`. `list_library` filters on `topic` and `format`. Shared items also carry `creator_id`, `creator_url`, `published_at` and `source_category` when the server's own lookup finds them (for YouTube, oEmbed gives only `creator_url`). Text over the library page's limits is cut and the cut fields are reported in `truncated`.

Thumbnails: `item.thumbnail_url` in `resolve_link`, `enqueue`, `list_queue`, `claim_next`, `save_summary`, `list_library` and `get_summary` is an https link to the item's thumbnail or cover art, or null. The server's own lookup sets it on the shared item: for YouTube it is `https://i.ytimg.com/vi/<id>/mqdefault.jpg`, built from the video id (so even a private video has one); for a podcast feed episode it is the episode's cover from the feed, else the show's (see above); for an Apple Podcasts episode it is the feed's cover, else Apple's `artworkUrl600`; other platforms will take it from their own metadata once they can be resolved. `list_feed_episodes` gives the same cover for each episode, and the show's as the result's `thumbnail_url`, checked the same way. When the item has none, a `thumbnailUrl` the user's own run passed to `save_summary` fills the gap for that user only. Only `https://` addresses are kept, from a provider or from `save_summary`: any other scheme (`http:`, `data:`, `javascript:` …) means no thumbnail is stored, and the summary still saves. The check runs again on the way out, and the database refuses a non-https `items.thumbnail_url`. A plain `enqueue` of a known item does not ask the platform again; `enqueue` with `resummarize: true` does, and a fresh thumbnail replaces the stored one (a lookup that finds none leaves it as it was).

## Every summary is your own

Two users who add the same item share one `item_id` and one record of its public details. Summaries are never shared: each user's library holds only what their own runs saved, and adding an item that someone else already summarized queues a run of your own.

`summary_language` (default `en`, read and changed with `get_settings` and `update_settings`) is the language your summaries are written in. `save_summary` fills a summary's `summaryLanguage` from it when the summary leaves it out.

## Who can read and write what

| Table | Signed-in user | Server (service key) |
|---|---|---|
| `library_entries`, `user_settings` | Own rows only, enforced by row-level security | Not used |
| `items` | Read only, and only items in their own library | Reads and writes |
| `item_aliases` | Nothing | Reads and writes |
| `device_tokens` | Own rows only: create, list without `token_hash`, revoke (never un-revoke) | Looks a token up by its hash for `/watch/pending` (`device_pending()`, which only the service role may run) |

A user's token works against the database directly, not only through this server. So a shared row that a user could write is a row any user could forge for everyone. For that reason only the server writes `items`, and only with metadata it looked up itself. Title, creator, duration, language and thumbnail that a user's own run reports are kept inside that user's summary and fill gaps for that user alone; a thumbnail a user reports never becomes the image other users see.

Supabase tokens are not tied to one server: any token from the same Supabase project is accepted here. Row-level security still separates users. Give this product its own Supabase project.

## Run it locally

Needs Docker, the Supabase CLI and uv.

1. Make a local signing key (once). The file is untracked.

   ```bash
   echo '[]' > supabase/signing_keys.json && supabase gen signing-key --algorithm ES256 --append
   ```

2. Start the stack from the repo root. `SUMMARIZER_SITE_URL` is this server's address; Supabase Auth sends the browser to that address plus `/oauth/consent`.

   ```bash
   SUMMARIZER_SITE_URL=http://localhost:8780 supabase start
   ```

   The API is on port 63321 and Postgres on 63322. Migrations are applied on start; `supabase db reset` reapplies them.

3. Create `server/.env` from `.env.example`. `supabase status -o env` prints `PUBLISHABLE_KEY` and `SECRET_KEY` for the two key settings. Keep the file out of git.

4. Start the server.

   ```bash
   cd server && uv run python -m summarizer_mcp
   ```

   Check `http://localhost:8780/health`. The MCP address is `http://localhost:8780/mcp`.

5. Connect a client, for example Claude Code:

   ```bash
   claude mcp add --transport http summarizer http://localhost:8780/mcp
   ```

   Signing in opens the consent page in a browser. Create an account there, then choose Allow.

### Tests

```bash
cd server && uv run pytest
```

Unit tests need nothing. Integration tests need the local stack and `server/.env`; they are skipped when the stack is not reachable. They start the server on a free port, sign two users in through the real OAuth flow, and replace YouTube, podcast feed and Apple Podcasts hosts (and their DNS) with stubs.

### Container

```bash
docker build -t summarizer-mcp server/
```

The image targets linux/amd64, the platform Cloud Run runs. CI builds it and checks that it starts and serves `/health`.

To run the image against the local stack, the container reaches Supabase at a different address than the browser does:

```bash
docker run --rm --read-only --cap-drop ALL --env-file server/.env \
  --add-host host.docker.internal:host-gateway \
  -e SUPABASE_INTERNAL_URL=http://host.docker.internal:63321 \
  -p 127.0.0.1:8780:8780 summarizer-mcp
```

### Reaching the server from claude.ai

claude.ai reads sign-in discovery from `/.well-known/oauth-authorization-server/auth/v1`. Hosted Supabase serves that path; the local stack answers 404. So a test from claude.ai needs a hosted Supabase project, not the local stack.

## Deploying to Google Cloud Run

[`deploy/cloudrun.sh`](deploy/cloudrun.sh) builds the amd64 image, pushes it to Artifact Registry and deploys one public Cloud Run service that scales to zero. Cloud Run terminates HTTPS, so there is no proxy or certificate to run.

```bash
PROJECT=<gcp project id> server/deploy/cloudrun.sh
```

It needs `gcloud` signed in, billing enabled on the project, Docker, and the hosted values in the untracked `server/.env.hosted`. Options are environment variables: `REGION` (default `asia-southeast1`), `SERVICE`, `MIN_INSTANCES` (default 0; 1 keeps one instance warm and is billed around the clock), `MAX_INSTANCES`, `PUBLIC_BASE_URL`.

- The Supabase secret key is stored in Secret Manager and mounted as `SUPABASE_SECRET_KEY`. The service runs as its own service account, which can read that one secret and nothing else.
- Invocations are unauthenticated at Google's side; the server does its own sign-in.
- `PUBLIC_BASE_URL` is the address clients use, and the only Host the server accepts besides localhost: any other Host is answered 421 on every route, before sign-in is checked. It defaults to `https://mcp.podtldr.app`, the domain mapped to the service, so a plain redeploy keeps that address. For a service with no domain mapped yet, pass `PUBLIC_BASE_URL=run.app` to use the service's `run.app` address; map a domain later and run again with `PUBLIC_BASE_URL=https://<domain>`.
- `FORWARDED_ALLOW_IPS=*`: the container is reachable only through Google's front end, whose address is not fixed.
- After the first deploy, set the Supabase project's **Site URL** to the same address (step 4 below).

### Cold start

With `MIN_INSTANCES=0` the first request after about 15 idle minutes waits for a new instance, and Claude's connector gives up on sign-in discovery after 10 seconds. The container itself starts in about 0.6 s; nearly all of the wait is Python importing about a thousand modules, because every file read goes through Cloud Run's sandbox and costs milliseconds (about 6 ms per module there, 0.4 ms on a laptop). So the image build runs [`deploy/zip_imports.py`](deploy/zip_imports.py), which packs the standard library and the pure-Python packages into two zip archives that Python imports from directly. Packages with compiled extensions, `certifi`, `summarizer_mcp` itself and all `*.dist-info` metadata stay ordinary files.

Measured on 4 Dec 2026 in `asia-southeast1` (1 vCPU, 512 MiB, startup CPU boost, first-generation environment), one `GET /health` per revision, each after its instance had been gone for 30 minutes or more:

| Image | Cold requests | Median | Worst |
| --- | --- | --- | --- |
| Before (files) | 6 | 7.5 s | 9.2 s |
| After (zip archives) | 6 | 4.1 s | 4.8 s |

The same comparison on Python 3.13, twelve requests each, gave 6.9 s and 9.9 s before, 3.7 s and 4.8 s after. A request that arrives a minute or two after an instance shut down is faster than these (3.6 s before the change), because the host still has the image cached; measure after a long idle. If the start ever creeps back towards 10 seconds, `MIN_INSTANCES=1` removes it at the cost of one always-on instance.

Cloud Run domain mappings are a preview feature that Google does not recommend for production; they need the domain verified in Search Console and a DNS record with any CDN proxy off.

## Hosted Supabase settings

Verified on 4 Dec 2026 against a new hosted project, with this server running on the owner's machine. A confirmed throwaway user signed in through the hosted OAuth flow (client registration, authorization, consent, token) and called every tool on a real YouTube link; a tampered token was refused; the same token could read its own rows directly and could not write `items`. The user and its rows were deleted afterwards. Not verified on hosted: the consent page's own sign-up with a confirmation email, the two-user tests, and the server at a public address.

1. **A project of its own**, for the reason given above.
2. **Schema**: `supabase link --project-ref <ref>` then `supabase db push --remote`. A signed-in CLI needs no database password.
3. **Authentication → OAuth Server**: enable the OAuth 2.1 server. Set **Authorization Path** to `/oauth/consent`. Allow dynamic client registration (the local setting is `allow_dynamic_registration = true`); MCP clients register themselves.
4. **Authentication → URL Configuration → Site URL**: this server's public address, for example `https://summarizer.example.com`. Supabase joins it with the authorization path to find the consent page. A new project starts with `http://localhost:3000`; until this is changed, a test server must run on that port.
5. **Authentication → Signing Keys**: the new project signed with ES256 without any change. If a project signs with HS256, this server rejects its tokens; switch to an asymmetric key. For RS256, set `SUPABASE_JWT_ALG=RS256`.
6. **Authentication → Sign In / Providers → Email**: email sign-in on. "Confirm email" is on by default, so a new account must open the emailed link before it can sign in; the consent page says so.
7. **Authentication → Sign In / Providers → Google** (optional): turns on "Continue with Google" on the consent page. The Google OAuth web client lives in Google Cloud project `tldr-podcasts` (**Google Auth Platform → Clients → "Supabase Auth (PodTLDR)"**); its authorized redirect URIs are this project's callback `https://<ref>.supabase.co/auth/v1/callback` and the local stack's `http://127.0.0.1:63321/auth/v1/callback`. Put its client ID and secret in the provider form. Google returns the browser to the consent page itself; Supabase accepts that address because it is on the Site URL's host. While the Google app's **Audience** is "Testing", only the listed test users can sign in; publish it to let anyone in.
8. **Server environment**: `SUPABASE_URL=https://<ref>.supabase.co`, the project's publishable key, its secret key, and `PUBLIC_BASE_URL`. Leave `SUPABASE_INTERNAL_URL` unset. `supabase projects api-keys` masks the secret key unless `--reveal` is passed; a masked key is answered with "Invalid API key". Keep hosted values in an untracked file such as `server/.env.hosted`.

Then confirm: `https://<ref>.supabase.co/.well-known/oauth-authorization-server/auth/v1` answers 200; an unauthenticated `POST /mcp` answers 401 with a `resource_metadata` address; one client can sign in and call `list_queue`.

**Redirect URLs**: the MCP sign-in needs no entries under **URL Configuration → Redirect URLs**. Each MCP client registers its own return address when it registers (Claude Code: `http://localhost:<port>/callback`; claude.ai: its own callback), and Supabase checks the address against that registration, exactly. The allow-list applies only to the consent page's own Google sign-in, which returns to the Site URL's host and so is allowed already. Checked on 5 Dec 2026: a client registered with a localhost callback was sent straight to `/oauth/consent`, and Claude Code 2.1.336 (`claude mcp login`) reached the consent page against `mcp.podtldr.app`; the same day a full `claude mcp login` sign-in completed and the client called the tools, with no allow-list entries.

## Layout

```
server/
  src/summarizer_mcp/
    app.py         tools, consent and health routes, sign-in
    store.py       database calls through PostgREST
    models.py      input and output shapes, summary normaliser
    resolver/      link providers: youtube, podcast feeds, apple podcasts (through the feed), planned platforms (matching only)
    static/        consent page; supabase-js 2.120.0 and the Geist 5.3.0 fonts vendored from npm, not loaded from a CDN
  tests/unit/           resolver and validation
  tests/integration/    two users against the local stack
supabase/
  config.toml      local stack
  migrations/      schema, row-level security, queue functions
```

### Adding a platform

Write a provider with a pure `match(url)` that returns the platform id and canonical URL, and an async `resolve(match, http)` that returns title, creator and, where the platform gives them, duration, language, `thumbnail_url` (an https link to the cover art; the server drops any other scheme) and aliases. The planned providers in `resolver/planned.py` note where each platform's artwork comes from. Set `resolvable = True` and add it to `default_registry()`. Aliases are other platform-and-id pairs for the same item; the store points them at one record. Store an alias only when its source can be trusted to name that item (a platform's own catalog, not a document anyone can publish).

A platform whose links stand for an item on another platform (Apple Podcasts episodes are feed episodes) sets `stored_elsewhere = True` and returns that item's match in `ItemMetadata.stored_as`, with its own id among the aliases; see `resolver/apple.py`. Once such a link is stored, `ensure_item` refreshes its item through the item's own key and never resolves the link again. `enqueue` stores the item under `stored_as`, and refuses the link when `resolve` cannot name one, rather than store an item the plugin cannot process; `resolve_link` raises the same reason. The key must be one the platform cannot misattribute: shared items are renamed by whatever metadata comes with them, so store under a key whose metadata comes from its own source (a feed episode described by its feed), or with no metadata at all (an audio file someone else may own). Fetch through `netguard.safe_fetch` with a short `deadline`, even for a fixed host, and raise `ItemNotFound` when the platform says there is no such item, `ResolveError` when it cannot be asked or the item cannot be used, with a message a user can read.

| Platform | Provider | Resolves | Item stored as |
|---|---|---|---|
| YouTube | `youtube.py` | yes (oEmbed) | `youtube`, video id |
| Podcast feed | `feed.py` | yes (the feed) | `podcast`, `<feed>#guid=<guid>` or the audio link |
| Apple Podcasts | `apple.py` | yes (iTunes lookup, then the feed) | the feed episode, alias `apple_podcasts:<episode id>` |
| Xiaoyuzhou, Bilibili, Spotify | `planned.py` | no, links are recognised only | — |
