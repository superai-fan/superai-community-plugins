"""Monorepo Conventional Commit scope validator and taxonomy auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-git-commit-scope"

DEFAULT_GLOBAL_SCOPES = ["deps", "ci", "docs", "release", "repo", "root", "config"]
CONV_HEADER_PATTERN = r"^(?P<ctype>[a-zA-Z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<desc>.+)$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_commit_scopes",
        "description": "Validate Conventional Commit scopes against active, global, and retired monorepo scopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "string"}},
                "active_scopes": {"type": "array", "items": {"type": "string"}},
                "global_scopes": {"type": "array", "items": {"type": "string"}},
                "retired_scopes": {"type": "array", "items": {"type": "string"}},
                "require_scope_types": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits", "active_scopes"],
        },
    },
    {
        "name": "suggest_scope_from_files",
        "description": "Infer the canonical monorepo scope(s) from changed file paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "active_scopes": {"type": "array", "items": {"type": "string"}},
                "package_prefixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "summarize_scope_taxonomy",
        "description": "Summarize commit counts by scope and type plus unscoped churn percentage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "render_scope_audit_report",
        "description": "Render a Markdown report of scope compliance, typo suggestions, and taxonomy stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "string"}},
                "active_scopes": {"type": "array", "items": {"type": "string"}},
                "retired_scopes": {"type": "array", "items": {"type": "string"}},
                "repo_name": {"type": "string"},
            },
            "required": ["commits", "active_scopes"],
        },
    },
]


def _parse_header(header: str) -> dict[str, Any]:
    first_line = str(header).strip().splitlines()[0] if str(header).strip() else ""
    match = re.match(CONV_HEADER_PATTERN, first_line)
    if not match:
        return {"raw": first_line, "conventional": False, "type": "", "scope": "", "desc": first_line}
    return {
        "raw": first_line,
        "conventional": True,
        "type": match.group("ctype").lower(),
        "scope": (match.group("scope") or "").strip(),
        "desc": match.group("desc").strip(),
    }


def validate_commit_scopes(
    commits: list[str],
    active_scopes: list[str],
    global_scopes: list[str] | None = None,
    retired_scopes: list[str] | None = None,
    require_scope_types: list[str] | None = None,
) -> dict[str, Any]:
    """Validate each commit header's scope against active, global, and retired lists."""
    if not isinstance(commits, list) or not isinstance(active_scopes, list):
        raise ValueError("'commits' and 'active_scopes' must be lists.")
    active = {str(s).strip().lower() for s in active_scopes if str(s).strip()}
    glob = {str(s).strip().lower() for s in (global_scopes if global_scopes is not None else DEFAULT_GLOBAL_SCOPES) if str(s).strip()}
    retired = {str(s).strip().lower() for s in (retired_scopes or []) if str(s).strip()}
    req_types = {str(t).strip().lower() for t in (require_scope_types if require_scope_types is not None else ["feat", "fix", "perf"])}
    valid_all = sorted(active | glob)

    results: list[dict[str, Any]] = []
    issue_counts: Counter[str] = Counter()

    for raw in commits:
        parsed = _parse_header(raw)
        status = "valid"
        rule = "ok"
        suggestion: str | None = None
        message = "Scope is valid."

        if not parsed["conventional"]:
            status = "invalid"
            rule = "non_conventional"
            message = "Header does not follow Conventional Commits format."
        elif not parsed["scope"]:
            if parsed["type"] in req_types:
                status = "warning"
                rule = "missing_scope"
                message = f"Commit type '{parsed['type']}' should declare a scope."
            else:
                message = "Unscoped non-feature commit allowed."
        else:
            raw_scope = parsed["scope"]
            low_scope = raw_scope.lower()
            parts = [p.strip() for p in low_scope.split(",") if p.strip()]
            if raw_scope != low_scope:
                status = "warning"
                rule = "non_lowercase_scope"
                suggestion = low_scope
                message = f"Scope '{raw_scope}' should be lowercase ('{low_scope}')."
            elif any(p in retired for p in parts):
                status = "invalid"
                rule = "retired_scope"
                hit = next(p for p in parts if p in retired)
                message = f"Scope '{hit}' is retired and no longer active."
            else:
                unknown = [p for p in parts if p not in active and p not in glob]
                if unknown:
                    status = "invalid"
                    rule = "unknown_scope"
                    matches = difflib.get_close_matches(unknown[0], valid_all, n=1, cutoff=0.6)
                    suggestion = matches[0] if matches else None
                    hint = f" Did you mean '{suggestion}'?" if suggestion else ""
                    message = f"Unknown scope '{unknown[0]}'.{hint}"

        if rule != "ok":
            issue_counts[rule] += 1
        results.append(
            {
                "header": parsed["raw"],
                "type": parsed["type"],
                "scope": parsed["scope"],
                "status": status,
                "rule": rule,
                "suggestion": suggestion,
                "message": message,
            }
        )

    total = len(results)
    valid_cnt = sum(1 for r in results if r["status"] == "valid")
    compliance = round((valid_cnt / total) * 100.0, 1) if total else 100.0
    return {
        "total_commits": total,
        "valid_count": valid_cnt,
        "invalid_count": sum(1 for r in results if r["status"] == "invalid"),
        "warning_count": sum(1 for r in results if r["status"] == "warning"),
        "compliance_pct": compliance,
        "issue_counts": dict(issue_counts),
        "results": results,
    }


