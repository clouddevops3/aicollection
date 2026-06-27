# outputs.tf

output "vpc_id" {
  description = "ID of the created VPC"
  value       = module.networking.vpc_id
}

output "private_subnet_ids" {
  description = "IDs of the private subnets"
  value       = module.networking.private_subnet_ids
}

output "public_subnet_ids" {
  description = "IDs of the public subnets"
  value       = module.networking.public_subnet_ids
}

output "artifact_bucket_name" {
  description = "Name of the artifact S3 bucket"
  value       = module.storage.bucket_name
}

output "artifact_bucket_arn" {
  description = "ARN of the artifact S3 bucket"
  value       = module.storage.bucket_arn
  sensitive   = false
}

output "asg_name" {
  description = "Name of the Auto Scaling Group"
  value       = module.compute.asg_name
}
