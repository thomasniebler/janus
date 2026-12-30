# The Entra ID app registration Janus signs in with: a public client, so there is no secret to store or renew.

terraform {
  required_version = ">= 1.7"
  required_providers {
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
  }
}

data "azuread_client_config" "current" {}

data "azuread_application_published_app_ids" "well_known" {}

data "azuread_service_principal" "graph" {
  client_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]
}

locals {
  permissions = distinct(concat(
    ["Calendars.Read.Shared", "Mail.Read"],
    var.send_mail ? ["Mail.Send"] : [],
    var.tasks ? ["Tasks.ReadWrite"] : [],
    var.agent_tools ? ["User.Read", "Calendars.Read", "Chat.Read"] : [],
    var.agent_tools && var.send_mail ? ["Chat.ReadWrite"] : [],
  ))
  only_this_tenant = var.sign_in_audience == "AzureADMyOrg"
}

resource "azuread_application" "janus" {
  display_name     = var.display_name
  sign_in_audience = var.sign_in_audience
  owners           = [data.azuread_client_config.current.object_id]
  # Stop instead of adding a second registration beside one that was made by hand.
  prevent_duplicate_names = true

  api {
    # Entra ID requires version 2 as soon as personal accounts may sign in.
    requested_access_token_version = 2
  }

  public_client {
    redirect_uris = concat(
      ["${var.base_url}/api/connections/microsoft/callback"],
      # `janus microsoft login` waits for the answer on the Janus host itself.
      var.agent_tools ? ["http://localhost"] : [],
    )
  }

  required_resource_access {
    resource_app_id = data.azuread_service_principal.graph.client_id

    dynamic "resource_access" {
      for_each = toset(local.permissions)
      content {
        id   = data.azuread_service_principal.graph.oauth2_permission_scope_ids[resource_access.value]
        type = "Scope"
      }
    }
  }
}

resource "azuread_service_principal" "janus" {
  client_id = azuread_application.janus.client_id
  owners    = [data.azuread_client_config.current.object_id]
}

resource "azuread_service_principal_delegated_permission_grant" "janus" {
  count = var.admin_consent ? 1 : 0

  service_principal_object_id          = azuread_service_principal.janus.object_id
  resource_service_principal_object_id = data.azuread_service_principal.graph.object_id
  claim_values                         = concat(["openid", "profile", "offline_access"], local.permissions)
}
