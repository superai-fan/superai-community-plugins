"""PR Conventional Commit title vs CHANGELOG gate checker (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-pr-changelog-chk"

CONV_TITLE_PATTERN = r"^(?P<ptype>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?:\s*(?P<desc>.+)$"

USER_FACING_TYPES = {"feat", "fix", "perf", "security", "sec", "revert"}
INTERNAL_TYPES = {"chore", "ci", "build", "test", "style", "refactor", "docs"}

TYPE_TO_SECTION: dict[str, str] = {
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Changed",
    "security": "Security",
    "sec": "Security",
    "revert": "Fixed",
    "refactor": "Changed",
    "docs": "Changed",
    "chore": "Changed",
    "build": "Changed",
    "ci": "Changed",
    "test": "Changed",
    "style": "Changed",
}

LABEL_TO_TYPE: dict[str, str] = {
    "feature": "feat",
    "enhancement": "feat",
    "feat": "feat",
    "bug": "fix",
    "bugfix": "fix",
    "fix": "fix",
    "hotfix": "fix",
    "perf": "perf",
    "performance": "perf",
    "security": "security",
    "sec": "security",
    "docs": "docs",
    "documentation": "docs",
    "chore": "chore",
    "refactor": "refactor",
}

DEFAULT_EXEMPT_LABELS = {"skip-changelog", "no-changelog", "trivial", "internal"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_pr_changelog",
        "description": "Verify a PR's Conventional Commit title aligns with labels and CHANGELOG update status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "number": {"type": ["integer", "string"]},
                "labels": {"type": "array", "items": {"type": "string"}},
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "changelog_diff": {"type": "string"},
                "exempt_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
    {
        "name": "audit_pr_batch",
        "description": "Audit multiple PR records and calculate changelog alignment compliance rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "exempt_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "suggest_changelog_entry",
        "description": "Generate a Keep-a-Changelog section and formatted bullet line for a PR title.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "number": {"type": ["integer", "string"]},
            },
            "required": ["title"],
        },
    },
    {
        "name": "render_changelog_gate_md",
        "description": "Render a Markdown report summarizing batch PR changelog alignment checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
            },
            "required": ["prs"],
        },
    },
]


def _parse_title(title: str) -> dict[str, Any]:
    clean = str(title).strip()
    if not clean:
        raise ValueError("PR 'title' must be non-empty.")
    match = re.match(CONV_TITLE_PATTERN, clean)
    if not match:
        return {
            "raw": clean,
            "conventional": False,
            "type": "",
            "scope": "",
            "breaking": False,
            "description": clean,
        }
    return {
        "raw": clean,
        "conventional": True,
        "type": match.group("ptype").lower(),
        "scope": (match.group("scope") or "").strip(),
        "breaking": bool(match.group("bang")),
        "description": match.group("desc").strip(),
    }


def suggest_changelog_entry(title: str, number: int | str | None = None) -> dict[str, Any]:
    """Build a formatted Keep-a-Changelog entry from a PR title."""
    parsed = _parse_title(title)
    section = TYPE_TO_SECTION.get(parsed["type"], "Changed")
    if parsed["breaking"]:
        section = "Changed"
    scope_prefix = f"**{parsed['scope']}**: " if parsed["scope"] else ""
    break_prefix = "**BREAKING**: " if parsed["breaking"] else ""
    num_suffix = f" (#{number})" if number is not None and str(number).strip() else ""
    line = f"- {break_prefix}{scope_prefix}{parsed['description']}{num_suffix}"
    return {
        "section": section,
        "breaking": parsed["breaking"],
        "entry": line,
    }


def check_pr_changelog(
    title: str,
    number: int | str | None = None,
    labels: list[str] | None = None,
    changed_files: list[str] | None = None,
    changelog_diff: str = "",
    exempt_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Validate title convention, label consistency, and changelog update presence for one PR."""
    parsed = _parse_title(title)
    lbl_list = [str(x).strip().lower() for x in (labels or []) if str(x).strip()]
    exempt_set = {str(x).strip().lower() for x in (exempt_labels if exempt_labels is not None else DEFAULT_EXEMPT_LABELS)}
    exempt_hits = [lbl for lbl in lbl_list if lbl in exempt_set]
    files = [str(f).strip().replace("\\", "/") for f in (changed_files or []) if str(f).strip()]
    touched_changelog = any(f.lower().rsplit("/", 1)[-1].startswith("changelog") for f in files) or bool(changelog_diff.strip())

    findings: list[dict[str, str]] = []
    if not parsed["conventional"]:
        findings.append(
            {
                "rule": "non_conventional_title",
                "severity": "high",
                "message": "PR title does not follow Conventional Commits format '<type>(scope): description'.",
            }
        )
    else:
        ptype = parsed["type"]
        if ptype not in USER_FACING_TYPES and ptype not in INTERNAL_TYPES:
            findings.append(
                {
                    "rule": "unknown_commit_type",
                    "severity": "medium",
                    "message": f"Commit type '{ptype}' is not in the standard taxonomy.",
                }
            )
        label_types = {LABEL_TO_TYPE[lbl] for lbl in lbl_list if lbl in LABEL_TO_TYPE}
        if label_types:
            norm_ptype = "security" if ptype == "sec" else ptype
            if norm_ptype not in label_types:
                findings.append(
                    {
                        "rule": "title_label_mismatch",
                        "severity": "medium",
                        "message": f"Title type '{ptype}' conflicts with PR label type(s) {sorted(label_types)}.",
                    }
                )
        has_break_label = any(lbl in {"breaking", "breaking-change", "major"} for lbl in lbl_list)
        if has_break_label and not parsed["breaking"]:
            findings.append(
                {
                    "rule": "missing_breaking_bang",
                    "severity": "medium",
                    "message": "PR carries a breaking label but title omits '!' indicator.",
                }
            )
        needs_changelog = (ptype in USER_FACING_TYPES or parsed["breaking"] or has_break_label) and not exempt_hits
        if needs_changelog and not touched_changelog:
            findings.append(
                {
                    "rule": "missing_changelog_entry",
                    "severity": "high",
                    "message": f"User-facing PR ({ptype}) does not update CHANGELOG.md and lacks an exemption label.",
                }
            )
        if touched_changelog and changelog_diff.strip() and number is not None:
            if f"#{number}" not in changelog_diff:
                findings.append(
                    {
                        "rule": "missing_pr_ref_in_changelog",
                        "severity": "low",
                        "message": f"Changelog diff does not reference PR '#{number}'.",
                    }
                )

    sev_counts = Counter(f["severity"] for f in findings)
    if exempt_hits and sev_counts["high"] == 0:
        status = "exempt"
    elif sev_counts["high"] == 0:
        status = "pass"
    else:
        status = "fail"
    suggested = suggest_changelog_entry(title, number=number)

    return {
        "number": number,
        "title": parsed["raw"],
        "type": parsed["type"],
        "breaking": parsed["breaking"],
        "status": status,
        "passed": sev_counts["high"] == 0,
        "touched_changelog": touched_changelog,
        "exempt_labels_matched": exempt_hits,
        "suggested_entry": suggested,
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_pr_batch(
    prs: list[dict[str, Any]],
    exempt_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Audit a batch of PR records and compute alignment compliance rate."""
    if not isinstance(prs, list):
        raise ValueError("'prs' must be a list of PR objects.")
    results: list[dict[str, Any]] = []
    for raw in prs:
        if not isinstance(raw, dict):
            raise ValueError("Each PR entry must be a JSON object.")
        results.append(
            check_pr_changelog(
                title=str(raw.get("title", "")),
                number=raw.get("number", raw.get("id")),
                labels=raw.get("labels"),
                changed_files=raw.get("changed_files", raw.get("files")),
                changelog_diff=str(raw.get("changelog_diff", "")),
                exempt_labels=exempt_labels,
            )
        )
    total = len(results)
    passed_cnt = sum(1 for r in results if r["passed"])
    rate = round((passed_cnt / total) * 100.0, 1) if total else 100.0
    return {
        "total_prs": total,
        "passed_count": passed_cnt,
        "failed_count": total - passed_cnt,
        "compliance_pct": rate,
        "results": results,
    }


def render_changelog_gate_md(
    prs: list[dict[str, Any]],
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown PR changelog alignment gate report."""
    batch = audit_pr_batch(prs)
    lines = [
        f"# PR Changelog Gate Report: {repo_name}",
        "",
        f"- PRs audited: **{batch['total_prs']}** | Compliance: **{batch['compliance_pct']}%** (pass={batch['passed_count']}, fail={batch['failed_count']})",
        "",
        "| PR | Status | Title | Findings |",
        "| --- | --- | --- | --- |",
    ]
    for item in batch["results"]:
        num = f"#{item['number']}" if item["number"] is not None else "-"
        f_txt = ", ".join(f["rule"] for f in item["findings"]) or "ok"
        lines.append(f"| {num} | {item['status']} | {item['title']} | {f_txt} |")
    return {
        "repo_name": repo_name,
        "compliance_pct": batch["compliance_pct"],
        "failed_count": batch["failed_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-changelog-chk."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "check_pr_changelog":
        return check_pr_changelog(
            title=str(args.get("title", "")),
            number=args.get("number"),
            labels=args.get("labels"),
            changed_files=args.get("changed_files"),
            changelog_diff=str(args.get("changelog_diff", "")),
            exempt_labels=args.get("exempt_labels"),
        )
    if name == "audit_pr_batch":
        return audit_pr_batch(prs=args.get("prs", []), exempt_labels=args.get("exempt_labels"))
    if name == "suggest_changelog_entry":
        return suggest_changelog_entry(title=str(args.get("title", "")), number=args.get("number"))
    if name == "render_changelog_gate_md":
        return render_changelog_gate_md(prs=args.get("prs", []), repo_name=str(args.get("repo_name", "repository")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_changelog_chk", description="PR title vs CHANGELOG gate CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
