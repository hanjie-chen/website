resource "cloudflare_ruleset" "cache" {
  zone_id = data.cloudflare_zone.website.id
  name    = "default"
  kind    = "zone"
  phase   = "http_request_cache_settings"

  rules = [{
    # Keep the existing rule reference stable when editing this ruleset.
    ref         = "ab272e76bd504ff592a7bbc67be1d794"
    description = "cache static assets"
    enabled     = true
    expression  = "(starts_with(http.request.uri.path, \"/static/\"))"
    action      = "set_cache_settings"
    action_parameters = {
      cache = true
      edge_ttl = {
        mode    = "override_origin"
        default = 2678400 # 31 days
      }
    }
  }]
}
