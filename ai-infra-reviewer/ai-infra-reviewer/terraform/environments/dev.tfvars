# environments/dev.tfvars
# ──────────────────────────────────────────────────────────────────────────────
# This is the file from the commit that triggered the AI review finding.
#
# The engineer set allow_public_access = true during initial testing to
# quickly verify bucket access from a local script, then forgot to revert
# it. The configuration was technically valid and would have been applied.
#
# AI review finding F-001 (HIGH / SECURITY):
#   "The artifact bucket for project 'sidepoc' in 'dev' environment has
#    public access enabled. Based on its naming convention and usage in
#    the compute module, this bucket stores application build artifacts.
#    Public access is inconsistent with this intent and creates a data
#    exposure risk. Recommend setting allow_public_access = false and
#    validating that no external consumers require direct public bucket
#    access."
# ──────────────────────────────────────────────────────────────────────────────

project_name = "sidepoc"
environment  = "dev"
aws_region   = "us-east-1"

vpc_cidr           = "10.0.0.0/16"
availability_zones = ["us-east-1a", "us-east-1b"]

instance_type = "t3.small"
min_size      = 1
max_size      = 2

# ⚠️  This is the flag the AI reviewer caught.
# Should be: false
allow_public_access = true

# ⚠️  Also flagged: encryption disabled for "speed" during dev
enable_encryption = false
kms_key_arn       = null
