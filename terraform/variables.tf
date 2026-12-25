variable "region" {
  description = "Must be a Region that offers the DuckDB engine preview. The test data is in us-east-1."
  type        = string
  default     = "us-east-1"
}

variable "name" {
  description = "Prefix for everything this creates."
  type        = string
  default     = "athena-engine-test"
}

variable "budget_usd" {
  description = "Monthly budget that triggers the email alerts. It does not stop spending."
  type        = number
  default     = 20
}

variable "alert_email" {
  description = "Where to send the budget alerts. Set it in terraform.tfvars, which Git ignores."
  type        = string
  sensitive   = true
}
