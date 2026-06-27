# AI-Powered Infrastructure Reviewer

A GitHub Actions CI/CD pipeline that adds an AI review stage to Terraform deployments. The AI reviewer evaluates whether infrastructure changes *should* be deployed — not just whether they *can* be.

## What It Does 

```
fmt → validate → static-analysis → plan → ai-review → apply
                  (tfsec/Checkov)            (Claude)    (manual gate)
```

The AI review stage sends the generated Terraform plan + Checkov results to Claude and receives a structured JSON assessment covering:

- 🔒 **Security** — IAM over-permissiveness, public exposure, encryption gaps, network misconfigs
- ⚡ **Reliability** — Single points of failure, unhealthy defaults
- 💰 **Cost** — Right-sizing, lifecycle gaps, unnecessary resources
- 📋 **Compliance** — Deviations from CIS/NIST/SOC2 baselines
- 📐 **Best Practices** — Tagging, naming, operational hygiene

## The Finding That Prompted This

On one commit, the dev `tfvars` had `allow_public_access = true` — set during quick local testing and never reverted. The Terraform configuration was **syntactically valid** and would have passed fmt, validate, tfsec (soft_fail), and Checkov (soft_fail).

The AI reviewer flagged it as **HIGH / REQUIRES_CHANGES**:

> *"The bucket 'sidepoc-dev-artifacts' is configured with public access enabled. Based on its naming convention and usage by the compute module for deployment artifacts, public access is almost certainly unintentional. This would allow anyone on the internet to potentially enumerate or access bucket contents."*

## Project Structure

```
.
├── .github/workflows/
│   └── terraform-ci.yml          # Full pipeline definition
├── scripts/
│   ├── ai_reviewer.py            # Core: calls Claude, produces review JSON
│   ├── post_github_comment.py    # Posts formatted review to PR
│   └── check_severity.py         # Pipeline gate: fails on CRITICAL findings
├── terraform/
│   ├── main.tf                   # Root module
│   ├── variables.tf
│   ├── outputs.tf
│   ├── environments/
│   │   └── dev.tfvars            # The file with the misconfiguration
│   └── modules/
│       ├── networking/           # VPC, subnets, NAT, flow logs
│       ├── storage/              # S3 artifact bucket (the flagged resource)
│       └── compute/              # ASG with IMDSv2, private subnet placement
├── tests/
│   └── test_ai_reviewer.py       # Unit tests
├── review-output.example.json    # Sample AI review output
└── requirements.txt
```

## Setup

### 1. Required GitHub Secrets

| Secret | Description |
|--------|-------------|
| `ANTHROPIC_API_KEY` | Claude API key for AI review |
| `AWS_ACCESS_KEY_ID` | AWS credentials for Terraform |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials for Terraform |
| `AWS_REGION` | Target AWS region |

### 2. GitHub Environment

Create a `production` environment in your repo settings with a required reviewer — this gates the `apply` job.

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Run Tests

```bash
python -m pytest tests/ -v
```

### 5. Run the AI Reviewer Locally

```bash
export ANTHROPIC_API_KEY=your_key_here

# Generate a plan first
cd terraform
terraform init
terraform plan -out=tfplan -var-file=environments/dev.tfvars
terraform show -json tfplan > tfplan.json

# Run the AI review
cd ..
python scripts/ai_reviewer.py \
  --plan-file terraform/tfplan.json \
  --output my-review.json

cat my-review.json | python -m json.tool
```

## AI Review Output Schema

```json
{
  "summary": "Plain-English description of the change",
  "overall_risk": "CRITICAL|HIGH|MEDIUM|LOW|INFO",
  "recommendation": "APPROVE|APPROVE_WITH_NOTES|REQUIRES_CHANGES|BLOCK",
  "findings": [
    {
      "id": "F-001",
      "severity": "HIGH",
      "category": "SECURITY",
      "title": "Short title",
      "description": "What the issue is",
      "resource": "module.storage.aws_s3_bucket.artifacts",
      "recommendation": "What to do",
      "references": ["https://..."]
    }
  ],
  "positive_observations": ["Things done well"],
  "cost_estimate_notes": "Any cost observations",
  "reviewed_at": "2025-08-14T11:23:45+00:00"
}
```

## Pipeline Gates

The `check_severity.py` script can block the pipeline based on severity threshold:

```bash
# Fail only on CRITICAL (default)
python scripts/check_severity.py --review-file review.json --fail-on CRITICAL

# Fail on HIGH or above
python scripts/check_severity.py --review-file review.json --fail-on HIGH
```

## Philosophy

This tool is **not** a replacement for:
- `terraform validate` — syntax correctness
- `tfsec` — rule-based security scanning
- `Checkov` — policy-as-code compliance
- Human code review

It's an **additional reviewer** that understands intent. Traditional CI/CD answers *"Can this be deployed?"* This adds the question *"Should this be deployed?"*
