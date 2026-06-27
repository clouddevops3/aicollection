#!/usr/bin/env python3
"""
post_github_comment.py
──────────────────────
Reads the AI review JSON and posts a formatted comment to the GitHub PR
using the GitHub REST API.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import requests

SEVERITY_EMOJI = {
    "CRITICAL": "🔴",
    "HIGH": "🟠",
    "MEDIUM": "🟡",
    "LOW": "🔵",
    "INFO": "⚪",
}

RECOMMENDATION_BADGE = {
    "APPROVE": "✅ **APPROVE** — Safe to deploy",
    "APPROVE_WITH_NOTES": "✅ **APPROVE WITH NOTES** — Minor items to address",
    "REQUIRES_CHANGES": "⚠️ **REQUIRES CHANGES** — Fix issues before merging",
    "BLOCK": "🚫 **BLOCKED** — Critical issues found, do not deploy",
}

CATEGORY_EMOJI = {
    "SECURITY": "🔒",
    "RELIABILITY": "⚡",
    "COST": "💰",
    "COMPLIANCE": "📋",
    "BEST_PRACTICE": "📐",
}


def build_comment(review: dict) -> str:
    """Render the review JSON into a nicely formatted GitHub Markdown comment."""

    overall_risk = review.get("overall_risk", "UNKNOWN")
    recommendation = review.get("recommendation", "UNKNOWN")
    summary = review.get("summary", "No summary provided.")
    findings = review.get("findings", [])
    positives = review.get("positive_observations", [])
    cost_notes = review.get("cost_estimate_notes", "")
    reviewed_at = review.get("reviewed_at", "")

    risk_emoji = SEVERITY_EMOJI.get(overall_risk, "❓")
    rec_badge = RECOMMENDATION_BADGE.get(recommendation, f"**{recommendation}**")

    lines = [
        "## 🤖 AI Infrastructure Review",
        "",
        f"> {rec_badge}",
        "",
        f"**Risk Level:** {risk_emoji} `{overall_risk}`  ",
        f"**Summary:** {summary}",
        "",
        "---",
    ]

    # ── Findings ──────────────────────────────────────────────────────────────
    if findings:
        lines += ["", f"### Findings ({len(findings)})", ""]

        # Group by severity
        for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            sev_findings = [f for f in findings if f.get("severity") == sev]
            if not sev_findings:
                continue

            emoji = SEVERITY_EMOJI.get(sev, "")
            lines.append(f"<details>")
            lines.append(f"<summary>{emoji} <b>{sev}</b> — {len(sev_findings)} finding(s)</summary>")
            lines.append("")

            for finding in sev_findings:
                cat = finding.get("category", "")
                cat_emoji = CATEGORY_EMOJI.get(cat, "")
                fid = finding.get("id", "")
                title = finding.get("title", "Untitled")
                desc = finding.get("description", "")
                resource = finding.get("resource", "")
                rec = finding.get("recommendation", "")
                refs = finding.get("references", [])

                lines.append(f"#### {cat_emoji} `{fid}` {title}")
                if resource:
                    lines.append(f"**Resource:** `{resource}`  ")
                lines.append(f"**Issue:** {desc}  ")
                if rec:
                    lines.append(f"**Recommendation:** {rec}  ")
                if refs:
                    ref_links = " · ".join(f"[ref]({r})" for r in refs)
                    lines.append(f"**References:** {ref_links}  ")
                lines.append("")

            lines.append("</details>")
            lines.append("")
    else:
        lines += ["", "### ✅ No findings", ""]

    # ── Positive observations ─────────────────────────────────────────────────
    if positives:
        lines += ["### 👍 Positive Observations", ""]
        for obs in positives:
            lines.append(f"- {obs}")
        lines.append("")

    # ── Cost notes ────────────────────────────────────────────────────────────
    if cost_notes:
        lines += ["### 💰 Cost Notes", "", cost_notes, ""]

    # ── Footer ────────────────────────────────────────────────────────────────
    lines += [
        "---",
        f"*AI review generated at {reviewed_at} · Powered by [Claude](https://anthropic.com)*",
        "",
        "> ℹ️ This review augments — but does not replace — tfsec, Checkov, and human review.",
    ]

    return "\n".join(lines)


def post_comment(body: str, pr_number: int, repo: str, token: str) -> None:
    url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    response = requests.post(url, headers=headers, json={"body": body}, timeout=30)
    response.raise_for_status()
    print(f"✅ Comment posted: {response.json().get('html_url')}")


def main():
    parser = argparse.ArgumentParser(description="Post AI review as a GitHub PR comment")
    parser.add_argument("--review-file", required=True)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--repo", required=True, help="owner/repo")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("ERROR: GITHUB_TOKEN not set.", file=sys.stderr)
        sys.exit(1)

    review = json.loads(Path(args.review_file).read_text())
    comment_body = build_comment(review)

    print(f"📤 Posting review to PR #{args.pr} in {args.repo}...")
    post_comment(comment_body, args.pr, args.repo, token)


if __name__ == "__main__":
    main()
