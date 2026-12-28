"""Pure-stdlib deterministic workload replay simulator for LLM routing policies."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-llm-router-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "replay_policy",
        "description": "Deterministically replay a request trace through a routing policy with simulated faults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "routes": {"type": "array", "items": {"type": "object"}},
                "seed": {"type": "integer"},
                "default_sla_ms": {"type": "number"},
                "default_min_quality": {"type": "number"},
                "failover_penalty_ms": {"type": "number"},
                "forced_down_models": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["models", "requests", "routes"],
        },
    },
    {
        "name": "compare_policies",
        "description": "Replay multiple candidate routing policies on the identical trace and rank outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "policies": {"type": "array", "items": {"type": "object"}},
                "seed": {"type": "integer"},
            },
            "required": ["models", "requests", "policies"],
        },
    },
    {
        "name": "audit_route_coverage",
        "description": "Check whether every request matches a valid route rule and known fallback targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["models", "requests", "routes"],
        },
    },
    {
        "name": "summarize_outage_impact",
        "description": "Measure fallback, drop, SLA, and cost impact if a target model is completely offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "routes": {"type": "array", "items": {"type": "object"}},
                "outage_model_id": {"type": "string"},
                "seed": {"type": "integer"},
            },
            "required": ["models", "requests", "routes", "outage_model_id"],
        },
    },
]


def _index_models(models: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(models, list) or not models:
        raise ValueError("models must be a non-empty list")
    indexed: dict[str, dict[str, Any]] = {}
    for idx, m in enumerate(models):
        if not isinstance(m, dict) or not str(m.get("id", "")).strip():
            raise ValueError(f"model[{idx}] must be an object with non-empty 'id'")
        mid = str(m["id"]).strip()
        avail = float(m.get("availability", 0.99))
        if not (0.0 <= avail <= 1.0):
            raise ValueError(f"model '{mid}' availability must be in [0, 1]")
        indexed[mid] = {
            "id": mid,
            "input_cost_per_1m": max(0.0, float(m.get("input_cost_per_1m", 0.0))),
            "output_cost_per_1m": max(0.0, float(m.get("output_cost_per_1m", 0.0))),
            "latency_ms": max(0.0, float(m.get("latency_ms", 500.0))),
            "quality": float(m.get("quality", 80.0)),
            "availability": avail,
        }
    return indexed


def _match_route(req: dict[str, Any], routes: list[dict[str, Any]]) -> dict[str, Any] | None:
    tier = str(req.get("task_type", req.get("tier", "default"))).lower()
    default_rule: dict[str, Any] | None = None
    for rule in routes:
        if not isinstance(rule, dict):
            continue
        pat = str(rule.get("match", "default")).lower()
        if pat == tier:
            return rule
        if pat in ("default", "*"):
            default_rule = rule
    return default_rule


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(pct / 100.0 * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def replay_policy(
    models: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    seed: int = 42,
    default_sla_ms: float = 2000.0,
    default_min_quality: float = 70.0,
    failover_penalty_ms: float = 150.0,
    forced_down_models: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically replay requests through a routing policy."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty list")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    model_map = _index_models(models)
    forced_down = {str(x) for x in (forced_down_models or [])}
    rng = random.Random(seed)

    served = 0
    dropped = 0
    fallback_count = 0
    sla_pass = 0
    quality_pass = 0
    total_cost = 0.0
    total_tokens = 0
    latencies: list[float] = []
    model_usage: Counter[str] = Counter()

    for req in requests:
        if not isinstance(req, dict):
            raise ValueError("each request must be an object")
        in_tok = max(0, int(req.get("input_tokens", 1000)))
        out_tok = max(0, int(req.get("output_tokens", 300)))
        sla_ms = float(req.get("max_latency_ms", default_sla_ms))
        min_qual = float(req.get("min_quality", default_min_quality))
        total_tokens += in_tok + out_tok

        rule = _match_route(req, routes)
        chain = [str(x) for x in rule.get("chain", [])] if rule else []
        if not chain:
            dropped += 1
            continue

        chosen: dict[str, Any] | None = None
        attempts = 0
        cum_lat = 0.0
        for mid in chain:
            m = model_map.get(mid)
            if m is None:
                continue
            attempts += 1
            is_up = (mid not in forced_down) and (rng.random() <= m["availability"])
            if is_up:
                chosen = m
                cum_lat += m["latency_ms"]
                break
            cum_lat += failover_penalty_ms

        if chosen is None:
            dropped += 1
            continue

        served += 1
        if attempts > 1:
            fallback_count += 1
        cost = (in_tok * chosen["input_cost_per_1m"] + out_tok * chosen["output_cost_per_1m"]) / 1_000_000.0
        total_cost += cost
        latencies.append(cum_lat)
        model_usage[chosen["id"]] += 1
        if cum_lat <= sla_ms:
            sla_pass += 1
        if chosen["quality"] >= min_qual:
            quality_pass += 1

    latencies.sort()
    n = len(requests)
    blended_per_1m = (total_cost / total_tokens * 1_000_000.0) if total_tokens > 0 else 0.0
    return {
        "total_requests": n,
        "served_count": served,
        "dropped_count": dropped,
        "availability_pct": round(served / n * 100.0, 2),
        "fallback_count": fallback_count,
        "fallback_rate_pct": round((fallback_count / served * 100.0) if served else 0.0, 2),
        "sla_pass_pct": round(sla_pass / n * 100.0, 2),
        "quality_floor_pass_pct": round(quality_pass / n * 100.0, 2),
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 6),
        "blended_cost_per_1m_tokens": round(blended_per_1m, 4),
        "latency_p50_ms": round(_percentile(latencies, 50), 1),
        "latency_p95_ms": round(_percentile(latencies, 95), 1),
        "model_usage": dict(sorted(model_usage.items())),
    }


def compare_policies(
    models: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    policies: list[dict[str, Any]],
    seed: int = 42,
) -> dict[str, Any]:
    """Replay multiple named policies on the same trace and rank outcomes."""
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list")
    results: list[dict[str, Any]] = []
    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict) or "routes" not in pol:
            raise ValueError(f"policy[{idx}] must be an object containing 'routes'")
        name = str(pol.get("name", f"policy-{idx + 1}"))
        rep = replay_policy(models=models, requests=requests, routes=pol["routes"], seed=seed)
        results.append({
            "policy": name,
            "availability_pct": rep["availability_pct"],
            "sla_pass_pct": rep["sla_pass_pct"],
            "quality_floor_pass_pct": rep["quality_floor_pass_pct"],
            "fallback_rate_pct": rep["fallback_rate_pct"],
            "blended_cost_per_1m_tokens": rep["blended_cost_per_1m_tokens"],
            "total_cost_usd": rep["total_cost_usd"],
        })
    results.sort(key=lambda r: (-r["sla_pass_pct"], -r["quality_floor_pass_pct"], r["total_cost_usd"]))
    return {"policy_count": len(results), "recommended": results[0]["policy"], "results": results}


def audit_route_coverage(
    models: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    routes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check whether all requests match valid route chains and known models."""
    model_map = _index_models(models)
    unknown_models: set[str] = set()
    single_hop_rules: list[str] = []
    unmatched_count = 0

    for rule in routes:
        if not isinstance(rule, dict):
            continue
        chain = [str(x) for x in rule.get("chain", [])]
        if len(chain) == 1:
            single_hop_rules.append(str(rule.get("match", "default")))
        for mid in chain:
            if mid not in model_map:
                unknown_models.add(mid)

    for req in requests:
        if not isinstance(req, dict):
            continue
        if _match_route(req, routes) is None:
            unmatched_count += 1

    return {
        "fully_covered": unmatched_count == 0 and not unknown_models,
        "unmatched_requests": unmatched_count,
        "unknown_models": sorted(unknown_models),
        "single_hop_rules": sorted(set(single_hop_rules)),
    }


def summarize_outage_impact(
    models: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    outage_model_id: str,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare healthy replay vs forced single-model outage replay."""
    normal = replay_policy(models=models, requests=requests, routes=routes, seed=seed)
    outage = replay_policy(
        models=models,
        requests=requests,
        routes=routes,
        seed=seed,
        forced_down_models=[outage_model_id],
    )
    return {
        "outage_model_id": outage_model_id,
        "normal": normal,
        "outage": outage,
        "deltas": {
            "availability_pct": round(outage["availability_pct"] - normal["availability_pct"], 2),
            "fallback_rate_pct": round(outage["fallback_rate_pct"] - normal["fallback_rate_pct"], 2),
            "sla_pass_pct": round(outage["sla_pass_pct"] - normal["sla_pass_pct"], 2),
            "total_cost_usd": round(outage["total_cost_usd"] - normal["total_cost_usd"], 6),
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "replay_policy":
            result = replay_policy(**args)
        elif tool_name == "compare_policies":
            result = compare_policies(**args)
        elif tool_name == "audit_route_coverage":
            result = audit_route_coverage(**args)
        elif tool_name == "summarize_outage_impact":
            result = summarize_outage_impact(**args)
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="LLM routing policy replay simulator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
