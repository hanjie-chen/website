terraform {
  required_version = ">= 1.7.0"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.30"
    }
  }

  backend "gcs" {
    bucket = "my-web-tfstate"
    prefix = "terraform/cloudflare"
  }
}

data "cloudflare_zone" "website" {
  filter = {
    name = "hanjie-chen.com"
  }
}
