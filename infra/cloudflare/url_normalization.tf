# Rules match the normalized path. The rate limit relies on this to catch
# variants such as //auth/assert/options; the origin still sees the raw URL.
resource "cloudflare_url_normalization_settings" "website" {
  zone_id = data.cloudflare_zone.website.id
  type    = "cloudflare"
  scope   = "incoming"
}
