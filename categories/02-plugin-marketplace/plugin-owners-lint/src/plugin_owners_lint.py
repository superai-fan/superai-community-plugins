"""Multi-plugin CODEOWNERS and maintainer coverage auditor.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-owners-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_codeowners_rules",
        "description": "Parse CODEOWNERS-style text into structured pattern-to-owner rules.",
        "inputSchema": {
            "type": "object",
            "required": ["content"],
            "properties": {
                "content": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_plugin_ownership",
        "description": "Audit plugin paths for missing owners, single-owner bottlenecks, and inactive owners.",
        "inputSchema": {
            "type": "object",
            "required": ["rules_text", "plugin_paths"],
            "properties": {
                "rules_text": {"type": "string"},
                "plugin_paths": {"type": "array"},
                "inactive_owners": {"type": "array"},
                "min_owners": {"type": "integer"},
            },
        },
    },
    {
        "name": "route_review_request",
        "description": "Determine required reviewers for a set of changed file paths (last-match-wins).",
        "inputSchema": {
            "type": "object",
            "required": ["rules_text", "changed_files"],
            "properties": {
                "rules_text": {"type": "string"},
                "changed_files": {"type": "array"},
                "inactive_owners": {"type": "array"},
            },
        },
    },
    {
        "name": "compute_bus_factor_stats",
        "description": "Compute per-owner load, SPOF counts, and bus-factor risk summary.",
        "inputSchema": {
            "type": "object",
            "required": ["rules_text", "plugin_paths"],
            "properties": {
                "rules_text": {"type": "string"},
                "plugin_paths": {"type": "array"},
                "inactive_owners": {"type": "array"},
            },
        },
    },
    {
        "name": "render_ownership_report",
        "description": "Render a Markdown ownership coverage and bus-factor audit report.",
        "inputSchema": {
            "type": "object",
            "required": ["rules_text", "plugin_paths"],
            "properties": {
                "rules_text": {"type": "string"},
                "plugin_paths": {"type": "array"},
                "inactive_owners": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_rules(content: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(content, str):
        raise ValueError("'content' / 'rules_text' must be a string.")
    rules: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        pattern = parts[0]
        owners = parts[1:]
        if not owners:
            warnings.append({"line": line_no, "pattern": pattern, "warning": "unowned_explicit_rule"})
        unique_owners: list[str] = []
        seen: set[str] = set()
        for owner in owners:
            key = owner.lower()
            if key not in seen:
                seen.add(key)
                unique_owners.append(owner)
        rules.append(
            {
                "line": line_no,
                "pattern": pattern,
                "owners": unique_owners,
                "team_count": sum(1 for o in unique_owners if "/" in o or o.startswith("@team-")),
            }
        )
    return rules, warnings


def _normalize_path(raw: str) -> str:
    return str(raw).strip().replace("\\", "/").removeprefix("./").lstrip("/")


def _matches_pattern(path: str, pattern: str) -> bool:
    norm_path = _normalize_path(path)
    pat = pattern.strip().replace("\\", "/").lstrip("/")
    if pat == "*":
        return True
    if pat.endswith("/"):
        return norm_path.startswith(pat) or (norm_path + "/") == pat
    if fnmatch.fnmatch(norm_path, pat):
        return True
    # Match directory prefix when pattern omits trailing slash (e.g., plugins/sec)
    if norm_path.startswith(pat.rstrip("/") + "/"):
        return True
    if "/" not in pat and fnmatch.fnmatch(norm_path.rsplit("/", 1)[-1], pat):
        return True
    return False


def _resolve_owners(path: str, rules: list[dict[str, Any]]) -> dict[str, Any] | None:
    matched: dict[str, Any] | None = None
    for rule in rules:
        if _matches_pattern(path, rule["pattern"]):
            matched = rule
    return matched


def _tool_parse_codeowners_rules(args: dict[str, Any]) -> dict[str, Any]:
    rules, warnings = _parse_rules(args.get("content", ""))
    all_owners = sorted({owner for rule in rules for owner in rule["owners"]})
    return {
        "rules": rules,
        "warnings": warnings,
        "summary": {
            "rule_count": len(rules),
            "unique_owner_count": len(all_owners),
            "warning_count": len(warnings),
        },
    }


def _audit_paths(
    rules_text: str,
    plugin_paths: list[str],
    inactive_raw: list[str] | None,
    min_owners: int,
) -> dict[str, Any]:
    rules, _ = _parse_rules(rules_text)
    inactive = {str(o).strip().lower() for o in (inactive_raw or []) if str(o).strip()}
    records: list[dict[str, Any]] = []
    unowned: list[str] = []
    single_owner: list[str] = []
    stale_owner_paths: list[str] = []

    for raw_path in plugin_paths:
        path = _normalize_path(raw_path)
        if not path:
            continue
        matched = _resolve_owners(path, rules)
        owners = list(matched["owners"]) if matched else []
        active_owners = [o for o in owners if o.lower() not in inactive]
        stale_owners = [o for o in owners if o.lower() in inactive]
        if not owners or not active_owners:
            status = "unowned"
            unowned.append(path)
        elif len(active_owners) < min_owners:
            status = "low_bus_factor"
            single_owner.append(path)
        else:
            status = "healthy"
        if stale_owners:
            stale_owner_paths.append(path)
        records.append(
            {
                "path": path,
                "matched_pattern": matched["pattern"] if matched else None,
                "matched_line": matched["line"] if matched else None,
                "owners": owners,
                "active_owners": active_owners,
                "inactive_owners": stale_owners,
                "status": status,
            }
        )

    total = max(1, len(records))
    healthy_count = sum(1 for r in records if r["status"] == "healthy")
    return {
        "records": records,
        "unowned_paths": unowned,
        "low_bus_factor_paths": single_owner,
        "inactive_owner_paths": stale_owner_paths,
        "summary": {
            "total_paths": len(records),
            "healthy_count": healthy_count,
            "unowned_count": len(unowned),
            "low_bus_factor_count": len(single_owner),
            "inactive_owner_path_count": len(stale_owner_paths),
            "healthy_coverage_pct": round(100.0 * healthy_count / total, 1),
        },
    }


def _tool_audit_plugin_ownership(args: dict[str, Any]) -> dict[str, Any]:
    paths = args.get("plugin_paths")
    if not isinstance(paths, list):
        raise ValueError("'plugin_paths' must be a list.")
    min_owners = max(1, int(args.get("min_owners", 2)))
    return _audit_paths(args.get("rules_text", ""), paths, args.get("inactive_owners"), min_owners)


def _tool_route_review_request(args: dict[str, Any]) -> dict[str, Any]:
    changed = args.get("changed_files")
    if not isinstance(changed, list):
        raise ValueError("'changed_files' must be a list.")
    rules, _ = _parse_rules(args.get("rules_text", ""))
    inactive = {str(o).strip().lower() for o in (args.get("inactive_owners") or []) if str(o).strip()}
    reviewer_set: set[str] = set()
    file_routes: list[dict[str, Any]] = []
    unmatched: list[str] = []

    for raw_file in changed:
        path = _normalize_path(raw_file)
        if not path:
            continue
        matched = _resolve_owners(path, rules)
        active = [o for o in (matched["owners"] if matched else []) if o.lower() not in inactive]
        if active:
            reviewer_set.update(active)
        else:
            unmatched.append(path)
        file_routes.append(
            {
                "file": path,
                "pattern": matched["pattern"] if matched else None,
                "reviewers": active,
            }
        )

    return {
        "required_reviewers": sorted(reviewer_set),
        "file_routes": file_routes,
        "unmatched_files": unmatched,
        "summary": {
            "files_checked": len(file_routes),
            "reviewer_count": len(reviewer_set),
            "unmatched_count": len(unmatched),
        },
    }


def _tool_compute_bus_factor_stats(args: dict[str, Any]) -> dict[str, Any]:
    paths = args.get("plugin_paths")
    if not isinstance(paths, list):
        raise ValueError("'plugin_paths' must be a list.")
    audit = _audit_paths(args.get("rules_text", ""), paths, args.get("inactive_owners"), min_owners=2)
    load: Counter[str] = Counter()
    spof_load: Counter[str] = Counter()
    for rec in audit["records"]:
        for owner in rec["active_owners"]:
            load[owner] += 1
        if len(rec["active_owners"]) == 1:
            spof_load[rec["active_owners"][0]] += 1

    owner_stats = [
        {
            "owner": owner,
            "owned_paths": count,
            "spof_paths": spof_load[owner],
            "share_pct": round(100.0 * count / max(1, len(audit["records"])), 1),
        }
        for owner, count in load.most_common()
    ]
    return {
        "owners": owner_stats,
        "summary": {
            "total_paths": audit["summary"]["total_paths"],
            "active_owner_count": len(load),
            "spof_path_count": sum(spof_load.values()),
            "top_owner": owner_stats[0]["owner"] if owner_stats else None,
        },
    }


def _tool_render_ownership_report(args: dict[str, Any]) -> dict[str, Any]:
    paths = args.get("plugin_paths")
    if not isinstance(paths, list):
        raise ValueError("'plugin_paths' must be a list.")
    audit = _audit_paths(args.get("rules_text", ""), paths, args.get("inactive_owners"), min_owners=2)
    bus = _tool_compute_bus_factor_stats(args)
    title = str(args.get("title") or "Plugin Ownership & Bus-Factor Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Total plugins: **{audit['summary']['total_paths']}** | Healthy (>=2 active owners): **{audit['summary']['healthy_coverage_pct']}%**",
        f"- Unowned: **{audit['summary']['unowned_count']}** | Low bus-factor: **{audit['summary']['low_bus_factor_count']}**",
        "",
        "## Ownership Gaps",
        "",
    ]
    if audit["unowned_paths"]:
        for path in audit["unowned_paths"]:
            lines.append(f"- [UNOWNED] `{path}`")
    if audit["low_bus_factor_paths"]:
        for path in audit["low_bus_factor_paths"]:
            lines.append(f"- [SINGLE] `{path}`")
    if not audit["unowned_paths"] and not audit["low_bus_factor_paths"]:
        lines.append("- All evaluated plugins have at least two active owners.")
    lines.extend(["", "## Maintainer Workload", ""])
    for item in bus["owners"][:10]:
        lines.append(f"- `{item['owner']}`: {item['owned_paths']} paths ({item['spof_paths']} SPOF)")
    return {"markdown": "\n".join(lines) + "\n", "summary": audit["summary"]}


_DISPATCH = {
    "parse_codeowners_rules": _tool_parse_codeowners_rules,
    "audit_plugin_ownership": _tool_audit_plugin_ownership,
    "route_review_request": _tool_route_review_request,
    "compute_bus_factor_stats": _tool_compute_bus_factor_stats,
    "render_ownership_report": _tool_render_ownership_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-owners-lint")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
