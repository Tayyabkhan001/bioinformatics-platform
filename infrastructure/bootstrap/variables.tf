variable "project" {
  type    = string
  default = "bioplatform"
}

variable "region" {
  type    = string
  default = "ap-southeast-2"
}

variable "alert_email" {
  description = "Where budget alerts go. Keep it in terraform.tfvars, which is not committed."
  type        = string
  sensitive   = true
}

variable "budget_usd" {
  type    = number
  default = 3
}

variable "github_subjects" {
  description = "GitHub OIDC subjects allowed to deploy: only the 'production' environment of this repository."
  type        = list(string)
  default     = ["repo:Tayyabkhan001/bioinformatics-platform:environment:production"]
}
