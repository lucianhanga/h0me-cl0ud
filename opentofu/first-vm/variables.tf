variable "server_name" {
  description = "Name of the OpenTofu-owned VM"
  type        = string
  default     = "h0me-tofu-01"

  validation {
    condition     = var.server_name == "h0me-tofu-01"
    error_message = "This example owns only h0me-tofu-01; do not target another VM."
  }
}

variable "auth_url" {
  description = "Optional Keystone URL, for example through the reviewed SSH tunnel"
  type        = string
  default     = null
}

variable "endpoint_overrides" {
  description = "Optional OpenStack service endpoint overrides through the reviewed SSH tunnel"
  type        = map(string)
  default     = {}
}
