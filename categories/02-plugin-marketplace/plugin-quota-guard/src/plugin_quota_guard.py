"""Pure-stdlib plugin marketplace resource quota, noisy-neighbor, and capacity policy engine."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-quota-guard"

TIER_ORDER: tuple[str, ...] = ("free", "standard", "pro", "enterprise")

TIER_CEILINGS: dict[str, dict[str, float]] = {
    "free": {"cpu_cores": 0.5, "memory_mb": 256, "timeout_sec": 30, "tool_count": 8, "loc": 1500, "rpm": 60},
    "standard": {"cpu_cores": 2.0, "memory_mb": 1024, "timeout_sec": 60, "tool_count": 20, "loc": 5000, "rpm": 300},
    "pro": {"cpu_cores": 4.0, "memory_mb": 4096, "timeout_sec": 180, "tool_count": 50, "loc": 15000, "rpm": 1200},
    "enterprise": {"cpu_cores": 16.0, "memory_mb": 16384, "timeout_sec": 600, "tool_count": 200, "loc": 100000, "rpm": 10000},
}

_RESOURCE_KEYS: tuple[str, ...] = ("cpu_cores", "memory_mb", "timeout_sec", "tool_count", "loc", "rpm")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_plugin_quota",
        "description": "Validate a plugin resource profile against a marketplace tier ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
                "tier": {"type": "string", "enum": list(TIER_ORDER)},
                "ceiling_override": {"type": "object"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "detect_noisy_neighbors",
        "description": "Identify plugins consuming a disproportionate share of fleet CPU, memory, or RPM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profiles": {"type": "array", "items": {"type": "object"}},
                "share_threshold": {"type": "number"},
                "z_threshold": {"type": "number"},
            },
            "required": ["profiles"],
        },
    },
    {
        "name": "simulate_fleet_capacity",
        "description": "Simulate concurrent plugin fleet demand against cluster CPU, memory, and RPS capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profiles": {"type": "array", "items": {"type": "object"}},
                "cluster": {"type": "object"},
                "concurrency_factor": {"type": "number"},
            },
            "required": ["profiles", "cluster"],
        },
    },
    {
        "name": "recommend_tier",
        "description": "Recommend the smallest marketplace tier fitting a plugin budget with headroom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
                "headroom_ratio": {"type": "number"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "enforce_quota_policy",
        "description": "Batch-evaluate plugin profiles against tier ceilings and emit enforcement verdicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profiles": {"type": "array", "items": {"type": "object"}},
                "default_tier": {"type": "string", "enum": list(TIER_ORDER)},
            },
            "required": ["profiles"],
        },
    },
]


def _extract_numeric(profile: dict[str, Any], key: str, default: float = 0.0) -> float:
    raw = profile.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"Field '{key}' must be a number, got {raw!r}")
    val = float(raw)
    if val < 0 or math.isnan(val) or math.isinf(val):
        raise ValueError(f"Field '{key}' must be a finite non-negative number")
    return val


def validate_plugin_quota(
    profile: dict[str, Any],
    tier: str = "standard",
    ceiling_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate one plugin budget against a tier ceiling."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    if tier not in TIER_CEILINGS:
        raise ValueError(f"Unknown tier: {tier!r}")
    ceiling = dict(TIER_CEILINGS[tier])
    if ceiling_override:
        if not isinstance(ceiling_override, dict):
            raise ValueError("ceiling_override must be an object")
        for k, v in ceiling_override.items():
            if k in _RESOURCE_KEYS:
                ceiling[k] = _extract_numeric({k: v}, k)

    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    utilization: dict[str, float] = {}
    for key in _RESOURCE_KEYS:
        if key not in profile:
            utilization[key] = 0.0
            continue
        actual = _extract_numeric(profile, key)
        limit = ceiling[key]
        ratio = (actual / limit) if limit > 0 else (999.0 if actual > 0 else 0.0)
        utilization[key] = round(ratio, 4)
        if actual > limit:
            violations.append({"metric": key, "actual": actual, "limit": limit, "ratio": round(ratio, 2)})
        elif ratio >= 0.85:
            warnings.append({"metric": key, "actual": actual, "limit": limit, "ratio": round(ratio, 2)})

    return {
        "plugin_id": str(profile.get("id", "unknown")),
        "tier": tier,
        "compliant": len(violations) == 0,
        "violation_count": len(violations),
        "warning_count": len(warnings),
        "violations": violations,
        "warnings": warnings,
        "utilization": utilization,
    }


def detect_noisy_neighbors(
    profiles: list[dict[str, Any]],
    share_threshold: float = 0.35,
    z_threshold: float = 2.0,
) -> dict[str, Any]:
    """Detect resource-skewed plugins dominating fleet CPU, memory, or RPM."""
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("profiles must be a non-empty list")
    metrics = ("cpu_cores", "memory_mb", "rpm")
    per_metric: dict[str, list[float]] = {m: [_extract_numeric(p, m, 0.0) for p in profiles] for m in metrics}
    totals = {m: sum(vals) for m, vals in per_metric.items()}
    means = {m: statistics.fmean(vals) for m, vals in per_metric.items()}
    stdevs = {m: (statistics.pstdev(vals) if len(vals) > 1 else 0.0) for m, vals in per_metric.items()}

    flagged: list[dict[str, Any]] = []
    for idx, prof in enumerate(profiles):
        pid = str(prof.get("id", f"plugin-{idx}"))
        reasons: list[dict[str, Any]] = []
        for m in metrics:
            val = per_metric[m][idx]
            share = (val / totals[m]) if totals[m] > 0 else 0.0
            z_score = ((val - means[m]) / stdevs[m]) if stdevs[m] > 0 else 0.0
            if (len(profiles) >= 3 and share >= share_threshold) or (z_score >= z_threshold and val > 0):
                reasons.append({
                    "metric": m,
                    "value": val,
                    "fleet_share": round(share, 4),
                    "z_score": round(z_score, 3),
                })
        if reasons:
            score = round(sum(r["fleet_share"] * 100.0 for r in reasons), 1)
            flagged.append({"plugin_id": pid, "severity_score": score, "reasons": reasons})

    flagged.sort(key=lambda item: item["severity_score"], reverse=True)
    return {
        "fleet_size": len(profiles),
        "noisy_count": len(flagged),
        "noisy_neighbors": flagged,
        "fleet_totals": totals,
    }


def simulate_fleet_capacity(
    profiles: list[dict[str, Any]],
    cluster: dict[str, Any],
    concurrency_factor: float = 0.5,
) -> dict[str, Any]:
    """Simulate concurrent fleet demand against cluster capacity."""
    if not isinstance(profiles, list):
        raise ValueError("profiles must be a list")
    if not isinstance(cluster, dict):
        raise ValueError("cluster must be an object")
    factor = max(0.05, min(2.0, float(concurrency_factor)))

    cap_cpu = _extract_numeric(cluster, "cpu_cores")
    cap_mem = _extract_numeric(cluster, "memory_mb")
    cap_rps = _extract_numeric(cluster, "rps")

    demand_cpu = sum(_extract_numeric(p, "cpu_cores", 0.0) for p in profiles) * factor
    demand_mem = sum(_extract_numeric(p, "memory_mb", 0.0) for p in profiles) * factor
    demand_rps = (sum(_extract_numeric(p, "rpm", 0.0) for p in profiles) / 60.0) * factor

    def _dim(name: str, demand: float, capacity: float) -> dict[str, Any]:
        util = (demand / capacity) if capacity > 0 else (999.0 if demand > 0 else 0.0)
        return {
            "dimension": name,
            "demand": round(demand, 3),
            "capacity": capacity,
            "utilization": round(util, 4),
            "headroom": round(capacity - demand, 3),
        }

    dims = [
        _dim("cpu_cores", demand_cpu, cap_cpu),
        _dim("memory_mb", demand_mem, cap_mem),
        _dim("rps", demand_rps, cap_rps),
    ]
    bottleneck = max(dims, key=lambda d: d["utilization"])
    max_util = bottleneck["utilization"]
    if max_util > 1.0:
        status = "overloaded"
    elif max_util >= 0.8:
        status = "tight"
    else:
        status = "healthy"

    return {
        "fleet_size": len(profiles),
        "concurrency_factor": factor,
        "status": status,
        "bottleneck": bottleneck["dimension"],
        "peak_utilization": max_util,
        "dimensions": dims,
    }


def recommend_tier(profile: dict[str, Any], headroom_ratio: float = 0.2) -> dict[str, Any]:
    """Recommend the smallest tier comfortably accommodating a plugin profile."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    margin = max(0.0, min(1.0, float(headroom_ratio)))
    scaled = {
        k: _extract_numeric(profile, k) * (1.0 + margin)
        for k in _RESOURCE_KEYS
        if k in profile
    }
    scaled["id"] = profile.get("id", "unknown")

    for tier in TIER_ORDER:
        check = validate_plugin_quota(scaled, tier=tier)
        if check["compliant"]:
            return {
                "plugin_id": str(profile.get("id", "unknown")),
                "recommended_tier": tier,
                "headroom_ratio": margin,
                "fits_existing_tiers": True,
                "ceiling": TIER_CEILINGS[tier],
            }

    return {
        "plugin_id": str(profile.get("id", "unknown")),
        "recommended_tier": "custom_enterprise",
        "headroom_ratio": margin,
        "fits_existing_tiers": False,
        "ceiling": TIER_CEILINGS["enterprise"],
    }


