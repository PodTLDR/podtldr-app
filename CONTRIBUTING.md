# Contributing

Thanks for helping. Bug reports, fixes and new link providers are all welcome.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md), never in a public issue.

## What lives where

| Path | What it is |
|---|---|
| `plugins/pod-tldr/` | The Claude Code plugin: the `summarize`, `run-queue` and `library-setup` skills, the transcript script, and the queue watcher (`watcher/pod_tldr_watch.py`) |
| `design/` | The design system: color and font tokens (`tokens.css`), the logo, and the rules every page follows (`README.md`) |
| `summary-page/` | The library page (`index.html`), which `/library-setup` downloads from the plugin version's Git tag and publishes as a claude.ai artifact. It stays out of the plugin, which may ship no HTML |
| `server/` | The remote MCP server (Python, FastMCP). See [server/README.md](server/README.md) |
| `supabase/` | The server's database: local stack config and migrations |

## Before you start

For anything bigger than a small fix, open an issue first so we can agree on the approach before you write it.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Git. Server work against the database also needs Docker and the Supabase CLI.

```bash
git clone https://github.com/PodTLDR/podtldr-app.git
cd podtldr-app
uvx pre-commit install          # runs ruff, gitleaks and file checks on every commit
cd server && uv sync            # server dependencies, including dev tools
```

To try the plugin from your clone, run `/plugin marketplace add ./podtldr-app` in Claude Code, then `/plugin install pod-tldr@pod-tldr`.

## Checks

CI runs all of these on every pull request. Run the ones your change touches before you push.

```bash
uvx pre-commit run --all-files  # lint, format, secret scan
cd server
uv run mypy                     # type check
uv run pytest tests/unit        # unit tests, need nothing else
uv run pytest tests/integration # need the local Supabase stack, see server/README.md
cd ..
uv run --no-project --with pytest pytest tests/plugin  # plugin script and page checks
```

If you change `server/pyproject.toml`, run `uv lock` and commit `uv.lock`; CI fails when the lock file is out of date.

## Making changes

- Keep a pull request to one change. Separate refactors from behaviour changes.
- Add or update tests with any change to the server or the transcript script.
- Database changes go in a new file in `supabase/migrations/`. Never edit a migration that is already on `main`.
- Every table a signed-in user can reach needs row-level security. Explain the policy in the pull request.
- Update the README that describes what you changed.
- Never commit secrets, `.env` files or real project ids. Use `.env.example` for new settings.

## Releasing the plugin

The library page (`summary-page/index.html`) is not shipped in the plugin: `/library-setup` downloads it from the Git tag `pod-tldr-v<version>`, so each plugin version gets the page it was tested with. To release a new plugin version:

1. Bump `version` in `plugins/pod-tldr/.claude-plugin/plugin.json`.
2. Change the tag in the page URL in `plugins/pod-tldr/skills/library-setup/SKILL.md` to match. If the page changed, also put its new SHA-256 (`sha256sum summary-page/index.html`) in that skill. `tests/plugin/test_page_manifest.py` fails until both agree.
3. Merge. Once the `Test` workflow passes on the merge commit, the `Plugin tag` workflow tags it `pod-tldr-v<version>` and checks the URL answers. Until then (a few minutes), `/library-setup` on the new version can't fetch the page. If the tests fail on `main`, no tag is made: fix `main`, or run `Plugin tag` by hand once it is green.

A change to the page needs a version bump too: tags never move, and CI fails when the page differs from the current version's tag.

## Commits and pull requests

- Write commit subjects in the imperative, capitalised, with no trailing period: "Add a Bilibili provider", not "added bilibili provider."
- Fill in the pull request template. Link the issue it closes.
- Pull requests are squash-merged, so the title becomes the commit subject on `main`.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
