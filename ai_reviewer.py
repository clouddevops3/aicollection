#!/usr/bin/env python3
"""
ai_reviewer.py
──────────────
Core AI-powered infrastructure review script.
Sends the Terraform plan + Checkov results to Claude and
structures the response into a machine-readable review report.
"""

import argparse
import json
import os
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import anthropic

# ── Severity rankings ─────────────────────────────────────────────────────────
SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}

REVIEW_SYSTEM_PROMPT = """
You are a senior cloud infrastructure security architect and DevOps expert.
You review Terraform plans and infrastructure-as-code changes for security,
reliability, cost, and best-practice issues.

Your job is NOT to replace static analysis tools like tfsec or Checkov.
Your job is to understand the INTENT of the change and evaluate whether
it SHOULD be deployed — not just whether it CAN be deployed.

Focus on:
1. SECURITY — IAM/RBAC over-permissiveness, public exposure, encryption gaps, network misconfigs
2. RELIABILITY — single points of failure, missing redundancy, unhealthy defaults
3. COST — obvious cost traps, right-sizing, reserved vs on-demand choices
4. COMPLIANCE — deviations from common baselines (CIS, NIST, SOC2)
5. BEST PRACTICES — naming conventions, tagging, resource lifecycle

Return ONLY valid JSON matching this exact schema:
{
  "summary": "<1-2 sentence plain-English summary of the change>",
  "overall_risk": "CRITICAL|HIGH|MEDIUM|LOW|INFO",
  "recommendation": "APPROVE|APPROVE_WITH_NOTES|REQUIRES_CHANGES|BLOCK",
  "findings": [
    {
      "id": "F-001",
      "severity": "CRITICAL|HIGH|MEDIUM|LOW|INFO",
      "category": "SECURITY|RELIABILITY|COST|COMPLIANCE|BEST_PRACTICE",
      "title": "<short title>",
      "description": "<what the issue is>",
      "resource": "<terraform resource address if applicable>",
      "recommendation": "<what the engineer should do>",
      "references": ["<url or doc ref>"]
    }
  ],
  "positive_observations": ["<things done well>"],
  "cost_estimate_notes": "<any cost observations>",
  "reviewed_at": "<ISO8601 timestamp>"
}
Do not include markdown fences or any text outside the JSON object.
""".strip()


def load_json_file(path: str) -> dict | list | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError:
        return None


def load_text_file(path: str) -> str | None:
    p = Path(path)
    if not p.exists():
        return None
    return p.read_text()


def summarise_plan(plan_json: dict) -> str:
    """Produce a compact, token-efficient summary of the terraform plan."""
    if not plan_json:
        return "No plan JSON available."

    changes = plan_json.get("resource_changes", [])
    if not changes:
        return "No resource changes detected in plan."

    lines = ["## Terraform Resource Changes\n"]
    for rc in changes:
        actions = rc.get("change", {}).get("actions", [])
        if "no-op" in actions:
            continue
        addr = rc.get("address", "unknown")
        action_str = "+".join(a.upper()[0] for a in actions)  # C/D/U/R
        before = rc.get("change", {}).get("before") or {}
        after = rc.get("change", {}).get("after") or {}
        lines.append(f"### [{action_str}] {addr}")
        # Include after-state config — strip sensitive fields
        config = {
            k: v
            for k, v in after.items()
            if k not in ("password", "secret", "token", "private_key")
            and not k.endswith("_hash")
        }
        lines.append(f"```json\n{json.dumps(config, indent=2, default=str)}\n```")

    return "\n".join(lines)


