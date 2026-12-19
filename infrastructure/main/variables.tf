variable "project" {
  type    = string
  default = "bioplatform"
}

variable "region" {
  type    = string
  default = "ap-southeast-2"
}

variable "image_tag" {
  description = "Docker image tag for the analysis containers (the Git commit)."
  type        = string
}

variable "extra_web_origins" {
  description = "Other websites allowed to call the API: the Vercel copy and local development."
  type        = list(string)
  default     = ["https://bioinformatics-platform.vercel.app", "http://localhost:3000"]
}

variable "enable_cloudfront" {
  description = "Turn on after AWS Support has verified the account for CloudFront. Until then Vercel serves the site."
  type        = bool
  default     = false
}

# --- Limits that keep a public demo cheap and safe ---

variable "max_upload_mb" {
  type    = number
  default = 10
}

variable "max_ncbi_mb" {
  type    = number
  default = 2
}

variable "daily_job_limit" {
  type    = number
  default = 100
}

variable "max_vcpus" {
  description = "Total vCPUs AWS Batch may use at the same time. Each job uses 1."
  type        = number
  default     = 2
}

variable "job_timeout_seconds" {
  type    = number
  default = 600
}

variable "retention_days" {
  description = "Uploads, results, job records and logs are deleted after this many days."
  type        = number
  default     = 7
}

variable "api_rate_per_second" {
  type    = number
  default = 10
}

variable "api_burst" {
  type    = number
  default = 20
}