def suggest_scope_from_files(
    files: list[str],
    active_scopes: list[str] | None = None,
    package_prefixes: list[str] | None = None,
) -> dict[str, Any]:
    """Infer canonical monorepo scope(s) from touched file paths."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file paths.")
    prefixes = [p.strip("/").lower() for p in (package_prefixes or ["packages", "apps", "services", "libs"])]
    active_set = {str(s).strip().lower() for s in (active_scopes or []) if str(s).strip()}
    hits: Counter[str] = Counter()

    for raw in files:
        norm = str(raw).strip().replace("\\", "/").lstrip("/")
        if not norm:
            continue
        parts = norm.split("/")
        low_parts = [p.lower() for p in parts]
        if len(parts) >= 2 and low_parts[0] in prefixes:
            hits[low_parts[1]] += 1
        elif low_parts[0] in {"docs", "ci"} or norm.lower().endswith(".md"):
            hits["docs" if norm.lower().endswith(".md") or low_parts[0] == "docs" else "ci"] += 1
        elif active_set and low_parts[0] in active_set:
            hits[low_parts[0]] += 1
        else:
            hits["repo"] += 1

    ranked = [{"scope": sc, "file_count": cnt} for sc, cnt in hits.most_common()]
    recommended = ranked[0]["scope"] if len(ranked) == 1 else (",".join(r["scope"] for r in ranked[:2]) if ranked else "repo")
    return {
        "file_count": len(files),
        "recommended_scope": recommended,
        "multi_scope": len(ranked) > 1,
        "scopes": ranked,
    }


def summarize_scope_taxonomy(commits: list[str]) -> dict[str, Any]:
    """Aggregate commit counts by scope and type plus unscoped percentage."""
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list of commit header strings.")
    scope_counts: Counter[str] = Counter()
    type_counts: Counter[str] = Counter()
    unscoped = 0
    non_conv = 0

    for raw in commits:
        parsed = _parse_header(raw)
        if not parsed["conventional"]:
            non_conv += 1
            continue
        type_counts[parsed["type"]] += 1
        if not parsed["scope"]:
            unscoped += 1
            scope_counts["<unscoped>"] += 1
        else:
            for part in parsed["scope"].lower().split(","):
                clean = part.strip()
                if clean:
                    scope_counts[clean] += 1

    total = len(commits)
    unscoped_pct = round((unscoped / total) * 100.0, 1) if total else 0.0
    return {
        "total_commits": total,
        "non_conventional_count": non_conv,
        "unscoped_count": unscoped,
        "unscoped_pct": unscoped_pct,
        "by_scope": [{"scope": s, "count": c} for s, c in scope_counts.most_common()],
        "by_type": [{"type": t, "count": c} for t, c in type_counts.most_common()],
    }


def render_scope_audit_report(
    commits: list[str],
    active_scopes: list[str],
    retired_scopes: list[str] | None = None,
    repo_name: str = "monorepo",
) -> dict[str, Any]:
    """Render a Markdown report summarizing scope compliance and taxonomy."""
    val = validate_commit_scopes(commits, active_scopes=active_scopes, retired_scopes=retired_scopes)
    tax = summarize_scope_taxonomy(commits)

    lines = [
        f"# Commit Scope Audit: {repo_name}",
        "",
        f"- Commits audited: **{val['total_commits']}**",
        f"- Scope compliance: **{val['compliance_pct']}%** (invalid={val['invalid_count']}, warning={val['warning_count']})",
        f"- Unscoped commits: **{tax['unscoped_count']}** ({tax['unscoped_pct']}%)",
        "",
    ]
    issues = [r for r in val["results"] if r["status"] != "valid"]
    if issues:
        lines.append("## Issues / 不合规提交")
        lines.append("")
        lines.append("| Status | Rule | Header | Suggestion |")
        lines.append("| --- | --- | --- | --- |")
        for item in issues:
            lines.append(f"| {item['status']} | {item['rule']} | `{item['header']}` | {item['suggestion'] or '-'} |")
        lines.append("")
    if tax["by_scope"]:
        lines.append("## Scope Taxonomy / 模块分布")
        lines.append("")
        lines.append("| Scope | Commits |")
        lines.append("| --- | ---: |")
        for row in tax["by_scope"]:
            lines.append(f"| `{row['scope']}` | {row['count']} |")

    return {
        "repo_name": repo_name,
        "compliance_pct": val["compliance_pct"],
        "invalid_count": val["invalid_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-commit-scope."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "validate_commit_scopes":
        return validate_commit_scopes(
            commits=args.get("commits", []),
            active_scopes=args.get("active_scopes", []),
            global_scopes=args.get("global_scopes"),
            retired_scopes=args.get("retired_scopes"),
            require_scope_types=args.get("require_scope_types"),
        )
    if name == "suggest_scope_from_files":
        return suggest_scope_from_files(
            files=args.get("files", []),
            active_scopes=args.get("active_scopes"),
            package_prefixes=args.get("package_prefixes"),
        )
    if name == "summarize_scope_taxonomy":
        return summarize_scope_taxonomy(commits=args.get("commits", []))
    if name == "render_scope_audit_report":
        return render_scope_audit_report(
            commits=args.get("commits", []),
            active_scopes=args.get("active_scopes", []),
            retired_scopes=args.get("retired_scopes"),
            repo_name=str(args.get("repo_name", "monorepo")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_commit_scope", description="Monorepo commit scope auditor CLI")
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
