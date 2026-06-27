#!/usr/bin/env python3
"""
tests/test_ai_reviewer.py
─────────────────────────
Unit tests for the AI reviewer scripts.
Run with: python -m pytest tests/ -v
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from ai_reviewer import (
    build_user_prompt,
    load_json_file,
    load_text_file,
    parse_review,
    summarise_checkov,
    summarise_plan,
)
from check_severity import main as severity_main
from post_github_comment import build_comment


# ── Fixtures ──────────────────────────────────────────────────────────────────

SAMPLE_PLAN_JSON = {
    "resource_changes": [
        {
            "address": "module.storage.aws_s3_bucket.artifacts",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "bucket": "sidepoc-dev-artifacts",
                    "tags": {"Environment": "dev"},
                },
            },
        },
        {
            "address": "module.storage.aws_s3_bucket_public_access_block.artifacts",
            "change": {
                "actions": ["create"],
                "before": None,
                "after": {
                    "block_public_acls": False,
                    "block_public_policy": False,
                    "ignore_public_acls": False,
                    "restrict_public_buckets": False,
                },
            },
        },
        {
            "address": "module.networking.aws_vpc.main",
            "change": {
                "actions": ["no-op"],
                "before": {"id": "vpc-123"},
                "after": {"id": "vpc-123"},
            },
        },
    ]
}

SAMPLE_CHECKOV_JSON = {
    "results": {
        "failed_checks": [
            {
                "check_id": "CKV_AWS_53",
                "check": {"name": "Ensure S3 bucket has block public ACLS enabled"},
                "resource": "module.storage.aws_s3_bucket_public_access_block.artifacts",
            },
            {
                "check_id": "CKV_AWS_19",
                "check": {"name": "Ensure all data stored in the S3 bucket is securely encrypted"},
                "resource": "module.storage.aws_s3_bucket.artifacts",
            },
        ]
    }
}

SAMPLE_REVIEW_JSON = {
    "summary": "Two security issues found in storage module.",
    "overall_risk": "HIGH",
    "recommendation": "REQUIRES_CHANGES",
    "findings": [
        {
            "id": "F-001",
            "severity": "HIGH",
            "category": "SECURITY",
            "title": "S3 Public Access Enabled",
            "description": "Public access block is disabled.",
            "resource": "module.storage.aws_s3_bucket_public_access_block.artifacts",
            "recommendation": "Set allow_public_access = false",
            "references": ["https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html"],
        },
        {
            "id": "F-002",
            "severity": "LOW",
            "category": "COST",
            "title": "No lifecycle policy",
            "description": "Versioned bucket has no expiry rule.",
            "resource": "module.storage.aws_s3_bucket.artifacts",
            "recommendation": "Add lifecycle rule.",
            "references": [],
        },
    ],
    "positive_observations": ["IMDSv2 enforced on EC2 instances."],
    "cost_estimate_notes": "NAT Gateways cost ~$65/month.",
    "reviewed_at": "2025-08-14T11:23:45+00:00",
}


# ── Tests: summarise_plan ─────────────────────────────────────────────────────

class TestSummarisePlan:
    def test_skips_noop_resources(self):
        summary = summarise_plan(SAMPLE_PLAN_JSON)
        assert "aws_vpc.main" not in summary  # no-op should be excluded

    def test_includes_create_resources(self):
        summary = summarise_plan(SAMPLE_PLAN_JSON)
        assert "aws_s3_bucket.artifacts" in summary

    def test_empty_plan(self):
        result = summarise_plan({})
        assert "No" in result  # Either "No plan JSON" or "No resource changes"

    def test_none_plan(self):
        result = summarise_plan(None)
        assert "No plan JSON" in result

    def test_strips_sensitive_keys(self):
        plan = {
            "resource_changes": [{
                "address": "aws_db_instance.main",
                "change": {
                    "actions": ["create"],
                    "before": None,
                    "after": {"username": "admin", "password": "supersecret123"},
                },
            }]
        }
        summary = summarise_plan(plan)
        assert "supersecret123" not in summary
        assert "username" in summary  # non-sensitive key kept


# ── Tests: summarise_checkov ──────────────────────────────────────────────────

class TestSummariseCheckov:
    def test_lists_failed_checks(self):
        summary = summarise_checkov(SAMPLE_CHECKOV_JSON)
        assert "CKV_AWS_53" in summary
        assert "CKV_AWS_19" in summary

    def test_none_returns_message(self):
        result = summarise_checkov(None)
        assert "No Checkov results" in result

    def test_empty_failures(self):
        result = summarise_checkov({"results": {"failed_checks": []}})
        assert "No failed checks" in result

    def test_caps_at_30_checks(self):
        many_checks = {
            "results": {
                "failed_checks": [
                    {"check_id": f"CKV_{i}", "check": {"name": f"Check {i}"}, "resource": f"res_{i}"}
                    for i in range(50)
                ]
            }
        }
        summary = summarise_checkov(many_checks)
        assert "truncated" in summary


# ── Tests: parse_review ───────────────────────────────────────────────────────

class TestParseReview:
    def test_parses_clean_json(self):
        raw = json.dumps(SAMPLE_REVIEW_JSON)
        result = parse_review(raw)
        assert result["overall_risk"] == "HIGH"

    def test_strips_markdown_fences(self):
        raw = f"```json\n{json.dumps(SAMPLE_REVIEW_JSON)}\n```"
        result = parse_review(raw)
        assert result["recommendation"] == "REQUIRES_CHANGES"

    def test_invalid_json_raises(self):
        with pytest.raises(json.JSONDecodeError):
            parse_review("not valid json at all")


# ── Tests: build_comment ──────────────────────────────────────────────────────

class TestBuildComment:
    def test_contains_recommendation(self):
        comment = build_comment(SAMPLE_REVIEW_JSON)
        assert "REQUIRES CHANGES" in comment

    def test_contains_findings(self):
        comment = build_comment(SAMPLE_REVIEW_JSON)
        assert "F-001" in comment
        assert "S3 Public Access Enabled" in comment

    def test_contains_positive_observations(self):
        comment = build_comment(SAMPLE_REVIEW_JSON)
        assert "IMDSv2" in comment

    def test_contains_risk_level(self):
        comment = build_comment(SAMPLE_REVIEW_JSON)
        assert "HIGH" in comment

    def test_block_recommendation(self):
        review = {**SAMPLE_REVIEW_JSON, "recommendation": "BLOCK", "overall_risk": "CRITICAL"}
        comment = build_comment(review)
        assert "BLOCKED" in comment

    def test_no_findings(self):
        review = {**SAMPLE_REVIEW_JSON, "findings": [], "recommendation": "APPROVE", "overall_risk": "INFO"}
        comment = build_comment(review)
        assert "No findings" in comment


# ── Tests: file loaders ───────────────────────────────────────────────────────

class TestFileLoaders:
    def test_load_json_file(self, tmp_path):
        p = tmp_path / "test.json"
        p.write_text(json.dumps({"key": "value"}))
        result = load_json_file(str(p))
        assert result == {"key": "value"}

    def test_load_json_file_missing(self):
        result = load_json_file("/nonexistent/path.json")
        assert result is None

    def test_load_text_file(self, tmp_path):
        p = tmp_path / "plan.txt"
        p.write_text("Terraform will perform...")
        result = load_text_file(str(p))
        assert "Terraform will perform" in result

    def test_load_text_file_missing(self):
        result = load_text_file("/nonexistent/plan.txt")
        assert result is None


# ── Tests: build_user_prompt ──────────────────────────────────────────────────

class TestBuildUserPrompt:
    def test_includes_all_sections(self):
        prompt = build_user_prompt("## Plan\nsome change", "## Checkov\nCKV_001", "Terraform plan output")
        assert "Plan" in prompt
        assert "Checkov" in prompt
        assert "Terraform plan output" in prompt

    def test_truncates_plan_text(self):
        long_plan = "\n".join(f"line {i}" for i in range(300))
        prompt = build_user_prompt("plan summary", "checkov", long_plan)
        # Should only contain first 200 lines
        assert "line 199" in prompt
        assert "line 200" not in prompt


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
