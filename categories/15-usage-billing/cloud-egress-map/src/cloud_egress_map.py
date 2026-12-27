"""Cross-AZ & Cross-Region Transfer Optimizer (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-cloud-egress-map"

DEFAULT_RATES_PER_GB: dict[str, float] = {
    "same_az": 0.0,
    "cross_az": 0.01,
    "cross_region": 0.02,
    "internet_egress": 0.09,
}


@dataclass(frozen=True)
class TrafficFlow:
    """Validated directed service-to-service traffic record."""

    src_service: str
    dst_service: str
    src_region: str
    src_az: str
    dst_region: str
    dst_az: str
    monthly_gb: float
    is_internet: bool


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _normalize_rates(raw_rates: dict[str, Any] | None) -> dict[str, float]:
    if raw_rates is None:
        return dict(DEFAULT_RATES_PER_GB)
    if not isinstance(raw_rates, dict):
        raise ValueError("rates_per_gb must be an object")
    rates = dict(DEFAULT_RATES_PER_GB)
    for key in DEFAULT_RATES_PER_GB:
        if key in raw_rates:
            rates[key] = _require_non_negative(raw_rates[key], f"rates_per_gb.{key}")
    return rates


def _parse_flows(raw: Any) -> list[TrafficFlow]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("flows must be a non-empty list")
    parsed: list[TrafficFlow] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"flows[{idx}] must be an object")
        src_s = str(entry.get("src_service", "")).strip()
        dst_s = str(entry.get("dst_service", "")).strip()
        if not src_s or not dst_s:
            raise ValueError(f"flows[{idx}] requires src_service and dst_service")
        src_r = str(entry.get("src_region", "us-east")).strip().lower()
        dst_r = str(entry.get("dst_region", src_r)).strip().lower()
        src_az = str(entry.get("src_az", "a")).strip().lower()
        dst_az = str(entry.get("dst_az", src_az)).strip().lower()
        gb = _require_non_negative(entry.get("monthly_gb", 0.0), f"flows[{idx}].monthly_gb")
        is_inet = bool(entry.get("is_internet", False)) or dst_r == "internet"
        parsed.append(
            TrafficFlow(
                src_service=src_s,
                dst_service=dst_s,
                src_region=src_r,
                src_az=src_az,
                dst_region=dst_r,
                dst_az=dst_az,
                monthly_gb=gb,
                is_internet=is_inet,
            )
        )
    return parsed


def _classify_scope(flow: TrafficFlow) -> str:
    if flow.is_internet:
        return "internet_egress"
    if flow.src_region != flow.dst_region:
        return "cross_region"
    if flow.src_az != flow.dst_az:
        return "cross_az"
    return "same_az"


def _flow_cost(flow: TrafficFlow, rates: dict[str, float]) -> tuple[str, float]:
    scope = _classify_scope(flow)
    # Cloud providers often bill cross-AZ transfer symmetrically on both ends; modeled by rate table
    return scope, flow.monthly_gb * rates[scope]


def analyze_traffic_matrix(
    flows: list[dict[str, Any]],
    rates_per_gb: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify transfer flows by scope and compute monthly USD breakdown."""
    records = _parse_flows(flows)
    rates = _normalize_rates(rates_per_gb)

    scope_gb = {k: 0.0 for k in DEFAULT_RATES_PER_GB}
    scope_cost = {k: 0.0 for k in DEFAULT_RATES_PER_GB}
    detailed: list[dict[str, Any]] = []
    total_gb = 0.0
    total_cost = 0.0

    for flow in records:
        scope, cost = _flow_cost(flow, rates)
        scope_gb[scope] += flow.monthly_gb
        scope_cost[scope] += cost
        total_gb += flow.monthly_gb
        total_cost += cost
        detailed.append(
            {
                "src_service": flow.src_service,
                "dst_service": flow.dst_service,
                "src_location": f"{flow.src_region}-{flow.src_az}",
                "dst_location": "internet" if flow.is_internet else f"{flow.dst_region}-{flow.dst_az}",
                "scope": scope,
                "monthly_gb": round(flow.monthly_gb, 2),
                "monthly_cost_usd": round(cost, 2),
            }
        )

    detailed.sort(key=lambda d: (-d["monthly_cost_usd"], -d["monthly_gb"]))
    for item in detailed:
        item["share_of_cost_pct"] = round((item["monthly_cost_usd"] / total_cost) * 100.0, 2) if total_cost > 0.0 else 0.0

    breakdown = {
        scope: {
            "monthly_gb": round(scope_gb[scope], 2),
            "monthly_cost_usd": round(scope_cost[scope], 2),
            "share_of_cost_pct": round((scope_cost[scope] / total_cost) * 100.0, 2) if total_cost > 0.0 else 0.0,
        }
        for scope in DEFAULT_RATES_PER_GB
    }
    return {
        "plugin_id": PLUGIN_ID,
        "flow_count": len(records),
        "total_monthly_gb": round(total_gb, 2),
        "total_monthly_cost_usd": round(total_cost, 2),
        "annual_run_rate_usd": round(total_cost * 12.0, 2),
        "breakdown_by_scope": breakdown,
        "top_flows": detailed,
    }


