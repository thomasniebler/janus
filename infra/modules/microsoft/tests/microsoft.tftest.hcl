mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = {
      tenant_id = "11111111-1111-1111-1111-111111111111"
      object_id = "22222222-2222-2222-2222-222222222222"
    }
  }
  mock_data "azuread_application_published_app_ids" {
    defaults = { result = { MicrosoftGraph = "00000003-0000-0000-c000-000000000000" } }
  }
  mock_data "azuread_service_principal" {
    defaults = {
      client_id = "00000003-0000-0000-c000-000000000000"
      object_id = "33333333-3333-3333-3333-333333333333"
      oauth2_permission_scope_ids = {
        "Calendars.Read"        = "00000000-0000-0000-0000-000000000001"
        "Calendars.Read.Shared" = "00000000-0000-0000-0000-000000000002"
        "Chat.Read"             = "00000000-0000-0000-0000-000000000003"
        "Chat.ReadWrite"        = "00000000-0000-0000-0000-000000000004"
        "Mail.Read"             = "00000000-0000-0000-0000-000000000005"
        "Mail.Send"             = "00000000-0000-0000-0000-000000000006"
        "Tasks.ReadWrite"       = "00000000-0000-0000-0000-000000000008"
        "User.Read"             = "00000000-0000-0000-0000-000000000007"
      }
    }
  }
  mock_resource "azuread_application" {
    defaults = { client_id = "44444444-4444-4444-4444-444444444444" }
  }
  mock_resource "azuread_service_principal" {
    defaults = { object_id = "55555555-5555-5555-5555-555555555555" }
  }
}

variables {
  base_url = "https://janus.example.org"
}

run "the_default_only_reads" {
  assert {
    condition     = output.permissions == tolist(["Calendars.Read.Shared", "Mail.Read"])
    error_message = "Without any option Janus may only read calendars and mail."
  }
  assert {
    condition = azuread_application.janus.public_client[0].redirect_uris == toset(
      ["https://janus.example.org/api/connections/microsoft/callback"]
    )
    error_message = "The redirect URI must be the callback of Janus."
  }
  assert {
    condition     = output.tenant_id == "11111111-1111-1111-1111-111111111111"
    error_message = "One tenant signs in at that tenant."
  }
  assert {
    condition     = length(azuread_service_principal_delegated_permission_grant.janus) == 0
    error_message = "Consent for everyone must be asked for."
  }
}

run "every_option" {
  variables {
    send_mail        = true
    tasks            = true
    agent_tools      = true
    admin_consent    = true
    sign_in_audience = "AzureADandPersonalMicrosoftAccount"
  }
  assert {
    condition = toset(output.permissions) == toset([
      "Calendars.Read", "Calendars.Read.Shared", "Chat.Read", "Chat.ReadWrite", "Mail.Read", "Mail.Send",
      "Tasks.ReadWrite", "User.Read",
    ])
    error_message = "All permissions from the docs must be listed."
  }
  assert {
    condition     = contains(azuread_application.janus.public_client[0].redirect_uris, "http://localhost")
    error_message = "The sign-in on the Janus host needs http://localhost."
  }
  assert {
    condition     = output.tenant_id == "common"
    error_message = "Accounts from elsewhere sign in at common."
  }
  assert {
    condition = contains(
      azuread_service_principal_delegated_permission_grant.janus[0].claim_values, "offline_access"
    )
    error_message = "Consent must cover staying signed in."
  }
}

run "plain_http_is_refused" {
  command = plan
  variables {
    base_url = "http://janus.example.org"
  }
  expect_failures = [var.base_url]
}
