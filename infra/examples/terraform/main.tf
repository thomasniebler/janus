# Both sign-ins for one Janus. Copy this folder into your own setup and delete the module you do not need.

terraform {
  required_version = ">= 1.7"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
  }
}

variable "base_url" {
  description = "Public address of Janus."
  type        = string
}

variable "google_project" {
  description = "The Google Cloud project to use."
  type        = string
}

provider "google" {
  project = var.google_project
  # With your own login, Google asks which project the calls count against.
  billing_project       = var.google_project
  user_project_override = true
}

provider "azuread" {}

# From another repository: source = "github.com/thomasniebler/janus//infra/modules/google?ref=<release tag>"
module "google" {
  source = "../../modules/google"

  project_id = var.google_project
  base_url   = var.base_url
}

module "microsoft" {
  source = "../../modules/microsoft"

  base_url = var.base_url
}

output "google_next_step" {
  value = {
    create_client_at = module.google.client_console_url
    redirect_uri     = module.google.redirect_uri
    scopes           = module.google.scopes
  }
}

output "janus_environment" {
  value = {
    JANUS_MICROSOFT_CLIENT_ID = module.microsoft.client_id
    JANUS_MICROSOFT_TENANT_ID = module.microsoft.tenant_id
  }
}
