# GitHub Actions Workflows

Automation for application delivery, knowledge base synchronization, GCP
infrastructure and container security. This guide covers triggers, operational
boundaries and repository setup; exact commands and action versions live in the
linked YAML.

## Workflow Index

Scheduled times below use UTC. All scheduled workflows also accept manual dispatch.

| Workflow | Trigger | Responsibility |
| --- | --- | --- |
| [ci.yml](ci.yml) | Push to `main`, `dependabot-merged` repository dispatch, pull request targeting `main`, or manual dispatch | Validate code/configuration and candidate runtime, publish images for pushes and auto-merges |
| [dependabot-merge.yml](dependabot-merge.yml) | Successful PR CI on Dependabot Python and Compose branches | Squash eligible updates and start CI on `main` |
| [cd.yml](cd.yml) | Called by CI after successful publication on `main` | Deploy application images tagged with the CI commit SHA, validate production and clean up old images |
| [content-sync.yml](content-sync.yml) | Manual or external `workflow_dispatch` | Sync the knowledge base on production, then run health and smoke checks |
| [container-security.yml](container-security.yml) | Daily at 19:45 UTC (03:45 UTC+8 next day) | Scan pinned third-party images, report vulnerabilities and check production image references |
| [infra-sync.yml](infra-sync.yml) | Sundays at 03:00 UTC (11:00 UTC+8) | Validate and plan GCP Terraform; automatically apply a plan containing changes |

## Application Delivery

```text
pull request / manual CI -> checks only
eligible Dependabot PR passes CI -> squash -> dependabot-merged dispatch
push to main / dependabot-merged -> checks -> GHCR image publication -> CD -> production validation
```

CI runs application/runtime checks and the container security gate independently.
The runtime job covers Compose, ShellCheck, Ruff, application, deployment image
cleanup and security-helper tests, coverage, Nginx configuration, service health
and smoke checks. Python `pip-audit` is advisory and does not block publication.

CI checks [bootstrap.sh](../../infra/gcp/bootstrap.sh) with ShellCheck.
[Host bootstrap](../../infra/gcp/README.md#host-bootstrap) is a manual step on the VM.

The container gate normally scans changed pinned third-party image references.
Policy changes or lack of a usable comparison revision cause a full tracked-image
scan. Existing findings in unchanged images remain with the daily security
workflow. Selection rules and vulnerability exceptions are documented in
[scripts/security/README.md](../../scripts/security/README.md).

`compose-check-and-build` aggregates the results and preserves the required-check
name. On pushes and auto-merge dispatches it also requires successful publication of `web-app` and
`articles-sync` images, tagged with both the commit SHA and `latest`. Pull requests
and manual CI runs neither publish images nor trigger CD.

CI calls CD directly after `compose-check-and-build` succeeds for a push or
Dependabot dispatch on `main`. Deployment appears in that CI run and selects
application images using the caller’s `github.sha`. The host checkout,
Compose configuration and deployment scripts are first updated to the latest
`main`; they are **not pinned to that CI SHA**. Third-party images use the
references in the host's Compose file. Deployment checks and rollback scope are
owned by [scripts/deploy/README.md](../../scripts/deploy/README.md).

### Dependabot

[Dependabot](../dependabot.yml) groups routine version updates by ecosystem.
The merge job accepts a single verified Dependabot commit on a same-repository
PR to `main`. It permits only Compose image updates in `compose.yml` or changes
to the web app requirements where every dependency in the commit metadata is
a minor or patch update. Major Python updates, unknown update types, additional
commits and GitHub Actions updates need manual review.

The job runs from the default branch without checking out PR code. It uses
`pull-requests: read` and `contents: write` to inspect the PR and squash with
the exact head SHA tested by CI. No branch protection or repository auto-merge
setting is required. A merge made with `GITHUB_TOKEN` does not start push CI,
so the job dispatches CI explicitly. CI checks the default branch tip and
compares images against the squash commit's parent, including any intervening
changes.

After the dispatch attempt, the job deletes the merged Dependabot branch with
a Git lease tied to the tested PR head SHA. It skips branches already deleted
by GitHub or updated since CI. Cleanup errors do not block the release.

If dispatch fails after a merge, retry with the squash SHA from the job log:

```bash
gh api 'repos/{owner}/{repo}/dispatches' -f event_type=dependabot-merged -f "client_payload[sha]=$SQUASH_SHA"
```

## Content and Infrastructure Updates

- **Content Sync** invokes `articles-sync` on the production host, which requests a
  reindex; a reindex failure fails the run. It leaves the website checkout at the
  deployed release, so that the checks fit the running site. Dispatch inputs such as `source_sha` are log
  context, not a requested checkout revision. The sync service follows its
  configured source branch; see [articles-sync](../../articles-sync/README.md).
- **Terraform Infra Sync** authenticates through GCP Workload Identity Federation
  and operates in `infra/gcp`. A plan error fails the run, no changes
  skips apply, and detected changes are applied automatically from the saved
  plan. Manual dispatch follows the same behavior; it is not a plan-only mode.
  Resource and backend details are in the [GCP guide](../../infra/gcp/README.md).

## Container Security

The daily workflow scans pinned Nginx/ModSecurity and Dozzle images for actionable
HIGH/CRITICAL vulnerabilities with available fixes, using the shared exception
policy. It reports findings without modifying image references or creating PRs.
Container version updates are proposed by [Dependabot](../dependabot.yml) on its
daily schedule and pass the same CI security gate and runtime checks as other PRs.
Urgent fixes can be proposed manually without waiting for Dependabot's cadence.

Actionable findings intentionally fail the scan job. Read the job summary to
distinguish findings from scanner, permission or runner errors. The security issue
is updated while findings remain and closed by a subsequent clean scan. Reports
are uploaded as `container-vulnerability-reports`. Scan policy, report contents
and helper usage belong in the [security guide](../../scripts/security/README.md).

A separate job compares running third-party image references with the production
host's current `compose.yml`. It neither updates that checkout nor depends on the
scan job succeeding.

## Coordination and Repository Setup

CD, Content Sync and the production image-reference check share the
`production-deploy` concurrency group. Terraform uses `terraform-infra-sync`;
the security workflow uses `container-security`. All set `cancel-in-progress:
false` to avoid interrupting active runs. These groups do not provide a lock for
manual commands run directly on the host.

| Actions secrets | Used by |
| --- | --- |
| `SSH_HOST`, `SSH_USER`, `SSH_PORT`, `SSH_PRIVATE_KEY` | CD, Content Sync and production image-reference checks |
| `GCP_WIF_PROVIDER`, `GCP_TERRAFORM_SERVICE_ACCOUNT` | Terraform authentication |

SSH jobs expect the website checkout at `/home/plain/projects/website` on the
production host, with Docker Compose and the deployment environment prepared.

CI uses `GITHUB_TOKEN` with `packages: write` for GHCR publication. The security
scan job's built-in token has `contents: read` and `issues: write` for checkout,
labels and security reporting. Terraform grants `id-token: write` for WIF.

Update this guide when triggers, publication rules, permissions or production
coordination change. Keep script internals and report formatting in their
subsystem guides.
