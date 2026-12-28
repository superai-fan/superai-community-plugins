"""Pure-stdlib multi-model capability, cost, and latency routing policy engine."""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-model-route-policy"

_PRIVACY_RANK: dict[str, int] = {
    "public": 1,
    "internal": 2,
    "confidential": 3,
    "restricted": 4,
}

_DEFAULT_WEIGHTS: dict[str, float] = {
    "quality": 0.45,
    "cost": 0.35,
    "speed": 0.20,
}

_DEFAULT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "alpha-flagship",
        "provider": "provider-alpha",
        "context_window": 200000,
        "input_cost_per_1m": 5.0,
        "output_cost_per_1m": 15.0,
        "latency_ms": 1450,
        "quality_score": 96.0,
        "vision": True,
        "tools": True,
        "json_mode": True,
        "regions": ["us", "eu", "apac"],
        "privacy_tier": "confidential",
    },
    {
        "id": "alpha-mini",
        "provider": "provider-alpha",
        "context_window": 128000,
        "input_cost_per_1m": 0.25,
        "output_cost_per_1m": 0.80,
        "latency_ms": 420,
        "quality_score": 78.0,
        "vision": True,
        "tools": True,
        "json_mode": True,
        "regions": ["us", "eu", "apac"],
        "privacy_tier": "confidential",
    },
    {
        "id": "beta-balanced",
        "provider": "provider-beta",
        "context_window": 200000,
        "input_cost_per_1m": 2.50,
        "output_cost_per_1m": 10.0,
        "latency_ms": 1050,
        "quality_score": 92.0,
        "vision": True,
        "tools": True,
        "json_mode": True,
        "regions": ["us", "eu"],
        "privacy_tier": "confidential",
    },
    {
        "id": "beta-fast",
        "provider": "provider-beta",
        "context_window": 64000,
        "input_cost_per_1m": 0.18,
        "output_cost_per_1m": 0.60,
        "latency_ms": 340,
        "quality_score": 74.0,
        "vision": False,
        "tools": True,
        "json_mode": True,
        "regions": ["us", "eu"],
        "privacy_tier": "internal",
    },
    {
        "id": "gamma-longctx",
        "provider": "provider-gamma",
        "context_window": 1000000,
        "input_cost_per_1m": 1.25,
        "output_cost_per_1m": 5.0,
        "latency_ms": 1150,
        "quality_score": 89.0,
        "vision": True,
        "tools": True,
        "json_mode": True,
        "regions": ["us", "apac"],
        "privacy_tier": "internal",
    },
    {
        "id": "gamma-lite",
        "provider": "provider-gamma",
        "context_window": 128000,
        "input_cost_per_1m": 0.10,
        "output_cost_per_1m": 0.40,
        "latency_ms": 290,
        "quality_score": 69.0,
        "vision": False,
        "tools": False,
        "json_mode": True,
        "regions": ["us", "apac"],
        "privacy_tier": "public",
    },
    {
        "id": "delta-coder",
        "provider": "provider-delta",
        "context_window": 128000,
        "input_cost_per_1m": 0.55,
        "output_cost_per_1m": 1.80,
        "latency_ms": 780,
        "quality_score": 88.0,
        "vision": False,
        "tools": True,
        "json_mode": True,
        "regions": ["cn", "apac", "eu"],
        "privacy_tier": "confidential",
    },
    {
        "id": "local-compact",
        "provider": "local-runtime",
        "context_window": 32768,
        "input_cost_per_1m": 0.0,
        "output_cost_per_1m": 0.0,
        "latency_ms": 520,
        "quality_score": 71.0,
        "vision": False,
        "tools": True,
        "json_mode": True,
        "regions": ["local", "cn", "us", "eu", "apac"],
        "privacy_tier": "restricted",
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_models",
        "description": "Filter candidate models by hard constraints and rank survivors by soft weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "constraints": {"type": "object", "description": "Hard filtering constraints."},
                "weights": {"type": "object", "description": "Soft weights for quality, cost, speed."},
                "models": {"type": "array", "items": {"type": "object"}, "description": "Optional custom model list."},
                "input_tokens": {"type": "integer", "description": "Reference input tokens for cost estimation."},
                "output_tokens": {"type": "integer", "description": "Reference output tokens for cost estimation."},
            },
        },
    },
    {
        "name": "build_fallback_chain",
        "description": "Compute an ordered fallback chain with optional cross-provider diversity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "constraints": {"type": "object"},
                "weights": {"type": "object"},
                "models": {"type": "array", "items": {"type": "object"}},
                "max_depth": {"type": "integer"},
                "prefer_diverse_providers": {"type": "boolean"},
            },
        },
    },
    {
        "name": "simulate_workload",
        "description": "Simulate batch workload routing and compute cost savings against a baseline model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "models": {"type": "array", "items": {"type": "object"}},
                "baseline_model_id": {"type": "string"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "validate_policy",
        "description": "Validate and normalize a routing policy configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "list_catalog",
        "description": "List built-in synthetic model profiles with optional capability/privacy filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_privacy_tier": {"type": "string"},
                "requires_vision": {"type": "boolean"},
                "requires_tools": {"type": "boolean"},
            },
        },
    },
]


