# Knowledge Base Sync Service

Maintains a mirror of the knowledge-base repository, with full history, in the
shared source volume and notifies the web app when its checked-out commit changes.
The web app reads each note's last commit date from that history; note discovery,
database import and HTML rendering belong to
[web-app](../web-app/README.md#note-pipeline).

## Files

| File | Responsibility |
| --- | --- |
| [Dockerfile](Dockerfile) | Alpine image with Git, curl, dcron, tini and su-exec; creates `appuser` and the source directory |
| [init.sh](init.sh) | Initial clone or update, cron installation and foreground cron daemon |
| [update-articles.sh](update-articles.sh) | Fetch/reset the mirror and conditionally request reindexing |
| [cron-heartbeat-sync.sh](cron-heartbeat-sync.sh) | Log a scheduled run and execute the update as `appuser` |
| [tests/](tests/) | Update script tests against local repositories |

The container starts through tini. Root installs/runs cron; initialization and
scheduled Git operations switch to `appuser`. The source directory must be
writable by that user (image build defaults: UID/GID 1000).

## Startup and Updates

- **Empty source directory:** initialization clones the configured branch with
  its full history, then starts cron. This initial clone does not request reindexing;
  [production initialization](../scripts/deploy/README.md#initial-setup) imports
  the source through the web app's database initializer.
- **Existing source directory:** initialization runs the update script before
  starting cron. An update failure that returns nonzero stops initialization.
- **Triggered update:** the website's [Content Sync workflow](../.github/workflows/content-sync.yml)
  runs the update inside the container over SSH. It can be dispatched by the
  knowledge-base publishing flow or manually; it follows the configured branch,
  not the workflow's informational `source_sha` input. This run must end with a
  successful reindex; see [Reindex Trigger](#reindex-trigger).
- **Scheduled update:** Compose sets a daily fallback at 03:00 UTC. Cron and sync
  messages include the timezone and are written to container logs.

An update sets the configured origin, fetches the branch (once with
`--unshallow` for a mirror cloned shallow by an earlier version), then uses
`git reset --hard FETCH_HEAD` and `git clean -fd`. This is a disposable content
mirror: tracked local changes and untracked files/directories can be discarded.
Do not use the source volume as a developer working copy.

When `.git` is missing or an update step fails, the script clones the branch again
into `.reclone` inside the source directory and swaps in only the new `.git`. The
directory is a volume mount and cannot itself be replaced, and the notes stay in
place throughout. If the clone fails too, for example while GitHub is unreachable,
the run returns nonzero and leaves the mirror as it was.

Runs take a lock on the source directory, so startup, cron, deployments, Content
Sync and manual runs wait for one another instead of overlapping.

### Reindex Trigger

If both the before/after HEAD values are non-empty and equal, the script exits
without reindexing. Otherwise, when `WEB_APP_REINDEX_URL` is configured, it sends
an HTTP POST with `X-REIMPORT-ARTICLES-TOKEN` if a token is configured.

Use the same non-empty `REIMPORT_ARTICLES_TOKEN` in both services. The client can
omit the header, but the web app rejects anonymous reindexing; see
[Reindex Authentication](../web-app/README.md#reindex-authentication).

Deployments and Content Sync run the script with `REQUIRE_REINDEX=1`: it reindexes
even when HEAD is unchanged, and a failed POST or missing `WEB_APP_REINDEX_URL`
fails the run. A deployment does this so a renderer change reaches every note.
After fixing the endpoint or token, rerun Content Sync to recover; unchanged
notes are skipped by the web app's incremental import.

Startup and cron runs leave `REQUIRE_REINDEX` unset. They only log a failed POST,
so a web app that is still starting cannot stop the container. There is no retry
queue: a later cron run that sees the same HEAD skips the request.

## Configuration

[compose.yml](../compose.yml) mounts `source_md_articles` read-write here and
read-only in the web app.

| Variable | Script default / deployment setting |
| --- | --- |
| `GITHUB_REPO` | `https://github.com/hanjie-chen/knowledge-base.git` |
| `REPO_BRANCH` | `main` |
| `SOURCE_ARTICLES_DIRECTORY` | `/articles/src`; a custom location must exist and be writable at startup |
| `CRON_SCHEDULE` | Script default: `0 */4 * * *`; Compose overrides it with `0 3 * * *` |
| `TZ` | Compose sets `UTC` |
| `WEB_APP_REINDEX_URL` | Unset in the script; Compose sets `http://web-app:5000/internal/reindex` |
| `REIMPORT_ARTICLES_TOKEN` | Unset by default; must match the web app token for successful reindexing |
| `REQUIRE_REINDEX` | Unset by default; deployments and Content Sync pass `1` to always reindex and fail on reindex errors |

If changing the source mount path, update the Compose health check too: it
currently checks the literal `/articles/src/.git` path.

## Operational Checks

Run from the repository root:

```bash
# Inspect recent sync and cron messages.
docker compose logs --tail=100 articles-sync

# Inspect the local mirror's revision without updating it.
docker compose exec -T articles-sync sh -lc 'su-exec appuser git -C "$SOURCE_ARTICLES_DIRECTORY" rev-parse HEAD'

# Update the mirror; this can discard local changes and trigger web-app writes.
docker compose exec -T articles-sync su-exec appuser /usr/local/bin/update-articles.sh
```

The health check only verifies that `.git` exists and `crond` is running. It does
not prove Git integrity, successful remote fetching, successful reindexing or
fresh rendered pages. For stale content, inspect the fetch/reset and reindex log
messages separately, then check web-app logs and token configuration without
printing the token. Web-app import may also skip unchanged canonical HTML; see
[Rebuild Behavior](../web-app/README.md#rebuild-behavior).

When editing shell scripts, run from the repository root:

```bash
python3 -m unittest discover -s articles-sync/tests -p 'test_*.py' -v
shellcheck -x infra/gcp/*.sh scripts/deploy/*.sh articles-sync/*.sh
```
