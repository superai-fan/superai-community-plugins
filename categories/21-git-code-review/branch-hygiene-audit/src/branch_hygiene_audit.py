"""Offline Git branch and commit hygiene auditor.

Pure Python 3.12 standard library implementation. Accepts metadata JSON only
and returns cleanup commands strictly as text suggestions without executing
any external programs.
"""

from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import json
import re
from typing import Any

PLUGIN_ID = "superai-branch-hygiene-audit"

DEFAULT_NAMING_PATTERN = r"^(?:feat|fix|chore|docs|refactor|test|hotfix|release|perf|ci)/[a-z0-9._-]+$"
DEFAULT_PROTECTED = frozenset({"main", "master", "develop", "release", "staging"})
WIP_RE = re.compile(r"^(?:wip\b|fixup!|squash!|tmp\b|temp\b|debug\b)", re.IGNORECASE)
LOW_QUALITY_MSG_RE = re.compile(r"^(?:update|updates|fix|changes?|misc|stuff|test|asdf|commit)\.?$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_branches",
        "description": "Audit branch metadata JSON for stale, merged, orphan, diverged, or misnamed branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string", "description": "ISO date YYYY-MM-DD (defaults to today)."},
                "stale_days": {"type": "integer", "minimum": 1, "default": 30},
                "max_behind": {"type": "integer", "minimum": 1, "default": 50},
                "naming_pattern": {"type": "string", "default": DEFAULT_NAMING_PATTERN},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "audit_commits",
        "description": "Audit commit metadata JSON for oversized commits, WIP/fixup labels, and poor messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "max_files": {"type": "integer", "minimum": 1, "default": 20},
                "max_lines": {"type": "integer", "minimum": 10, "default": 600},
                "min_subject_len": {"type": "integer", "minimum": 3, "default": 10},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "generate_hygiene_report",
        "description": "Combine branch and commit hygiene audits into a scored Markdown report and cleanup plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}, "default": []},
                "commits": {"type": "array", "items": {"type": "object"}, "default": []},
                "reference_date": {"type": "string"},
                "stale_days": {"type": "integer", "minimum": 1, "default": 30},
            },
        },
    },
]