def _normalize_weights(weights: dict[str, Any] | None) -> dict[str, float]:
    raw = weights if isinstance(weights, dict) else _DEFAULT_WEIGHTS
    q = float(raw.get("quality", _DEFAULT_WEIGHTS["quality"]))
    c = float(raw.get("cost", _DEFAULT_WEIGHTS["cost"]))
    s = float(raw.get("speed", _DEFAULT_WEIGHTS["speed"]))
    if q < 0 or c < 0 or s < 0:
        raise ValueError("weights must be non-negative numbers")
    total = q + c + s
    if total <= 0:
        raise ValueError("at least one weight must be greater than zero")
    return {"quality": q / total, "cost": c / total, "speed": s / total}


def _estimate_cost(model: dict[str, Any], input_tokens: int, output_tokens: int) -> float:
    in_rate = float(model.get("input_cost_per_1m", 0.0))
    out_rate = float(model.get("output_cost_per_1m", 0.0))
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


def _check_constraints(model: dict[str, Any], constraints: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    min_ctx = constraints.get("min_context")
    if min_ctx is not None and int(model.get("context_window", 0)) < int(min_ctx):
        reasons.append(f"context_window {model.get('context_window')} < min_context {min_ctx}")
    if constraints.get("requires_vision") and not model.get("vision", False):
        reasons.append("missing vision capability")
    if constraints.get("requires_tools") and not model.get("tools", False):
        reasons.append("missing tools capability")
    if constraints.get("requires_json_mode") and not model.get("json_mode", False):
        reasons.append("missing json_mode capability")
    max_in = constraints.get("max_input_cost")
    if max_in is not None and float(model.get("input_cost_per_1m", 0.0)) > float(max_in):
        reasons.append(f"input_cost {model.get('input_cost_per_1m')} > max_input_cost {max_in}")
    max_out = constraints.get("max_output_cost")
    if max_out is not None and float(model.get("output_cost_per_1m", 0.0)) > float(max_out):
        reasons.append(f"output_cost {model.get('output_cost_per_1m')} > max_output_cost {max_out}")
    max_lat = constraints.get("max_latency_ms")
    if max_lat is not None and float(model.get("latency_ms", 0.0)) > float(max_lat):
        reasons.append(f"latency_ms {model.get('latency_ms')} > max_latency_ms {max_lat}")
    min_qual = constraints.get("min_quality")
    if min_qual is not None and float(model.get("quality_score", 0.0)) < float(min_qual):
        reasons.append(f"quality_score {model.get('quality_score')} < min_quality {min_qual}")
    allowed_regions = constraints.get("allowed_regions")
    if allowed_regions:
        model_regions = {str(r).lower() for r in model.get("regions", [])}
        wanted = {str(r).lower() for r in allowed_regions}
        if not (model_regions & wanted):
            reasons.append(f"no region overlap with {sorted(wanted)}")
    min_tier = constraints.get("min_privacy_tier")
    if min_tier is not None:
        key = str(min_tier).lower()
        if key not in _PRIVACY_RANK:
            raise ValueError(f"Invalid privacy tier: {min_tier}")
        model_tier = str(model.get("privacy_tier", "public")).lower()
        if _PRIVACY_RANK.get(model_tier, 0) < _PRIVACY_RANK[key]:
            reasons.append(f"privacy_tier '{model_tier}' below required '{key}'")
    excluded = {str(p).lower() for p in constraints.get("excluded_providers", [])}
    if str(model.get("provider", "")).lower() in excluded:
        reasons.append(f"provider '{model.get('provider')}' is excluded")
    return reasons


def _resolve_models(models: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if models is None:
        return [copy.deepcopy(m) for m in _DEFAULT_CATALOG]
    if not isinstance(models, list) or not models:
        raise ValueError("models must be a non-empty list of objects")
    return [copy.deepcopy(m) for m in models]


def score_models(
    constraints: dict[str, Any] | None = None,
    weights: dict[str, Any] | None = None,
    models: list[dict[str, Any]] | None = None,
    input_tokens: int = 2000,
    output_tokens: int = 500,
) -> dict[str, Any]:
    """Filter candidate models by hard constraints and rank survivors by soft weights."""
    active_constraints = constraints if isinstance(constraints, dict) else {}
    norm_weights = _normalize_weights(weights)
    candidates = _resolve_models(models)
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must be non-negative")

    eligible: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for model in candidates:
        reasons = _check_constraints(model, active_constraints)
        if reasons:
            rejected.append({"model_id": model.get("id", "unknown"), "reasons": reasons})
        else:
            eligible.append(model)

    if not eligible:
        return {
            "weights": norm_weights,
            "constraints": active_constraints,
            "eligible_count": 0,
            "ranked": [],
            "rejected": rejected,
        }

    costs = [_estimate_cost(m, input_tokens, output_tokens) for m in eligible]
    latencies = [float(m.get("latency_ms", 0.0)) for m in eligible]
    qualities = [float(m.get("quality_score", 0.0)) for m in eligible]

    min_cost, max_cost = min(costs), max(costs)
    min_lat, max_lat = min(latencies), max(latencies)
    min_qual, max_qual = min(qualities), max(qualities)

    def _inv_norm(val: float, low: float, high: float) -> float:
        return 1.0 if math.isclose(high, low) else (high - val) / (high - low)

    def _dir_norm(val: float, low: float, high: float) -> float:
        return 1.0 if math.isclose(high, low) else (val - low) / (high - low)

    ranked: list[dict[str, Any]] = []
    for model, est_cost, lat, qual in zip(eligible, costs, latencies, qualities):
        q_norm = _dir_norm(qual, min_qual, max_qual) if len(eligible) > 1 else qual / 100.0
        c_norm = _inv_norm(est_cost, min_cost, max_cost)
        s_norm = _inv_norm(lat, min_lat, max_lat)
        total_score = (
            norm_weights["quality"] * q_norm
            + norm_weights["cost"] * c_norm
            + norm_weights["speed"] * s_norm
        )
        ranked.append(
            {
                "model_id": model["id"],
                "provider": model.get("provider", "unknown"),
                "score": round(total_score, 4),
                "score_breakdown": {
                    "quality": round(q_norm, 4),
                    "cost": round(c_norm, 4),
                    "speed": round(s_norm, 4),
                },
                "estimated_cost_usd": round(est_cost, 6),
                "latency_ms": lat,
                "quality_score": qual,
                "privacy_tier": model.get("privacy_tier", "public"),
                "context_window": model.get("context_window", 0),
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["estimated_cost_usd"], item["latency_ms"], item["model_id"]))
    return {
        "weights": {k: round(v, 4) for k, v in norm_weights.items()},
        "constraints": active_constraints,
        "eligible_count": len(ranked),
        "ranked": ranked,
        "rejected": rejected,
    }


def build_fallback_chain(
    constraints: dict[str, Any] | None = None,
    weights: dict[str, Any] | None = None,
    models: list[dict[str, Any]] | None = None,
    max_depth: int = 3,
    prefer_diverse_providers: bool = True,
) -> dict[str, Any]:
    """Compute an ordered fallback chain with optional cross-provider diversity."""
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    scored = score_models(constraints=constraints, weights=weights, models=models)
    ranked = scored["ranked"]
    selected: list[dict[str, Any]] = []
    remaining = list(ranked)

    if prefer_diverse_providers:
        seen_providers: set[str] = set()
        deferred: list[dict[str, Any]] = []
        for item in remaining:
            prov = item["provider"]
            if prov not in seen_providers:
                selected.append(item)
                seen_providers.add(prov)
                if len(selected) >= max_depth:
                    break
            else:
                deferred.append(item)
        for item in deferred:
            if len(selected) >= max_depth:
                break
            selected.append(item)
    else:
        selected = remaining[:max_depth]

    chain: list[dict[str, Any]] = []
    cumulative_latency = 0.0
    providers_used: set[str] = set()
    for idx, item in enumerate(selected):
        cumulative_latency += float(item["latency_ms"])
        providers_used.add(item["provider"])
        chain.append(
            {
                "role": "primary" if idx == 0 else f"fallback_{idx}",
                "model_id": item["model_id"],
                "provider": item["provider"],
                "score": item["score"],
                "latency_ms": item["latency_ms"],
                "worst_case_cumulative_latency_ms": round(cumulative_latency, 1),
            }
        )

    return {
        "max_depth": max_depth,
        "prefer_diverse_providers": prefer_diverse_providers,
        "chain_length": len(chain),
        "unique_providers": len(providers_used),
        "chain": chain,
        "rejected_count": len(scored["rejected"]),
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(pct / 100.0 * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def simulate_workload(
    tasks: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    models: list[dict[str, Any]] | None = None,
    baseline_model_id: str | None = None,
) -> dict[str, Any]:
    """Simulate routing a batch workload and estimate cost savings vs a baseline model."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    catalog = _resolve_models(models)
    model_map = {m["id"]: m for m in catalog}
    base_id = baseline_model_id or max(catalog, key=lambda m: float(m.get("quality_score", 0.0)))["id"]
    if base_id not in model_map:
        raise ValueError(f"baseline_model_id '{base_id}' not found in catalog")
    baseline = model_map[base_id]

    pol = policy if isinstance(policy, dict) else {}
    base_constraints = pol.get("constraints", {}) if isinstance(pol.get("constraints"), dict) else {}
    base_weights = pol.get("weights", _DEFAULT_WEIGHTS)

    assignments: list[dict[str, Any]] = []
    unroutable: list[dict[str, Any]] = []
    latencies: list[float] = []
    model_usage: dict[str, int] = {}
    routed_total_cost = 0.0
    baseline_total_cost = 0.0

    for idx, task in enumerate(tasks):
        if not isinstance(task, dict):
            raise ValueError("each task must be an object")
        task_id = str(task.get("id", f"task-{idx}"))
        in_tok = int(task.get("input_tokens", 1000))
        out_tok = int(task.get("output_tokens", 300))
        if in_tok < 0 or out_tok < 0:
            raise ValueError(f"negative token count in task '{task_id}'")

        merged_constraints = copy.deepcopy(base_constraints)
        for key in (
            "min_context", "requires_vision", "requires_tools", "requires_json_mode",
            "max_input_cost", "max_output_cost", "max_latency_ms", "min_quality",
            "allowed_regions", "min_privacy_tier", "excluded_providers",
        ):
            if key in task:
                merged_constraints[key] = task[key]

        weights = task.get("weights", base_weights)
        scored = score_models(
            constraints=merged_constraints,
            weights=weights,
            models=catalog,
            input_tokens=in_tok,
            output_tokens=out_tok,
        )
        base_cost = _estimate_cost(baseline, in_tok, out_tok)
        baseline_total_cost += base_cost

        if not scored["ranked"]:
            unroutable.append({"task_id": task_id, "rejected_count": len(scored["rejected"])})
            continue

        chosen = scored["ranked"][0]
        routed_total_cost += chosen["estimated_cost_usd"]
        latencies.append(float(chosen["latency_ms"]))
        model_usage[chosen["model_id"]] = model_usage.get(chosen["model_id"], 0) + 1
        assignments.append(
            {
                "task_id": task_id,
                "model_id": chosen["model_id"],
                "score": chosen["score"],
                "routed_cost_usd": chosen["estimated_cost_usd"],
                "baseline_cost_usd": round(base_cost, 6),
                "latency_ms": chosen["latency_ms"],
            }
        )

    latencies.sort()
    savings = max(0.0, baseline_total_cost - routed_total_cost)
    savings_pct = (savings / baseline_total_cost * 100.0) if baseline_total_cost > 0 else 0.0
    return {
        "total_tasks": len(tasks),
        "routed_tasks": len(assignments),
        "unroutable_tasks": unroutable,
        "baseline_model_id": base_id,
        "baseline_total_cost_usd": round(baseline_total_cost, 6),
        "routed_total_cost_usd": round(routed_total_cost, 6),
        "estimated_savings_usd": round(savings, 6),
        "estimated_savings_pct": round(savings_pct, 2),
        "latency_p50_ms": round(_percentile(latencies, 50), 1),
        "latency_p95_ms": round(_percentile(latencies, 95), 1),
        "model_usage": model_usage,
        "assignments": assignments,
    }


def validate_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a routing policy configuration."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    errors: list[str] = []
    warnings: list[str] = []
    normalized: dict[str, Any] = {}

    if "weights" in policy:
        try:
            normalized["weights"] = {k: round(v, 4) for k, v in _normalize_weights(policy["weights"]).items()}
            raw_sum = sum(float(v) for v in policy["weights"].values() if isinstance(v, (int, float)))
            if not math.isclose(raw_sum, 1.0, abs_tol=0.01):
                warnings.append(f"weights sum to {raw_sum:.4f}; auto-normalized to 1.0")
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
    else:
        normalized["weights"] = dict(_DEFAULT_WEIGHTS)
        warnings.append("weights omitted; using default weights")

    constraints = policy.get("constraints", {})
    if not isinstance(constraints, dict):
        errors.append("constraints must be an object")
        constraints = {}
    else:
        for pos_key in ("min_context", "max_latency_ms"):
            if pos_key in constraints and (not isinstance(constraints[pos_key], (int, float)) or constraints[pos_key] <= 0):
                errors.append(f"constraints.{pos_key} must be > 0")
        for nn_key in ("max_input_cost", "max_output_cost", "min_quality"):
            if nn_key in constraints and (not isinstance(constraints[nn_key], (int, float)) or constraints[nn_key] < 0):
                errors.append(f"constraints.{nn_key} must be >= 0")
        tier = constraints.get("min_privacy_tier")
        if tier is not None and str(tier).lower() not in _PRIVACY_RANK:
            errors.append(f"constraints.min_privacy_tier must be one of {sorted(_PRIVACY_RANK.keys())}")
    normalized["constraints"] = copy.deepcopy(constraints)

    depth = policy.get("max_depth", 3)
    if not isinstance(depth, int) or depth < 1:
        errors.append("max_depth must be an integer >= 1")
    else:
        normalized["max_depth"] = depth

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings, "normalized_policy": normalized}


def list_catalog(
    min_privacy_tier: str | None = None,
    requires_vision: bool = False,
    requires_tools: bool = False,
) -> dict[str, Any]:
    """List built-in synthetic model profiles with optional filtering."""
    constraints: dict[str, Any] = {}
    if min_privacy_tier is not None:
        constraints["min_privacy_tier"] = min_privacy_tier
    if requires_vision:
        constraints["requires_vision"] = True
    if requires_tools:
        constraints["requires_tools"] = True
    items = [copy.deepcopy(m) for m in _DEFAULT_CATALOG if not _check_constraints(m, constraints)]
    return {"total": len(items), "models": items}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_models":
            result = score_models(
                constraints=args.get("constraints"),
                weights=args.get("weights"),
                models=args.get("models"),
                input_tokens=int(args.get("input_tokens", 2000)),
                output_tokens=int(args.get("output_tokens", 500)),
            )
        elif tool_name == "build_fallback_chain":
            result = build_fallback_chain(
                constraints=args.get("constraints"),
                weights=args.get("weights"),
                models=args.get("models"),
                max_depth=int(args.get("max_depth", 3)),
                prefer_diverse_providers=bool(args.get("prefer_diverse_providers", True)),
            )
        elif tool_name == "simulate_workload":
            result = simulate_workload(
                tasks=args["tasks"],
                policy=args.get("policy"),
                models=args.get("models"),
                baseline_model_id=args.get("baseline_model_id"),
            )
        elif tool_name == "validate_policy":
            result = validate_policy(args["policy"])
        elif tool_name == "list_catalog":
            result = list_catalog(
                min_privacy_tier=args.get("min_privacy_tier"),
                requires_vision=bool(args.get("requires_vision", False)),
                requires_tools=bool(args.get("requires_tools", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-model routing policy engine")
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
