#!/usr/bin/env python3
"""
check_severity.py
─────────────────
Reads the AI review output and exits non-zero if any finding
meets or exceeds the specified severity threshold.
This is the gate that can BLOCK a pipeline.
"""

import argparse
import json
import sys
from pathlib import Path

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def main():
    parser = argparse.ArgumentParser(description="Gate pipeline on AI review severity")
    parser.add_argument("--review-file", required=True)
    parser.add_argument(
        "--fail-on",
        default="CRITICAL",
        choices=list(SEVERITY_RANK.keys()),
        help="Minimum severity level that causes a pipeline failure",
    )
    args = parser.parse_args()

    review = json.loads(Path(args.review_file).read_text())
    threshold = SEVERITY_RANK[args.fail_on]

    blocking_findings = [
        f
        for f in review.get("findings", [])
        if SEVERITY_RANK.get(f.get("severity", "INFO"), 0) >= threshold
    ]

    recommendation = review.get("recommendation", "")
    if recommendation == "BLOCK":
        print(f"🚫 AI review recommends BLOCKING this deployment.")
        print(f"   Overall Risk: {review.get('overall_risk')}")
        for f in blocking_findings:
            sev = f.get("severity")
            title = f.get("title")
            resource = f.get("resource", "N/A")
            print(f"   [{sev}] {title} (resource: {resource})")
        sys.exit(1)

    if blocking_findings:
        print(
            f"❌ Found {len(blocking_findings)} finding(s) at or above "
            f"'{args.fail_on}' threshold:"
        )
        for f in blocking_findings:
            sev = f.get("severity")
            title = f.get("title")
            resource = f.get("resource", "N/A")
            print(f"   [{sev}] {title} (resource: {resource})")
        sys.exit(1)

    print(
        f"✅ No findings at or above '{args.fail_on}' threshold. "
        f"Pipeline may proceed."
    )
    print(f"   Recommendation: {recommendation}")
    sys.exit(0)


if __name__ == "__main__":
    main()
