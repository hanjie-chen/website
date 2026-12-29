# Repository Guide

## Read First

- Start with the root `README.md`.
- Before planning or making non-trivial changes in a subsystem, read its nearest `README.md`.
- Before giving the personal system ("she") a new ability, or changing what she says, does or brings to the owner's attention, read `docs/personal-dashboard.md` and follow it, in any subsystem. Technical fixes and maintenance do not need it.

## Design Principles

- Keep changes within the task's scope.
- Backward compatibility is not required. Remove superseded code instead of keeping compatibility layers, and update affected callers and configuration.
- Prefer a simpler design even if it requires a larger diff.
- Weigh the likelihood and impact of edge cases against the complexity of handling them. Accept low-risk edge cases when handling them would disproportionately complicate the normal flow.
- Treat existing implementation choices as revisable while respecting explicit constraints.

## Cross-Cutting Changes

- When changing a public route, language prefix, or other shared contract, search for affected references across the repository and update them in the same change, including tests, health checks, smoke checks, deployment scripts, monitoring, and documentation.

## Documentation

- Keep the root `README.md` as a concise repository entry point, including security and operations summaries. Document subsystem-specific behavior in the relevant subsystem `README.md`.
- Default to Chinese for the root `README.md` and English for `AGENTS.md` and subsystem `README.md` files.
- Document current behavior, essential procedures, constraints, and the rationale behind key decisions. Leave routine change history to Git.
- Avoid duplicating information already clear from code, configuration, or other documentation. Link to it when useful.
- Update affected documentation in the same change. Prefer editing existing sections over adding new ones.
- `docs/personal-dashboard.md` is the owner's own statement of what this project is for. It is written in Chinese in the owner's voice. Change it only together with the owner. Keep it free of implementation details, schedules and private matters.

## Verification

- Verify the intended outcome and check for regressions in related behavior, including affected consumers of shared components. When a failure reveals a shared assumption, check other tests that rely on it.
- Run focused checks during development. Complete the project's required checks and resolve related failures before finishing.
- Keep the default test suite deterministic. Make tests that call live external services opt-in.
- For documentation-only changes, verify accuracy and run `git diff --check`. Skip the full test suite.
- Shell script changes: run `shellcheck -x infra/gcp/*.sh scripts/deploy/*.sh articles-sync/*.sh` when practical.
- Compose changes: validate both configurations with `docker compose -f compose.yml config --quiet` and `docker compose -f compose.yml -f compose.dev.yml config --quiet`.

## Git Workflow

- Work directly on `main` by default. Create a branch or PR only when explicitly requested by the user.
- Explain what changed and why in commit messages.
