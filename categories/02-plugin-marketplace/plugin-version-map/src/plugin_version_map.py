"""Multi-host runtime version-support matrix and LTS planner.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-version-map"

_KNOWN_STATUSES = frozenset({"active", "lts", "maintenance", "eol"})
_DEFAULT_WARNING_DAYS = 90
_DEFAULT_AS_OF = "2026-12-26"

_SEMVER_RE = re.compile(
    r"^[vV]?(?P<major>\d+)(?:\.(?P<minor>\d+))?(?:\.(?P<patch>\d+))?"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_CLAUSE_RE = re.compile(r"^(>=|<=|!=|==|=|>|<|\^|~)?\s*(.+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_host_support",
        "description": "Evaluate a plugin's host runtime version constraints against a release catalog.",
        "inputSchema": {
            "type": "object",
            "required": ["plugin", "releases"],
            "properties": {
                "plugin": {"type": "object"},
                "releases": {"type": "array"},
                "as_of_date": {"type": "string"},
                "warning_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_eol_host_deps",
        "description": "Detect plugins pinned solely to EOL or soon-to-expire host releases.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "releases"],
            "properties": {
                "plugins": {"type": "array"},
                "releases": {"type": "array"},
                "as_of_date": {"type": "string"},
                "warning_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "compute_upgrade_gaps",
        "description": "Compute major/minor/patch gaps between plugin support bounds and latest LTS releases.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "releases"],
            "properties": {
                "plugins": {"type": "array"},
                "releases": {"type": "array"},
                "target_hosts": {"type": "array"},
            },
        },
    },
    {
        "name": "build_support_matrix",
        "description": "Build a cross-host compatibility matrix classifying support as supported, legacy, or unsupported.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "releases"],
            "properties": {
                "plugins": {"type": "array"},
                "releases": {"type": "array"},
                "as_of_date": {"type": "string"},
                "warning_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_lts_roadmap",
        "description": "Render a Markdown LTS support and host-upgrade roadmap report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "releases"],
            "properties": {
                "plugins": {"type": "array"},
                "releases": {"type": "array"},
                "as_of_date": {"type": "string"},
                "warning_days": {"type": "integer"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_version(raw: str) -> tuple[int, int, int, tuple[Any, ...]] | None:
    text = str(raw).strip()
    if not text or text == "*":
        return None
    match = _SEMVER_RE.match(text)
    if not match:
        return None
    major = int(match.group("major"))
    minor = int(match.group("minor") or 0)
    patch = int(match.group("patch") or 0)
    pre_raw = match.group("pre")
    pre_key: tuple[Any, ...] = ()
    if pre_raw:
        parts: list[Any] = []
        for token in pre_raw.split("."):
            if token.isdigit():
                parts.append((0, int(token)))
            else:
                parts.append((1, token))
        pre_key = tuple(parts)
    return (major, minor, patch, pre_key)


def _compare_versions(
    left: tuple[int, int, int, tuple[Any, ...]],
    right: tuple[int, int, int, tuple[Any, ...]],
) -> int:
    if left[:3] != right[:3]:
        return -1 if left[:3] < right[:3] else 1
    lpre, rpre = left[3], right[3]
    if lpre == rpre:
        return 0
    if not lpre:
        return 1
    if not rpre:
        return -1
    for ltok, rtok in zip(lpre, rpre):
        if ltok != rtok:
            return -1 if ltok < rtok else 1
    return -1 if len(lpre) < len(rpre) else 1


def _parse_iso_date(raw: Any, fallback: date | None = None) -> date | None:
    if raw is None or raw == "":
        return fallback
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"Invalid ISO date: {raw!r}")


def _version_tuple_str(ver: tuple[int, int, int, tuple[Any, ...]]) -> str:
    base = f"{ver[0]}.{ver[1]}.{ver[2]}"
    if not ver[3]:
        return base
    pre = ".".join(str(item[1]) for item in ver[3])
    return f"{base}-{pre}"


def _match_clause(version_str: str, clause: str) -> bool:
    token = clause.strip()
    if not token or token in {"*", "x", "X", "any"}:
        return True
    parsed_ver = _parse_version(version_str)
    if parsed_ver is None:
        return False
    match = _CLAUSE_RE.match(token)
    if not match:
        return False
    op, target_raw = match.group(1) or "==", match.group(2).strip()
    if target_raw in {"*", "x", "X"}:
        return True
    # Handle wildcard minor/patch such as 2.x or 2.1.*
    wildcard_parts = target_raw.lstrip("vV").split(".")
    if any(part in {"*", "x", "X"} for part in wildcard_parts):
        if len(wildcard_parts) >= 1 and wildcard_parts[0] not in {"*", "x", "X"}:
            if parsed_ver[0] != int(wildcard_parts[0]):
                return False
        if len(wildcard_parts) >= 2 and wildcard_parts[1] not in {"*", "x", "X"}:
            if parsed_ver[1] != int(wildcard_parts[1]):
                return False
        return True
    target = _parse_version(target_raw)
    if target is None:
        return False
    cmp_val = _compare_versions(parsed_ver, target)
    if op in {"==", "="}:
        return cmp_val == 0
    if op == "!=":
        return cmp_val != 0
    if op == ">":
        return cmp_val > 0
    if op == ">=":
        return cmp_val >= 0
    if op == "<":
        return cmp_val < 0
    if op == "<=":
        return cmp_val <= 0
    if op == "^":
        if cmp_val < 0:
            return False
        if target[0] > 0:
            upper = (target[0] + 1, 0, 0, ())
        elif target[1] > 0:
            upper = (0, target[1] + 1, 0, ())
        else:
            upper = (0, 0, target[2] + 1, ())
        return _compare_versions(parsed_ver, upper) < 0
    if op == "~":
        if cmp_val < 0:
            return False
        upper = (target[0], target[1] + 1, 0, ())
        return _compare_versions(parsed_ver, upper) < 0
    return False


def _matches_constraint(version_str: str, constraint: str) -> bool:
    expr = str(constraint or "").strip()
    if not expr or expr == "*":
        return True
    or_groups = [group.strip() for group in expr.split("||")]
    for group in or_groups:
        if not group:
            continue
        # Allow comma or whitespace separated AND clauses while keeping operator+version joined
        normalized = re.sub(r"(>=|<=|!=|==|=|>|<|\^|~)\s+", r"\1", group.replace(",", " "))
        clauses = [tok for tok in normalized.split() if tok]
        if clauses and all(_match_clause(version_str, clause) for clause in clauses):
            return True
    return False


def _normalize_releases(
    releases: list[dict[str, Any]],
    as_of: date,
    warning_days: int,
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for entry in releases:
        if not isinstance(entry, dict):
            raise ValueError("Each release entry must be an object.")
        host = str(entry.get("host", "")).strip().lower()
        version = str(entry.get("version", "")).strip()
        if not host or not version:
            raise ValueError("Each release requires non-empty 'host' and 'version'.")
        parsed = _parse_version(version)
        if parsed is None:
            raise ValueError(f"Invalid release version {version!r} for host {host!r}.")
        status = str(entry.get("status", "active")).strip().lower()
        if status not in _KNOWN_STATUSES:
            status = "active"
        eol_date = _parse_iso_date(entry.get("eol_date"))
        is_eol = status == "eol" or (eol_date is not None and eol_date <= as_of)
        days_to_eol = (eol_date - as_of).days if eol_date is not None else None
        expiring_soon = (
            not is_eol and days_to_eol is not None and 0 < days_to_eol <= warning_days
        )
        effective_status = "eol" if is_eol else status
        is_lts = status == "lts" or bool(entry.get("lts", False))
        normalized.append(
            {
                "host": host,
                "version": version,
                "parsed": parsed,
                "status": effective_status,
                "is_lts": is_lts,
                "eol_date": eol_date.isoformat() if eol_date else None,
                "days_to_eol": days_to_eol,
                "is_eol": is_eol,
                "expiring_soon": expiring_soon,
            }
        )
    normalized.sort(key=lambda item: (item["host"], item["parsed"][:3]), reverse=False)
    return normalized


def _normalize_plugin(plugin: dict[str, Any]) -> tuple[str, dict[str, str]]:
    if not isinstance(plugin, dict):
        raise ValueError("Each plugin entry must be an object.")
    pid = str(plugin.get("id") or plugin.get("slug") or "").strip()
    if not pid:
        raise ValueError("Each plugin requires a non-empty 'id' or 'slug'.")
    raw_constraints = plugin.get("host_constraints")
    if raw_constraints is None:
        raw_constraints = plugin.get("hosts", {})
    if not isinstance(raw_constraints, dict):
        raise ValueError(f"Plugin {pid!r} 'host_constraints' must be an object.")
    constraints = {
        str(host).strip().lower(): str(spec).strip()
        for host, spec in raw_constraints.items()
        if str(host).strip()
    }
    return pid, constraints


def _resolve_date_and_window(args: dict[str, Any]) -> tuple[date, int]:
    as_of = _parse_iso_date(args.get("as_of_date"), date.fromisoformat(_DEFAULT_AS_OF))
    assert as_of is not None
    warning_days_raw = args.get("warning_days", _DEFAULT_WARNING_DAYS)
    try:
        warning_days = int(warning_days_raw)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid warning_days: {warning_days_raw!r}")
    if warning_days < 0:
        raise ValueError("warning_days must be non-negative.")
    return as_of, warning_days


def _classify_host_state(matched: list[dict[str, Any]], constraint: str | None) -> str:
    if constraint is None or not matched:
        return "unsupported"
    if any(not item["is_eol"] and not item["expiring_soon"] for item in matched):
        return "supported"
    if any(not item["is_eol"] for item in matched):
        return "legacy"
    return "legacy"


def _evaluate_single_plugin(
    plugin: dict[str, Any],
    norm_releases: list[dict[str, Any]],
) -> dict[str, Any]:
    pid, constraints = _normalize_plugin(plugin)
    by_host: dict[str, list[dict[str, Any]]] = {}
    for rel in norm_releases:
        by_host.setdefault(rel["host"], []).append(rel)

    hosts_out: dict[str, Any] = {}
    all_hosts = sorted(set(by_host.keys()) | set(constraints.keys()))
    supported_count = 0
    legacy_count = 0
    unsupported_count = 0

    for host in all_hosts:
        constraint = constraints.get(host)
        catalog = by_host.get(host, [])
        if constraint is None:
            matched = []
        else:
            matched = [rel for rel in catalog if _matches_constraint(rel["version"], constraint)]
        state = _classify_host_state(matched, constraint)
        if state == "supported":
            supported_count += 1
        elif state == "legacy":
            legacy_count += 1
        else:
            unsupported_count += 1

        hosts_out[host] = {
            "constraint": constraint,
            "state": state,
            "matched_versions": [rel["version"] for rel in matched],
            "active_versions": [rel["version"] for rel in matched if not rel["is_eol"]],
            "eol_versions": [rel["version"] for rel in matched if rel["is_eol"]],
            "expiring_versions": [rel["version"] for rel in matched if rel["expiring_soon"]],
            "lts_supported": any(rel["is_lts"] and not rel["is_eol"] for rel in matched),
            "highest_matched": matched[-1]["version"] if matched else None,
        }

    return {
        "plugin_id": pid,
        "hosts": hosts_out,
        "summary": {
            "hosts_evaluated": len(all_hosts),
            "supported": supported_count,
            "legacy": legacy_count,
            "unsupported": unsupported_count,
        },
    }


def _latest_lts_by_host(norm_releases: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    chosen: dict[str, dict[str, Any]] = {}
    for rel in norm_releases:
        host = rel["host"]
        candidate_rank = (1 if rel["is_lts"] and not rel["is_eol"] else 0, 1 if not rel["is_eol"] else 0, rel["parsed"][:3])
        current = chosen.get(host)
        if current is None:
            chosen[host] = rel
            continue
        current_rank = (
            1 if current["is_lts"] and not current["is_eol"] else 0,
            1 if not current["is_eol"] else 0,
            current["parsed"][:3],
        )
        if candidate_rank > current_rank:
            chosen[host] = rel
    return chosen


def _tool_evaluate_host_support(args: dict[str, Any]) -> dict[str, Any]:
    if "plugin" not in args or "releases" not in args:
        raise ValueError("Missing required arguments: 'plugin' and 'releases'.")
    as_of, warning_days = _resolve_date_and_window(args)
    norm_releases = _normalize_releases(args["releases"], as_of, warning_days)
    result = _evaluate_single_plugin(args["plugin"], norm_releases)
    result["as_of_date"] = as_of.isoformat()
    result["warning_days"] = warning_days
    return result


def _tool_detect_eol_host_deps(args: dict[str, Any]) -> dict[str, Any]:
    if "plugins" not in args or "releases" not in args:
        raise ValueError("Missing required arguments: 'plugins' and 'releases'.")
    as_of, warning_days = _resolve_date_and_window(args)
    norm_releases = _normalize_releases(args["releases"], as_of, warning_days)
    eol_only: list[dict[str, Any]] = []
    expiring_only: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []

    for plugin in args["plugins"]:
        evaluated = _evaluate_single_plugin(plugin, norm_releases)
        pid = evaluated["plugin_id"]
        for host, info in evaluated["hosts"].items():
            if info["constraint"] is None:
                continue
            if not info["matched_versions"]:
                unmatched.append(
                    {"plugin_id": pid, "host": host, "constraint": info["constraint"], "reason": "no_matching_release"}
                )
            elif not info["active_versions"]:
                eol_only.append(
                    {
                        "plugin_id": pid,
                        "host": host,
                        "constraint": info["constraint"],
                        "eol_versions": info["eol_versions"],
                        "severity": "critical",
                    }
                )
            elif len(info["active_versions"]) == len(info["expiring_versions"]):
                expiring_only.append(
                    {
                        "plugin_id": pid,
                        "host": host,
                        "constraint": info["constraint"],
                        "expiring_versions": info["expiring_versions"],
                        "severity": "warning",
                    }
                )

    return {
        "as_of_date": as_of.isoformat(),
        "warning_days": warning_days,
        "eol_only": eol_only,
        "expiring_only": expiring_only,
        "unmatched": unmatched,
        "summary": {
            "plugins_scanned": len(args["plugins"]),
            "eol_only_count": len(eol_only),
            "expiring_only_count": len(expiring_only),
            "unmatched_count": len(unmatched),
        },
    }


def _tool_compute_upgrade_gaps(args: dict[str, Any]) -> dict[str, Any]:
    if "plugins" not in args or "releases" not in args:
        raise ValueError("Missing required arguments: 'plugins' and 'releases'.")
    as_of = date.fromisoformat(_DEFAULT_AS_OF)
    norm_releases = _normalize_releases(args["releases"], as_of, _DEFAULT_WARNING_DAYS)
    targets = _latest_lts_by_host(norm_releases)
    filter_hosts = {str(h).strip().lower() for h in args.get("target_hosts", []) if str(h).strip()}
    gaps: list[dict[str, Any]] = []

    for plugin in args["plugins"]:
        pid, constraints = _normalize_plugin(plugin)
        for host in sorted(targets.keys()):
            if filter_hosts and host not in filter_hosts:
                continue
            target_rel = targets[host]
            target_ver = target_rel["parsed"]
            constraint = constraints.get(host)
            if constraint is None:
                gaps.append(
                    {
                        "plugin_id": pid,
                        "host": host,
                        "target_version": target_rel["version"],
                        "target_is_lts": target_rel["is_lts"],
                        "highest_supported": None,
                        "major_gap": None,
                        "minor_gap": None,
                        "patch_gap": None,
                        "status": "missing_host",
                    }
                )
                continue
            matched = [
                rel for rel in norm_releases if rel["host"] == host and _matches_constraint(rel["version"], constraint)
            ]
            if not matched:
                gaps.append(
                    {
                        "plugin_id": pid,
                        "host": host,
                        "target_version": target_rel["version"],
                        "target_is_lts": target_rel["is_lts"],
                        "highest_supported": None,
                        "major_gap": None,
                        "minor_gap": None,
                        "patch_gap": None,
                        "status": "no_match",
                    }
                )
                continue
            highest = matched[-1]
            high_ver = highest["parsed"]
            major_gap = max(0, target_ver[0] - high_ver[0])
            minor_gap = max(0, target_ver[1] - high_ver[1]) if major_gap == 0 else target_ver[1]
            patch_gap = (
                max(0, target_ver[2] - high_ver[2])
                if major_gap == 0 and target_ver[1] == high_ver[1]
                else (target_ver[2] if major_gap > 0 or minor_gap > 0 else 0)
            )
            if _compare_versions(high_ver, target_ver) >= 0:
                status = "current"
            elif major_gap > 0:
                status = "major_behind"
            elif minor_gap > 0:
                status = "minor_behind"
            else:
                status = "patch_behind"
            gaps.append(
                {
                    "plugin_id": pid,
                    "host": host,
                    "target_version": target_rel["version"],
                    "target_is_lts": target_rel["is_lts"],
                    "highest_supported": highest["version"],
                    "major_gap": major_gap,
                    "minor_gap": minor_gap,
                    "patch_gap": patch_gap,
                    "status": status,
                }
            )

    return {
        "target_lts": {
            host: {"version": rel["version"], "is_lts": rel["is_lts"], "status": rel["status"]}
            for host, rel in sorted(targets.items())
            if not filter_hosts or host in filter_hosts
        },
        "gaps": gaps,
        "summary": {
            "entries": len(gaps),
            "current": sum(1 for item in gaps if item["status"] == "current"),
            "major_behind": sum(1 for item in gaps if item["status"] == "major_behind"),
            "minor_behind": sum(1 for item in gaps if item["status"] == "minor_behind"),
            "patch_behind": sum(1 for item in gaps if item["status"] == "patch_behind"),
            "missing_or_unmatched": sum(1 for item in gaps if item["status"] in {"missing_host", "no_match"}),
        },
    }


def _tool_build_support_matrix(args: dict[str, Any]) -> dict[str, Any]:
    if "plugins" not in args or "releases" not in args:
        raise ValueError("Missing required arguments: 'plugins' and 'releases'.")
    as_of, warning_days = _resolve_date_and_window(args)
    norm_releases = _normalize_releases(args["releases"], as_of, warning_days)
    hosts = sorted({rel["host"] for rel in norm_releases})
    rows: list[dict[str, Any]] = []
    totals = {"supported": 0, "legacy": 0, "unsupported": 0}

    for plugin in args["plugins"]:
        evaluated = _evaluate_single_plugin(plugin, norm_releases)
        row_cells: dict[str, str] = {}
        for host in hosts:
            state = evaluated["hosts"].get(host, {}).get("state", "unsupported")
            row_cells[host] = state
            totals[state] += 1
        rows.append(
            {
                "plugin_id": evaluated["plugin_id"],
                "cells": row_cells,
                "lts_hosts": [
                    host for host in hosts if evaluated["hosts"].get(host, {}).get("lts_supported")
                ],
            }
        )

    total_cells = max(1, sum(totals.values()))
    coverage_pct = round(100.0 * totals["supported"] / total_cells, 1)
    return {
        "as_of_date": as_of.isoformat(),
        "hosts": hosts,
        "matrix": rows,
        "summary": {
            "plugin_count": len(rows),
            "host_count": len(hosts),
            "supported_cells": totals["supported"],
            "legacy_cells": totals["legacy"],
            "unsupported_cells": totals["unsupported"],
            "supported_coverage_pct": coverage_pct,
        },
    }


def _tool_render_lts_roadmap(args: dict[str, Any]) -> dict[str, Any]:
    if "plugins" not in args or "releases" not in args:
        raise ValueError("Missing required arguments: 'plugins' and 'releases'.")
    matrix = _tool_build_support_matrix(args)
    eol_report = _tool_detect_eol_host_deps(args)
    gap_report = _tool_compute_upgrade_gaps(args)
    title = str(args.get("title") or "Plugin LTS Support & Upgrade Roadmap").strip()

    lines = [
        f"# {title}",
        "",
        f"- As of date: `{matrix['as_of_date']}`",
        f"- Plugins: **{matrix['summary']['plugin_count']}** | Hosts: **{matrix['summary']['host_count']}** | Supported coverage: **{matrix['summary']['supported_coverage_pct']}%**",
        f"- EOL-only dependencies: **{eol_report['summary']['eol_only_count']}** | Expiring soon: **{eol_report['summary']['expiring_only_count']}**",
        "",
        "## Compatibility Matrix",
        "",
    ]
    hosts = matrix["hosts"]
    if hosts:
        lines.append("| Plugin | " + " | ".join(hosts) + " |")
        lines.append("| --- | " + " | ".join("---" for _ in hosts) + " |")
        for row in matrix["matrix"]:
            cells = " | ".join(row["cells"][host] for host in hosts)
            lines.append(f"| `{row['plugin_id']}` | {cells} |")
    else:
        lines.append("_No host releases provided._")

    lines.extend(["", "## Upgrade Gaps to Latest LTS", ""])
    behind = [item for item in gap_report["gaps"] if item["status"] != "current"]
    if behind:
        for item in behind:
            high = item["highest_supported"] or "none"
            lines.append(
                f"- `{item['plugin_id']}` on `{item['host']}`: `{high}` -> `{item['target_version']}` "
                f"(`{item['status']}`)"
            )
    else:
        lines.append("- All evaluated plugins align with the latest target LTS releases.")

    lines.extend(["", "## EOL & Expiring Risk Items", ""])
    risks = eol_report["eol_only"] + eol_report["expiring_only"]
    if risks:
        for item in risks:
            lines.append(
                f"- [{item['severity'].upper()}] `{item['plugin_id']}` on `{item['host']}` "
                f"constraint `{item['constraint']}`"
            )
    else:
        lines.append("- No plugins are pinned solely to EOL or expiring host runtimes.")

    return {
        "markdown": "\n".join(lines) + "\n",
        "summary": {
            "matrix": matrix["summary"],
            "eol": eol_report["summary"],
            "gaps": gap_report["summary"],
        },
    }


_DISPATCH = {
    "evaluate_host_support": _tool_evaluate_host_support,
    "detect_eol_host_deps": _tool_detect_eol_host_deps,
    "compute_upgrade_gaps": _tool_compute_upgrade_gaps,
    "build_support_matrix": _tool_build_support_matrix,
    "render_lts_roadmap": _tool_render_lts_roadmap,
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
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-version-map")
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
