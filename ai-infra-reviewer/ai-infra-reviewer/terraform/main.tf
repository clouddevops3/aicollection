# main.tf — Root module
# Demonstrates the actual infra that the AI reviewer flagged:
# an S3 bucket with overly broad network access + missing encryption
# that passed Terraform validate but was caught by the AI review.

terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket         = "my-tfstate-bucket"
    key            = "poc/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-lock"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

# ── Networking ────────────────────────────────────────────────────────────────
module "networking" {
  source = "./modules/networking"

  project_name       = var.project_name
  environment        = var.environment
  vpc_cidr           = var.vpc_cidr
  availability_zones = var.availability_zones
}

# ── Storage ───────────────────────────────────────────────────────────────────
module "storage" {
  source = "./modules/storage"

  project_name = var.project_name
  environment  = var.environment

  # ⚠️  THIS is the resource the AI reviewer flagged:
  # allow_public_access was set to true for "quick testing"
  # and was never reverted before the PR was opened.
  # tfsec and Checkov warned about it softly (soft_fail=true),
  # but the AI reviewer flagged it as HIGH severity with context:
  # "This bucket appears to store application artifacts based on
  #  its naming convention. Public access is unlikely to be
  #  intentional and poses a data exposure risk."
  allow_public_access = var.allow_public_access

  # Missing encryption — another AI finding
  enable_encryption = var.enable_encryption
  kms_key_arn       = var.kms_key_arn
}

# ── Compute ───────────────────────────────────────────────────────────────────
module "compute" {
  source = "./modules/compute"

  project_name     = var.project_name
  environment      = var.environment
  vpc_id           = module.networking.vpc_id
  private_subnets  = module.networking.private_subnet_ids
  instance_type    = var.instance_type
  min_size         = var.min_size
  max_size         = var.max_size
}
