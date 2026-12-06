# Security policy

## Reporting a vulnerability

Report vulnerabilities privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue, pull request or discussion for a security problem.

Include what is affected (the MCP server, the database migrations, the Claude Code plugin or the summary page), how to reproduce it, and what an attacker could do with it. You should get a first reply within 7 days.

## Supported versions

Only the latest commit on `main` is supported. Fixes are not backported.

## Scope

In scope:

- `server/`: authentication, the consent page, Host checks, and anything that lets one user read or change another user's queue, library or settings.
- `supabase/migrations/`: row-level security and the database functions. A signed-in user's token reaches the database directly, so a policy gap is a vulnerability even when the server never calls the affected table.
- `plugins/pod-tldr/`: anything that makes the plugin run commands or write files it should not, including the queue watcher (`watcher/pod_tldr_watch.py`) and the commands it lets a headless run use.
- Device tokens and `GET /watch/pending`: a device token must read nothing but its owner's pending count, and must stop working once revoked.

Out of scope:

- Reports that need a leaked Supabase secret key or a compromised Google Cloud project.
- Summary text that is wrong or misleading.
- Missing hardening headers on pages that hold no data.

## Secrets

Device tokens (`ptd_…`) are stored on the server only as SHA-256 hashes and on the user's computer in `~/.config/pod-tldr/token`, mode 0600. A leaked device token reveals how many links its owner has waiting and nothing else; revoke it with `revoke_device_token` or by removing the watcher in `/library-setup`.

The server's Supabase secret (service role) key bypasses row-level security. It belongs in an untracked `.env` file or in Secret Manager, never in the repository. CI runs gitleaks on every pull request and push to `main`. If you find a credential in this repository or its history, report it as above.
