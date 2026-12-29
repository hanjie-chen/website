# Repository Guide

## Read First

- Start with the root `README.md` and read the applicable `AGENTS.md` files on the path from the repository root to the target files before planning changes or editing.
- Before planning or making non-trivial changes in a subsystem, read its nearest `README.md`.
- Before giving the personal system ("she") a new ability, or changing what she says, does or brings to the owner's attention, read `docs/personal-dashboard.md` and follow it, in any subsystem. Technical fixes and maintenance do not need it.

## Design Principles

- This is a personal project. Backward compatibility is not required, and breaking changes are acceptable. Remove superseded code instead of keeping compatibility layers, and update affected callers and configuration within the task's scope.
- Prefer the simplest solution that fully addresses the problem and related cases within the current requirements. Do not optimize for the smallest diff or add abstractions for hypothetical needs.
- Evaluate edge cases by their likelihood, impact, and the complexity of handling them. Accept low-risk edge cases when handling them would add disproportionate complexity. Keep the normal flow simple and easy to understand.
- Treat existing implementation choices as revisable, not as requirements. Preserve explicit user constraints.

## Route Changes

- When changing a public route or language prefix, search for the old path and update affected tests, health checks, smoke checks, deployment scripts, monitoring, and documentation in the same change.

## Documentation

- Keep the root `README.md` concise, covering the repository overview and security and operations summaries. Use subsystem `README.md` files for subsystem-specific behavior and details.
- Write the root `README.md` in Chinese, using English technical terms when clearer; write `AGENTS.md` and subsystem `README.md` files in English by default.
- `docs/personal-dashboard.md` is the owner's own statement of what this project is for. It is in Chinese and in their voice; change it only together with the owner. Keep it free of implementation details, schedules and private matters.
- Update the relevant README files in the same change when their descriptions would otherwise become outdated.

## Verification

- Determine verification scope from the affected behavior, including consumers of shared components. Verify the intended outcome and key neighboring cases that should remain unaffected. When a failure reveals a shared assumption, check other tests that rely on it.
- Run the smallest set of checks that covers this scope during development. Complete the project's required checks and resolve related failures before finishing.
- Keep automated tests deterministic; do not call live external services from tests.
- For documentation-only changes, review accuracy and run `git diff --check`; the full test suite is not required.
- Shell script changes: run `shellcheck -x infra/gcp/*.sh scripts/deploy/*.sh articles-sync/*.sh` when practical.
- Compose changes: validate both configurations with `docker compose -f compose.yml config --quiet` and `docker compose -f compose.yml -f compose.dev.yml config --quiet`.

## Git Workflow

- Work directly on `main` by default. Create a branch or PR only when explicitly requested by the user.
