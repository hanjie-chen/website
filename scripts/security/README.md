# Container Security

Policy and a Python helper for pinned third-party container images. CI and the
daily security workflow perform the actual Trivy scans; triggers, permissions
and production checks are described in the
[workflow guide](../../.github/workflows/README.md#container-security).

## Files and Responsibilities

| File | Responsibility |
| --- | --- |
| [container-images.json](container-images.json) | Tracked repositories and allowed tag patterns |
| [container_ci_gate.py](container_ci_gate.py) | Validate pinned references and select images for CI scanning |
| [trivyignore.yaml](trivyignore.yaml) | Shared, scoped vulnerability exceptions |
| [tests/](tests/) | Policy, pinned-reference and image-selection checks |

Image references live in [compose.yml](../../compose.yml). The current scope is
Nginx/ModSecurity and Dozzle, not the application's own images.

## Scan and Update Policy

Actionable findings are HIGH/CRITICAL vulnerabilities with a fix available, after
applying the shared exceptions. Passing this policy does not establish runtime
compatibility; updated images also go through CI runtime checks before release.
Dependabot proposes container version updates on its configured daily schedule.
The daily security workflow reports vulnerabilities; it does not search for
replacement images, change pinned references or create update PRs. Urgent fixes
can be proposed manually without waiting for Dependabot's update cadence.

### CI Selection

Each tracked repository must appear exactly once with an allowed tag and a full
`sha256` digest. Missing, duplicate or invalid references fail the gate. The helper
reads literal `image:` lines; it does not resolve Compose variables or overlays.

With a base revision, the helper selects changed head references, including a
changed digest on the same tag. Without a base it selects all tracked images.
Comparing changed image policies also selects all images; removing a tracked
repository from the policy is rejected. CI passes `--base-config` to compare
policies and `--force-all` when `trivyignore.yaml` changes. The helper does not
inspect Git or detect exception-file changes itself.

## Temporary Vulnerability Exceptions

Keep each exception's affected target/package, reason, supporting sources and
expiry in [trivyignore.yaml](trivyignore.yaml). Review or remove entries before
expiry; expired entries stop suppressing findings. Use `vulnerabilities: []`
when no exceptions remain. Avoid duplicating individual CVE status in this guide.

Both CI and daily scans use this file. Scope exceptions narrowly and
review policy changes together with the resulting scan; a policy edit triggers
CI scanning of all tracked images.

## Reports

The daily workflow retains `container-vulnerability-reports` for 30 days.
`actionable.json` contains package-level findings used for security reporting;
`grouped-by-cve.json` groups them for presentation. The issue summarizes CVEs,
packages and images, with truncated display tables; use the artifact for complete
reports. Report generation and formatting are implemented in
[container-security.yml](../../.github/workflows/container-security.yml).

## Local Checks

Run from the repository root with Python 3; the helper uses the standard library.
This command validates current pinned references and lists all tracked images
without contacting a registry or modifying files:

```bash
python3 scripts/security/container_ci_gate.py changed \
  --config scripts/security/container-images.json --head compose.yml
python3 -m unittest discover -s scripts/security/tests -p 'test_*.py' -v
```

For comparison, add `--base <base-compose-path>` and
`--base-config <base-policy-path>`. Use `changed --help` for arguments. Unit tests
use local fixtures and do not execute Trivy scans or contact external services.
