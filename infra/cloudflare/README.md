# Cloudflare infrastructure

Terraform looks up the existing `hanjie-chen.com` zone by name. Run this
configuration manually. The weekly [infra sync](../../.github/workflows/infra-sync.yml)
operates only on [GCP](../gcp/README.md).

## Managed resources

| File | Scope |
| --- | --- |
| [dns.tf](dns.tf) | Proxied apex A record pointing to the GCP VM and proxied `www` CNAME pointing to the apex. Both use automatic TTL. |
| [tls.tf](tls.tf) | Full (strict), Always Use HTTPS, Automatic HTTPS Rewrites, minimum TLS 1.2 and TLS 1.3 enabled. |
| [cache.tf](cache.tf) | The entire zone cache ruleset. The single rule makes paths starting with `/static/` eligible for caching with a 31-day edge TTL overriding origin TTL. |
| [rate_limit.tf](rate_limit.tf) | The entire zone rate limiting ruleset. Each Cloudflare data center counts requests to `/auth/assert/options` per IP. More than five requests in ten seconds triggers a ten-second block on that path. |
| [url_normalization.tf](url_normalization.tf) | Cloudflare-type URL normalization for incoming requests. Rules see paths with merged slashes and backslashes converted to slashes; the origin still receives the original URL. |

Keep all cache rules in the same ordered ruleset and preserve existing rule
references when editing it. The zone-wide browser TTL (four hours at import)
is separate. Review the cache policy after the site redesign.

The limit covers starting a passkey sign-in or re-verifying to add or delete
a key. It leaves session checks and assertion completion available. It reduces
pressure on the 256 pending login slots without guaranteeing availability
against traffic from multiple IPs. Keep any future rate limits in this ruleset.
The exact path match relies on URL normalization to catch variants such as
`//auth/assert/options`. Normalization leaves `%2F` encoded, so the web app
rejects percent-encoded `/auth` paths itself.

Cloudflare Access for `/web-log`, other WAF rules, certificate issuance,
origin keys and other zone settings remain outside this configuration.

## State and credentials

[foundation.tf](foundation.tf) uses the GCS bucket `my-web-tfstate` with prefix
`terraform/cloudflare`. The apex record reads `vm_external_ip` from the last
saved GCP state at `terraform/state`. After a VM address change, update GCP
state first and then review the Cloudflare plan. Access to the GCP state
object exposes the full snapshot. Restrict access to both states and keep
plan files and logs private because they can contain the origin IP.

Use Google Application Default Credentials with access to the Cloudflare
state and read access to the GCP state. Supply `CLOUDFLARE_API_TOKEN` to the
provider through the environment. For plans, use read permissions for the
zone, DNS, zone settings, cache rules, Zone WAF and URL normalization
settings. For changes, grant the corresponding edit permissions only where
needed, including Zone WAF Write for rate limiting changes. A Cloudflare CLI
login alone does not configure the Terraform provider.

## Local workflow

Run from the repository root with credentials available. Commit
[.terraform.lock.hcl](.terraform.lock.hcl) when changing provider versions.

```bash
cd infra/cloudflare
terraform init
terraform fmt -check
terraform validate
terraform state list
terraform plan -out=tfplan
```

Review the plan. To apply an intended change, run `terraform apply tfplan`
from the same directory. An unchanged deployment should show no differences.

## Existing resource imports

The managed objects are already in the remote state. Only import a
missing binding after checking the backend and the live object. Use the
matching ID format for each resource.

```bash
terraform import cloudflare_dns_record.apex '<zone_id>/<apex_record_id>'
terraform import cloudflare_dns_record.www '<zone_id>/<www_record_id>'
terraform import 'cloudflare_zone_setting.tls["ssl"]' '<zone_id>/ssl'
terraform import cloudflare_ruleset.cache 'zones/<zone_id>/<cache_ruleset_id>'
terraform import cloudflare_ruleset.rate_limit 'zones/<zone_id>/<rate_limit_ruleset_id>'
terraform import cloudflare_url_normalization_settings.website '<zone_id>'
```

For the other TLS settings, use the same setting key from [tls.tf](tls.tf)
in both the resource address and the import ID. Confirm a clean plan after
adoption before making any policy changes.
