"""Marketplace storage, egress, and search-index capacity planner.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-registry-quota-sim"

_BYTES_PER_MB = 1024 * 1024
_MB_PER_GB = 1024.0
_SECONDS_PER_MONTH = 30 * 24 * 3600

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "project_storage_growth",
        "description": "Project monthly plugin counts, artifact storage, and multi-region mirror footprint.",
        "inputSchema": {
            "type": "object",
            "required": ["current_plugins"],
            "properties": {
                "current_plugins": {"type": "integer"},
                "monthly_growth_rate": {"type": "number"},
                "monthly_new_plugins": {"type": "integer"},
                "months": {"type": "integer"},
                "avg_bundle_mb": {"type": "number"},
                "versions_retained": {"type": "integer"},
                "mirror_regions": {"type": "integer"},
                "dedup_ratio": {"type": "number"},
            },
        },
    },
    {
        "name": "estimate_search_index_ram",
        "description": "Estimate search-index RAM across metadata docs, postings, trigrams, and query cache.",
        "inputSchema": {
            "type": "object",
            "required": ["plugin_count"],
            "properties": {
                "plugin_count": {"type": "integer"},
                "avg_doc_kb": {"type": "number"},
                "avg_tags_per_plugin": {"type": "number"},
                "enable_trigrams": {"type": "boolean"},
                "cache_ratio": {"type": "number"},
                "safety_margin": {"type": "number"},
            },
        },
    },
    {
        "name": "model_egress_bandwidth",
        "description": "Model monthly registry egress bandwidth, origin offload, and peak RPS.",
        "inputSchema": {
            "type": "object",
            "required": ["plugin_count", "monthly_installs_per_plugin"],
            "properties": {
                "plugin_count": {"type": "integer"},
                "monthly_installs_per_plugin": {"type": "number"},
                "avg_bundle_mb": {"type": "number"},
                "cdn_hit_ratio": {"type": "number"},
                "peak_factor": {"type": "number"},
            },
        },
    },
    {
        "name": "evaluate_tier_headroom",
        "description": "Evaluate projected storage, RAM, and egress usage against tier quota limits.",
        "inputSchema": {
            "type": "object",
            "required": ["current_plugins", "tier_limits"],
            "properties": {
                "current_plugins": {"type": "integer"},
                "tier_limits": {"type": "object"},
                "monthly_growth_rate": {"type": "number"},
                "months": {"type": "integer"},
                "avg_bundle_mb": {"type": "number"},
                "versions_retained": {"type": "integer"},
                "mirror_regions": {"type": "integer"},
                "monthly_installs_per_plugin": {"type": "number"},
                "warn_pct": {"type": "number"},
                "crit_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "render_capacity_plan",
        "description": "Render a Markdown marketplace capacity and quota planning report.",
        "inputSchema": {
            "type": "object",
            "required": ["current_plugins", "tier_limits"],
            "properties": {
                "current_plugins": {"type": "integer"},
                "tier_limits": {"type": "object"},
                "monthly_growth_rate": {"type": "number"},
                "months": {"type": "integer"},
                "avg_bundle_mb": {"type": "number"},
                "versions_retained": {"type": "integer"},
                "mirror_regions": {"type": "integer"},
                "monthly_installs_per_plugin": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _pos_float(val: Any, name: str, allow_zero: bool = True) -> float:
    num = float(val)
    if num < 0 or (not allow_zero and num == 0):
        op = ">=" if allow_zero else ">"
        raise ValueError(f"{name} must be {op} 0.")
    return num


def _pos_int(val: Any, name: str, allow_zero: bool = False) -> int:
    num = int(val)
    if num < 0 or (not allow_zero and num == 0):
        op = ">=" if allow_zero else ">"
        raise ValueError(f"{name} must be {op} 0.")
    return num


def _tool_project_storage_growth(args: dict[str, Any]) -> dict[str, Any]:
    current = _pos_int(args.get("current_plugins", 0), "current_plugins", allow_zero=True)
    months = _pos_int(args.get("months", 12), "months", allow_zero=False)
    growth_rate = _pos_float(args.get("monthly_growth_rate", 0.08), "monthly_growth_rate")
    linear_add = _pos_int(args.get("monthly_new_plugins", 0), "monthly_new_plugins", allow_zero=True)
    avg_bundle_mb = _pos_float(args.get("avg_bundle_mb", 0.8), "avg_bundle_mb", allow_zero=False)
    versions_retained = _pos_int(args.get("versions_retained", 5), "versions_retained", allow_zero=False)
    mirror_regions = _pos_int(args.get("mirror_regions", 3), "mirror_regions", allow_zero=False)
    dedup_ratio = _pos_float(args.get("dedup_ratio", 0.15), "dedup_ratio")
    if dedup_ratio >= 1.0:
        raise ValueError("dedup_ratio must be < 1.0.")

    timeline: list[dict[str, Any]] = []
    for month in range(0, months + 1):
        count = int(math.ceil(current * ((1.0 + growth_rate) ** month) + linear_add * month))
        raw_mb = count * versions_retained * avg_bundle_mb
        effective_mb = raw_mb * (1.0 - dedup_ratio)
        primary_gb = effective_mb / _MB_PER_GB
        replicated_gb = primary_gb * mirror_regions
        timeline.append(
            {
                "month": month,
                "plugin_count": count,
                "primary_storage_gb": round(primary_gb, 3),
                "replicated_storage_gb": round(replicated_gb, 3),
            }
        )

    final_pt = timeline[-1]
    start_pt = timeline[0]
    return {
        "timeline": timeline,
        "summary": {
            "start_plugins": start_pt["plugin_count"],
            "end_plugins": final_pt["plugin_count"],
            "end_primary_gb": final_pt["primary_storage_gb"],
            "end_replicated_gb": final_pt["replicated_storage_gb"],
            "growth_multiplier": round(final_pt["plugin_count"] / max(1, start_pt["plugin_count"]), 2),
        },
    }


def _tool_estimate_search_index_ram(args: dict[str, Any]) -> dict[str, Any]:
    count = _pos_int(args.get("plugin_count", 0), "plugin_count", allow_zero=True)
    avg_doc_kb = _pos_float(args.get("avg_doc_kb", 3.5), "avg_doc_kb")
    avg_tags = _pos_float(args.get("avg_tags_per_plugin", 8.0), "avg_tags_per_plugin")
    enable_trigrams = bool(args.get("enable_trigrams", True))
    cache_ratio = _pos_float(args.get("cache_ratio", 0.25), "cache_ratio")
    safety_margin = _pos_float(args.get("safety_margin", 1.35), "safety_margin", allow_zero=False)

    doc_mb = (count * avg_doc_kb) / 1024.0
    # Inverted index postings overhead approximates 0.65x doc payload + tag facets
    inverted_mb = doc_mb * 0.65 + (count * avg_tags * 0.048) / 1024.0 * 16.0
    trigram_mb = doc_mb * 1.1 if enable_trigrams else 0.0
    subtotal_mb = doc_mb + inverted_mb + trigram_mb
    cache_mb = subtotal_mb * cache_ratio
    recommended_mb = (subtotal_mb + cache_mb) * safety_margin

    return {
        "plugin_count": count,
        "layers_mb": {
            "metadata_docs_mb": round(doc_mb, 3),
            "inverted_postings_mb": round(inverted_mb, 3),
            "trigram_index_mb": round(trigram_mb, 3),
            "query_cache_mb": round(cache_mb, 3),
        },
        "total_working_mb": round(subtotal_mb + cache_mb, 3),
        "recommended_ram_mb": round(recommended_mb, 3),
        "recommended_ram_gb": round(recommended_mb / _MB_PER_GB, 4),
    }


def _tool_model_egress_bandwidth(args: dict[str, Any]) -> dict[str, Any]:
    count = _pos_int(args.get("plugin_count", 0), "plugin_count", allow_zero=True)
    installs = _pos_float(args.get("monthly_installs_per_plugin", 0.0), "monthly_installs_per_plugin")
    avg_bundle_mb = _pos_float(args.get("avg_bundle_mb", 0.8), "avg_bundle_mb")
    cdn_hit_ratio = _pos_float(args.get("cdn_hit_ratio", 0.82), "cdn_hit_ratio")
    if cdn_hit_ratio > 1.0:
        raise ValueError("cdn_hit_ratio must be <= 1.0.")
    peak_factor = _pos_float(args.get("peak_factor", 6.0), "peak_factor", allow_zero=False)

    total_downloads = count * installs
    gross_egress_gb = (total_downloads * avg_bundle_mb) / _MB_PER_GB
    origin_egress_gb = gross_egress_gb * (1.0 - cdn_hit_ratio)
    cdn_egress_gb = gross_egress_gb - origin_egress_gb
    avg_rps = total_downloads / _SECONDS_PER_MONTH
    peak_rps = avg_rps * peak_factor
    peak_mbps = (peak_rps * avg_bundle_mb * 8.0)

    return {
        "total_monthly_downloads": int(round(total_downloads)),
        "gross_egress_gb": round(gross_egress_gb, 3),
        "cdn_egress_gb": round(cdn_egress_gb, 3),
        "origin_egress_gb": round(origin_egress_gb, 3),
        "avg_rps": round(avg_rps, 4),
        "peak_rps": round(peak_rps, 4),
        "peak_bandwidth_mbps": round(peak_mbps, 3),
    }


def _classify_alert(pct: float, warn_pct: float, crit_pct: float) -> str:
    if pct >= 100.0:
        return "exceeded"
    if pct >= crit_pct:
        return "critical"
    if pct >= warn_pct:
        return "warning"
    return "ok"


def _tool_evaluate_tier_headroom(args: dict[str, Any]) -> dict[str, Any]:
    limits = args.get("tier_limits")
    if not isinstance(limits, dict):
        raise ValueError("tier_limits must be an object.")
    storage_limit_gb = _pos_float(limits.get("storage_gb", 100.0), "tier_limits.storage_gb", allow_zero=False)
    ram_limit_gb = _pos_float(limits.get("ram_gb", 8.0), "tier_limits.ram_gb", allow_zero=False)
    egress_limit_gb = _pos_float(limits.get("egress_gb", 500.0), "tier_limits.egress_gb", allow_zero=False)
    warn_pct = _pos_float(args.get("warn_pct", 70.0), "warn_pct")
    crit_pct = _pos_float(args.get("crit_pct", 90.0), "crit_pct")
    if warn_pct > crit_pct:
        raise ValueError("warn_pct must be <= crit_pct.")

    projection = _tool_project_storage_growth(args)
    installs = _pos_float(args.get("monthly_installs_per_plugin", 120.0), "monthly_installs_per_plugin")
    avg_bundle_mb = _pos_float(args.get("avg_bundle_mb", 0.8), "avg_bundle_mb", allow_zero=False)

    exhaustion_month: dict[str, int | None] = {"storage_gb": None, "ram_gb": None, "egress_gb": None}
    monthly_checks: list[dict[str, Any]] = []

    for point in projection["timeline"]:
        month = point["month"]
        pcount = point["plugin_count"]
        ram_est = _tool_estimate_search_index_ram({"plugin_count": pcount})
        egress_est = _tool_model_egress_bandwidth(
            {
                "plugin_count": pcount,
                "monthly_installs_per_plugin": installs,
                "avg_bundle_mb": avg_bundle_mb,
            }
        )
        storage_pct = round(100.0 * point["replicated_storage_gb"] / storage_limit_gb, 2)
        ram_pct = round(100.0 * ram_est["recommended_ram_gb"] / ram_limit_gb, 2)
        egress_pct = round(100.0 * egress_est["gross_egress_gb"] / egress_limit_gb, 2)
        if exhaustion_month["storage_gb"] is None and storage_pct >= 100.0:
            exhaustion_month["storage_gb"] = month
        if exhaustion_month["ram_gb"] is None and ram_pct >= 100.0:
            exhaustion_month["ram_gb"] = month
        if exhaustion_month["egress_gb"] is None and egress_pct >= 100.0:
            exhaustion_month["egress_gb"] = month
        monthly_checks.append(
            {
                "month": month,
                "plugin_count": pcount,
                "storage_pct": storage_pct,
                "ram_pct": ram_pct,
                "egress_pct": egress_pct,
            }
        )

    final = monthly_checks[-1]
    alerts = {
        "storage_gb": _classify_alert(final["storage_pct"], warn_pct, crit_pct),
        "ram_gb": _classify_alert(final["ram_pct"], warn_pct, crit_pct),
        "egress_gb": _classify_alert(final["egress_pct"], warn_pct, crit_pct),
    }
    severity_order = {"ok": 0, "warning": 1, "critical": 2, "exceeded": 3}
    overall = max(alerts.values(), key=lambda status: severity_order[status])

    return {
        "tier_limits": {"storage_gb": storage_limit_gb, "ram_gb": ram_limit_gb, "egress_gb": egress_limit_gb},
        "final_utilization_pct": {
            "storage_gb": final["storage_pct"],
            "ram_gb": final["ram_pct"],
            "egress_gb": final["egress_pct"],
        },
        "alerts": alerts,
        "overall_status": overall,
        "exhaustion_month": exhaustion_month,
        "monthly_checks": monthly_checks,
    }


def _tool_render_capacity_plan(args: dict[str, Any]) -> dict[str, Any]:
    headroom = _tool_evaluate_tier_headroom(args)
    title = str(args.get("title") or "Registry Capacity & Quota Plan").strip()
    lines = [
        f"# {title}",
        "",
        f"- Overall Status: **{headroom['overall_status'].upper()}**",
        f"- Tier Limits: storage `{headroom['tier_limits']['storage_gb']} GB`, "
        f"RAM `{headroom['tier_limits']['ram_gb']} GB`, egress `{headroom['tier_limits']['egress_gb']} GB/mo`",
        "",
        "## Horizon Utilization",
        "",
        "| Resource | Final % | Alert | Exhaustion Month |",
        "| --- | --- | --- | --- |",
    ]
    for key in ("storage_gb", "ram_gb", "egress_gb"):
        pct = headroom["final_utilization_pct"][key]
        status = headroom["alerts"][key]
        ex = headroom["exhaustion_month"][key]
        ex_str = f"month {ex}" if ex is not None else "none"
        lines.append(f"| `{key}` | {pct}% | `{status}` | {ex_str} |")
    return {
        "markdown": "\n".join(lines) + "\n",
        "overall_status": headroom["overall_status"],
        "alerts": headroom["alerts"],
    }


_DISPATCH = {
    "project_storage_growth": _tool_project_storage_growth,
    "estimate_search_index_ram": _tool_estimate_search_index_ram,
    "model_egress_bandwidth": _tool_model_egress_bandwidth,
    "evaluate_tier_headroom": _tool_evaluate_tier_headroom,
    "render_capacity_plan": _tool_render_capacity_plan,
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
    parser = argparse.ArgumentParser(prog="registry-quota-sim")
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
