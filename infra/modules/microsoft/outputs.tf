output "client_id" {
  description = "The value for JANUS_MICROSOFT_CLIENT_ID."
  value       = azuread_application.janus.client_id
}

output "tenant_id" {
  description = "The value for JANUS_MICROSOFT_TENANT_ID."
  value       = local.only_this_tenant ? data.azuread_client_config.current.tenant_id : "common"
}

output "permissions" {
  description = "The delegated Microsoft Graph permissions of the registration."
  value       = local.permissions
}
