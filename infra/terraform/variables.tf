variable "project" {
  type    = string
  default = "support-assistant"
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}

variable "image_tag" {
  description = "Backend image tag to run. CI deploys new tags by updating the ECS service directly."
  type        = string
  default     = "latest"
}

variable "anthropic_model" {
  type    = string
  default = "claude-haiku-5-5"
}

variable "sagemaker_endpoint_name" {
  description = "Name of the SageMaker endpoint serving the pretrained churn model. Empty = heuristic fallback."
  type        = string
  default     = ""
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "desired_count" {
  type    = number
  default = 1
}

variable "github_repo" {
  description = "owner/name of the GitHub repo allowed to deploy via OIDC."
  type        = string
  default     = "Chaitali04509/agentic-support-assistant"
}

variable "create_github_oidc_provider" {
  description = "Set false if the account already has the token.actions.githubusercontent.com provider."
  type        = bool
  default     = true
}

variable "alarm_email" {
  description = "Optional email for CloudWatch alarm notifications."
  type        = string
  default     = ""
}
