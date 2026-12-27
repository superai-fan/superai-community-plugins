"""Plugin staleness and maintenance-health tracker.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-freshness"

_DEFAULT_AS_OF = "2026-12-26"
_DEBT_WEIGHTS = {"active": 0.0, "aging": 1.0, "stale": 3.0, "abandoned": 6.0, "deprecated": 4.0}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_plugin_freshness",
        "description": "Score a single plugin's freshness, maintenance health, and staleness tier.",
        "inputSchema": {
            "type": "object",
            "required": ["plugin"],
            "properties": {
                "plugin": {"type": "object"},
                "as_of_date": {"type": "string"},
                "aging_days": {"type": "integer"},
                "stale_days": {"type": "integer"},
                "abandoned_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "scan_catalog_staleness",
        "description": "Scan a list of plugins and classify each into active, aging, stale, abandoned, or deprecated.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "as_of_date": {"type": "string"},
                "aging_days": {"type": "integer"},
                "stale_days": {"type": "integer"},
                "abandoned_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "plan_archive_candidates",
        "description": "Identify archive/deprecation candidates with cooling-off notice dates.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "as_of_date": {"type": "string"},
                "notice_days": {"type": "integer"},
                "max_score": {"type": "number"},
            },
        },
    },
    {
        "name": "compute_maintenance_debt",
        "description": "Aggregate weighted maintenance debt by category across a plugin catalog.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "as_of_date": {"type": "string"},
            },
        },
    },
    {
        "name": "render_freshness_report",
        "description": "Render a Markdown catalog freshness and archive-planning report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "as_of_date": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_date(raw: Any, fallback: date | None = None) -> date:
    if raw is None or not str(raw).strip():
        if fallback is not None:
            return fallback
        raise ValueError("Missing required ISO date.")
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"Invalid ISO date: {raw!r}")


def _score_plugin(
    plugin: dict[str, Any],
    as_of: date,
    aging_days: int,
    stale_days: int,
    abandoned_days: int,
) -> dict[str, Any]:
    if not isinstance(plugin, dict):
        raise ValueError("Each plugin entry must be an object.")
    pid = str(plugin.get("id") or plugin.get("slug") or "").strip()
    if not pid:
        raise ValueError("Each plugin requires 'id' or 'slug'.")
    category = str(plugin.get("category") or "general").strip()
    last_rel = _parse_date(plugin.get("last_release_date"))
    age_days = max(0, (as_of - last_rel).days)
    open_issues = max(0, int(plugin.get("open_issues", 0)))
    maintainers = max(0, int(plugin.get("maintainers", 1)))
    releases_last_year = max(0, int(plugin.get("releases_last_year", 0)))
    deprecated = bool(plugin.get("deprecated", False))
    replacement = str(plugin.get("replacement") or "").strip() or None
    security_open = max(0, int(plugin.get("open_security_issues", 0)))

    # Health score starts at 100 and deducts penalties for age, backlog, bus factor, and security debt
    score = 100.0
    if age_days > aging_days:
        score -= min(45.0, (age_days - aging_days) * 0.08)
    score -= min(20.0, open_issues * 1.2)
    score -= min(25.0, security_open * 10.0)
    if maintainers == 0:
        score -= 20.0
    elif maintainers == 1:
        score -= 5.0
    if releases_last_year >= 4:
        score += 5.0
    if deprecated:
        score -= 30.0
    health_score = round(max(0.0, min(100.0, score)), 1)

    if deprecated:
        status = "deprecated"
    elif age_days >= abandoned_days or maintainers == 0:
        status = "abandoned"
    elif age_days >= stale_days or security_open >= 2:
        status = "stale"
    elif age_days >= aging_days or open_issues >= 10:
        status = "aging"
    else:
        status = "active"

    reasons: list[str] = []
    if deprecated:
        reasons.append("marked_deprecated")
    if age_days >= abandoned_days:
        reasons.append(f"inactive_{age_days}d")
    elif age_days >= stale_days:
        reasons.append(f"stale_{age_days}d")
    if maintainers == 0:
        reasons.append("no_maintainer")
    elif maintainers == 1:
        reasons.append("single_maintainer")
    if security_open > 0:
        reasons.append(f"open_security:{security_open}")
    if open_issues >= 10:
        reasons.append(f"high_issue_backlog:{open_issues}")

    return {
        "plugin_id": pid,
        "category": category,
        "last_release_date": last_rel.isoformat(),
        "age_days": age_days,
        "health_score": health_score,
        "status": status,
        "open_issues": open_issues,
        "open_security_issues": security_open,
        "maintainers": maintainers,
        "replacement": replacement,
        "reasons": reasons,
    }


def _thresholds(args: dict[str, Any]) -> tuple[date, int, int, int]:
    as_of = _parse_date(args.get("as_of_date"), date.fromisoformat(_DEFAULT_AS_OF))
    aging = max(1, int(args.get("aging_days", 90)))
    stale = max(aging + 1, int(args.get("stale_days", 180)))
    abandoned = max(stale + 1, int(args.get("abandoned_days", 365)))
    return as_of, aging, stale, abandoned


def _tool_evaluate_plugin_freshness(args: dict[str, Any]) -> dict[str, Any]:
    if "plugin" not in args:
        raise ValueError("Missing required argument: 'plugin'.")
    as_of, aging, stale, abandoned = _thresholds(args)
    evaluated = _score_plugin(args["plugin"], as_of, aging, stale, abandoned)
    evaluated["as_of_date"] = as_of.isoformat()
    return evaluated


def _tool_scan_catalog_staleness(args: dict[str, Any]) -> dict[str, Any]:
    plugins = args.get("plugins")
    if not isinstance(plugins, list):
        raise ValueError("'plugins' must be a list.")
    as_of, aging, stale, abandoned = _thresholds(args)
    results = [_score_plugin(item, as_of, aging, stale, abandoned) for item in plugins]
    counts = {key: 0 for key in ("active", "aging", "stale", "abandoned", "deprecated")}
    for rec in results:
        counts[rec["status"]] += 1
    avg_score = round(sum(r["health_score"] for r in results) / max(1, len(results)), 1)
    return {
        "as_of_date": as_of.isoformat(),
        "plugins": results,
        "summary": {
            "total_plugins": len(results),
            "avg_health_score": avg_score,
            "status_counts": counts,
        },
    }


def _tool_plan_archive_candidates(args: dict[str, Any]) -> dict[str, Any]:
    plugins = args.get("plugins")
    if not isinstance(plugins, list):
        raise ValueError("'plugins' must be a list.")
    as_of, aging, stale, abandoned = _thresholds(args)
    notice_days = max(0, int(args.get("notice_days", 60)))
    max_score = float(args.get("max_score", 55.0))
    archive_date = (as_of + timedelta(days=notice_days)).isoformat()

    candidates: list[dict[str, Any]] = []
    for item in plugins:
        rec = _score_plugin(item, as_of, aging, stale, abandoned)
        if rec["status"] in {"abandoned", "deprecated", "stale"} or rec["health_score"] <= max_score:
            action = "archive_immediately" if rec["status"] == "deprecated" else "send_deprecation_notice"
            candidates.append(
                {
                    "plugin_id": rec["plugin_id"],
                    "status": rec["status"],
                    "health_score": rec["health_score"],
                    "age_days": rec["age_days"],
                    "action": action,
                    "target_archive_date": as_of.isoformat() if action == "archive_immediately" else archive_date,
                    "replacement": rec["replacement"],
                    "reasons": rec["reasons"],
                }
            )
    candidates.sort(key=lambda c: (c["health_score"], -c["age_days"], c["plugin_id"]))
    return {
        "as_of_date": as_of.isoformat(),
        "notice_days": notice_days,
        "candidates": candidates,
        "summary": {
            "scanned": len(plugins),
            "candidate_count": len(candidates),
            "immediate_count": sum(1 for c in candidates if c["action"] == "archive_immediately"),
        },
    }


def _tool_compute_maintenance_debt(args: dict[str, Any]) -> dict[str, Any]:
    scan = _tool_scan_catalog_staleness(args)
    by_cat: dict[str, dict[str, Any]] = {}
    total_debt = 0.0
    for rec in scan["plugins"]:
        cat = rec["category"]
        bucket = by_cat.setdefault(cat, {"category": cat, "plugin_count": 0, "debt_points": 0.0, "stale_or_worse": 0})
        weight = _DEBT_WEIGHTS.get(rec["status"], 1.0) + rec["open_security_issues"] * 2.5
        bucket["plugin_count"] += 1
        bucket["debt_points"] = round(bucket["debt_points"] + weight, 2)
        if rec["status"] in {"stale", "abandoned", "deprecated"}:
            bucket["stale_or_worse"] += 1
        total_debt += weight
    ranked = sorted(by_cat.values(), key=lambda b: (-b["debt_points"], b["category"]))
    return {
        "as_of_date": scan["as_of_date"],
        "categories": ranked,
        "summary": {
            "category_count": len(ranked),
            "total_debt_points": round(total_debt, 2),
            "hotspot_category": ranked[0]["category"] if ranked else None,
        },
    }


def _tool_render_freshness_report(args: dict[str, Any]) -> dict[str, Any]:
    scan = _tool_scan_catalog_staleness(args)
    archive = _tool_plan_archive_candidates(args)
    debt = _tool_compute_maintenance_debt(args)
    title = str(args.get("title") or "Catalog Freshness & Archive Report").strip()
    sc = scan["summary"]["status_counts"]
    lines = [
        f"# {title}",
        "",
        f"- As of: `{scan['as_of_date']}`",
        f"- Plugins: **{scan['summary']['total_plugins']}** | Avg Health: **{scan['summary']['avg_health_score']}**",
        f"- Active: `{sc['active']}` | Aging: `{sc['aging']}` | Stale: `{sc['stale']}` | Abandoned: `{sc['abandoned']}` | Deprecated: `{sc['deprecated']}`",
        f"- Total Maintenance Debt: **{debt['summary']['total_debt_points']}** pts",
        "",
        "## Archive Candidates",
        "",
    ]
    if archive["candidates"]:
        for cand in archive["candidates"]:
            repl = f" -> `{cand['replacement']}`" if cand["replacement"] else ""
            lines.append(
                f"- `{cand['plugin_id']}` (`{cand['status']}`, score `{cand['health_score']}`): {cand['action']}{repl}"
            )
    else:
        lines.append("- No plugins meet archive or deprecation thresholds.")
    return {
        "markdown": "\n".join(lines) + "\n",
        "summary": scan["summary"],
        "candidate_count": archive["summary"]["candidate_count"],
    }


_DISPATCH = {
    "evaluate_plugin_freshness": _tool_evaluate_plugin_freshness,
    "scan_catalog_staleness": _tool_scan_catalog_staleness,
    "plan_archive_candidates": _tool_plan_archive_candidates,
    "compute_maintenance_debt": _tool_compute_maintenance_debt,
    "render_freshness_report": _tool_render_freshness_report,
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
    parser = argparse.ArgumentParser(prog="catalog-freshness")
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
