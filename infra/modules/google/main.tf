# What Janus needs from a Google Cloud project, as far as Google lets code set it up: the APIs.
# The OAuth client itself can only be created in the console; the outputs name every value to enter there.

terraform {
  required_version = ">= 1.7"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0, < 9.0"
    }
  }
}

locals {
  apis = concat(
    ["calendar-json.googleapis.com", "tasks.googleapis.com"],
    var.drive ? ["drive.googleapis.com", "sheets.googleapis.com", "docs.googleapis.com"] : [],
  )
  scopes = concat(
    [
      "openid",
      "https://www.googleapis.com/auth/userinfo.email",
      "https://www.googleapis.com/auth/userinfo.profile",
      "https://www.googleapis.com/auth/calendar.readonly",
      "https://www.googleapis.com/auth/calendar.events",
      "https://www.googleapis.com/auth/tasks.readonly",
      "https://www.googleapis.com/auth/tasks",
      "https://mail.google.com/",
    ],
    var.drive ? ["https://www.googleapis.com/auth/drive"] : [],
  )
}

resource "google_project_service" "janus" {
  for_each = toset(local.apis)

  project = var.project_id
  service = each.value

  # Something else in the project may use the same API, so destroying this module leaves it on.
  disable_on_destroy = false
}
