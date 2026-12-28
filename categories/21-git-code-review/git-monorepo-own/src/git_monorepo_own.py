"""Directory-Level Ownership & SLA Matrix (git-monorepo-own).

Pure Python 3.12 stdlib implementation providing:
- Longest-prefix directory ownership and SLA resolver
- Orphan directory, missing-backup, and team-overload auditor
- Per-team load and tightest-SLA aggregator
- Markdown ownership matrix renderer
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-git-monorepo-own"


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


def _normalize_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rules, list):
        raise ValueError("'rules' must be a list of ownership rule objects.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(rules):
        if not isinstance(raw, dict):
            raise ValueError(f"Rule at index {idx} must be an object.")
        prefix = _norm_path(str(raw.get("prefix", "")))
        owner = str(raw.get("owner", "")).strip()
        if not prefix or not owner:
            raise ValueError(f"Rule at index {idx} requires non-empty 'prefix' and 'owner'.")
        sla = float(raw.get("sla_hours", 24.0))
        if sla <= 0:
            raise ValueError(f"Rule '{prefix}': 'sla_hours' must be positive.")
        norm.append(
            {
                "prefix": prefix,
                "owner": owner,
                "backup": str(raw.get("backup") or "").strip(),
                "sla_hours": sla,
                "tier": str(raw.get("tier") or "standard").strip(),
            }
        )
    norm.sort(key=lambda r: (-len(r["prefix"]), r["prefix"]))
    return norm


def _match_rule(path: str, sorted_rules: list[dict[str, Any]]) -> dict[str, Any] | None:
    for rule in sorted_rules:
        pfx = rule["prefix"]
        if path == pfx or path.startswith(pfx + "/"):
            return rule
    return None


def resolve_directory_owners(
    paths: list[str],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    """Resolve ownership, review SLA, and backup owner for each directory/file path."""
    if not isinstance(paths, list):
        raise ValueError("'paths' must be a list of directory or file paths.")
    sorted_rules = _normalize_rules(rules)

    resolved: list[dict[str, Any]] = []
    orphans: list[str] = []
    for raw_p in paths:
        norm_p = _norm_path(raw_p)
        rule = _match_rule(norm_p, sorted_rules)
        if rule is None:
            orphans.append(norm_p)
            resolved.append(
                {
                    "path": norm_p,
                    "owned": False,
                    "owner": None,
                    "backup": None,
                    "sla_hours": None,
                    "matched_prefix": None,
                }
            )
        else:
            resolved.append(
                {
                    "path": norm_p,
                    "owned": True,
                    "owner": rule["owner"],
                    "backup": rule["backup"] or None,
                    "sla_hours": rule["sla_hours"],
                    "matched_prefix": rule["prefix"],
                }
            )

    total = len(resolved)
    cov = round(((total - len(orphans)) / total) * 100.0, 1) if total else 100.0
    return {
        "total_paths": total,
        "owned_count": total - len(orphans),
        "orphan_count": len(orphans),
        "coverage_pct": cov,
        "orphans": orphans,
        "entries": resolved,
    }


def compute_team_load_summary(
    paths: list[str],
    rules: list[dict[str, Any]],
    max_paths_per_team: int = 5,
) -> dict[str, Any]:
    """Aggregate owned path count, tightest SLA, and overload status per team."""
    if max_paths_per_team < 1:
        raise ValueError("'max_paths_per_team' must be >= 1.")
    resolved = resolve_directory_owners(paths, rules)
    stats: dict[str, dict[str, Any]] = {}

    for entry in resolved["entries"]:
        owner = entry["owner"]
        if not owner:
            continue
        rec = stats.setdefault(
            owner,
            {"team": owner, "path_count": 0, "tightest_sla_hours": entry["sla_hours"], "paths": [], "missing_backup": 0},
        )
        rec["path_count"] += 1
        rec["paths"].append(entry["path"])
        if entry["sla_hours"] < rec["tightest_sla_hours"]:
            rec["tightest_sla_hours"] = entry["sla_hours"]
        if not entry["backup"]:
            rec["missing_backup"] += 1

    teams: list[dict[str, Any]] = []
    overloaded: list[str] = []
    for team in sorted(stats, key=lambda t: (-stats[t]["path_count"], t)):
        item = stats[team]
        is_over = item["path_count"] > max_paths_per_team
        if is_over:
            overloaded.append(team)
        teams.append({**item, "overloaded": is_over})

    return {
        "team_count": len(teams),
        "overloaded_teams": overloaded,
        "teams": teams,
    }


def audit_ownership_matrix(
    paths: list[str],
    rules: list[dict[str, Any]],
    max_paths_per_team: int = 5,
    require_backup: bool = True,
) -> dict[str, Any]:
    """Audit monorepo ownership matrix for orphans, missing backups, and overloaded teams."""
    resolved = resolve_directory_owners(paths, rules)
    load = compute_team_load_summary(paths, rules, max_paths_per_team=max_paths_per_team)
    findings: list[dict[str, str]] = []

    for orph in resolved["orphans"]:
        findings.append({"target": orph, "rule": "orphan_path", "severity": "error", "detail": f"Path '{orph}' has no owning team."})

    if require_backup:
        for entry in resolved["entries"]:
            if entry["owned"] and not entry["backup"]:
                findings.append(
                    {
                        "target": entry["path"],
                        "rule": "missing_backup_owner",
                        "severity": "warning",
                        "detail": f"Owned by {entry['owner']} without backup escalation target.",
                    }
                )

    for team in load["overloaded_teams"]:
        findings.append(
            {
                "target": team,
                "rule": "overloaded_team",
                "severity": "warning",
                "detail": f"Team '{team}' exceeds max_paths_per_team={max_paths_per_team}.",
            }
        )

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "passed": err_count == 0,
        "coverage_pct": resolved["coverage_pct"],
        "error_count": err_count,
        "warning_count": warn_count,
        "findings": findings,
        "resolved": resolved,
        "team_load": load,
    }


def render_ownership_matrix_md(
    paths: list[str],
    rules: list[dict[str, Any]],
    max_paths_per_team: int = 5,
) -> dict[str, Any]:
    """Render a Markdown table summarizing directory ownership, SLA, and backup owners."""
    audit = audit_ownership_matrix(paths, rules, max_paths_per_team=max_paths_per_team)
    status = "PASS" if audit["passed"] else "FAIL"
    lines = [
        f"## Monorepo Ownership Matrix — `{status}`",
        "",
        f"- **Coverage**: `{audit['coverage_pct']}%` | Errors: {audit['error_count']} | Warnings: {audit['warning_count']}",
        "",
        "| Path | Owner | Backup | SLA (h) |",
        "| --- | --- | --- | --- |",
    ]
    for e in audit["resolved"]["entries"]:
        lines.append(
            f"| `{e['path']}` | {e['owner'] or '(unowned)'} | {e['backup'] or '(none)'} | {e['sla_hours'] if e['sla_hours'] is not None else '-'} |"
        )
    return {
        "passed": audit["passed"],
        "audit": audit,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_directory_owners",
        "description": "Map repository paths to owning team, review SLA, and backup via longest prefix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
            },
            "required": ["paths", "rules"],
        },
    },
    {
        "name": "compute_team_load_summary",
        "description": "Aggregate owned directory counts and tightest SLA per team.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
                "max_paths_per_team": {"type": "integer", "default": 5},
            },
            "required": ["paths", "rules"],
        },
    },
    {
        "name": "audit_ownership_matrix",
        "description": "Audit ownership matrix for orphans, missing backups, and overloaded teams.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
                "max_paths_per_team": {"type": "integer", "default": 5},
                "require_backup": {"type": "boolean", "default": True},
            },
            "required": ["paths", "rules"],
        },
    },
    {
        "name": "render_ownership_matrix_md",
        "description": "Render a Markdown monorepo ownership and SLA matrix table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
                "max_paths_per_team": {"type": "integer", "default": 5},
            },
            "required": ["paths", "rules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "resolve_directory_owners":
        return resolve_directory_owners(paths=args["paths"], rules=args["rules"])
    if name == "compute_team_load_summary":
        return compute_team_load_summary(
            paths=args["paths"],
            rules=args["rules"],
            max_paths_per_team=int(args.get("max_paths_per_team", 5)),
        )
    if name == "audit_ownership_matrix":
        return audit_ownership_matrix(
            paths=args["paths"],
            rules=args["rules"],
            max_paths_per_team=int(args.get("max_paths_per_team", 5)),
            require_backup=bool(args.get("require_backup", True)),
        )
    if name == "render_ownership_matrix_md":
        return render_ownership_matrix_md(
            paths=args["paths"],
            rules=args["rules"],
            max_paths_per_team=int(args.get("max_paths_per_team", 5)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Directory-Level Ownership & SLA Matrix MCP plugin")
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
