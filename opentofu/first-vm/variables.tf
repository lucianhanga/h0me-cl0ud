variable "server_name" {
  description = "Name of the OpenTofu-owned VM"
  type        = string
  default     = "h0me-tofu-01"

  validation {
    condition     = var.server_name == "h0me-tofu-01"
    error_message = "This example owns only h0me-tofu-01; do not target another VM."
  }
}
