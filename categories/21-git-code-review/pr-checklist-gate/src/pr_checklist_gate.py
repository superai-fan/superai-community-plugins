"""PR Review Gate & Policy Checklist Engine (pr-checklist-gate).

Pure Python 3.12 stdlib implementation providing:
- Policy-driven PR merge gate evaluation (default / strict / hotfix / custom)
- PR title and description hygiene linter
- Multi-profile policy comparison matrix
- Tailored Markdown review checklist generator
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-pr-checklist-gate"

POLICY_PROFILES: dict[str, dict[str, Any]] = {
    "default": {
        "min_approvals": 1,
        "max_lines_changed": 500,
        "min_test_ratio": 0.15,
        "require_ci_green": True,
        "require_linked_issue": True,
        "require_conventional_title": True,
        "require_test_plan": True,
        "block_labels": ["do-not-merge", "wip", "blocked"],
        "exempt_test_labels": ["docs-only", "chore"],
        "require_changelog_on_feat": False,
    },
    "strict": {
        "min_approvals": 2,
        "max_lines_changed": 300,
        "min_test_ratio": 0.25,
        "require_ci_green": True,
        "require_linked_issue": True,
        "require_conventional_title": True,
        "require_test_plan": True,
        "block_labels": ["do-not-merge", "wip", "blocked", "needs-security-review"],
        "exempt_test_labels": ["docs-only"],
        "require_changelog_on_feat": True,
    },
    "hotfix": {
        "min_approvals": 1,
        "max_lines_changed": 150,
        "min_test_ratio": 0.10,
        "require_ci_green": True,
        "require_linked_issue": False,
        "require_conventional_title": False,
        "require_test_plan": True,
        "block_labels": ["do-not-merge"],
        "exempt_test_labels": ["docs-only"],
        "require_changelog_on_feat": False,
    },
}

_CONV_TITLE = r"^(?:feat|fix|perf|refactor|docs|test|build|ci|chore|style|revert)(?:\([^()\r\n]+\))?!?: .+"
_ISSUE_REF = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?)\s+#\d+|(?<![A-Za-z0-9_])#\d+"


def _resolve_policy(policy: str | dict[str, Any] | None) -> tuple[str, dict[str, Any]]:
    if policy is None:
        return "default", dict(POLICY_PROFILES["default"])
    if isinstance(policy, str):
        key = policy.strip().lower()
        if key not in POLICY_PROFILES:
            raise ValueError(f"Unknown policy profile: {policy!r}. Available: {sorted(POLICY_PROFILES)}")
        return key, dict(POLICY_PROFILES[key])
    if isinstance(policy, dict):
        base = dict(POLICY_PROFILES["default"])
        base.update(policy)
        return "custom", base
    raise ValueError("'policy' must be a profile name string or policy dict.")


def lint_pr_description(title: str, body: str = "") -> dict[str, Any]:
    """Lint PR title and description for clarity, issue linkage, and test plan."""
    if not isinstance(title, str):
        raise ValueError("'title' must be a string.")
    clean_title = title.strip()
    clean_body = (body or "").strip()

    has_conv_title = bool(re.match(_CONV_TITLE, clean_title))
    issues = re.findall(r"(?<![A-Za-z0-9_])#(\d+)", f"{clean_title}\n{clean_body}")
    has_issue_ref = bool(re.search(_ISSUE_REF, f"{clean_title}\n{clean_body}", flags=re.IGNORECASE))
    has_test_plan = bool(re.search(r"(?:##?\s*test(?:\s+plan)?|pytest|unit tests?|verified with)", clean_body, flags=re.IGNORECASE))
    has_summary = len(clean_body) >= 20
    has_breaking_note = bool(re.search(r"breaking[\s-]+change", clean_body, flags=re.IGNORECASE)) or bool(
        re.match(r"^[a-z]+(?:\([^)]+\))?!:", clean_title)
    )

    findings: list[str] = []
    if not clean_title:
        findings.append("PR title is empty.")
    elif not has_conv_title:
        findings.append("Title does not follow Conventional Commits format.")
    if not has_summary:
        findings.append("Description is too short (< 20 chars); add motivation/summary.")
    if not has_issue_ref:
        findings.append("No linked issue reference (e.g. 'Closes #123') found.")
    if not has_test_plan:
        findings.append("No test plan or verification section detected.")

    score = 100
    if not has_conv_title:
        score -= 20
    if not has_summary:
        score -= 25
    if not has_issue_ref:
        score -= 25
    if not has_test_plan:
        score -= 30

    return {
        "score": max(0, score),
        "has_conventional_title": has_conv_title,
        "has_summary": has_summary,
        "has_linked_issue": has_issue_ref,
        "has_test_plan": has_test_plan,
        "has_breaking_indicator": has_breaking_note,
        "referenced_issues": [f"#{i}" for i in dict.fromkeys(issues)],
        "findings": findings,
    }


def evaluate_pr_gate(
    pr: dict[str, Any],
    policy: str | dict[str, Any] | None = "default",
) -> dict[str, Any]:
    """Evaluate a PR metadata object against a merge policy profile."""
    if not isinstance(pr, dict):
        raise ValueError("'pr' must be a JSON object.")

    profile_name, rules = _resolve_policy(policy)
    title = str(pr.get("title", ""))
    body = str(pr.get("body", ""))
    labels = [str(lbl).strip().lower() for lbl in (pr.get("labels") or [])]
    changed_files = [str(f).replace("\\", "/") for f in (pr.get("changed_files") or [])]
    approvals = int(pr.get("approvals", 0) or 0)
    ci_passed = bool(pr.get("ci_passed", False))
    draft = bool(pr.get("draft", False))
    has_conflicts = bool(pr.get("has_conflicts", False))
    unresolved_threads = int(pr.get("unresolved_threads", 0) or 0)
    lines_changed = int(pr.get("lines_changed", 0) or 0)
    test_lines = int(pr.get("test_lines", 0) or 0)
    desc_lint = lint_pr_description(title, body)

    prod_lines = max(0, lines_changed - test_lines)
    test_ratio = round(test_lines / prod_lines, 2) if prod_lines > 0 else 1.0
    label_set = set(labels)
    exempt_tests = bool(label_set & set(rules["exempt_test_labels"]))

    checks: list[dict[str, str]] = []

    def record(check_id: str, status: str, detail: str) -> None:
        checks.append({"id": check_id, "status": status, "detail": detail})

    record("draft_state", "block" if draft else "pass", "PR is still marked draft." if draft else "Ready for review.")
    record("merge_conflicts", "block" if has_conflicts else "pass", "Merge conflicts detected." if has_conflicts else "No merge conflicts.")

    blocked_lbls = sorted(label_set & {lbl.lower() for lbl in rules["block_labels"]})
    record(
        "blocking_labels",
        "block" if blocked_lbls else "pass",
        f"Blocking label(s): {', '.join(blocked_lbls)}." if blocked_lbls else "No blocking labels.",
    )

    if rules["require_ci_green"]:
        record("ci_status", "pass" if ci_passed else "block", "All required CI checks passed." if ci_passed else "CI checks have not passed.")

    min_app = int(rules["min_approvals"])
    record(
        "approvals",
        "pass" if approvals >= min_app else "block",
        f"{approvals}/{min_app} required approval(s).",
    )

    record(
        "review_threads",
        "pass" if unresolved_threads == 0 else "block",
        "All review threads resolved." if unresolved_threads == 0 else f"{unresolved_threads} unresolved review thread(s).",
    )

    max_lines = int(rules["max_lines_changed"])
    record(
        "diff_size",
        "pass" if lines_changed <= max_lines else "warn",
        f"{lines_changed} lines changed (policy limit {max_lines}).",
    )

    min_ratio = float(rules["min_test_ratio"])
    if exempt_tests or prod_lines == 0:
        record("test_ratio", "pass", "Test ratio check exempt for non-code/docs change.")
    elif test_ratio >= min_ratio:
        record("test_ratio", "pass", f"Test-to-code ratio {test_ratio} meets >= {min_ratio}.")
    else:
        record("test_ratio", "warn", f"Test-to-code ratio {test_ratio} below recommended {min_ratio}.")

    if rules["require_linked_issue"]:
        record(
            "linked_issue",
            "pass" if desc_lint["has_linked_issue"] else "warn",
            f"Linked: {', '.join(desc_lint['referenced_issues'])}" if desc_lint["has_linked_issue"] else "No linked issue reference.",
        )

    if rules["require_conventional_title"]:
        record(
            "conventional_title",
            "pass" if desc_lint["has_conventional_title"] else "warn",
            "Title matches Conventional Commits." if desc_lint["has_conventional_title"] else "Title is non-conventional.",
        )

    if rules["require_test_plan"]:
        record(
            "test_plan",
            "pass" if desc_lint["has_test_plan"] else "warn",
            "Test plan section detected." if desc_lint["has_test_plan"] else "Missing test plan section.",
        )

    if rules["require_changelog_on_feat"] and title.lower().startswith("feat"):
        has_changelog = any("changelog" in f.lower() for f in changed_files) or "changelog" in body.lower()
        record(
            "changelog_entry",
            "pass" if has_changelog else "block",
            "Changelog updated for feature PR." if has_changelog else "Feature PR missing changelog update under strict policy.",
        )

    block_count = sum(1 for c in checks if c["status"] == "block")
    warn_count = sum(1 for c in checks if c["status"] == "warn")
    pass_count = sum(1 for c in checks if c["status"] == "pass")

    if block_count > 0:
        decision = "block"
    elif warn_count > 0:
        decision = "pass_with_warnings"
    else:
        decision = "pass"

    return {
        "policy": profile_name,
        "decision": decision,
        "mergeable": block_count == 0,
        "counts": {"pass": pass_count, "warn": warn_count, "block": block_count},
        "test_to_code_ratio": test_ratio,
        "description_lint": desc_lint,
        "checks": checks,
    }


def compare_policy_profiles(pr: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a PR against default, strict, and hotfix profiles side-by-side."""
    results: dict[str, dict[str, Any]] = {}
    for profile in ("default", "strict", "hotfix"):
        res = evaluate_pr_gate(pr, policy=profile)
        results[profile] = {
            "decision": res["decision"],
            "mergeable": res["mergeable"],
            "counts": res["counts"],
            "blockers": [c["id"] for c in res["checks"] if c["status"] == "block"],
        }
    return {
        "title": str(pr.get("title", "")),
        "profiles": results,
    }


