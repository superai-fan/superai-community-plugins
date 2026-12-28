"""Model Cost Comparator — pure-Python 3.12 stdlib multi-model pricing simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-model-cost-compare"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_models",
        "description": "Compute per-model cost breakdowns and Pareto frontier ranking for a workload using configurable pricing tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "workload": {"type": "object"},
                "optimize_secondary": {
                    "type": "string",
                    "enum": ["quality_score", "latency_ms", "none"],
                    "default": "quality_score",
                },
            },
            "required": ["models", "workload"],
        },
    },
    {
        "name": "simulate_blended_routing",
        "description": "Estimate blended cost and savings of weighted multi-tier model routing against a single baseline model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "workload": {"type": "object"},
                "routes": {"type": "object"},
                "baseline_model": {"type": "string"},
            },
            "required": ["models", "workload", "routes"],
        },
    },
    {
        "name": "sensitivity_matrix",
        "description": "Evaluate lowest-cost winning model across a grid of cache-hit ratios and output-to-input ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "input_tokens": {"type": "number", "minimum": 1, "default": 1000000},
                "cache_hit_ratios": {"type": "array", "items": {"type": "number"}},
                "output_ratios": {"type": "array", "items": {"type": "number"}},
                "batch_mode": {"type": "boolean", "default": False},
            },
            "required": ["models"],
        },
    },
]


def _num(value: Any, name: str, minimum: float = 0.0) -> float:
    if value is None:
        return minimum
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and >= {minimum}")
    return float(value)


def _normalize_models(models: Any) -> list[dict[str, Any]]:
    if not isinstance(models, list) or not models:
        raise ValueError("'models' must be a non-empty list of pricing entries")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(models):
        if not isinstance(entry, dict):
            raise ValueError(f"Model entry at index {idx} must be an object")
        name = str(entry.get("name") or "").strip()
        if not name:
            raise ValueError(f"Model entry at index {idx} requires non-empty 'name'")
        if name in seen:
            raise ValueError(f"Duplicate model name: {name!r}")
        seen.add(name)
        inp = _num(entry.get("input_per_1m", 0.0), f"{name}.input_per_1m", 0.0)
        out = _num(entry.get("output_per_1m", 0.0), f"{name}.output_per_1m", 0.0)
        cached = _num(entry.get("cached_input_per_1m", inp), f"{name}.cached_input_per_1m", 0.0)
        reasoning = _num(entry.get("reasoning_per_1m", out), f"{name}.reasoning_per_1m", 0.0)
        batch_disc = _num(entry.get("batch_discount_pct", 0.0), f"{name}.batch_discount_pct", 0.0)
        if batch_disc > 95.0:
            raise ValueError(f"{name}.batch_discount_pct must be <= 95")
        quality = float(entry["quality_score"]) if entry.get("quality_score") is not None else None
        latency = float(entry["latency_ms"]) if entry.get("latency_ms") is not None else None
        result.append(
            {
                "name": name,
                "input_per_1m": inp,
                "output_per_1m": out,
                "cached_input_per_1m": cached,
                "reasoning_per_1m": reasoning,
                "batch_discount_pct": batch_disc,
                "quality_score": quality,
                "latency_ms": latency,
            }
        )
    return result


def _parse_workload(workload: Any) -> dict[str, Any]:
    if not isinstance(workload, dict):
        raise ValueError("'workload' must be an object")
    inp = _num(workload.get("input_tokens", 0.0), "input_tokens", 0.0)
    out = _num(workload.get("output_tokens", 0.0), "output_tokens", 0.0)
    reasoning = _num(workload.get("reasoning_tokens", 0.0), "reasoning_tokens", 0.0)
    if "cache_hit_ratio" in workload and workload["cache_hit_ratio"] is not None:
        ratio = _num(workload["cache_hit_ratio"], "cache_hit_ratio", 0.0)
        if ratio > 1.0:
            raise ValueError("cache_hit_ratio must be in [0, 1]")
        cached = inp * ratio
    else:
        cached = min(inp, _num(workload.get("cached_input_tokens", 0.0), "cached_input_tokens", 0.0))
    batch_mode = bool(workload.get("batch_mode", False))
    requests = max(1.0, _num(workload.get("requests", 1.0), "requests", 1.0))
    return {
        "input_tokens": inp,
        "cached_input_tokens": cached,
        "uncached_input_tokens": max(0.0, inp - cached),
        "output_tokens": out,
        "reasoning_tokens": reasoning,
        "batch_mode": batch_mode,
        "requests": requests,
    }


def _price_model(model: dict[str, Any], wl: dict[str, Any]) -> dict[str, Any]:
    scale = wl["requests"] / 1_000_000.0
    uncached_cost = wl["uncached_input_tokens"] * scale * model["input_per_1m"]
    cached_cost = wl["cached_input_tokens"] * scale * model["cached_input_per_1m"]
    output_cost = wl["output_tokens"] * scale * model["output_per_1m"]
    reasoning_cost = wl["reasoning_tokens"] * scale * model["reasoning_per_1m"]
    subtotal = uncached_cost + cached_cost + output_cost + reasoning_cost
    discount_factor = (1.0 - model["batch_discount_pct"] / 100.0) if wl["batch_mode"] else 1.0
    total = subtotal * discount_factor
    return {
        "name": model["name"],
        "total_cost_usd": round(total, 6),
        "subtotal_before_batch_usd": round(subtotal, 6),
        "batch_savings_usd": round(subtotal - total, 6),
        "components": {
            "uncached_input_usd": round(uncached_cost, 6),
            "cached_input_usd": round(cached_cost, 6),
            "output_usd": round(output_cost, 6),
            "reasoning_usd": round(reasoning_cost, 6),
        },
        "quality_score": model["quality_score"],
        "latency_ms": model["latency_ms"],
    }


def _mark_pareto(ranked: list[dict[str, Any]], secondary: str) -> list[str]:
    frontier: list[str] = []
    if secondary == "none":
        for row in ranked:
            row["pareto_optimal"] = row is ranked[0]
        return [ranked[0]["name"]] if ranked else []

    higher_better = secondary == "quality_score"
    for row in ranked:
        val = row.get(secondary)
        if val is None:
            row["pareto_optimal"] = False
            continue
        dominated = False
        for other in ranked:
            oval = other.get(secondary)
            if other is row or oval is None:
                continue
            cost_le = other["total_cost_usd"] <= row["total_cost_usd"]
            sec_ge = (oval >= val) if higher_better else (oval <= val)
            strict = (other["total_cost_usd"] < row["total_cost_usd"]) or (
                (oval > val) if higher_better else (oval < val)
            )
            if cost_le and sec_ge and strict:
                dominated = True
                break
        row["pareto_optimal"] = not dominated
        if not dominated:
            frontier.append(row["name"])
    return frontier


def _compare_models(args: dict[str, Any]) -> dict[str, Any]:
    models = _normalize_models(args.get("models"))
    wl = _parse_workload(args.get("workload"))
    secondary = str(args.get("optimize_secondary") or "quality_score")
    if secondary not in {"quality_score", "latency_ms", "none"}:
        raise ValueError(f"Unsupported optimize_secondary: {secondary!r}")

    ranked = [_price_model(m, wl) for m in models]
    ranked.sort(key=lambda r: (r["total_cost_usd"], r["name"]))
    cheapest = ranked[0]["total_cost_usd"]
    for idx, row in enumerate(ranked, start=1):
        row["cost_rank"] = idx
        row["cost_multiplier_vs_cheapest"] = (
            round(row["total_cost_usd"] / cheapest, 3) if cheapest > 0 else 1.0
        )
    frontier = _mark_pareto(ranked, secondary)
    return {
        "cheapest_model": ranked[0]["name"],
        "most_expensive_model": ranked[-1]["name"],
        "spread_usd": round(ranked[-1]["total_cost_usd"] - cheapest, 6),
        "pareto_frontier": frontier,
        "optimize_secondary": secondary,
        "models": ranked,
    }


def _simulate_blended_routing(args: dict[str, Any]) -> dict[str, Any]:
    models = {m["name"]: m for m in _normalize_models(args.get("models"))}
    wl = _parse_workload(args.get("workload"))
    routes = args.get("routes")
    if not isinstance(routes, dict) or not routes:
        raise ValueError("'routes' must be a non-empty mapping of model_name -> share")

    shares: dict[str, float] = {}
    for name, raw_share in routes.items():
        if name not in models:
            raise ValueError(f"Route model {name!r} not found in pricing table")
        shares[name] = _num(raw_share, f"routes.{name}", 0.0)
    total_share = sum(shares.values())
    if total_share <= 0:
        raise ValueError("Route shares must sum to > 0")

    normalized = {k: v / total_share for k, v in shares.items()}
    blended_cost = 0.0
    breakdown = []
    for name, share in sorted(normalized.items(), key=lambda kv: -kv[1]):
        priced = _price_model(models[name], wl)
        alloc = priced["total_cost_usd"] * share
        blended_cost += alloc
        breakdown.append(
            {
                "model": name,
                "share_pct": round(share * 100.0, 2),
                "full_cost_usd": priced["total_cost_usd"],
                "allocated_cost_usd": round(alloc, 6),
            }
        )

    baseline_name = args.get("baseline_model")
    if baseline_name is None:
        baseline_name = max(models.keys(), key=lambda n: _price_model(models[n], wl)["total_cost_usd"])
    if baseline_name not in models:
        raise ValueError(f"baseline_model {baseline_name!r} not found in pricing table")
    baseline_cost = _price_model(models[baseline_name], wl)["total_cost_usd"]
    savings = baseline_cost - blended_cost
    savings_pct = (savings / baseline_cost * 100.0) if baseline_cost > 0 else 0.0

    return {
        "baseline_model": baseline_name,
        "baseline_cost_usd": round(baseline_cost, 6),
        "blended_cost_usd": round(blended_cost, 6),
        "savings_usd": round(savings, 6),
        "savings_pct": round(savings_pct, 2),
        "routes": breakdown,
    }


def _sensitivity_matrix(args: dict[str, Any]) -> dict[str, Any]:
    models = _normalize_models(args.get("models"))
    input_tokens = _num(args.get("input_tokens", 1_000_000), "input_tokens", 1.0)
    cache_ratios = args.get("cache_hit_ratios") or [0.0, 0.3, 0.6, 0.9]
    out_ratios = args.get("output_ratios") or [0.1, 0.25, 0.5, 1.0]
    batch_mode = bool(args.get("batch_mode", False))

    cells = []
    for cr in cache_ratios:
        cr_f = _num(cr, "cache_hit_ratio", 0.0)
        if cr_f > 1.0:
            raise ValueError("cache_hit_ratios entries must be in [0, 1]")
        for oratio in out_ratios:
            or_f = _num(oratio, "output_ratio", 0.0)
            wl = _parse_workload(
                {
                    "input_tokens": input_tokens,
                    "output_tokens": input_tokens * or_f,
                    "cache_hit_ratio": cr_f,
                    "batch_mode": batch_mode,
                }
            )
            priced = sorted((_price_model(m, wl) for m in models), key=lambda r: (r["total_cost_usd"], r["name"]))
            cells.append(
                {
                    "cache_hit_ratio": cr_f,
                    "output_to_input_ratio": or_f,
                    "winner": priced[0]["name"],
                    "winner_cost_usd": priced[0]["total_cost_usd"],
                }
            )
    return {"input_tokens": int(round(input_tokens)), "batch_mode": batch_mode, "cells": cells}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "compare_models":
            return {"ok": True, "result": _compare_models(args)}
        if tool_name == "simulate_blended_routing":
            return {"ok": True, "result": _simulate_blended_routing(args)}
        if tool_name == "sensitivity_matrix":
            return {"ok": True, "result": _sensitivity_matrix(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Model Cost Comparator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(args.tool, parsed)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
