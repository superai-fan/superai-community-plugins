"""Offline analytical speculative-decoding speedup calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-speculative-dec"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_speedup",
        "description": "Compute expected tokens per verification step, net speedup, and target calls saved.",
        "inputSchema": {
            "type": "object",
            "required": ["alpha", "gamma", "cost_ratio"],
            "properties": {
                "alpha": {"type": "number"},
                "gamma": {"type": "integer"},
                "cost_ratio": {"type": "number"},
                "verify_overhead": {"type": "number", "default": 0.0},
                "target_step_ms": {"type": "number"},
            },
        },
    },
    {
        "name": "sweep_gamma",
        "description": "Sweep draft lengths gamma to find the optimal lookahead depth for a draft model.",
        "inputSchema": {
            "type": "object",
            "required": ["alpha", "cost_ratio"],
            "properties": {
                "alpha": {"type": "number"},
                "cost_ratio": {"type": "number"},
                "max_gamma": {"type": "integer", "default": 10},
                "verify_overhead": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "find_breakeven_alpha",
        "description": "Solve the minimum draft acceptance rate alpha needed to achieve a target speedup.",
        "inputSchema": {
            "type": "object",
            "required": ["gamma", "cost_ratio"],
            "properties": {
                "gamma": {"type": "integer"},
                "cost_ratio": {"type": "number"},
                "verify_overhead": {"type": "number", "default": 0.0},
                "target_speedup": {"type": "number", "default": 1.0},
            },
        },
    },
    {
        "name": "compare_draft_models",
        "description": "Compare multiple draft-model candidates and pick the best speedup/cost option.",
        "inputSchema": {
            "type": "object",
            "required": ["candidates"],
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}},
                "max_gamma": {"type": "integer", "default": 8},
            },
        },
    },
]


def _expected_tokens(alpha: float, gamma: int) -> float:
    if abs(1.0 - alpha) < 1e-9:
        return float(gamma + 1)
    return (1.0 - (alpha ** (gamma + 1))) / (1.0 - alpha)


def _eval_point(
    alpha: float,
    gamma: int,
    cost_ratio: float,
    verify_overhead: float = 0.0,
    target_step_ms: float | None = None,
) -> dict[str, Any]:
    if not (0.0 <= alpha <= 1.0):
        raise ValueError("'alpha' must be within [0, 1].")
    if gamma < 0:
        raise ValueError("'gamma' must be >= 0.")
    if cost_ratio < 0.0 or verify_overhead < 0.0:
        raise ValueError("'cost_ratio' and 'verify_overhead' must be >= 0.")

    exp_toks = _expected_tokens(alpha, gamma)
    step_cost_units = gamma * cost_ratio + 1.0 + verify_overhead
    speedup = exp_toks / step_cost_units
    target_calls_saved_pct = (1.0 - (1.0 / exp_toks)) * 100.0 if exp_toks > 0 else 0.0
    accept_prob_full = alpha**gamma
    draft_efficiency = (exp_toks - 1.0) / gamma if gamma > 0 else 0.0

    result: dict[str, Any] = {
        "alpha": round(alpha, 4),
        "gamma": gamma,
        "cost_ratio": round(cost_ratio, 4),
        "verify_overhead": round(verify_overhead, 4),
        "expected_tokens_per_step": round(exp_toks, 4),
        "step_cost_units": round(step_cost_units, 4),
        "net_speedup": round(speedup, 4),
        "profitable": speedup > 1.0,
        "target_calls_saved_pct": round(target_calls_saved_pct, 2),
        "full_block_accept_prob": round(accept_prob_full, 4),
        "draft_token_efficiency": round(draft_efficiency, 4),
    }
    if target_step_ms is not None:
        if target_step_ms <= 0:
            raise ValueError("'target_step_ms' must be > 0.")
        spec_ms_per_tok = (target_step_ms * step_cost_units) / exp_toks
        result["baseline_ms_per_token"] = round(target_step_ms, 3)
        result["speculative_ms_per_token"] = round(spec_ms_per_tok, 3)
        result["baseline_tok_per_sec"] = round(1000.0 / target_step_ms, 2)
        result["speculative_tok_per_sec"] = round(1000.0 / spec_ms_per_tok, 2)
    return result


def _solve_breakeven(gamma: int, cost_ratio: float, verify_overhead: float, target_speedup: float) -> dict[str, Any]:
    if gamma < 1:
        raise ValueError("'gamma' must be >= 1.")
    if cost_ratio < 0.0 or verify_overhead < 0.0:
        raise ValueError("'cost_ratio' and 'verify_overhead' must be >= 0.")
    if target_speedup <= 0.0:
        raise ValueError("'target_speedup' must be > 0.")

    step_cost = gamma * cost_ratio + 1.0 + verify_overhead
    max_possible = (gamma + 1.0) / step_cost
    needed_tokens = target_speedup * step_cost
    if needed_tokens > gamma + 1.0 + 1e-12:
        return {
            "achievable": False,
            "gamma": gamma,
            "cost_ratio": round(cost_ratio, 4),
            "target_speedup": round(target_speedup, 4),
            "max_theoretical_speedup": round(max_possible, 4),
            "breakeven_alpha": None,
        }
    if needed_tokens <= 1.0:
        return {
            "achievable": True,
            "gamma": gamma,
            "cost_ratio": round(cost_ratio, 4),
            "target_speedup": round(target_speedup, 4),
            "max_theoretical_speedup": round(max_possible, 4),
            "breakeven_alpha": 0.0,
        }

    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if _expected_tokens(mid, gamma) < needed_tokens:
            lo = mid
        else:
            hi = mid
    return {
        "achievable": True,
        "gamma": gamma,
        "cost_ratio": round(cost_ratio, 4),
        "target_speedup": round(target_speedup, 4),
        "max_theoretical_speedup": round(max_possible, 4),
        "breakeven_alpha": round((lo + hi) / 2.0, 4),
    }


def _tool_calc_speedup(args: dict[str, Any]) -> dict[str, Any]:
    target_ms = float(args["target_step_ms"]) if args.get("target_step_ms") is not None else None
    return _eval_point(
        alpha=float(args["alpha"]),
        gamma=int(args["gamma"]),
        cost_ratio=float(args["cost_ratio"]),
        verify_overhead=float(args.get("verify_overhead", 0.0)),
        target_step_ms=target_ms,
    )


def _tool_sweep_gamma(args: dict[str, Any]) -> dict[str, Any]:
    alpha = float(args["alpha"])
    cost_ratio = float(args["cost_ratio"])
    verify_overhead = float(args.get("verify_overhead", 0.0))
    max_gamma = int(args.get("max_gamma", 10))
    if max_gamma < 1 or max_gamma > 64:
        raise ValueError("'max_gamma' must be within [1, 64].")

    curve = [_eval_point(alpha, g, cost_ratio, verify_overhead) for g in range(1, max_gamma + 1)]
    best = max(curve, key=lambda item: (item["net_speedup"], -item["gamma"]))
    return {
        "alpha": round(alpha, 4),
        "cost_ratio": round(cost_ratio, 4),
        "optimal_gamma": best["gamma"],
        "best_speedup": best["net_speedup"],
        "recommend_enable": best["net_speedup"] > 1.0,
        "curve": curve,
    }


def _tool_find_breakeven_alpha(args: dict[str, Any]) -> dict[str, Any]:
    return _solve_breakeven(
        gamma=int(args["gamma"]),
        cost_ratio=float(args["cost_ratio"]),
        verify_overhead=float(args.get("verify_overhead", 0.0)),
        target_speedup=float(args.get("target_speedup", 1.0)),
    )


def _tool_compare_draft_models(args: dict[str, Any]) -> dict[str, Any]:
    candidates = args.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("'candidates' must be a non-empty array.")
    max_gamma = int(args.get("max_gamma", 8))
    if max_gamma < 1 or max_gamma > 64:
        raise ValueError("'max_gamma' must be within [1, 64].")

    ranked: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        if not isinstance(cand, dict) or not str(cand.get("name", "")).strip():
            raise ValueError(f"Candidate at index {idx} must include a non-empty 'name'.")
        alpha = float(cand["alpha"])
        cost_ratio = float(cand["cost_ratio"])
        overhead = float(cand.get("verify_overhead", 0.0))
        if "gamma" in cand and cand["gamma"] is not None:
            best = _eval_point(alpha, int(cand["gamma"]), cost_ratio, overhead)
        else:
            curve = [_eval_point(alpha, g, cost_ratio, overhead) for g in range(1, max_gamma + 1)]
            best = max(curve, key=lambda item: (item["net_speedup"], -item["gamma"]))
        ranked.append(
            {
                "name": str(cand["name"]).strip(),
                "optimal_gamma": best["gamma"],
                "net_speedup": best["net_speedup"],
                "profitable": best["profitable"],
                "expected_tokens_per_step": best["expected_tokens_per_step"],
                "target_calls_saved_pct": best["target_calls_saved_pct"],
            }
        )

    ranked.sort(key=lambda r: (-r["net_speedup"], r["name"]))
    return {
        "candidate_count": len(ranked),
        "best_candidate": ranked[0]["name"],
        "best_speedup": ranked[0]["net_speedup"],
        "ranking": ranked,
    }


_DISPATCH = {
    "calc_speedup": _tool_calc_speedup,
    "sweep_gamma": _tool_sweep_gamma,
    "find_breakeven_alpha": _tool_find_breakeven_alpha,
    "compare_draft_models": _tool_compare_draft_models,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Speculative Decoding Calculator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