def recommend_colocation_moves(
    flows: list[dict[str, Any]],
    rates_per_gb: dict[str, Any] | None = None,
    pinned_services: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate single-service relocations to minimize cross-AZ and cross-region spend."""
    records = _parse_flows(flows)
    rates = _normalize_rates(rates_per_gb)
    pinned = set(pinned_services) if pinned_services is not None else set()

    baseline_total = sum(_flow_cost(f, rates)[1] for f in records)
    services = sorted({f.src_service for f in records} | {f.dst_service for f in records})
    locations: set[tuple[str, str]] = set()
    for f in records:
        locations.add((f.src_region, f.src_az))
        if not f.is_internet:
            locations.add((f.dst_region, f.dst_az))
    sorted_locs = sorted(locations)

    recommendations: list[dict[str, Any]] = []
    for svc in services:
        if svc in pinned:
            continue
        best_cost = baseline_total
        best_loc: tuple[str, str] | None = None
        for region, az in sorted_locs:
            sim_cost = 0.0
            for f in records:
                moved = TrafficFlow(
                    src_service=f.src_service,
                    dst_service=f.dst_service,
                    src_region=region if f.src_service == svc else f.src_region,
                    src_az=az if f.src_service == svc else f.src_az,
                    dst_region=region if (f.dst_service == svc and not f.is_internet) else f.dst_region,
                    dst_az=az if (f.dst_service == svc and not f.is_internet) else f.dst_az,
                    monthly_gb=f.monthly_gb,
                    is_internet=f.is_internet,
                )
                sim_cost += _flow_cost(moved, rates)[1]
            if sim_cost < best_cost - 0.01:
                best_cost = sim_cost
                best_loc = (region, az)
        if best_loc is not None:
            savings = baseline_total - best_cost
            recommendations.append(
                {
                    "service": svc,
                    "target_location": f"{best_loc[0]}-{best_loc[1]}",
                    "monthly_savings_usd": round(savings, 2),
                    "annual_savings_usd": round(savings * 12.0, 2),
                    "projected_total_usd": round(best_cost, 2),
                    "savings_pct": round((savings / baseline_total) * 100.0, 2) if baseline_total > 0.0 else 0.0,
                }
            )

    recommendations.sort(key=lambda r: (-r["monthly_savings_usd"], r["service"]))
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_monthly_cost_usd": round(baseline_total, 2),
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    }


def simulate_compression_savings(
    flows: list[dict[str, Any]],
    compression_ratio_pct: float = 40.0,
    local_cache_hit_pct: float = 0.0,
    rates_per_gb: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Model egress savings from payload compression and local/edge caching."""
    comp = _require_non_negative(compression_ratio_pct, "compression_ratio_pct")
    if comp > 95.0:
        raise ValueError("compression_ratio_pct must be <= 95")
    cache = _require_non_negative(local_cache_hit_pct, "local_cache_hit_pct")
    if cache > 100.0:
        raise ValueError("local_cache_hit_pct must be <= 100")

    base = analyze_traffic_matrix(flows, rates_per_gb)
    keep_mult = (1.0 - comp / 100.0) * (1.0 - cache / 100.0)
    proj_gb = base["total_monthly_gb"] * keep_mult
    proj_cost = base["total_monthly_cost_usd"] * keep_mult
    savings = base["total_monthly_cost_usd"] - proj_cost
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_monthly_gb": base["total_monthly_gb"],
        "projected_monthly_gb": round(proj_gb, 2),
        "baseline_monthly_cost_usd": base["total_monthly_cost_usd"],
        "projected_monthly_cost_usd": round(proj_cost, 2),
        "monthly_savings_usd": round(savings, 2),
        "annual_savings_usd": round(savings * 12.0, 2),
        "effective_reduction_pct": round((1.0 - keep_mult) * 100.0, 2),
    }


