# GCP Infrastructure

Terraform manages the VM and firewall. Run [host bootstrap](#host-bootstrap)
manually on a new Ubuntu VM before
[initializing the application](../../scripts/deploy/README.md#initial-setup).

## Managed Resources

| Configuration | Scope |
| --- | --- |
| [compute.tf](compute.tf) | `google_compute_instance.web`: existing VM, boot disk attachment, network and service account settings; metadata changes are ignored |
| [firewall.tf](firewall.tf) | `google_compute_firewall.allow_cf_https`: allow TCP 443 from dynamically fetched Cloudflare IPv4 ranges |

Default VPC firewall rules are outside this configuration. The managed firewall
rule allows Cloudflare IPv4 ranges. Other rules could still allow direct access.

[Cloudflare Terraform](../cloudflare/README.md) reads the `vm_external_ip`
output from this state. If the VM address changes, update this state first,
then plan and apply the DNS change from `infra/cloudflare`.

## State and Configuration

[foundation.tf](foundation.tf) declares Terraform `>= 1.6.0`, Google/HTTP provider
constraints and a GCS backend at `gs://my-web-tfstate/terraform/state`. Access to
the state bucket is required in addition to permissions for managed resources.
Commit [.terraform.lock.hcl](.terraform.lock.hcl) when provider selections change.

[variables.tf](variables.tf) contains the production project, location, existing
VM/disk/network references and firewall settings. Review these defaults before
using another environment. Changing variables does not select a separate state
backend automatically.

Local `terraform.tfvars` is Git-ignored. Any overrides used locally must also be
supplied to automation when appropriate.

## Local Terraform Workflow

From the repository root, authenticate with Application Default Credentials and review the plan.

```bash
gcloud auth application-default login
cd infra/gcp  # from the repository root
terraform init
terraform validate
terraform plan -out=tfplan
```

Inspect the saved plan, including replacements and deletions, then apply that
reviewed plan when intended:

```bash
terraform apply tfplan
```

Planning refreshes data sources, including the configured Cloudflare IPv4 URL.
The VM resource has deletion protection disabled; its existing-resource modeling
is not a guarantee against replacement when configuration changes.

## Importing Existing Resources

The initial setup adopted existing resources. Imports are a recovery or adoption
step, not part of routine deployment. Check the selected backend and current
state first, then import only a resource not already tracked. For example:

```bash
terraform state list
terraform import google_compute_instance.web \
  'projects/<project_id>/zones/<zone>/instances/<vm_name>'
terraform plan
```

The other resource addresses are listed above. Use the actual resource IDs from
the target project rather than copied historical IDs. Review configuration drift
after import before applying any proposed changes.

## Terraform Automation

[infra-sync.yml](../../.github/workflows/infra-sync.yml) uses GCP Workload
Identity Federation with the `GCP_WIF_PROVIDER` and
`GCP_TERRAFORM_SERVICE_ACCOUNT` Actions secrets. Both scheduled and manual runs
validate, plan and automatically apply a saved plan when changes are detected.
This can reconcile any managed resource, not only Cloudflare firewall CIDRs.
Triggers, permissions and concurrency are documented in the
[workflow guide](../../.github/workflows/README.md).

## Host Bootstrap

On a new Ubuntu VM with systemd, sign in over SSH as the trusted deployment user
with sudo access. From the repository root, run [bootstrap.sh](bootstrap.sh)
without prefixing the command with `sudo`.

```bash
./infra/gcp/bootstrap.sh
```

The script uses sudo to remove conflicting distribution packages (including
`containerd` and `runc`), install missing Docker Engine, CLI, containerd,
Buildx and Compose packages from [Docker's Ubuntu repository](https://docs.docker.com/engine/install/ubuntu/),
enable and start Docker, and add the invoking user to the
[`docker` group](https://docs.docker.com/engine/install/linux-postinstall/).
This group grants root-level access. Use a dedicated host.

Reconnect over SSH after a group change, then verify without sudo.

```bash
docker info
docker buildx version
docker compose version
```

You can rerun bootstrap to restore missing packages, service startup or group
membership. An already configured host skips package operations and does not
restart Docker. Bootstrap does not invoke Compose or initialize the database.
