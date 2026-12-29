variable "project_id" {
  description = "The existing Google Cloud project that holds the OAuth client of Janus."
  type        = string
}

variable "base_url" {
  description = "Public address of Janus, the same as JANUS_BASE_URL."
  type        = string

  validation {
    condition     = can(regex("^https?://[^/]+(/.*[^/])?$", var.base_url))
    error_message = "Give the address with http:// or https:// and without a slash at the end."
  }
}

variable "drive" {
  description = "Also enable what coaches and the Google Docs and Sheets tools need."
  type        = bool
  default     = true
}