def aggregate_by_service_pair(
    flows: list[dict[str, Any]],
    rates_per_gb: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate bidirectional GB and cost between service pairs."""
    records = _parse_flows(flows)
    rates = _normalize_rates(rates_per_gb)
    pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for f in records:
        pair_key = tuple(sorted((f.src_service, f.dst_service)))
        _, cost = _flow_cost(f, rates)
        bucket = pairs.setdefault(
            pair_key,
            {"service_a": pair_key[0], "service_b": pair_key[1], "monthly_gb": 0.0, "monthly_cost_usd": 0.0, "edge_count": 0},
        )
        bucket["monthly_gb"] += f.monthly_gb
        bucket["monthly_cost_usd"] += cost
        bucket["edge_count"] += 1

    rows = [
        {
            "service_a": v["service_a"],
            "service_b": v["service_b"],
            "edge_count": v["edge_count"],
            "monthly_gb": round(v["monthly_gb"], 2),
            "monthly_cost_usd": round(v["monthly_cost_usd"], 2),
        }
        for v in pairs.values()
    ]
    rows.sort(key=lambda r: (-r["monthly_cost_usd"], -r["monthly_gb"]))
    return {
        "plugin_id": PLUGIN_ID,
        "pair_count": len(rows),
        "pairs": rows,
    }


_FLOWS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["src_service", "dst_service", "monthly_gb"],
        "properties": {
            "src_service": {"type": "string"},
            "dst_service": {"type": "string"},
            "src_region": {"type": "string"},
            "src_az": {"type": "string"},
            "dst_region": {"type": "string"},
            "dst_az": {"type": "string"},
            "monthly_gb": {"type": "number", "minimum": 0},
            "is_internet": {"type": "boolean"},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_traffic_matrix",
        "description": "Classify service-to-service traffic flows by scope and calculate egress cost.",
        "inputSchema": {
            "type": "object",
            "required": ["flows"],
            "properties": {
                "flows": _FLOWS_SCHEMA,
                "rates_per_gb": {"type": "object"},
            },
        },
    },
    {
        "name": "recommend_colocation_moves",
        "description": "Recommend single-service AZ/region moves to cut cross-zone transfer cost.",
        "inputSchema": {
            "type": "object",
            "required": ["flows"],
            "properties": {
                "flows": _FLOWS_SCHEMA,
                "rates_per_gb": {"type": "object"},
                "pinned_services": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "simulate_compression_savings",
        "description": "Simulate egress cost savings from payload compression and local caching.",
        "inputSchema": {
            "type": "object",
            "required": ["flows"],
            "properties": {
                "flows": _FLOWS_SCHEMA,
                "compression_ratio_pct": {"type": "number", "default": 40.0},
                "local_cache_hit_pct": {"type": "number", "default": 0.0},
                "rates_per_gb": {"type": "object"},
            },
        },
    },
    {
        "name": "aggregate_by_service_pair",
        "description": "Roll up bidirectional traffic GB and USD cost by unordered service pair.",
        "inputSchema": {
            "type": "object",
            "required": ["flows"],
            "properties": {
                "flows": _FLOWS_SCHEMA,
                "rates_per_gb": {"type": "object"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cloud egress optimizer functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "analyze_traffic_matrix":
        return analyze_traffic_matrix(**args)
    if name == "recommend_colocation_moves":
        return recommend_colocation_moves(**args)
    if name == "simulate_compression_savings":
        return simulate_compression_savings(**args)
    if name == "aggregate_by_service_pair":
        return aggregate_by_service_pair(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Cross-AZ & Cross-Region Transfer Optimizer")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
