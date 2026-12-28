"""Compute CPU/RAM Utilization Right-Sizer (superai-infra-rightsize).

Pure Python 3.12 stdlib MCP plugin analyzing p50/p95/p99 CPU and memory
utilization series against instance SKU catalogs to recommend safe
right-sizing changes and quantify annual savings.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-infra-rightsize"

DEFAULT_SKU_CATALOG: list[dict[str, Any]] = [
    {"sku": "s-1x2", "vcpu": 1, "ram_gb": 2, "hourly_usd": 0.025},
    {"sku": "s-2x4", "vcpu": 2, "ram_gb": 4, "hourly_usd": 0.050},
    {"sku": "m-2x8", "vcpu": 2, "ram_gb": 8, "hourly_usd": 0.085},
    {"sku": "m-4x16", "vcpu": 4, "ram_gb": 16, "hourly_usd": 0.170},
    {"sku": "m-8x32", "vcpu": 8, "ram_gb": 32, "hourly_usd": 0.340},
    {"sku": "m-16x64", "vcpu": 16, "ram_gb": 64, "hourly_usd": 0.680},
    {"sku": "m-32x128", "vcpu": 32, "ram_gb": 128, "hourly_usd": 1.360},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "summarize_utilization_stats",
        "description": (
            "Compute mean, max, p50, p95, and p99 utilization metrics for CPU "
            "and memory sample arrays."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cpu_pct_samples": {"type": "array", "items": {"type": "number"}},
                "ram_pct_samples": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["cpu_pct_samples", "ram_pct_samples"],
        },
    },
    {
        "name": "recommend_instance_sku",
        "description": (
            "Recommend the cheapest safe instance SKU fitting observed p95/p99 "
            "CPU and memory demand with configurable headroom."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_sku": {"type": "string"},
                "cpu_pct_samples": {"type": "array", "items": {"type": "number"}},
                "ram_pct_samples": {"type": "array", "items": {"type": "number"}},
                "sku_catalog": {"type": "array", "items": {"type": "object"}},
                "headroom_factor": {"type": "number", "minimum": 1.0, "default": 1.35},
                "percentile": {"type": "number", "minimum": 0.5, "maximum": 0.99, "default": 0.95},
                "hours_per_month": {"type": "number", "minimum": 1, "maximum": 744, "default": 730},
            },
            "required": ["current_sku", "cpu_pct_samples", "ram_pct_samples"],
        },
    },
    {
        "name": "audit_fleet_rightsizing",
        "description": (
            "Audit a fleet of compute nodes classifying each as downsize, upsize, "
            "optimal, or idle_candidate with total annual savings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "sku_catalog": {"type": "array", "items": {"type": "object"}},
                "headroom_factor": {"type": "number", "minimum": 1.0, "default": 1.35},
                "idle_cpu_threshold_pct": {"type": "number", "minimum": 0, "default": 5.0},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "rank_savings_opportunities",
        "description": (
            "Return top fleet right-sizing changes ranked by annual USD savings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "sku_catalog": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer", "minimum": 1, "default": 10},
            },
            "required": ["nodes"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def summarize_utilization_stats(
    cpu_pct_samples: list[float],
    ram_pct_samples: list[float],
) -> dict[str, Any]:
    """Compute distribution statistics for CPU and RAM utilization samples."""
    if not cpu_pct_samples or not ram_pct_samples:
        raise ValueError("CPU and RAM sample lists must be non-empty.")
    cpu = [_num(v, "cpu_pct", minimum=0.0, maximum=100.0) for v in cpu_pct_samples]
    ram = [_num(v, "ram_pct", minimum=0.0, maximum=100.0) for v in ram_pct_samples]

    def _stats(vals: list[float]) -> dict[str, float]:
        return {
            "mean": round(statistics.fmean(vals), 2),
            "p50": round(_percentile(vals, 0.50), 2),
            "p95": round(_percentile(vals, 0.95), 2),
            "p99": round(_percentile(vals, 0.99), 2),
            "max": round(max(vals), 2),
        }

    return {"plugin_id": PLUGIN_ID, "cpu_pct": _stats(cpu), "ram_pct": _stats(ram)}


def recommend_instance_sku(
    current_sku: str,
    cpu_pct_samples: list[float],
    ram_pct_samples: list[float],
    sku_catalog: list[dict[str, Any]] | None = None,
    headroom_factor: float = 1.35,
    percentile: float = 0.95,
    hours_per_month: float = 730.0,
) -> dict[str, Any]:
    """Recommend the cheapest safe SKU matching observed utilization."""
    catalog = sku_catalog if sku_catalog else DEFAULT_SKU_CATALOG
    sku_map = {str(s["sku"]): s for s in catalog}
    if current_sku not in sku_map:
        raise ValueError(f"Current SKU {current_sku!r} not found in catalog.")
    headroom = _num(headroom_factor, "headroom_factor", minimum=1.0)
    pct_q = _num(percentile, "percentile", minimum=0.5, maximum=0.99)
    hours = _num(hours_per_month, "hours_per_month", minimum=1.0, maximum=744.0)

    stats = summarize_utilization_stats(cpu_pct_samples, ram_pct_samples)
    cur = sku_map[current_sku]
    cpu_p = _percentile([_num(v, "cpu", 0, 100) for v in cpu_pct_samples], pct_q)
    ram_p = _percentile([_num(v, "ram", 0, 100) for v in ram_pct_samples], pct_q)

    req_vcpu = (float(cur["vcpu"]) * (cpu_p / 100.0)) * headroom
    req_ram = (float(cur["ram_gb"]) * (ram_p / 100.0)) * headroom

    fitting = [s for s in catalog if float(s["vcpu"]) >= req_vcpu and float(s["ram_gb"]) >= req_ram]
    if not fitting:
        best = max(catalog, key=lambda s: (float(s["vcpu"]), float(s["ram_gb"])))
    else:
        best = min(fitting, key=lambda s: float(s["hourly_usd"]))

    cur_monthly = float(cur["hourly_usd"]) * hours
    rec_monthly = float(best["hourly_usd"]) * hours
    delta = cur_monthly - rec_monthly

    if best["sku"] == current_sku:
        action = "optimal"
    elif delta > 0.01:
        action = "downsize"
    else:
        action = "upsize"

    return {
        "plugin_id": PLUGIN_ID,
        "current_sku": current_sku,
        "recommended_sku": str(best["sku"]),
        "action": action,
        "required_vcpu_with_headroom": round(req_vcpu, 2),
        "required_ram_gb_with_headroom": round(req_ram, 2),
        "current_monthly_usd": round(cur_monthly, 2),
        "recommended_monthly_usd": round(rec_monthly, 2),
        "monthly_savings_usd": round(delta, 2),
        "annual_savings_usd": round(delta * 12.0, 2),
        "stats": {"cpu_pct": stats["cpu_pct"], "ram_pct": stats["ram_pct"]},
    }


def audit_fleet_rightsizing(
    nodes: list[dict[str, Any]],
    sku_catalog: list[dict[str, Any]] | None = None,
    headroom_factor: float = 1.35,
    idle_cpu_threshold_pct: float = 5.0,
) -> dict[str, Any]:
    """Audit right-sizing recommendations across an entire compute fleet."""
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("'nodes' must be a non-empty list.")
    idle_thresh = _num(idle_cpu_threshold_pct, "idle_cpu_threshold_pct", minimum=0.0, maximum=100.0)

    counts = {"downsize": 0, "upsize": 0, "optimal": 0, "idle_candidate": 0}
    total_monthly_savings = 0.0
    results: list[dict[str, Any]] = []

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise ValueError(f"nodes[{idx}] must be an object.")
        nid = str(node.get("node_id", f"node_{idx + 1}"))
        rec = recommend_instance_sku(
            current_sku=str(node["current_sku"]),
            cpu_pct_samples=node.get("cpu_pct_samples", []),
            ram_pct_samples=node.get("ram_pct_samples", []),
            sku_catalog=sku_catalog,
            headroom_factor=headroom_factor,
        )
        if rec["stats"]["cpu_pct"]["p95"] <= idle_thresh and rec["stats"]["ram_pct"]["p95"] <= 15.0:
            rec["action"] = "idle_candidate"
        counts[rec["action"]] += 1
        total_monthly_savings += rec["monthly_savings_usd"]
        results.append({"node_id": nid, **{k: v for k, v in rec.items() if k != "plugin_id"}})

    return {
        "plugin_id": PLUGIN_ID,
        "nodes_audited": len(nodes),
        "action_counts": counts,
        "net_monthly_savings_usd": round(total_monthly_savings, 2),
        "net_annual_savings_usd": round(total_monthly_savings * 12.0, 2),
        "nodes": results,
    }


def rank_savings_opportunities(
    nodes: list[dict[str, Any]],
    sku_catalog: list[dict[str, Any]] | None = None,
    top_n: int = 10,
) -> dict[str, Any]:
    """Rank nodes offering positive annual right-sizing savings."""
    audit = audit_fleet_rightsizing(nodes, sku_catalog=sku_catalog)
    opps = [n for n in audit["nodes"] if n["annual_savings_usd"] > 0]
    opps.sort(key=lambda n: n["annual_savings_usd"], reverse=True)
    top = opps[: max(1, int(top_n))]
    return {
        "plugin_id": PLUGIN_ID,
        "opportunity_count": len(opps),
        "top_opportunities": top,
        "top_annual_savings_usd": round(sum(o["annual_savings_usd"] for o in top), 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "summarize_utilization_stats":
        return summarize_utilization_stats(
            cpu_pct_samples=args.get("cpu_pct_samples", []),
            ram_pct_samples=args.get("ram_pct_samples", []),
        )
    if name == "recommend_instance_sku":
        return recommend_instance_sku(
            current_sku=str(args.get("current_sku", "")),
            cpu_pct_samples=args.get("cpu_pct_samples", []),
            ram_pct_samples=args.get("ram_pct_samples", []),
            sku_catalog=args.get("sku_catalog"),
            headroom_factor=float(args.get("headroom_factor", 1.35)),
            percentile=float(args.get("percentile", 0.95)),
            hours_per_month=float(args.get("hours_per_month", 730.0)),
        )
    if name == "audit_fleet_rightsizing":
        return audit_fleet_rightsizing(
            nodes=args.get("nodes", []),
            sku_catalog=args.get("sku_catalog"),
            headroom_factor=float(args.get("headroom_factor", 1.35)),
            idle_cpu_threshold_pct=float(args.get("idle_cpu_threshold_pct", 5.0)),
        )
    if name == "rank_savings_opportunities":
        return rank_savings_opportunities(
            nodes=args.get("nodes", []),
            sku_catalog=args.get("sku_catalog"),
            top_n=int(args.get("top_n", 10)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Compute CPU/RAM Utilization Right-Sizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
