# Updating Shortshot-minus from the original

The original is `groovy2312/PS5_Longshot_Plus` (branch `LongShot-Plus-Stable`). This fork's own work is small, so updates
are mostly automatic:

| Fork's own | Where |
|---|---|
| Title art and its tool | `ps5/art/`, `ps5/tools/customize_art.py`, `docs/CUSTOM_ART.md` |
| Builder hooks for the art | `ps5/builder/pipeline.py` (`DEFAULT_ART`, `--art`, `--no-art`), `ps5/builder/package.py` (`art_files`, `icon_png`, `--art`) |
| Workflows | `.github/workflows/builder-release.yml` (art job, `release` branch makes a release), `sync-upstream.yml` |
| README | the fork notice at the top |

## From GitHub

Actions > **Sync upstream** > Run workflow. The first run links this fork's history with the original's (files unchanged), then merges what
the original changed since. It pushes the branch `sync/upstream` and opens a pull request; merge it into `main`.
GitHub does not let a workflow change files under `.github/workflows`: if the original changed those, the push is refused and
the run says so; use the PC way below.

## On your PC (conflicts, or workflow changes)

```
git clone https://github.com/GotZe9011/Shortshot-minus && cd Shortshot-minus
git remote add upstream https://github.com/groovy2312/PS5_Longshot_Plus.git
git fetch upstream
# first time only, links the histories (files unchanged):
git merge -s ours --allow-unrelated-histories -m "Link history with the original" bf8265747297ae1381ef5264037fdc0d6f4e0c21
git merge upstream/LongShot-Plus-Stable
# conflicts: keep both sides' intent; the fork's lines are the ones in the table above
git push
```

After a merge, push to `release` (`git push origin main:release`) to build and publish a new Release.
