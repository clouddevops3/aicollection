# modules/storage/main.tf
# Artifact storage bucket — the resource flagged by the AI reviewer

resource "aws_s3_bucket" "artifacts" {
  bucket = "${var.project_name}-${var.environment}-artifacts"

  tags = {
    Name    = "${var.project_name}-${var.environment}-artifacts"
    Purpose = "build-artifacts"
  }
}

# ── Public access block ───────────────────────────────────────────────────────
# The AI reviewer caught that this was set to allow public access.
# When allow_public_access = true, all four block_* settings are false,
# meaning S3 will not prevent public ACLs or policies from being applied.
resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  block_public_acls       = !var.allow_public_access
  block_public_policy     = !var.allow_public_access
  ignore_public_acls      = !var.allow_public_access
  restrict_public_buckets = !var.allow_public_access
}

# ── Versioning ────────────────────────────────────────────────────────────────
resource "aws_s3_bucket_versioning" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  versioning_configuration {
    status = "Enabled"
  }
}

# ── Encryption ────────────────────────────────────────────────────────────────
# Second AI finding: encryption was disabled entirely.
# The AI noted: "Build artifacts may contain compiled binaries, configs,
# or environment-specific settings. Encryption at rest is a baseline
# security control and should not be disabled even in dev environments."
resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  count  = var.enable_encryption ? 1 : 0
  bucket = aws_s3_bucket.artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = var.kms_key_arn != null ? "aws:kms" : "AES256"
      kms_master_key_id = var.kms_key_arn
    }
    bucket_key_enabled = var.kms_key_arn != null
  }
}

# ── Lifecycle rules ───────────────────────────────────────────────────────────
# AI finding F-003 (LOW / COST): "No lifecycle policy defined.
# Artifact buckets typically accumulate versions over time.
# Consider adding a lifecycle rule to expire old versions
# after 30-90 days to control storage costs."
resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}
