## What and why

<!-- What does this change, and why? Link the issue: "Closes #123". -->

## How it was tested

<!-- Commands you ran and what you checked by hand. -->

## Checklist

- [ ] `uvx pre-commit run --all-files` passes
- [ ] Tests added or updated for server or script changes, and `uv run pytest` passes
- [ ] New database changes are in a new migration file, with row-level security on any table users can reach
- [ ] READMEs updated where behaviour or setup changed
- [ ] No secrets, `.env` files or real project ids in the diff
