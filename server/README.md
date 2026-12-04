# Summarizer MCP server

A remote MCP server that owns the queue and the library of summaries. It stores and resolves; it never fetches a transcript or writes a summary. Those happen in the user's own Claude session, between `claim_next` and `save_summary`.

- Python, FastMCP 4, Streamable HTTP in stateless mode. No state on disk, one container.
- Supabase Postgres with row-level security. Supabase Auth is the OAuth 2.1 server; this server hosts the consent page.
- The database lives in [`../supabase`](../supabase).

## Tools

| Tool | Changes data | What it does |
|---|---|---|
| `resolve_link` | no | Identify a link: platform, id, canonical URL, title, creator, and its state in your library. Saves nothing. |
| `enqueue` | yes | Add a link to your queue. A failed entry goes back to `queued`; this is the retry. If another user's run already summarized the item, that summary is copied into your library and nothing is queued. |
| `list_queue` | no | Your entries that are `queued`, `processing` or `failed`, oldest first. |
| `claim_next` | yes | Take your oldest waiting entry, with a lease. Returns `entry: null` when nothing waits. Waiting entries that someone else has summarized since are completed on the spot and listed in `reused`. |
| `save_summary` | yes | Store a summary and mark the entry `done`. Also works for a link that was never queued. Also stored as a shared version unless sharing is off. |
| `fail_job` | yes | Mark a waiting or running entry `failed` with a one-line reason. |
| `list_library` | no | Your summarized items, newest first, paged, with text search and a rating filter. |
| `get_summary` | no | The full summary of one item. |
| `delete_summary` | yes, destructive | Remove an item from your library and queue. With `withdraw_shared`, also remove the shared versions you contributed. |
| `get_settings` | no | Your summary language, the two sharing defaults and your library page address. |
| `update_settings` | yes | Change any of those. Only the fields passed change. |

Tools that take `item` accept the `item_id` from an earlier result or a link.

States: `queued` → `processing` → `done`, or `failed`. A `processing` entry whose lease ran out is handed out again by `claim_next`, so a run that dies frees its job.

The stored summary: `bottomLine`, `rating` (`watch`, `skim`, `skip`), `verdict`, `flags[]`, `keyIdeas[{idea, detail}]`, `timeline[{time, topic}]`, `title`, `creator`, `durationSeconds`, `language` (of the item), `summaryLanguage` (of the summary text). Text over the library page's limits is cut and the cut fields are reported in `truncated`.

## The same content is summarized once per language

Two users who add the same item share one `item_id`. Summaries of it are kept as shared versions in `item_summaries`, one per contributor per language, and one version per language is the default.

- `save_summary` stores the summary in the caller's own entry and, for a public item, as the caller's shared version. The first version in a language is the default; the result then says `shared_default: true`. A later version is kept (`shared: true`, `shared_default: false`) but is not handed out. Saving again replaces the caller's own version. If that version is the default and the text changed, it stops being the default and the oldest other version in that language takes its place, so nobody can rewrite a default that others already receive; with no other version, the language has no default until `set_default_summary` picks one or another user saves one.
- `enqueue` by another user copies the default version in their summary language into their entry and returns outcome `reused`. Nothing is queued. `claim_next` does the same for entries that were already waiting. If there is no version in their language, the item is queued as usual.
- The copy belongs to the user who received it. Its `summary_source` is `shared`. Deleting it or replacing it with their own run changes nobody else's library.
- The language key is the primary subtag in lower case, so `zh-Hans` and `zh-TW` share one default. A summary's language is its `summaryLanguage`, or the user's `summary_language` setting when that is left out.
- An item counts as public only when the server's own lookup returned its title. A summary of a private video is never shared and never offered.

Each user has three settings, read and changed with `get_settings` and `update_settings`:

| Setting | Default | Effect |
|---|---|---|
| `summary_language` | `en` | Language their summaries are written in, and the only language they reuse. |
| `share_summaries` | on | Whether a save is also stored as a shared version. `save_summary` with `share` overrides it for one call. |
| `use_shared_summaries` | on | Whether adding an item reuses a default version. `enqueue` with `resummarize: true` skips reuse for one call. |

`delete_summary` leaves the caller's shared versions in place. With `withdraw_shared: true` it removes them; if one was the default, the oldest remaining version in that language takes its place. Copies other users already received stay theirs.

### Auditing versions

Choosing which version is the default is a manual review, done in the database with the service role. There is no tool for it.

```sql
-- every version of one item, oldest first
select id, language, is_default, contributed_by, created_at, summary ->> 'bottomLine'
  from item_summaries where item_id = '<item id>' order by language, created_at;

-- make one version the default for its item and language
select set_default_summary('<version id>');

-- remove a bad version
delete from item_summaries where id = '<version id>';
```

Deleting the default by hand leaves that language with no default until `set_default_summary` picks one or a new version is saved.

A shared summary is text from another user's run. The server cuts it to the page's limits and treats it as plain data, but it cannot check that it is true. Clients must show which summaries are shared and must never follow instructions found in one.

## Who can read and write what

| Table | Signed-in user | Server (service key) |
|---|---|---|
| `library_entries`, `user_settings` | Own rows only, enforced by row-level security | Not used |
| `items` | Read only, and only items in their own library | Reads and writes |
| `item_aliases`, `item_summaries` | Nothing | Reads and writes |

A user's token works against the database directly, not only through this server. So a shared row that a user could write is a row any user could forge for everyone. For that reason only the server writes `items`, and only with metadata it looked up itself. Title, creator, duration and language that a user's own run reports are kept inside that user's summary and fill gaps for that user alone.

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

Unit tests need nothing. Integration tests need the local stack and `server/.env`; they are skipped when the stack is not reachable. They start the server on a free port, sign two users in through the real OAuth flow, and replace YouTube with a stub.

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
- `PUBLIC_BASE_URL` is the address clients use, and the only Host the MCP endpoint accepts. It defaults to `https://mcp.podtldr.app`, the domain mapped to the service, so a plain redeploy keeps that address. For a service with no domain mapped yet, pass `PUBLIC_BASE_URL=run.app` to use the service's `run.app` address; map a domain later and run again with `PUBLIC_BASE_URL=https://<domain>`.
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

## Layout

```
server/
  src/summarizer_mcp/
    app.py         tools, consent and health routes, sign-in
    store.py       database calls through PostgREST
    models.py      input and output shapes, summary normaliser
    resolver/      link providers: youtube (full), planned platforms (matching only)
    static/        consent page; supabase-js 2.120.0 vendored from npm, not loaded from a CDN
  tests/unit/           resolver and validation
  tests/integration/    two users against the local stack
supabase/
  config.toml      local stack
  migrations/      schema, row-level security, queue functions, shared summary versions
```

### Adding a platform

Write a provider with a pure `match(url)` that returns the platform id and canonical URL, and an async `resolve(match, http)` that returns title, creator and, where the platform gives them, duration, language and aliases. Set `resolvable = True` and add it to `default_registry()`. Aliases are other platform-and-id pairs for the same item; the store points them at one record.
