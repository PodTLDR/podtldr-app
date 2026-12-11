# podtldr.app homepage

The public homepage at `https://podtldr.app`: what Pod TLDR is, how to install it, and links to the privacy policy, terms, repository and contact address. Google needs it before the sign-in app can leave Testing (issue #6).

The copy follows [`docs/marketing/home-page-copy.md`](../docs/marketing/home-page-copy.md); change it there first. Plain HTML and CSS with one small script (`samples.js`, which rotates the sample summaries; without it the first sample shows on its own), and no build step. Cloudflare Pages serves this folder as is.

| File | What it is |
|---|---|
| `index.html` | The page. |
| `404.html` | The not-found page. Without a top-level `404.html`, Cloudflare Pages treats the folder as a single-page app and serves `index.html` for every unknown path, `/robots.txt` included. |
| `robots.txt` | Allows every crawler, AI search crawlers included, and points to the sitemap. |
| `sitemap.xml` | The one page; bump its `lastmod` when the copy changes. |
| `style.css` | Its styles. The tokens are copies of `design/tokens.css`, checked by `tests/plugin/test_design_tokens.py`. |
| `fonts/` | Geist and Geist Mono (Latin, variable weight, SIL Open Font License), copies of the server's `static/vendor/` files. |
| `samples.js` | Rotates the three sample summaries in the hero: dots to pick one, pauses on hover or focus, and stays still for reduced motion. |
| `thumb-*.svg` | Original thumbnails for the sample summaries (not real channels); only `thumb-rates.svg` is clickbait-style. |
| `favicon.svg`, `favicon.ico` | Copies of `design/logo.svg` and the server's `favicon.ico`. |
| `_headers` | Security headers and font caching. |
| `_redirects` | `/privacy` and `/terms` go to the server's pages on `mcp.podtldr.app`. |

The name on the page is **Pod TLDR**, the server's `SERVICE_NAME` and the name shown on the consent page. The Google sign-in app's name must match it exactly.

To look at it locally:

```
python3 -m http.server -d site 8000
```

and open `http://localhost:8000`. (`_headers` and `_redirects` only take effect on Cloudflare.)

## Publishing (manual, once)

### 1. Cloudflare Pages

1. Cloudflare dashboard → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**, and pick `PodTLDR/podtldr-app`.
2. Production branch `main`. Framework preset **None**, build command empty, build output directory `site`. Under **Build watch paths** (Settings → Build), include only `site/*` so other changes don't redeploy it.
3. Project → **Custom domains** → **Set up a custom domain**: `podtldr.app`. The zone is already on Cloudflare, so it adds the record itself.
4. Add `www.podtldr.app` as a second custom domain on the same project (so it gets a certificate and a DNS record), then redirect it to the apex: zone `podtldr.app` → **Rules** → **Redirect Rules** → **Create rule** → template **Redirect from WWW to root**, or by hand: when hostname equals `www.podtldr.app`, dynamic redirect to `concat("https://podtldr.app", http.request.uri.path)`, status 301, preserve query string. (Pages' `_redirects` matches paths only, not hosts, so this can't live in this folder.)
5. Let AI search crawlers in. In the zone's bot settings (Security → Bots, or AI Crawl Control on newer dashboards), make sure AI crawlers aren't blocked and that a managed robots.txt, if turned on, doesn't disallow them. Blocking OAI-SearchBot or PerplexityBot keeps the page out of ChatGPT search and Perplexity answers; blocking only training crawlers (GPTBot, Google-Extended) doesn't affect live answers.
6. Check: `https://podtldr.app` shows the page, `https://podtldr.app/robots.txt` shows the file above (not the page), `https://podtldr.app/nope` answers 404, `https://www.podtldr.app/x` answers 301 to `https://podtldr.app/x`, and `https://podtldr.app/privacy` answers 301 to `https://mcp.podtldr.app/privacy`.

### 2. The server

Deploy the server (see `server/README.md`) so `https://mcp.podtldr.app/` answers 301 to `https://podtldr.app` (setting `HOMEPAGE_URL`, default `https://podtldr.app`).

### 3. Google Cloud (project `tldr-podcasts`)

1. **Google Auth Platform → Branding**: app name `Pod TLDR`; app homepage `https://podtldr.app`; privacy policy `https://mcp.podtldr.app/privacy`; terms of service `https://mcp.podtldr.app/terms`; confirm `podtldr.app` is under **Authorised domains**.
2. If Google asks, verify ownership of `podtldr.app` in [Google Search Console](https://search.google.com/search-console) (a Domain property, verified with a DNS TXT record added in Cloudflare).
3. **Google Auth Platform → Audience**: **Publish app** (Testing → In production). Pod TLDR asks only for email and basic profile, so no security review should be needed; the brand check for showing the name and logo may take a few days.
4. Check: a Google account that is not on the test-user list can sign in on the consent page.
