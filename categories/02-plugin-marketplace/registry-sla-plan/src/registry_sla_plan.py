"""Marketplace SLA uptime, mirror failover, CDN TTL, and on-call planner.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-registry-sla-plan"

_MINUTES_PER_MONTH = 30 * 24 * 60
_MINUTES_PER_YEAR = 365 * 24 * 60

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_composite_sla",
        "description": "Compute composite availability across serial components and parallel replicas.",
        "inputSchema": {
            "type": "object",
            "required": ["components"],
            "properties": {
                "components": {"type": "array"},
                "target_sla_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "plan_mirror_failover",
        "description": "Evaluate survivor utilization and RTO/RPO readiness under single-region mirror loss.",
        "inputSchema": {
            "type": "object",
            "required": ["regions", "peak_rps"],
            "properties": {
                "regions": {"type": "array"},
                "peak_rps": {"type": "number"},
                "target_rto_seconds": {"type": "integer"},
                "max_utilization_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "optimize_cdn_ttl",
        "description": "Compare candidate CDN cache TTLs by origin hit ratio, RPS, and staleness window.",
        "inputSchema": {
            "type": "object",
            "required": ["total_rps", "ttl_candidates_seconds"],
            "properties": {
                "total_rps": {"type": "number"},
                "ttl_candidates_seconds": {"type": "array"},
                "publish_rate_per_hour": {"type": "number"},
                "max_origin_rps": {"type": "number"},
                "max_stale_seconds": {"type": "integer"},
            },
        },
    },
    {
        "name": "size_incident_rotation",
        "description": "Size an on-call rotation to keep weekly alerts per engineer below burnout thresholds.",
        "inputSchema": {
            "type": "object",
            "required": ["weekly_pages"],
            "properties": {
                "weekly_pages": {"type": "number"},
                "max_pages_per_shift": {"type": "number"},
                "min_rotation_size": {"type": "integer"},
                "avg_mttr_minutes": {"type": "number"},
            },
        },
    },
    {
        "name": "render_sla_plan_report",
        "description": "Render a Markdown SLA uptime, failover, and rotation capacity report.",
        "inputSchema": {
            "type": "object",
            "required": ["components", "regions", "peak_rps"],
            "properties": {
                "components": {"type": "array"},
                "regions": {"type": "array"},
                "peak_rps": {"type": "number"},
                "target_sla_pct": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _tool_compute_composite_sla(args: dict[str, Any]) -> dict[str, Any]:
    comps = args.get("components")
    if not isinstance(comps, list) or not comps:
        raise ValueError("'components' must be a non-empty list.")
    target_sla = float(args.get("target_sla_pct", 99.9))
    if not (0.0 < target_sla <= 100.0):
        raise ValueError("target_sla_pct must be in (0, 100].")

    composite = 1.0
    details: list[dict[str, Any]] = []
    for idx, comp in enumerate(comps):
        if not isinstance(comp, dict):
            raise ValueError(f"Component #{idx} must be an object.")
        name = str(comp.get("name") or f"comp-{idx + 1}").strip()
        avail_pct = float(comp.get("availability_pct", 99.9))
        if not (0.0 <= avail_pct <= 100.0):
            raise ValueError(f"Component {name!r} availability_pct must be in [0, 100].")
        replicas = max(1, int(comp.get("replicas", 1)))
        p_single = avail_pct / 100.0
        eff = 1.0 - ((1.0 - p_single) ** replicas)
        composite *= eff
        details.append(
            {
                "name": name,
                "single_pct": avail_pct,
                "replicas": replicas,
                "effective_pct": round(eff * 100.0, 5),
                "monthly_downtime_min": round((1.0 - eff) * _MINUTES_PER_MONTH, 2),
            }
        )

    comp_pct = composite * 100.0
    month_budget = (1.0 - composite) * _MINUTES_PER_MONTH
    year_budget = (1.0 - composite) * _MINUTES_PER_YEAR
    return {
        "components": details,
        "composite_availability_pct": round(comp_pct, 5),
        "target_sla_pct": target_sla,
        "meets_target": comp_pct >= target_sla,
        "downtime_minutes_per_month": round(month_budget, 2),
        "downtime_minutes_per_year": round(year_budget, 2),
    }


def _tool_plan_mirror_failover(args: dict[str, Any]) -> dict[str, Any]:
    regions = args.get("regions")
    if not isinstance(regions, list) or len(regions) < 2:
        raise ValueError("'regions' must contain at least 2 mirror regions.")
    peak_rps = float(args.get("peak_rps", 0.0))
    if peak_rps < 0:
        raise ValueError("peak_rps must be >= 0.")
    target_rto = max(1, int(args.get("target_rto_seconds", 60)))
    max_util = float(args.get("max_utilization_pct", 80.0))

    parsed: list[dict[str, Any]] = []
    total_cap = 0.0
    for idx, reg in enumerate(regions):
        if not isinstance(reg, dict):
            raise ValueError(f"Region #{idx} must be an object.")
        name = str(reg.get("name") or f"region-{idx + 1}").strip()
        cap = float(reg.get("capacity_rps", 0.0))
        if cap < 0:
            raise ValueError(f"Region {name!r} capacity_rps must be >= 0.")
        rto = int(reg.get("failover_rto_seconds", 30))
        parsed.append({"name": name, "capacity_rps": cap, "rto_seconds": rto})
        total_cap += cap

    scenarios: list[dict[str, Any]] = []
    all_safe = True
    for lost in parsed:
        survivor_cap = total_cap - lost["capacity_rps"]
        util_pct = (100.0 * peak_rps / survivor_cap) if survivor_cap > 0 else 999.0
        rto_ok = lost["rto_seconds"] <= target_rto
        cap_ok = util_pct <= max_util
        safe = rto_ok and cap_ok
        if not safe:
            all_safe = False
        scenarios.append(
            {
                "failed_region": lost["name"],
                "survivor_capacity_rps": round(survivor_cap, 2),
                "survivor_utilization_pct": round(util_pct, 2),
                "failover_rto_seconds": lost["rto_seconds"],
                "capacity_ok": cap_ok,
                "rto_ok": rto_ok,
                "resilient": safe,
            }
        )

    return {
        "total_capacity_rps": round(total_cap, 2),
        "peak_rps": peak_rps,
        "all_single_failures_safe": all_safe,
        "scenarios": scenarios,
    }


def _tool_optimize_cdn_ttl(args: dict[str, Any]) -> dict[str, Any]:
    total_rps = float(args.get("total_rps", 0.0))
    ttls = args.get("ttl_candidates_seconds")
    if total_rps < 0 or not isinstance(ttls, list) or not ttls:
        raise ValueError("Provide non-negative 'total_rps' and non-empty 'ttl_candidates_seconds'.")
    pub_per_hr = max(0.0, float(args.get("publish_rate_per_hour", 4.0)))
    max_origin_rps = float(args.get("max_origin_rps", max(1.0, total_rps * 0.2)))
    max_stale = int(args.get("max_stale_seconds", 600))

    options: list[dict[str, Any]] = []
    for raw_ttl in sorted({max(1, int(t)) for t in ttls}):
        # Smooth asymptotic cache-hit model balancing request density vs publish churn
        req_term = total_rps * raw_ttl
        churn_term = (pub_per_hr / 3600.0) * raw_ttl
        hit_ratio = min(0.99, (req_term / (req_term + 25.0)) * (1.0 / (1.0 + churn_term * 0.35)))
        origin_rps = total_rps * (1.0 - hit_ratio)
        feasible = origin_rps <= max_origin_rps and raw_ttl <= max_stale
        options.append(
            {
                "ttl_seconds": raw_ttl,
                "estimated_hit_ratio_pct": round(hit_ratio * 100.0, 2),
                "origin_rps": round(origin_rps, 2),
                "max_stale_seconds": raw_ttl,
                "feasible": feasible,
            }
        )
    feasible_opts = [o for o in options if o["feasible"]]
    recommended = min(feasible_opts, key=lambda o: (o["origin_rps"], o["ttl_seconds"])) if feasible_opts else None
    return {"recommended": recommended, "options": options}


def _tool_size_incident_rotation(args: dict[str, Any]) -> dict[str, Any]:
    weekly_pages = float(args.get("weekly_pages", 0.0))
    if weekly_pages < 0:
        raise ValueError("weekly_pages must be >= 0.")
    max_per_shift = max(1.0, float(args.get("max_pages_per_shift", 10.0)))
    min_size = max(2, int(args.get("min_rotation_size", 4)))
    avg_mttr = max(1.0, float(args.get("avg_mttr_minutes", 25.0)))

    needed_by_load = int(math.ceil(weekly_pages / max_per_shift)) if weekly_pages > 0 else min_size
    recommended_size = max(min_size, needed_by_load)
    # With N engineers rotating weekly shifts, average monthly pages per engineer is 4.33 * weekly / N
    monthly_pages_each = (weekly_pages * 4.33) / recommended_size
    monthly_toil_hours = (monthly_pages_each * avg_mttr) / 60.0
    return {
        "weekly_pages": weekly_pages,
        "recommended_rotation_size": recommended_size,
        "monthly_pages_per_engineer": round(monthly_pages_each, 2),
        "monthly_toil_hours_per_engineer": round(monthly_toil_hours, 2),
        "sustainable": monthly_toil_hours <= 16.0,
    }


def _tool_render_sla_plan_report(args: dict[str, Any]) -> dict[str, Any]:
    sla = _tool_compute_composite_sla(args)
    failover = _tool_plan_mirror_failover(args)
    title = str(args.get("title") or "Registry SLA & Resilience Plan").strip()
    lines = [
        f"# {title}",
        "",
        f"- Composite Availability: **{sla['composite_availability_pct']}%** (target `{sla['target_sla_pct']}%`, meets: `{sla['meets_target']}`)",
        f"- Downtime Budget: **{sla['downtime_minutes_per_month']} min/mo** | **{sla['downtime_minutes_per_year']} min/yr**",
        f"- Single-Region Failover Safe: **{failover['all_single_failures_safe']}**",
        "",
        "## Region Failover Scenarios",
        "",
    ]
    for sc in failover["scenarios"]:
        lines.append(
            f"- Loss of `{sc['failed_region']}`: survivor util `{sc['survivor_utilization_pct']}%`, "
            f"RTO `{sc['failover_rto_seconds']}s` (resilient: `{sc['resilient']}`)"
        )
    return {
        "markdown": "\n".join(lines) + "\n",
        "meets_target": sla["meets_target"],
        "all_single_failures_safe": failover["all_single_failures_safe"],
    }


_DISPATCH = {
    "compute_composite_sla": _tool_compute_composite_sla,
    "plan_mirror_failover": _tool_plan_mirror_failover,
    "optimize_cdn_ttl": _tool_optimize_cdn_ttl,
    "size_incident_rotation": _tool_size_incident_rotation,
    "render_sla_plan_report": _tool_render_sla_plan_report,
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
    parser = argparse.ArgumentParser(prog="registry-sla-plan")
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
