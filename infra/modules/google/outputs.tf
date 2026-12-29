output "enabled_apis" {
  description = "The APIs that are switched on in the project."
  value       = sort([for service in google_project_service.janus : service.service])
}

output "client_console_url" {
  description = "Where to create the OAuth client, type Web application."
  value       = "https://console.cloud.google.com/auth/clients?project=${var.project_id}"
}

output "redirect_uri" {
  description = "The authorized redirect URI of the OAuth client."
  value       = "${var.base_url}/api/connections/google/callback"
}

output "scopes" {
  description = "The scopes to list on the consent screen (Data access)."
  value       = local.scopes
}
