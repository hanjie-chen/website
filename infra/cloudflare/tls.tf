resource "cloudflare_zone_setting" "tls" {
  for_each = {
    ssl                      = "strict"
    always_use_https         = "on"
    automatic_https_rewrites = "on"
    min_tls_version          = "1.2"
    tls_1_3                  = "on"
  }

  zone_id    = data.cloudflare_zone.website.id
  setting_id = each.key
  value      = each.value
}
