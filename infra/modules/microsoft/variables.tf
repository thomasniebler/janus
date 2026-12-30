variable "base_url" {
  description = "Public address of Janus, the same as JANUS_BASE_URL."
  type        = string

  validation {
    condition     = can(regex("^(https://|http://localhost(:|/|$))", var.base_url)) && !endswith(var.base_url, "/")
    error_message = "Microsoft accepts https:// addresses and http://localhost only, here without a slash at the end."
  }
}

variable "display_name" {
  description = "The name users see on Microsoft's sign-in page."
  type        = string
  default     = "Janus"
}

variable "sign_in_audience" {
  description = "Who may sign in: AzureADMyOrg (this tenant), AzureADMultipleOrgs or AzureADandPersonalMicrosoftAccount."
  type        = string
  default     = "AzureADMyOrg"

  validation {
    condition = contains(
      ["AzureADMyOrg", "AzureADMultipleOrgs", "AzureADandPersonalMicrosoftAccount"], var.sign_in_audience
    )
    error_message = "Use AzureADMyOrg, AzureADMultipleOrgs or AzureADandPersonalMicrosoftAccount."
  }
}

variable "send_mail" {
  description = "Also list Mail.Send, and Chat.ReadWrite with agent_tools. Janus still asks before every message."
  type        = bool
  default     = false
}

variable "tasks" {
  description = "Also list Tasks.ReadWrite, so that users can keep their tasks in Microsoft To Do."
  type        = bool
  default     = false
}

variable "agent_tools" {
  description = "Also set up the instance-wide Microsoft 365 tools (Outlook, calendar and Teams in chat)."
  type        = bool
  default     = false
}

variable "admin_consent" {
  description = "Consent to the permissions for everyone in the tenant. Needs an administrator role."
  type        = bool
  default     = false
}
