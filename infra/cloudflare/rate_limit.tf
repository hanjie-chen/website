resource "cloudflare_ruleset" "rate_limit" {
  zone_id = data.cloudflare_zone.website.id
  name    = "default"
  kind    = "zone"
  phase   = "http_ratelimit"

  rules = [{
    ref         = "limit_passkey_assertion_options"
    description = "Limit passkey assertion starts per IP"
    enabled     = true
    expression  = "(http.request.uri.path eq \"/auth/assert/options\")"
    action      = "block"
    ratelimit = {
      characteristics     = ["cf.colo.id", "ip.src"]
      period              = 10
      requests_per_period = 5
      mitigation_timeout  = 10
    }
  }]
}
