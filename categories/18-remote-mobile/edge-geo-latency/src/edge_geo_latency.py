"""Multi-Region Edge PoP Latency Estimator - stdlib only.

Uses Haversine great-circle distance and optical-fiber propagation models to
estimate RTT latency between user regions and candidate edge PoPs, evaluate
failover penalties, and optimize greedy k-PoP placement.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-edge-geo-latency"

EARTH_RADIUS_KM = 6371.0
FIBER_SPEED_KM_PER_MS = 200.0  # ~2/3 speed of light in silica fiber
DEFAULT_ROUTING_STRETCH = 1.35
DEFAULT_PROCESSING_MS = 6.0

REFERENCE_POPS: list[dict[str, Any]] = [
    {"id": "us-east", "city": "Ashburn", "region": "NA", "lat": 39.0438, "lon": -77.4874},
    {"id": "us-west", "city": "San Jose", "region": "NA", "lat": 37.3382, "lon": -121.8863},
    {"id": "eu-west", "city": "Frankfurt", "region": "EU", "lat": 50.1109, "lon": 8.6821},
    {"id": "eu-north", "city": "Stockholm", "region": "EU", "lat": 59.3293, "lon": 18.0686},
    {"id": "ap-east", "city": "Tokyo", "region": "APAC", "lat": 35.6762, "lon": 139.6503},
    {"id": "ap-south", "city": "Singapore", "region": "APAC", "lat": 1.3521, "lon": 103.8198},
    {"id": "ap-se", "city": "Sydney", "region": "APAC", "lat": -33.8688, "lon": 151.2093},
    {"id": "sa-east", "city": "Sao Paulo", "region": "LATAM", "lat": -23.5505, "lon": -46.6333},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_pair_rtt",
        "description": "Compute Haversine distance, routed fiber length, and estimated RTT between two geographic coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lat_a": {"type": "number", "description": "Origin latitude (-90..90)."},
                "lon_a": {"type": "number", "description": "Origin longitude (-180..180)."},
                "lat_b": {"type": "number", "description": "Destination latitude (-90..90)."},
                "lon_b": {"type": "number", "description": "Destination longitude (-180..180)."},
                "routing_stretch": {"type": "number", "description": "Fiber detour multiplier >= 1.0 (default 1.35)."},
                "processing_ms": {"type": "number", "description": "Access + router overhead ms (default 6.0)."},
            },
            "required": ["lat_a", "lon_a", "lat_b", "lon_b"],
        },
    },
    {
        "name": "evaluate_pop_coverage",
        "description": "Assign user regions to nearest primary and secondary failover PoPs computing weighted average, p95 RTT, and SLA compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "description": "List of {name, lat, lon, traffic_pct} user regions."},
                "pops": {"type": "array", "description": "Optional candidate PoPs {id, lat, lon} (defaults to built-in catalog)."},
                "sla_rtt_ms": {"type": "number", "description": "Target maximum RTT budget in ms (default 80.0)."},
                "routing_stretch": {"type": "number", "description": "Fiber detour multiplier (default 1.35)."},
                "processing_ms": {"type": "number", "description": "Endpoint overhead ms (default 6.0)."},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "optimize_pop_placement",
        "description": "Greedily pick k PoPs from a candidate pool to minimize traffic-weighted global RTT across user regions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "description": "List of {name, lat, lon, traffic_pct} user regions."},
                "k": {"type": "integer", "description": "Number of PoPs to select (default 3)."},
                "candidates": {"type": "array", "description": "Optional candidate PoPs (defaults to built-in catalog)."},
                "sla_rtt_ms": {"type": "number", "description": "Target RTT SLA in ms (default 80.0)."},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "list_reference_pops",
        "description": "List the built-in catalog of global reference edge PoP coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "region": {"type": "string", "description": "Optional region filter (NA, EU, APAC, LATAM)."},
            },
        },
    },
]


def _validate_coord(lat: float, lon: float) -> tuple[float, float]:
    la = float(lat)
    lo = float(lon)
    if not (-90.0 <= la <= 90.0):
        raise ValueError(f"Latitude {la} out of range [-90, 90]")
    if not (-180.0 <= lo <= 180.0):
        raise ValueError(f"Longitude {lo} out of range [-180, 180]")
    return la, lo


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r1, r2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2.0) ** 2 + math.cos(r1) * math.cos(r2) * math.sin(dlon / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_pair_rtt(
    lat_a: float,
    lon_a: float,
    lat_b: float,
    lon_b: float,
    routing_stretch: float = DEFAULT_ROUTING_STRETCH,
    processing_ms: float = DEFAULT_PROCESSING_MS,
) -> dict[str, Any]:
    """Estimate routed fiber distance and RTT between two lat/lon points."""
    la1, lo1 = _validate_coord(lat_a, lon_a)
    la2, lo2 = _validate_coord(lat_b, lon_b)
    stretch = max(1.0, min(3.0, float(routing_stretch)))
    proc = max(0.0, min(100.0, float(processing_ms)))

    great_circle = _haversine_km(la1, lo1, la2, lo2)
    routed_km = great_circle * stretch
    propagation_rtt = (2.0 * routed_km) / FIBER_SPEED_KM_PER_MS
    total_rtt = propagation_rtt + proc
    return {
        "great_circle_km": round(great_circle, 2),
        "routed_fiber_km": round(routed_km, 2),
        "routing_stretch": stretch,
        "propagation_rtt_ms": round(propagation_rtt, 2),
        "processing_ms": proc,
        "estimated_rtt_ms": round(total_rtt, 2),
    }


def _weighted_percentile(pairs: list[tuple[float, float]], pct: float) -> float:
    if not pairs:
        return 0.0
    ordered = sorted(pairs, key=lambda x: x[0])
    total_w = sum(w for _, w in ordered)
    if total_w <= 0:
        return round(ordered[-1][0], 2)
    target = (pct / 100.0) * total_w
    acc = 0.0
    for val, w in ordered:
        acc += w
        if acc >= target:
            return round(val, 2)
    return round(ordered[-1][0], 2)


def evaluate_pop_coverage(
    regions: list[dict[str, Any]],
    pops: list[dict[str, Any]] | None = None,
    sla_rtt_ms: float = 80.0,
    routing_stretch: float = DEFAULT_ROUTING_STRETCH,
    processing_ms: float = DEFAULT_PROCESSING_MS,
) -> dict[str, Any]:
    """Evaluate primary and failover PoP assignments for user regions."""
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list")
    pop_list = pops if isinstance(pops, list) and pops else REFERENCE_POPS
    if not pop_list:
        raise ValueError("pops must be non-empty")

    sla = max(1.0, float(sla_rtt_ms))
    assignments: list[dict[str, Any]] = []
    weighted_pairs: list[tuple[float, float]] = []
    weighted_sum = 0.0
    failover_sum = 0.0
    total_weight = 0.0
    sla_weight = 0.0

    for idx, reg in enumerate(regions):
        if not isinstance(reg, dict):
            continue
        rname = str(reg.get("name") or f"region-{idx + 1}")
        rlat, rlon = _validate_coord(reg["lat"], reg["lon"])
        weight = max(0.01, float(reg.get("traffic_pct", 1.0)))

        ranked = []
        for p in pop_list:
            plat, plon = _validate_coord(p["lat"], p["lon"])
            est = estimate_pair_rtt(rlat, rlon, plat, plon, routing_stretch=routing_stretch, processing_ms=processing_ms)
            ranked.append((est["estimated_rtt_ms"], str(p.get("id") or "pop"), est["great_circle_km"]))
        ranked.sort(key=lambda x: x[0])

        primary_rtt, primary_id, primary_km = ranked[0]
        if len(ranked) > 1:
            failover_rtt, failover_id, _ = ranked[1]
        else:
            failover_rtt, failover_id = primary_rtt, primary_id

        meets_sla = primary_rtt <= sla
        total_weight += weight
        weighted_sum += weight * primary_rtt
        failover_sum += weight * failover_rtt
        if meets_sla:
            sla_weight += weight
        weighted_pairs.append((primary_rtt, weight))

        assignments.append(
            {
                "region": rname,
                "traffic_pct": weight,
                "primary_pop": primary_id,
                "primary_rtt_ms": primary_rtt,
                "primary_km": primary_km,
                "failover_pop": failover_id,
                "failover_rtt_ms": failover_rtt,
                "failover_penalty_ms": round(failover_rtt - primary_rtt, 2),
                "meets_sla": meets_sla,
            }
        )

    avg_rtt = (weighted_sum / total_weight) if total_weight else 0.0
    avg_fo_rtt = (failover_sum / total_weight) if total_weight else 0.0
    sla_pct = (sla_weight / total_weight) * 100.0 if total_weight else 0.0
    p95 = _weighted_percentile(weighted_pairs, 95.0)
    return {
        "region_count": len(assignments),
        "pop_count": len(pop_list),
        "sla_rtt_ms": sla,
        "weighted_avg_rtt_ms": round(avg_rtt, 2),
        "weighted_p95_rtt_ms": p95,
        "weighted_failover_avg_rtt_ms": round(avg_fo_rtt, 2),
        "sla_coverage_pct": round(sla_pct, 2),
        "assignments": assignments,
    }


def optimize_pop_placement(
    regions: list[dict[str, Any]],
    k: int = 3,
    candidates: list[dict[str, Any]] | None = None,
    sla_rtt_ms: float = 80.0,
) -> dict[str, Any]:
    """Greedily select k PoPs minimizing traffic-weighted global RTT."""
    pool = list(candidates if isinstance(candidates, list) and candidates else REFERENCE_POPS)
    target_k = max(1, min(len(pool), int(k)))

    selected: list[dict[str, Any]] = []
    remaining = list(pool)
    progression: list[dict[str, Any]] = []

    for step in range(1, target_k + 1):
        best_pop: dict[str, Any] | None = None
        best_eval: dict[str, Any] | None = None
        for cand in remaining:
            trial = selected + [cand]
            ev = evaluate_pop_coverage(regions, pops=trial, sla_rtt_ms=sla_rtt_ms)
            if best_eval is None or ev["weighted_avg_rtt_ms"] < best_eval["weighted_avg_rtt_ms"]:
                best_pop = cand
                best_eval = ev
        if best_pop is None or best_eval is None:
            break
        selected.append(best_pop)
        remaining = [c for c in remaining if c.get("id") != best_pop.get("id")]
        progression.append(
            {
                "step": step,
                "added_pop": str(best_pop.get("id")),
                "weighted_avg_rtt_ms": best_eval["weighted_avg_rtt_ms"],
                "weighted_p95_rtt_ms": best_eval["weighted_p95_rtt_ms"],
                "sla_coverage_pct": best_eval["sla_coverage_pct"],
            }
        )

    final_eval = evaluate_pop_coverage(regions, pops=selected, sla_rtt_ms=sla_rtt_ms)
    return {
        "k": len(selected),
        "selected_pop_ids": [str(p.get("id")) for p in selected],
        "final_weighted_avg_rtt_ms": final_eval["weighted_avg_rtt_ms"],
        "final_p95_rtt_ms": final_eval["weighted_p95_rtt_ms"],
        "final_sla_coverage_pct": final_eval["sla_coverage_pct"],
        "progression": progression,
        "assignments": final_eval["assignments"],
    }


def list_reference_pops(region: str | None = None) -> dict[str, Any]:
    """Return built-in global reference edge PoPs."""
    reg = str(region).strip().upper() if region else None
    items = [dict(p) for p in REFERENCE_POPS if not reg or p["region"] == reg]
    return {"count": len(items), "pops": items}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "estimate_pair_rtt":
        return estimate_pair_rtt(
            lat_a=args["lat_a"],
            lon_a=args["lon_a"],
            lat_b=args["lat_b"],
            lon_b=args["lon_b"],
            routing_stretch=args.get("routing_stretch", DEFAULT_ROUTING_STRETCH),
            processing_ms=args.get("processing_ms", DEFAULT_PROCESSING_MS),
        )
    if name == "evaluate_pop_coverage":
        return evaluate_pop_coverage(
            regions=args["regions"],
            pops=args.get("pops"),
            sla_rtt_ms=args.get("sla_rtt_ms", 80.0),
            routing_stretch=args.get("routing_stretch", DEFAULT_ROUTING_STRETCH),
            processing_ms=args.get("processing_ms", DEFAULT_PROCESSING_MS),
        )
    if name == "optimize_pop_placement":
        return optimize_pop_placement(
            regions=args["regions"],
            k=args.get("k", 3),
            candidates=args.get("candidates"),
            sla_rtt_ms=args.get("sla_rtt_ms", 80.0),
        )
    if name == "list_reference_pops":
        return list_reference_pops(region=args.get("region"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Region Edge PoP Latency Estimator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
