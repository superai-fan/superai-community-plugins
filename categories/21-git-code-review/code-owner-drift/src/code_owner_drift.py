"""CODEOWNERS stale team, dead-path, and shadowed-rule drift auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-code-owner-drift"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_codeowners",
        "description": "Parse CODEOWNERS content into ordered rules preserving line numbers, patterns, and owners.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners_text": {"type": "string"},
            },
            "required": ["codeowners_text"],
        },
    },
    {
        "name": "audit_codeowners_drift",
        "description": "Audit CODEOWNERS against repo files and active owners to detect dead paths, stale teams, and shadowing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners_text": {"type": "string"},
                "repo_files": {"type": "array", "items": {"type": "string"}},
                "active_owners": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["codeowners_text", "repo_files"],
        },
    },
    {
        "name": "resolve_file_owners",
        "description": "Resolve effective last-match-wins owners for given file paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners_text": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["codeowners_text", "paths"],
        },
    },
    {
        "name": "render_drift_report",
        "description": "Render a Markdown CODEOWNERS drift and coverage report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners_text": {"type": "string"},
                "repo_files": {"type": "array", "items": {"type": "string"}},
                "active_owners": {"type": "array", "items": {"type": "string"}},
                "repo_name": {"type": "string"},
            },
            "required": ["codeowners_text", "repo_files"],
        },
    },
]


def _normalize_repo_path(path: str) -> str:
    cleaned = str(path).strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _matches_codeowners_pattern(pattern: str, rel_path: str) -> bool:
    pat = pattern.strip()
    path = _normalize_repo_path(rel_path)
    if not pat or not path:
        return False
    if pat == "*":
        return True
    anchored = pat.startswith("/")
    clean = pat.lstrip("/")
    dir_only = clean.endswith("/")
    if dir_only:
        clean = clean.rstrip("/")
        if anchored:
            return path.startswith(clean + "/") or fnmatch.fnmatchcase(path, clean + "/*")
        parts = path.split("/")
        return any(fnmatch.fnmatchcase(seg, clean) for seg in parts[:-1]) or (f"/{clean}/" in f"/{path}")
    if anchored:
        return fnmatch.fnmatchcase(path, clean) or path.startswith(clean + "/")
    if "/" in clean:
        return fnmatch.fnmatchcase(path, clean) or path.startswith(clean + "/") or fnmatch.fnmatchcase(path, "*/" + clean)
    base = path.rsplit("/", 1)[-1]
    return fnmatch.fnmatchcase(base, clean) or fnmatch.fnmatchcase(path, clean)


def parse_codeowners(codeowners_text: str) -> dict[str, Any]:
    """Parse CODEOWNERS text into structured rule objects."""
    if not isinstance(codeowners_text, str):
        raise ValueError("'codeowners_text' must be a string.")
    rules: list[dict[str, Any]] = []
    syntax_issues: list[dict[str, Any]] = []

    for line_no, raw_line in enumerate(codeowners_text.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Strip inline comment separated by whitespace.
        tokens = stripped.split()
        filtered: list[str] = []
        for tok in tokens:
            if tok.startswith("#"):
                break
            filtered.append(tok)
        if not filtered:
            continue
        pattern = filtered[0]
        owners = filtered[1:]
        if pattern.startswith("!"):
            syntax_issues.append(
                {
                    "line": line_no,
                    "rule": "negation_unsupported",
                    "pattern": pattern,
                    "message": "Negation patterns ('!') are not supported in CODEOWNERS.",
                }
            )
        rules.append(
            {
                "line": line_no,
                "pattern": pattern,
                "owners": owners,
            }
        )

    return {
        "rule_count": len(rules),
        "syntax_issue_count": len(syntax_issues),
        "rules": rules,
        "syntax_issues": syntax_issues,
    }


def resolve_file_owners(codeowners_text: str, paths: list[str]) -> dict[str, Any]:
    """Resolve effective CODEOWNERS assignment using last-match-wins semantics."""
    if not isinstance(paths, list):
        raise ValueError("'paths' must be a list of repository paths.")
    parsed = parse_codeowners(codeowners_text)
    rules = parsed["rules"]
    resolved: list[dict[str, Any]] = []

    for raw_path in paths:
        norm = _normalize_repo_path(raw_path)
        matched_rule: dict[str, Any] | None = None
        for rule in rules:
            if _matches_codeowners_pattern(rule["pattern"], norm):
                matched_rule = rule
        resolved.append(
            {
                "path": norm,
                "owners": matched_rule["owners"] if matched_rule else [],
                "matched_pattern": matched_rule["pattern"] if matched_rule else None,
                "matched_line": matched_rule["line"] if matched_rule else None,
                "owned": bool(matched_rule and matched_rule["owners"]),
            }
        )

    owned_count = sum(1 for r in resolved if r["owned"])
    return {
        "path_count": len(resolved),
        "owned_count": owned_count,
        "unowned_count": len(resolved) - owned_count,
        "results": resolved,
    }


def audit_codeowners_drift(
    codeowners_text: str,
    repo_files: list[str],
    active_owners: list[str] | None = None,
) -> dict[str, Any]:
    """Cross-audit CODEOWNERS against repo files and active owner rosters."""
    if not isinstance(repo_files, list):
        raise ValueError("'repo_files' must be a list of repository paths.")
    parsed = parse_codeowners(codeowners_text)
    rules = parsed["rules"]
    norm_files = sorted({_normalize_repo_path(f) for f in repo_files if _normalize_repo_path(f)})
    active_set = {str(o).strip().lower() for o in active_owners if str(o).strip()} if active_owners is not None else None

    findings: list[dict[str, Any]] = []
    for issue in parsed["syntax_issues"]:
        findings.append(
            {
                "rule": issue["rule"],
                "severity": "high",
                "line": issue["line"],
                "target": issue["pattern"],
                "message": issue["message"],
            }
        )

    rule_matches: list[set[str]] = []
    winner_by_file: dict[str, int] = {}

    for idx, rule in enumerate(rules):
        matched = {fpath for fpath in norm_files if _matches_codeowners_pattern(rule["pattern"], fpath)}
        rule_matches.append(matched)
        if not matched:
            findings.append(
                {
                    "rule": "dead_path_pattern",
                    "severity": "medium",
                    "line": rule["line"],
                    "target": rule["pattern"],
                    "message": f"Pattern '{rule['pattern']}' matches zero tracked files.",
                }
            )
        for fpath in matched:
            winner_by_file[fpath] = idx

        if active_set is not None:
            for owner in rule["owners"]:
                if owner.lower() not in active_set:
                    findings.append(
                        {
                            "rule": "stale_or_unknown_owner",
                            "severity": "high",
                            "line": rule["line"],
                            "target": owner,
                            "message": f"Owner '{owner}' on line {rule['line']} is not in the active roster.",
                        }
                    )

    winner_counts = Counter(winner_by_file.values())
    for idx, rule in enumerate(rules):
        if rule_matches[idx] and winner_counts[idx] == 0:
            findings.append(
                {
                    "rule": "shadowed_rule",
                    "severity": "low",
                    "line": rule["line"],
                    "target": rule["pattern"],
                    "message": f"Rule '{rule['pattern']}' is completely shadowed by later rules.",
                }
            )

    unowned_files: list[str] = []
    for fpath in norm_files:
        widx = winner_by_file.get(fpath)
        if widx is None or not rules[widx]["owners"]:
            unowned_files.append(fpath)

    total_files = len(norm_files)
    owned_files = total_files - len(unowned_files)
    coverage_pct = round((owned_files / total_files) * 100.0, 1) if total_files else 100.0
    sev_counts = Counter(f["severity"] for f in findings)

    return {
        "rule_count": len(rules),
        "file_count": total_files,
        "owned_file_count": owned_files,
        "unowned_file_count": len(unowned_files),
        "ownership_coverage_pct": coverage_pct,
        "unowned_files": unowned_files,
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0 and sev_counts["medium"] == 0,
        "findings": sorted(findings, key=lambda f: (f["line"], f["rule"])),
    }


def render_drift_report(
    codeowners_text: str,
    repo_files: list[str],
    active_owners: list[str] | None = None,
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown CODEOWNERS drift audit report."""
    audit = audit_codeowners_drift(codeowners_text, repo_files, active_owners=active_owners)
    lines = [
        f"# CODEOWNERS Drift Report: {repo_name}",
        "",
        f"- Rules parsed: **{audit['rule_count']}**",
        f"- File ownership coverage: **{audit['ownership_coverage_pct']}%** ({audit['owned_file_count']}/{audit['file_count']})",
        f"- Status: **{'PASS' if audit['passed'] else 'FAIL'}** (high={audit['severity_counts']['high']}, medium={audit['severity_counts']['medium']}, low={audit['severity_counts']['low']})",
        "",
    ]
    if audit["findings"]:
        lines.append("## Findings / 漂移问题")
        lines.append("")
        lines.append("| Line | Severity | Rule | Target | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(
                f"| {item['line']} | {item['severity']} | {item['rule']} | `{item['target']}` | {item['message']} |"
            )
        lines.append("")
    if audit["unowned_files"]:
        lines.append("## Unowned Files / 无主文件")
        lines.append("")
        for fpath in audit["unowned_files"][:20]:
            lines.append(f"- `{fpath}`")

    return {
        "repo_name": repo_name,
        "passed": audit["passed"],
        "ownership_coverage_pct": audit["ownership_coverage_pct"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for code-owner-drift."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "parse_codeowners":
        return parse_codeowners(codeowners_text=args.get("codeowners_text", ""))
    if name == "audit_codeowners_drift":
        return audit_codeowners_drift(
            codeowners_text=args.get("codeowners_text", ""),
            repo_files=args.get("repo_files", []),
            active_owners=args.get("active_owners"),
        )
    if name == "resolve_file_owners":
        return resolve_file_owners(
            codeowners_text=args.get("codeowners_text", ""),
            paths=args.get("paths", []),
        )
    if name == "render_drift_report":
        return render_drift_report(
            codeowners_text=args.get("codeowners_text", ""),
            repo_files=args.get("repo_files", []),
            active_owners=args.get("active_owners"),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="code_owner_drift", description="CODEOWNERS drift auditor CLI")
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
