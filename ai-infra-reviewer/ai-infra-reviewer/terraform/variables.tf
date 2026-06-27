# variables.tf

variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name prefix used in resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, staging, prod."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "List of AZs to deploy into"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "instance_type" {
  description = "EC2 instance type for the compute module"
  type        = string
  default     = "t3.small"
}

variable "min_size" {
  description = "Minimum number of instances in the ASG"
  type        = number
  default     = 1
}

variable "max_size" {
  description = "Maximum number of instances in the ASG"
  type        = number
  default     = 3
}

# ── Storage flags that triggered the AI review finding ────────────────────────

variable "allow_public_access" {
  description = <<-EOT
    Allow public access to the artifact S3 bucket.
    WARNING: The AI reviewer flagged this as HIGH severity.
    This should be false in all environments except where
    explicitly required and approved.
  EOT
  type        = bool
  default     = false  # Safe default — was accidentally set to true in the PR
}

variable "enable_encryption" {
  description = "Enable SSE-KMS encryption on the S3 bucket"
  type        = bool
  default     = true
}

variable "kms_key_arn" {
  description = "ARN of the KMS key for S3 encryption (required if enable_encryption=true)"
  type        = string
  default     = null
}
