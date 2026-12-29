mock_provider "google" {}

variables {
  project_id = "janus-example"
  base_url   = "https://janus.example.org"
}

run "everything_is_enabled_by_default" {
  assert {
    condition     = length(output.enabled_apis) == 5 && contains(output.enabled_apis, "docs.googleapis.com")
    error_message = "Calendar, Tasks, Drive, Sheets and Docs must be enabled."
  }
  assert {
    condition     = output.redirect_uri == "https://janus.example.org/api/connections/google/callback"
    error_message = "The redirect URI must be the callback of Janus."
  }
  assert {
    condition     = alltrue([for service in google_project_service.janus : service.disable_on_destroy == false])
    error_message = "Destroying the module must not switch an API off."
  }
}

run "drive_can_be_left_out" {
  variables {
    drive = false
  }
  assert {
    condition     = output.enabled_apis == tolist(["calendar-json.googleapis.com", "tasks.googleapis.com"])
    error_message = "Without Drive only Calendar and Tasks are needed."
  }
  assert {
    condition     = !contains(output.scopes, "https://www.googleapis.com/auth/drive")
    error_message = "Without Drive its scope is not listed."
  }
}

run "a_slash_at_the_end_is_refused" {
  command = plan
  variables {
    base_url = "https://janus.example.org/"
  }
  expect_failures = [var.base_url]
}
