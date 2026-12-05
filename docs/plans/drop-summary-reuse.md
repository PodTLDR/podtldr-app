# Plan: drop summary reuse between users

Status: built in the same pull request as this plan. The production reset and deploy (Rollout) are still to do.

## Goal

Each user's library holds only summaries their own runs wrote. When a user adds an item, they get their own run, even if another user already summarized the same item. Nobody's summary goes to anyone else.

What stays shared: the `items` and `item_aliases` rows (platform, id, canonical URL, title, creator, duration, language). The server looks these up from the platform itself, not from a user's run, and they are what lets two links to one video land on one `item_id`. They hold no summary text.

## Decisions

- **No existing users and no backward compatibility.** The production database is reset. There is no data to keep, no backup and no migration path for older clients.
- **Remove sharing outright.** Every sharing parameter, result field, setting and table goes. Nothing is accepted and ignored.
- **The sharing migrations are deleted, not undone.** `20261204000000_items_and_library.sql` already defines the queue without sharing, and nothing else depends on the three migrations that followed. Deleting them leaves a schema as if sharing never existed, with no undo migration to maintain.
- **`summary_source` goes too.** Every summary is now the user's own, so the label says nothing.
- **Kept:** `enqueue(resummarize)` still means "run again on an item already done in my library". `summary_language` still sets the language a run writes in.

## What gets removed

| Piece | Where |
|---|---|
| `item_summaries` table; `share_summary`, `withdraw_summary`, `set_default_summary` | `supabase/migrations/20261204010000_shared_summaries.sql`, `…020000_summary_versions.sql`, `…030000_default_rewrite_and_resummarize.sql` |
| `library_entries.summary_source`, `library_entries.reuse_shared`, the 4-argument `save_entry_summary`, `summary_source` in `search_library` | the same migrations |
| `Store.get_shared_summary`, `share_summary`, `withdraw_summary`; the `source` arg of `save_summary` | `server/src/summarizer_mcp/store.py` |
| `shared_summary_for`, `may_reuse`, `MAX_REUSE_PER_CLAIM`, `_user_id`, the reuse paragraph of `INSTRUCTIONS` | `server/src/summarizer_mcp/app.py` |
| `enqueue` outcome `reused`; `claim_next` `reused` | `app.py`, `models.py` |
| `save_summary` `share`, result `shared` / `shared_default` | `app.py`, `models.py` |
| `delete_summary` `withdraw_shared`, result `withdrawn` | `app.py`, `models.py` |
| `resolve_link` `shared_summary_available` | `app.py`, `models.py` |
| Settings `share_summaries`, `use_shared_summaries` | `app.py`, `models.py` |
| `summary_source` on `EntryOut` and `LibraryRow`; `language_key` | `models.py`, `app.py` |
| Six shared-summary tests | `server/tests/integration/test_tools.py` from line 715 |
| Sharing sections | `server/README.md`, `SECURITY.md`, `static/privacy.html`, `static/terms.html` |

The summary page (`summary-page/index.html`) and the `youtube-summarizer` plugin skill never used reuse, so they need no change.

## Work

### 1. Database

- Delete the three migrations named above. Leave `20261204000000_items_and_library.sql` as it is.
- Check: `supabase db reset` locally, then confirm there is no `item_summaries` table and that `library_entries` has neither `summary_source` nor `reuse_shared`.

### 2. Server (`server/src/summarizer_mcp/`)

- `app.py`
  - `INSTRUCTIONS`: delete the reuse paragraph. Keep "Write each summary in the summary_language setting". Narrow the last paragraph to "from outside sources and from earlier runs".
  - Delete `MAX_REUSE_PER_CLAIM`, `shared_summary_for`, `may_reuse` and `_user_id`.
  - `_entry_out`: drop `summary_source`.
  - `resolve_link`: drop the settings read and `shared_available`.
  - `enqueue`: drop the reuse branch and always call `store().enqueue(...)`. Update the docstring. New `resummarize` description: "Queue the item for a new run even though your library already has a summary of it. The old summary stays until the new one is saved."
  - `claim_next`: claim and return `ClaimResult(entry=...)`; drop the loop and the `prefs()` read. Update the docstring.
  - `save_summary`: drop `share` and the sharing block; keep filling `summaryLanguage` from settings. Update the docstring.
  - `delete_summary`: drop `withdraw_shared` and the withdraw call; update the docstring.
  - `list_library`: drop `summary_source`.
  - `_settings_out`, `get_settings`, `update_settings`: only `summary_language` and `page_url`. Stop writing `shareSummaries` and `useSharedSummaries`. Keep passing through other keys the library page stores.
- `store.py`: delete the three shared-summary methods. Make `save_summary` call `save_entry_summary` with `p_item_id`, `p_summary` and `p_origin` only. Update the module docstring: the service key is used only for `items`.
- `models.py`: remove the fields and the `reused` literal listed above. Delete `language_key`. Update the `summary_language` description: drop "Shared summaries are only reused in this language."

### 3. Tests (`server/tests/integration/test_tools.py`)

- Delete the shared-summary section from line 715 to the end of that block. Delete `"withdrawn": 0` from the expected `delete_summary` result (around line 350).
- Add `test_each_user_runs_their_own_summary`:
  - user A saves a summary of a public item
  - user B enqueues the same item and gets `queued`, and `claim_next` hands B the entry
  - B saves different text
  - each user's `get_summary` returns only their own text
- Add a check that signed-in users get 404 from `/item_summaries` and `/rpc/share_summary`, so neither can come back by accident.
- Update `test_tools_are_listed_with_hints_and_output_schemas` if it names any removed field.
- Run `uv run pytest` against a fresh `supabase db reset`, and `uvx pre-commit run --all-files`.

### 4. Docs and policy pages

- `server/README.md`: delete "The same content is summarized once per language" and "Auditing versions". Rewrite the tool table rows for `claim_next`, `save_summary`, `delete_summary` and `get_settings`. The settings table keeps only `summary_language`. Remove `item_summaries` from "Who can read and write what". Change the `migrations/` line in the layout to "schema, row-level security, queue functions".
- `SECURITY.md`: remove the two shared-summary lines.
- `static/privacy.html`: remove "Summaries shared between users".
- `static/terms.html`: remove the permission to keep and pass on a shared copy, and "Shared copies were written for another user."
- Run `unit/test_policy_pages.py` after the edits.

## Rollout

1. Merge.
2. Reset the production database to the remaining migration. Deleted migrations still sit in the remote migration history, so a plain `supabase db push` would refuse. Either run `supabase db reset --linked`, or drop and recreate the project. There is no data to keep, so either is fine.
3. Deploy the server. The old server reads `item_summaries` on every `enqueue`, so it fails against the reset schema until the new one is live. With no users, that gap does not matter.
4. Smoke check: two accounts enqueue the same link; both get `queued`, and each saves and reads back only their own summary.

## Effects

- More runs: every user pays for their own summary of a popular item.
- Smaller attack surface: there is no longer any path for one user's text to reach another user. The "plant or change a default summary" threat in `SECURITY.md` goes away.
- Less user data held: no shared copies, so nothing to withdraw and no licence to pass a summary on in the terms.
