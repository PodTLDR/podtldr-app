# Releasing

How a change gets from an issue to users, and how to cut a plugin release.

## From issue to `main`

1. **Issue.** Bugs and features start as an issue. Triage it: confirm it, label it (`bug`, `enhancement`, ...), and agree the approach before anyone writes much code.
2. **Pull request.** Fill in the template and write `Closes #N`. CI must pass. Area labels (`area:plugin`, `area:server`, `area:db`, `area:site`) are added automatically from the changed paths; add `breaking` by hand when the change breaks something for users or for older plugin versions.
3. **Merge.** Pull requests are squash-merged, so the title becomes the commit subject on `main` and the line in the release notes.

## What ships when

| Part | Ships |
|---|---|
| Site (`site/`) | Cloudflare Pages deploys it from `main` on every merge. |
| Server (`server/`) | When someone runs `server/deploy/cloudrun.sh`. An automated deploy is planned. |
| Database (`supabase/migrations/`) | When someone runs `supabase db push`, before the server that needs it. |
| Plugin (`plugins/pod-tldr/`) | Existing installs update only when `version` in `plugins/pod-tldr/.claude-plugin/plugin.json` changes. New installs get `main` as it is. |

The marketplace serves the plugin straight from `main`, so a plugin change on `main` reaches every new install at once and existing installs at the next release. **`main` must always be installable.**

## Cutting a plugin release

1. Open a pull request that bumps `version` in `plugins/pod-tldr/.claude-plugin/plugin.json`:
   - patch (`0.7.1` → `0.7.2`): fixes only;
   - minor (`0.7.1` → `0.8.0`): new features;
   - major (`0.7.1` → `1.0.0`): a change that breaks something for users.
2. Merge it.
3. Tag the merge commit and push the tag:

   ```bash
   git fetch origin main
   git tag vX.Y.Z <sha of the bump commit>
   git push origin vX.Y.Z
   ```

4. The [Release workflow](../.github/workflows/release.yml) checks that the tag matches `plugin.json` at that commit and that the commit is on `main`, then creates the GitHub release with notes generated from the merged pull requests, grouped by label ([`.github/release.yml`](../.github/release.yml)). Edit the notes on GitHub if they need it; re-running the workflow leaves an existing release alone.
5. Comment "Released in vX.Y.Z" on the issues the release fixes.

If the tag is wrong, the workflow fails and creates nothing: delete the tag (`git push origin :vX.Y.Z`), fix it, and push it again.

## Compatibility rules

Released plugin versions keep running against the live server for as long as people have them installed.

- **Server before plugin.** Deploy the server a plugin change needs before releasing that plugin version.
- **MCP tools are an API.** Never remove or rename an MCP tool, or remove, rename or make stricter one of its parameters, while a released plugin version still calls it. Add the new tool or parameter, release the plugin that uses it, and remove the old one only once nothing calls it.
- **Migrations are expand/contract and forward-only.** A migration must work with both the server that is running and the next one: add columns and tables first, switch the server over, and drop the old ones in a later migration. Never edit a migration that is on `main`.

## Rolling back

- **Server:** send all traffic to the previous Cloud Run revision:

  ```bash
  gcloud run revisions list --service SERVICE --region REGION
  gcloud run services update-traffic SERVICE --region REGION --to-revisions=REV=100
  ```

  The next deploy sends traffic to the new revision again.
- **Database:** write a new migration that undoes the change. Migrations are never reverted in place.
- **Plugin:** a released version cannot be withdrawn. Revert the change on `main` and release a patch version.

## Security fixes

Follow [SECURITY.md](../SECURITY.md): the report comes in as a private security advisory. Fix it in the advisory's temporary private fork, not in a public pull request. Merge the fix, deploy the server and database if they are affected, release a patch plugin version if the plugin is, and then publish the advisory with the fixed version.

## First releases

There are no tags yet. Tag the commits that bumped the plugin's version so far, one at a time and in this order, letting the Release workflow finish between them, so each release's notes start where the previous one ended:

| Tag | Commit |
|---|---|
| `v0.6.0` | `ba14eaf` (#3) |
| `v0.7.0` | `472bf38` (#19) |
| `v0.7.1` | `d4a2048` (#27) |

The notes for `v0.6.0` have no earlier tag to start from, so they cover the whole history before it.