def build_review_checklist(
    pr: dict[str, Any],
    policy: str | dict[str, Any] | None = "default",
) -> dict[str, Any]:
    """Build a tailored Markdown PR review checklist with domain-specific items."""
    gate = evaluate_pr_gate(pr, policy=policy)
    changed_files = [str(f).replace("\\", "/").lower() for f in (pr.get("changed_files") or [])]

    domain_items: list[str] = []
    if any(tok in f for f in changed_files for tok in ("auth", "token", "crypto", "security")):
        domain_items.append("- [ ] Security reviewer verified auth/crypto handling and secret hygiene.")
    if any(tok in f for f in changed_files for tok in ("migration", "schema", ".sql")):
        domain_items.append("- [ ] Database migration has rollback script and backward-compatibility check.")
    if any(f.endswith((".json", ".yaml", ".yml", ".toml")) for f in changed_files):
        domain_items.append("- [ ] Configuration schema changes are documented and validated.")
    if gate["description_lint"]["has_breaking_indicator"]:
        domain_items.append("- [ ] Breaking change migration note added to release notes.")

    marker = {"pass": "[x]", "warn": "[!]", "block": "[ ]"}
    lines = [
        f"## PR Gate Checklist (`{gate['policy']}` — `{gate['decision']}`)",
        "",
        f"- **Mergeable**: `{'yes' if gate['mergeable'] else 'no'}` | Pass: {gate['counts']['pass']}, Warn: {gate['counts']['warn']}, Block: {gate['counts']['block']}",
        "",
        "### Policy Checks",
    ]
    for chk in gate["checks"]:
        lines.append(f"- {marker.get(chk['status'], '[ ]')} **{chk['id']}** (`{chk['status']}`): {chk['detail']}")

    if domain_items:
        lines.extend(["", "### Area-Specific Review Items"])
        lines.extend(domain_items)

    return {
        "gate": gate,
        "domain_item_count": len(domain_items),
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_pr_gate",
        "description": "Evaluate PR metadata against default, strict, hotfix, or custom merge policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pr": {"type": "object"},
                "policy": {"type": ["string", "object", "null"], "default": "default"},
            },
            "required": ["pr"],
        },
    },
    {
        "name": "build_review_checklist",
        "description": "Generate a tailored Markdown PR review checklist with domain-specific items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pr": {"type": "object"},
                "policy": {"type": ["string", "object", "null"], "default": "default"},
            },
            "required": ["pr"],
        },
    },
    {
        "name": "compare_policy_profiles",
        "description": "Compare PR merge gate outcomes across default, strict, and hotfix profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {"pr": {"type": "object"}},
            "required": ["pr"],
        },
    },
    {
        "name": "lint_pr_description",
        "description": "Audit PR title and description for Conventional title, summary, issue links, and test plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string", "default": ""},
            },
            "required": ["title"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "evaluate_pr_gate":
        return evaluate_pr_gate(pr=args["pr"], policy=args.get("policy", "default"))
    if name == "build_review_checklist":
        return build_review_checklist(pr=args["pr"], policy=args.get("policy", "default"))
    if name == "compare_policy_profiles":
        return compare_policy_profiles(pr=args["pr"])
    if name == "lint_pr_description":
        return lint_pr_description(title=args["title"], body=str(args.get("body", "")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="PR Review Gate & Policy Checklist Engine MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
