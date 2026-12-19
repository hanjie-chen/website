# Use the VM address from the last GCP apply. No origin IP in the repository.
data "terraform_remote_state" "gcp" {
  backend = "gcs"
  config = {
    bucket = "my-web-tfstate"
    prefix = "terraform/state"
  }
}

resource "cloudflare_dns_record" "apex" {
  zone_id = data.cloudflare_zone.website.id
  name    = data.cloudflare_zone.website.name
  type    = "A"
  content = data.terraform_remote_state.gcp.outputs.vm_external_ip
  proxied = true
  ttl     = 1 # Automatic
  comment = "gcp vm"
}

resource "cloudflare_dns_record" "www" {
  zone_id = data.cloudflare_zone.website.id
  name    = "www.${data.cloudflare_zone.website.name}"
  type    = "CNAME"
  content = data.cloudflare_zone.website.name
  proxied = true
  ttl     = 1
  comment = "www.hanjie-chen.com will point to hanjie-chen.com"
}
