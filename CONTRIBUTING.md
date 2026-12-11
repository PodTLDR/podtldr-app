# Contributing

Thanks for helping. Bug reports, fixes and new link providers are all welcome.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md), never in a public issue.

## What lives where

| Path | What it is |
|---|---|
| `plugins/pod-tldr/` | The Claude Code plugin: the `summarize`, `run-queue` and `library-setup` skills, the transcript script, the queue watcher (`watcher/pod_tldr_watch.py`) and the library page (`page/index.html`) |
| `design/` | The design system: color and font tokens (`tokens.css`), the logo, and the rules every page follows (`README.md`) |
| `summary-page/` | A link to the library page in the plugin, which `/library-setup` publishes as a claude.ai artifact |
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

## Commits and pull requests

- Write commit subjects in the imperative, capitalised, with no trailing period: "Add a Bilibili provider", not "added bilibili provider."
- Fill in the pull request template. Link the issue it closes.
- Pull requests are squash-merged, so the title becomes the commit subject on `main`.
- Area labels (`area:plugin`, `area:server`, `area:db`, `area:site`) are added automatically from the paths you change. A maintainer adds `breaking` by hand when a change breaks something for users or for older plugin versions.

## Releases

The site deploys from `main`; the server, database and plugin are released by a maintainer. Plugin changes reach existing installs only when a release bumps the plugin's version, but new installs get `main` straight away, so `main` must always be installable. See [docs/RELEASING.md](docs/RELEASING.md) for the whole process and the compatibility rules a change must follow.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
