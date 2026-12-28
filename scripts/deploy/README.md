# Deploy Scripts

Application initialization, release deployment and validation for the Docker
Compose stack. GitHub Actions runs deployment and validation over SSH.
See the [workflow guide](../../.github/workflows/README.md) for triggers and credentials.

## Prerequisites

On a new GCP VM, complete [host bootstrap](../../infra/gcp/README.md#host-bootstrap)
first. Run deployment commands from the repository root on the target host.
Prepare Docker Compose, Bash, curl, Python 3, access to the configured images,
production environment variables and Nginx TLS files. See [compose.yml](../../compose.yml),
[application configuration](../../web-app/README.md#configuration) and
[Nginx documentation](../../nginx-modsecurity/README.md).

Use the production Compose configuration. Most helpers resolve the active Compose
configuration from the environment; `prod_init.sh` explicitly uses `compose.yml`
for startup. Wait helpers inspect container names directly, so the fixed names
in Compose must match the service names passed to them.

## Initialize or Deploy

### Initial Setup

On a prepared new host:

```bash
./scripts/deploy/prod_init.sh
```

[prod_init.sh](prod_init.sh) starts `articles-sync`, waits for its health check,
builds the notes, then starts the full stack and checks
web-app/Nginx health plus HTTP smoke paths. Images use the tags
resolved from
Compose and the environment, defaulting to `latest` for application images.

Notes can be built again at any time without changing their addresses. The owner's
passkeys and the Daily Briefs are stored separately and are not touched.

### Release Deployment

Use an existing CI-published commit SHA:

```bash
DEPLOY_SHA=<commit_sha>
./scripts/deploy/prod_deploy.sh "$DEPLOY_SHA"
./scripts/deploy/cleanup_old_images.sh "$DEPLOY_SHA"
```

[prod_deploy.sh](prod_deploy.sh) selects the `web-app` and `articles-sync` image
tags, records running third-party image references, explicitly pulls all four
service images and [builds the notes](../../web-app/README.md#builds) with the new
one while the old release still serves the site. When that fails, the deployment
stops there and the site stays as it was; fix the note it names, run Content Sync
and deploy again.

It then applies Compose, reloads or recreates Nginx, waits for the web app, runs the
[articles-sync](../../articles-sync/README.md#reindex-trigger) update for anything
pushed to the knowledge base since, and checks service health, HTTP smoke paths and
third-party image references. When that update fails, the site keeps the notes it
has: the checks still run, and the deployment then fails without rolling back. Rerun
Content Sync to recover.

Deployment and rollback reload Nginx with
`docker compose exec -T nginx-modsecurity nginx -s reload`. This refreshes the
active configuration without marking the container as manually stopped in
Docker, preserving automatic startup under its `unless-stopped` restart policy.
Deployment falls back to a container restart if the reload command fails. When
applying Compose has just replaced the Nginx container, for example for a new
image, it already starts with the current configuration, so deployment leaves it
alone.

A reload does not pick up changes to the mounted site template or CRS exclusions:
the image renders the template only when the container starts, and Compose does
not notice edited files. When either file in the checkout differs from the one
inside the container, deployment recreates Nginx instead, which interrupts the
site for a few seconds.

Daily Brief reads enforce the rolling 14-day window; expired files are cleaned
on successful publishing. Deployment does not trigger brief cleanup. The existing
`docker compose up -d --remove-orphans` removes the retired `daily-brief-cleanup`
container when upgrading, while preserving the shared brief data volume.
Data retention is documented in the
[web app guide](../../web-app/README.md#daily-briefs).

The script does not check out Git revisions. CD updates the host checkout to
latest `main` before invoking it with the successful CI run's SHA; host scripts,
Compose and mounted configuration may therefore be newer than the application
images. For manual deployment, verify the host checkout and environment as well
as the image tag. Run cleanup only after deployment succeeds.

## Rollback

After Compose application begins, failures in apply, reload or validation cause
an attempt to restore the previous Nginx and Dozzle image references. Rollback
then waits for those services and reruns smoke checks. A service without a
recorded previous image is skipped; rollback itself can fail. The deployment
returns failure even when rollback succeeds.

This rollback does not restore application images, stored data, Git files or
mounted configuration. A failed pull or note build before Compose apply exits
without attempting rollback. Keep data backups and recovery decisions separate
from this limited image rollback.

## Independent Checks

| Command | Scope |
| --- | --- |
| `./scripts/deploy/wait_services_healthy.sh [services...]` | Wait for Docker health; defaults to `web-app nginx-modsecurity` |
| `./scripts/deploy/smoke_check.sh` | Request `/`, `/zh/notes`, the first note it lists and `/zh/briefs` through local Nginx, following redirects to the page they open, and check that `/web-log/` turns away signed-out requests |
| `./scripts/deploy/verify_image_refs.sh [services...]` | Compare running container image references with resolved Compose configuration; defaults to `nginx-modsecurity dozzle` |

[service_wait.sh](service_wait.sh) is a sourced helper, not a standalone command.
[verify_image_refs.sh](verify_image_refs.sh) checks the container's configured
image reference string; it does not independently attest image contents.

### Smoke Check Boundaries

[smoke_check.sh](smoke_check.sh) defaults to `https://127.0.0.1` with
`Host: hanjie-chen.com`. It skips TLS certificate verification.
These checks exercise the host's Nginx/application path, not public DNS,
Cloudflare rules or end-to-end certificate validity.

For an already prepared development stack:

```bash
COMPOSE_FILE=compose.yml:compose.dev.yml BASE_URL=https://127.0.0.1:8444 ./scripts/deploy/smoke_check.sh
```

Setting `BRIEF_INGEST_TEST_TOKEN` enables additional publishing, 128 KiB body-limit
and WAF-blocking probes. **The publishing probe writes or replaces today's brief
in `Asia/Singapore` and does not clean it up.** Use it with disposable test data,
as CI does; do not treat it as a read-only production check.

## Image Cleanup

[cleanup_old_images.sh](cleanup_old_images.sh) manages four repositories:
`ghcr.io/hanjie-chen/website-web-app`,
`ghcr.io/hanjie-chen/website-articles-sync`, `amir20/dozzle` and
`owasp/modsecurity-crs`. Supply the actual active release SHA for deployment log
context. Retention follows actual container image IDs and immutable digest
references, including stopped containers; neither historical releases nor an
unused `latest` image are retained. Multiple tags pointing to a retained image
remain, since they do not occupy additional image storage.

Run cleanup only after deployment validation succeeds. Failed deployment rollback
can therefore still use the previous third-party images; after successful cleanup,
manual rollback requires pulling the old image again from its registry.

Cleanup removes unused tags first, then rescans for unused digest-only references.
It does not force removals or prune volumes, build cache, other repositories or
fully anonymous `<none>:<none>` images whose repository cannot be identified.
Container inspection failure or an empty container list aborts cleanup. Failed
removals produce warnings and a nonzero exit status so CD reports incomplete
cleanup. `KEEP_PREVIOUS_RELEASES` is no longer used.

## Configuration Reference

| Variable | Default / use |
| --- | --- |
| `WEB_APP_IMAGE_TAG`, `ARTICLES_SYNC_IMAGE_TAG` | Set to the supplied SHA by release deployment; Compose defaults to `latest` |
| `ARTICLES_SYNC_READY_TIMEOUT`, `CORE_SERVICES_READY_TIMEOUT` | Initialization waits: 600 / 180 seconds |
| `WAIT_HEALTH_TIMEOUT_SECONDS`, `WAIT_HEALTH_INTERVAL_SECONDS` | Health wrapper: 180 / 3 seconds per service |
| `BASE_URL`, `HOST_HEADER` | Smoke target: `https://127.0.0.1`, `hanjie-chen.com` |
| `SMOKE_TIMEOUT_SECONDS`, `SMOKE_INTERVAL_SECONDS` | Basic smoke-path retries: 60 / 2 seconds per path |
| `BRIEF_INGEST_TEST_TOKEN` | Unset; enables probes that include a persistent test write |

When editing scripts, run the repository's ShellCheck command and validate the
relevant deployment behavior; see the root [AGENTS.md](../../AGENTS.md).
Run the isolated deployment and image cleanup tests with
`python3 -m unittest discover -s scripts/deploy/tests -p 'test_*.py' -v`.
These tests replace the Docker CLI with a fixture and do not touch host images.