def summarise_checkov(checkov_json: dict | list | None) -> str:
    """Pull failed Checkov checks into a readable summary."""
    if not checkov_json:
        return "No Checkov results available."

    # Checkov output can be a list of results or wrapped in a dict
    results = checkov_json if isinstance(checkov_json, list) else [checkov_json]
    failed_checks = []

    for result in results:
        if isinstance(result, dict):
            checks = result.get("results", {}).get("failed_checks", [])
            failed_checks.extend(checks)

    if not failed_checks:
        return "Checkov: No failed checks."

    lines = [f"## Checkov Failed Checks ({len(failed_checks)} total)\n"]
    for check in failed_checks[:30]:  # Cap at 30 to stay within context window
        check_id = check.get("check_id", "N/A")
        check_name = check.get("check", {}).get("name", "Unknown")
        resource = check.get("resource", "N/A")
        lines.append(f"- **{check_id}** `{resource}`: {check_name}")

    if len(failed_checks) > 30:
        lines.append(f"\n_...and {len(failed_checks) - 30} more checks (truncated)_")

    return "\n".join(lines)


def build_user_prompt(plan_summary: str, checkov_summary: str, plan_text: str) -> str:
    """Compose the user message for Claude."""
    return textwrap.dedent(f"""
        Please review the following Terraform infrastructure changes and provide
        your assessment as JSON per the schema in your system instructions.

        ---

        {plan_summary}

        ---

        {checkov_summary}

        ---

        ## Raw Terraform Plan Output (truncated to 200 lines)

        ```
        {chr(10).join((plan_text or "").splitlines()[:200])}
        ```

        Provide your complete JSON review now.
    """).strip()


def call_claude(user_prompt: str, api_key: str) -> str:
    """Send the review request to Claude and return raw response text."""
    client = anthropic.Anthropic(api_key=api_key)

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=REVIEW_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    return message.content[0].text


def parse_review(raw: str) -> dict:
    """Parse Claude's JSON response, stripping any accidental markdown fences."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    return json.loads(text.strip())


def main():
    parser = argparse.ArgumentParser(description="AI-powered Terraform plan reviewer")
    parser.add_argument("--plan-file", required=True, help="Path to tfplan.json")
    parser.add_argument("--checkov-file", help="Path to checkov-results.json")
    parser.add_argument("--plan-text", help="Path to plan.txt (human-readable)")
    parser.add_argument("--output", default="review-output.json", help="Output file path")
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY environment variable not set.", file=sys.stderr)
        sys.exit(1)

    print("📂 Loading plan artifacts...")
    plan_json = load_json_file(args.plan_file)
    checkov_json = load_json_file(args.checkov_file) if args.checkov_file else None
    plan_text = load_text_file(args.plan_text) if args.plan_text else None

    if plan_json is None:
        print(f"ERROR: Could not load plan file: {args.plan_file}", file=sys.stderr)
        sys.exit(1)

    print("🔍 Summarising plan changes...")
    plan_summary = summarise_plan(plan_json)
    checkov_summary = summarise_checkov(checkov_json)

    print("🤖 Sending to Claude for AI review...")
    user_prompt = build_user_prompt(plan_summary, checkov_summary, plan_text or "")
    raw_response = call_claude(user_prompt, api_key)

    print("📝 Parsing AI review response...")
    try:
        review = parse_review(raw_response)
    except json.JSONDecodeError as e:
        print(f"ERROR: Failed to parse Claude response as JSON: {e}", file=sys.stderr)
        print("Raw response:", raw_response[:500], file=sys.stderr)
        sys.exit(1)

    # Stamp the review time if Claude didn't
    review.setdefault("reviewed_at", datetime.now(timezone.utc).isoformat())

    # Write output
    Path(args.output).write_text(json.dumps(review, indent=2))
    print(f"✅ Review written to {args.output}")

    # Print summary to console
    risk = review.get("overall_risk", "UNKNOWN")
    recommendation = review.get("recommendation", "UNKNOWN")
    findings = review.get("findings", [])
    print(f"\n{'='*60}")
    print(f"  AI REVIEW COMPLETE")
    print(f"  Overall Risk:     {risk}")
    print(f"  Recommendation:   {recommendation}")
    print(f"  Findings:         {len(findings)}")
    print(f"{'='*60}")

    for finding in findings:
        sev = finding.get("severity", "?")
        title = finding.get("title", "Untitled")
        print(f"  [{sev}] {title}")


if __name__ == "__main__":
    main()