def _parse_iso_date(value: Any) -> dt.date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def _grade_for_score(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def audit_branches(
    branches: list[dict[str, Any]],
    reference_date: str | None = None,
    stale_days: int = 30,
    max_behind: int = 50,
    naming_pattern: str = DEFAULT_NAMING_PATTERN,
) -> dict[str, Any]:
    """Audit branch metadata records and generate text-only cleanup commands."""
    if not isinstance(branches, list):
        raise ValueError("branches must be a list")
    if not isinstance(stale_days, int) or stale_days < 1:
        raise ValueError("stale_days must be an integer >= 1")
    if not isinstance(max_behind, int) or max_behind < 1:
        raise ValueError("max_behind must be an integer >= 1")

    ref_date = _parse_iso_date(reference_date) if reference_date else dt.date.today()
    if ref_date is None:
        raise ValueError(f"Invalid ISO reference_date: {reference_date!r}")

    try:
        name_re = re.compile(naming_pattern)
    except re.error as exc:
        raise ValueError(f"Invalid naming_pattern regex: {exc}") from exc

    findings: list[dict[str, Any]] = []
    cleanup_suggestions: list[dict[str, str]] = []

    for br in branches:
        if not isinstance(br, dict) or not br.get("name"):
            raise ValueError("Each branch entry must be an object containing 'name'")
        name = str(br["name"]).strip()
        is_protected = bool(br.get("is_default")) or bool(br.get("is_protected")) or name in DEFAULT_PROTECTED
        merged = bool(br.get("merged", False))
        is_orphan = bool(br.get("is_orphan", False))
        upstream_gone = bool(br.get("upstream_gone", False))
        has_upstream = bool(br.get("has_upstream", True))
        ahead = int(br.get("ahead", 0) or 0)
        behind = int(br.get("behind", 0) or 0)
        last_dt = _parse_iso_date(br.get("last_commit_date"))
        age_days = (ref_date - last_dt).days if last_dt else None

        if not is_protected and not name_re.match(name):
            findings.append({
                "branch": name,
                "rule": "naming-convention",
                "severity": "low",
                "message": f"Branch '{name}' does not match naming convention.",
            })

        if is_orphan:
            findings.append({
                "branch": name,
                "rule": "orphan-branch",
                "severity": "high",
                "message": f"Branch '{name}' is marked as orphan (no shared ancestor with default branch).",
            })
            if not is_protected:
                cleanup_suggestions.append({
                    "branch": name,
                    "action": "review-and-remove",
                    "command_suggestion": f"git branch -D {name}",
                    "note": "Text suggestion only — confirm orphan commits are backed up before deleting.",
                })
            continue

        if merged and not is_protected:
            findings.append({
                "branch": name,
                "rule": "merged-branch",
                "severity": "medium",
                "message": f"Branch '{name}' is already merged and can be deleted.",
            })
            cmd = f"git branch -d {name}"
            if has_upstream and not upstream_gone:
                cmd += f" ; git push origin --delete {name}"
            cleanup_suggestions.append({
                "branch": name,
                "action": "delete-merged",
                "command_suggestion": cmd,
                "note": "Text suggestion only — safe deletion after merge.",
            })

        if upstream_gone and not is_protected:
            findings.append({
                "branch": name,
                "rule": "upstream-gone",
                "severity": "medium",
                "message": f"Remote tracking branch for '{name}' no longer exists.",
            })
            cleanup_suggestions.append({
                "branch": name,
                "action": "prune-stale-ref",
                "command_suggestion": f"git branch -d {name}",
                "note": "Text suggestion only — run git fetch --prune first to verify remote state.",
            })

        if age_days is not None and age_days >= stale_days and not is_protected:
            sev = "high" if age_days >= stale_days * 3 else "medium"
            findings.append({
                "branch": name,
                "rule": "stale-branch",
                "severity": sev,
                "message": f"Branch '{name}' has been inactive for {age_days} days (threshold {stale_days}).",
            })
            if not merged:
                cleanup_suggestions.append({
                    "branch": name,
                    "action": "archive-stale",
                    "command_suggestion": f"git tag archive/{name.replace('/', '-')} {name}",
                    "note": "Text suggestion only — archive with a tag before removing stale work.",
                })

        if behind >= max_behind and not is_protected:
            findings.append({
                "branch": name,
                "rule": "heavily-diverged",
                "severity": "medium",
                "message": f"Branch '{name}' is {behind} commits behind base (ahead {ahead}).",
            })

    rule_counts = Counter(f["rule"] for f in findings)
    return {
        "reference_date": ref_date.isoformat(),
        "branches_audited": len(branches),
        "finding_counts": dict(sorted(rule_counts.items())),
        "findings": findings,
        "cleanup_suggestions": cleanup_suggestions,
        "execution_policy": "suggestions_only_no_execution",
    }


def audit_commits(
    commits: list[dict[str, Any]],
    max_files: int = 20,
    max_lines: int = 600,
    min_subject_len: int = 10,
) -> dict[str, Any]:
    """Audit commit metadata records for size and message hygiene."""
    if not isinstance(commits, list):
        raise ValueError("commits must be a list")
    if not isinstance(max_files, int) or max_files < 1:
        raise ValueError("max_files must be an integer >= 1")
    if not isinstance(max_lines, int) or max_lines < 10:
        raise ValueError("max_lines must be an integer >= 10")

    findings: list[dict[str, Any]] = []
    for item in commits:
        if not isinstance(item, dict):
            raise ValueError("Each commit entry must be an object")
        if item.get("is_merge"):
            continue
        sha = str(item.get("sha", "unknown"))[:7]
        subject = str(item.get("subject", item.get("message", ""))).strip().splitlines()[0] if item.get("subject") or item.get("message") else ""
        files_changed = int(item.get("files_changed", 0) or 0)
        insertions = int(item.get("insertions", 0) or 0)
        deletions = int(item.get("deletions", 0) or 0)
        total_lines = insertions + deletions

        if files_changed > max_files or total_lines > max_lines:
            findings.append({
                "sha": sha,
                "rule": "oversized-commit",
                "severity": "medium",
                "message": f"Commit {sha} touches {files_changed} file(s) and {total_lines} line(s) (limits: {max_files} files, {max_lines} lines).",
            })
        if WIP_RE.match(subject):
            findings.append({
                "sha": sha,
                "rule": "wip-commit",
                "severity": "medium",
                "message": f"Commit {sha} looks temporary/WIP: {subject!r}.",
            })
        elif len(subject) < min_subject_len or LOW_QUALITY_MSG_RE.match(subject):
            findings.append({
                "sha": sha,
                "rule": "poor-commit-message",
                "severity": "low",
                "message": f"Commit {sha} subject is too brief or vague: {subject!r}.",
            })

    rule_counts = Counter(f["rule"] for f in findings)
    return {
        "commits_audited": len(commits),
        "finding_counts": dict(sorted(rule_counts.items())),
        "findings": findings,
    }


def generate_hygiene_report(
    branches: list[dict[str, Any]] | None = None,
    commits: list[dict[str, Any]] | None = None,
    reference_date: str | None = None,
    stale_days: int = 30,
) -> dict[str, Any]:
    """Generate a combined branch and commit hygiene health report."""
    br_res = audit_branches(branches or [], reference_date=reference_date, stale_days=stale_days)
    cm_res = audit_commits(commits or [])

    all_findings = br_res["findings"] + cm_res["findings"]
    penalty = 0
    for f in all_findings:
        sev = f["severity"]
        penalty += 12 if sev == "high" else (6 if sev == "medium" else 2)
    score = max(0, min(100, 100 - penalty))
    grade = _grade_for_score(score)

    lines = [
        "# Repository Hygiene Audit Report",
        "",
        f"- **Reference Date**: `{br_res['reference_date']}`",
        f"- **Health Score**: **{score}/100** (Grade `{grade}`)",
        f"- **Branches Audited**: {br_res['branches_audited']}",
        f"- **Commits Audited**: {cm_res['commits_audited']}",
        f"- **Total Findings**: {len(all_findings)}",
        "",
    ]
    if br_res["findings"]:
        lines.append("## Branch Findings")
        for f in br_res["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['branch']}` (`{f['rule']}`): {f['message']}")
        lines.append("")
    if cm_res["findings"]:
        lines.append("## Commit Findings")
        for f in cm_res["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['sha']}` (`{f['rule']}`): {f['message']}")
        lines.append("")
    if br_res["cleanup_suggestions"]:
        lines.append("## Cleanup Command Suggestions (Text Only — Review Before Running)")
        for s in br_res["cleanup_suggestions"]:
            lines.append(f"- `{s['branch']}` ({s['action']}): `{s['command_suggestion']}`")
        lines.append("")

    return {
        "score": score,
        "grade": grade,
        "branch_audit": br_res,
        "commit_audit": cm_res,
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "audit_branches":
            if "branches" not in args:
                return {"ok": False, "error": "Missing required argument: branches"}
            return {
                "ok": True,
                "result": audit_branches(
                    branches=args["branches"],
                    reference_date=args.get("reference_date"),
                    stale_days=args.get("stale_days", 30),
                    max_behind=args.get("max_behind", 50),
                    naming_pattern=args.get("naming_pattern", DEFAULT_NAMING_PATTERN),
                ),
            }
        if tool_name == "audit_commits":
            if "commits" not in args:
                return {"ok": False, "error": "Missing required argument: commits"}
            return {
                "ok": True,
                "result": audit_commits(
                    commits=args["commits"],
                    max_files=args.get("max_files", 20),
                    max_lines=args.get("max_lines", 600),
                    min_subject_len=args.get("min_subject_len", 10),
                ),
            }
        if tool_name == "generate_hygiene_report":
            return {
                "ok": True,
                "result": generate_hygiene_report(
                    branches=args.get("branches", []),
                    commits=args.get("commits", []),
                    reference_date=args.get("reference_date"),
                    stale_days=args.get("stale_days", 30),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Git branch and commit hygiene auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
