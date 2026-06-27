# modules/storage/variables.tf

variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "allow_public_access" {
  type    = bool
  default = false
}

variable "enable_encryption" {
  type    = bool
  default = true
}

variable "kms_key_arn" {
  type    = string
  default = null
}