def enforce_quota_policy(
    profiles: list[dict[str, Any]],
    default_tier: str = "standard",
) -> dict[str, Any]:
    """Batch-evaluate plugin profiles and emit enforcement actions."""
    if not isinstance(profiles, list):
        raise ValueError("profiles must be a list")
    if default_tier not in TIER_CEILINGS:
        raise ValueError(f"Unknown default_tier: {default_tier!r}")

    decisions: list[dict[str, Any]] = []
    counts = {"allow": 0, "throttle": 0, "upgrade_required": 0, "reject": 0}
    for prof in profiles:
        tier = str(prof.get("tier", default_tier))
        check = validate_plugin_quota(prof, tier=tier)
        rec = recommend_tier(prof, headroom_ratio=0.1)
        if check["compliant"]:
            action = "throttle" if check["warning_count"] > 0 else "allow"
        elif rec["fits_existing_tiers"]:
            action = "upgrade_required"
        else:
            action = "reject"
        counts[action] += 1
        decisions.append({
            "plugin_id": check["plugin_id"],
            "declared_tier": tier,
            "action": action,
            "recommended_tier": rec["recommended_tier"],
            "violations": check["violations"],
            "warnings": check["warnings"],
        })

    return {
        "total": len(profiles),
        "summary": counts,
        "decisions": decisions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_plugin_quota":
            res = validate_plugin_quota(
                args["profile"],
                tier=str(args.get("tier", "standard")),
                ceiling_override=args.get("ceiling_override"),
            )
        elif tool_name == "detect_noisy_neighbors":
            res = detect_noisy_neighbors(
                args["profiles"],
                share_threshold=float(args.get("share_threshold", 0.35)),
                z_threshold=float(args.get("z_threshold", 2.0)),
            )
        elif tool_name == "simulate_fleet_capacity":
            res = simulate_fleet_capacity(
                args["profiles"],
                args["cluster"],
                concurrency_factor=float(args.get("concurrency_factor", 0.5)),
            )
        elif tool_name == "recommend_tier":
            res = recommend_tier(args["profile"], headroom_ratio=float(args.get("headroom_ratio", 0.2)))
        elif tool_name == "enforce_quota_policy":
            res = enforce_quota_policy(args["profiles"], default_tier=str(args.get("default_tier", "standard")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin marketplace quota guard")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
