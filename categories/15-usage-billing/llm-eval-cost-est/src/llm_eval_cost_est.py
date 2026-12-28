"""Offline Benchmark & Judge Run Cost Planner (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-eval-cost-est"

JUDGE_MODES = ("none", "pointwise", "pairwise_vs_baseline", "round_robin_pairwise")


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _require_pct(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num > 100.0:
        raise ValueError(f"{field} must be between 0 and 100")
    return num


def _parse_models(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("models must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"models[{idx}] must be an object")
        mid = str(item.get("model_id", "")).strip()
        if not mid:
            raise ValueError(f"models[{idx}].model_id is required")
        if mid in seen:
            raise ValueError(f"Duplicate model_id: {mid}")
        seen.add(mid)
        in_p = _require_non_negative(item.get("input_per_1m", 0.0), f"models[{idx}].input_per_1m")
        out_p = _require_non_negative(item.get("output_per_1m", 0.0), f"models[{idx}].output_per_1m")
        parsed.append({"model_id": mid, "input_per_1m": in_p, "output_per_1m": out_p})
    return parsed


def _judge_call_count(prompt_count: int, model_count: int, samples: int, mode: str) -> int:
    if mode == "none":
        return 0
    if mode == "pointwise":
        return prompt_count * model_count * samples
    if mode == "pairwise_vs_baseline":
        return prompt_count * max(0, model_count - 1) * samples
    # round_robin_pairwise: K*(K-1)/2 pairs
    pairs = (model_count * (model_count - 1)) // 2
    return prompt_count * pairs * samples


def estimate_eval_sweep_cost(
    prompt_count: int,
    models: list[dict[str, Any]],
    samples_per_prompt: int = 1,
    avg_prompt_tokens: float = 800.0,
    avg_output_tokens: float = 400.0,
    shared_prefix_tokens: float = 0.0,
    cache_discount_pct: float = 0.0,
    batch_discount_pct: float = 0.0,
    judge_mode: str = "pointwise",
    judge_input_per_1m: float = 2.5,
    judge_output_per_1m: float = 10.0,
    judge_rubric_tokens: float = 350.0,
    judge_output_tokens: float = 180.0,
    judge_repeats: int = 1,
) -> dict[str, Any]:
    """Estimate total token and USD cost for a multi-model benchmark + judge sweep."""
    if judge_mode not in JUDGE_MODES:
        raise ValueError(f"judge_mode must be one of {JUDGE_MODES}")
    n_prompts = _require_positive_int(prompt_count, "prompt_count")
    m_list = _parse_models(models)
    samples = _require_positive_int(samples_per_prompt, "samples_per_prompt")
    in_tok = _require_non_negative(avg_prompt_tokens, "avg_prompt_tokens")
    out_tok = _require_non_negative(avg_output_tokens, "avg_output_tokens")
    prefix_tok = _require_non_negative(shared_prefix_tokens, "shared_prefix_tokens")
    cache_disc = _require_pct(cache_discount_pct, "cache_discount_pct") / 100.0
    batch_disc = _require_pct(batch_discount_pct, "batch_discount_pct") / 100.0
    j_in_p = _require_non_negative(judge_input_per_1m, "judge_input_per_1m")
    j_out_p = _require_non_negative(judge_output_per_1m, "judge_output_per_1m")
    j_rubric = _require_non_negative(judge_rubric_tokens, "judge_rubric_tokens")
    j_out = _require_non_negative(judge_output_tokens, "judge_output_tokens")
    j_rep = _require_positive_int(judge_repeats, "judge_repeats")

    total_calls_per_model = n_prompts * samples
    batch_mult = 1.0 - batch_disc
    prefix_eff = min(prefix_tok, in_tok)
    dyn_in = max(0.0, in_tok - prefix_eff)

    # First call pays full prefix; remaining calls enjoy cache discount
    if total_calls_per_model > 0:
        eff_in_tokens_per_model = dyn_in * total_calls_per_model + prefix_eff + prefix_eff * (total_calls_per_model - 1) * (1.0 - cache_disc)
    else:
        eff_in_tokens_per_model = 0.0
    raw_in_tokens_per_model = in_tok * total_calls_per_model
    out_tokens_per_model = out_tok * total_calls_per_model

    model_rows: list[dict[str, Any]] = []
    gen_cost_total = 0.0
    for model in m_list:
        in_cost = (eff_in_tokens_per_model / 1_000_000.0) * model["input_per_1m"] * batch_mult
        out_cost = (out_tokens_per_model / 1_000_000.0) * model["output_per_1m"] * batch_mult
        m_cost = in_cost + out_cost
        gen_cost_total += m_cost
        model_rows.append(
            {
                "model_id": model["model_id"],
                "calls": total_calls_per_model,
                "raw_input_tokens": round(raw_in_tokens_per_model),
                "effective_input_tokens": round(eff_in_tokens_per_model),
                "output_tokens": round(out_tokens_per_model),
                "generation_cost_usd": round(m_cost, 4),
            }
        )

    base_judge_calls = _judge_call_count(n_prompts, len(m_list), samples, judge_mode)
    total_judge_calls = base_judge_calls * j_rep
    answers_per_judge = 2.0 if "pairwise" in judge_mode else 1.0
    j_in_tokens_per_call = j_rubric + in_tok + answers_per_judge * out_tok
    j_total_in = total_judge_calls * j_in_tokens_per_call
    j_total_out = total_judge_calls * j_out
    judge_cost = (
        (j_total_in / 1_000_000.0) * j_in_p + (j_total_out / 1_000_000.0) * j_out_p
    ) * batch_mult

    grand_total = gen_cost_total + judge_cost
    return {
        "plugin_id": PLUGIN_ID,
        "sweep": {
            "prompt_count": n_prompts,
            "model_count": len(m_list),
            "samples_per_prompt": samples,
            "total_generation_calls": total_calls_per_model * len(m_list),
            "judge_mode": judge_mode,
            "total_judge_calls": total_judge_calls,
            "batch_discount_pct": round(batch_disc * 100.0, 2),
            "cache_discount_pct": round(cache_disc * 100.0, 2),
        },
        "generation_cost_usd": round(gen_cost_total, 4),
        "judge_cost_usd": round(judge_cost, 4),
        "total_cost_usd": round(grand_total, 4),
        "cost_per_prompt_usd": round(grand_total / n_prompts, 6),
        "models": model_rows,
    }


def plan_budget_constrained_eval(
    budget_usd: float,
    models: list[dict[str, Any]],
    samples_per_prompt: int = 1,
    avg_prompt_tokens: float = 800.0,
    avg_output_tokens: float = 400.0,
    judge_mode: str = "pointwise",
    judge_input_per_1m: float = 2.5,
    judge_output_per_1m: float = 10.0,
    batch_discount_pct: float = 0.0,
) -> dict[str, Any]:
    """Solve maximum feasible prompt count within a hard USD budget."""
    budget = _require_non_negative(budget_usd, "budget_usd")
    unit = estimate_eval_sweep_cost(
        prompt_count=1,
        models=models,
        samples_per_prompt=samples_per_prompt,
        avg_prompt_tokens=avg_prompt_tokens,
        avg_output_tokens=avg_output_tokens,
        judge_mode=judge_mode,
        judge_input_per_1m=judge_input_per_1m,
        judge_output_per_1m=judge_output_per_1m,
        batch_discount_pct=batch_discount_pct,
    )
    cost_per_prompt = unit["total_cost_usd"]
    if cost_per_prompt <= 0.0:
        max_prompts = 0
        est_spend = 0.0
    else:
        max_prompts = int(math.floor(budget / cost_per_prompt))
        est_spend = max_prompts * cost_per_prompt
    return {
        "plugin_id": PLUGIN_ID,
        "budget_usd": round(budget, 2),
        "cost_per_prompt_usd": round(cost_per_prompt, 6),
        "max_feasible_prompts": max_prompts,
        "estimated_spend_usd": round(est_spend, 4),
        "remaining_budget_usd": round(max(0.0, budget - est_spend), 4),
    }


def compare_judge_strategies(
    prompt_count: int,
    models: list[dict[str, Any]],
    samples_per_prompt: int = 1,
    avg_prompt_tokens: float = 800.0,
    avg_output_tokens: float = 400.0,
    judge_input_per_1m: float = 2.5,
    judge_output_per_1m: float = 10.0,
) -> dict[str, Any]:
    """Compare pointwise, pairwise-vs-baseline, and round-robin judge grading costs."""
    rows: list[dict[str, Any]] = []
    for mode in JUDGE_MODES:
        res = estimate_eval_sweep_cost(
            prompt_count=prompt_count,
            models=models,
            samples_per_prompt=samples_per_prompt,
            avg_prompt_tokens=avg_prompt_tokens,
            avg_output_tokens=avg_output_tokens,
            judge_mode=mode,
            judge_input_per_1m=judge_input_per_1m,
            judge_output_per_1m=judge_output_per_1m,
        )
        rows.append(
            {
                "judge_mode": mode,
                "total_judge_calls": res["sweep"]["total_judge_calls"],
                "judge_cost_usd": res["judge_cost_usd"],
                "total_cost_usd": res["total_cost_usd"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "model_count": len(models),
        "strategies": rows,
    }


def annualize_ci_eval_budget(
    single_run_cost_usd: float,
    runs_per_week: float = 20.0,
    nightly_full_multiplier: float = 0.0,
    nightly_runs_per_week: float = 0.0,
) -> dict[str, Any]:
    """Project monthly and annual CI evaluation spend from run frequencies."""
    run_cost = _require_non_negative(single_run_cost_usd, "single_run_cost_usd")
    rpw = _require_non_negative(runs_per_week, "runs_per_week")
    n_mult = _require_non_negative(nightly_full_multiplier, "nightly_full_multiplier")
    n_rpw = _require_non_negative(nightly_runs_per_week, "nightly_runs_per_week")

    weekly_pr = run_cost * rpw
    weekly_nightly = run_cost * n_mult * n_rpw
    weekly_total = weekly_pr + weekly_nightly
    annual_total = weekly_total * 52.0
    return {
        "plugin_id": PLUGIN_ID,
        "weekly_pr_cost_usd": round(weekly_pr, 2),
        "weekly_nightly_cost_usd": round(weekly_nightly, 2),
        "weekly_total_usd": round(weekly_total, 2),
        "monthly_projected_usd": round(annual_total / 12.0, 2),
        "annual_projected_usd": round(annual_total, 2),
    }


_MODELS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["model_id", "input_per_1m", "output_per_1m"],
        "properties": {
            "model_id": {"type": "string"},
            "input_per_1m": {"type": "number", "minimum": 0},
            "output_per_1m": {"type": "number", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_eval_sweep_cost",
        "description": "Estimate total token and USD budget for N-prompt x K-model x M-sample + judge sweeps.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt_count", "models"],
            "properties": {
                "prompt_count": {"type": "integer", "minimum": 1},
                "models": _MODELS_SCHEMA,
                "samples_per_prompt": {"type": "integer", "default": 1},
                "avg_prompt_tokens": {"type": "number", "default": 800.0},
                "avg_output_tokens": {"type": "number", "default": 400.0},
                "shared_prefix_tokens": {"type": "number", "default": 0.0},
                "cache_discount_pct": {"type": "number", "default": 0.0},
                "batch_discount_pct": {"type": "number", "default": 0.0},
                "judge_mode": {"type": "string", "enum": list(JUDGE_MODES), "default": "pointwise"},
            },
        },
    },
    {
        "name": "plan_budget_constrained_eval",
        "description": "Solve maximum feasible prompt count within a hard USD budget.",
        "inputSchema": {
            "type": "object",
            "required": ["budget_usd", "models"],
            "properties": {
                "budget_usd": {"type": "number", "minimum": 0},
                "models": _MODELS_SCHEMA,
                "samples_per_prompt": {"type": "integer", "default": 1},
                "judge_mode": {"type": "string", "enum": list(JUDGE_MODES), "default": "pointwise"},
            },
        },
    },
    {
        "name": "compare_judge_strategies",
        "description": "Compare pointwise, pairwise-vs-baseline, and round-robin judge grading costs.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt_count", "models"],
            "properties": {
                "prompt_count": {"type": "integer", "minimum": 1},
                "models": _MODELS_SCHEMA,
                "samples_per_prompt": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "annualize_ci_eval_budget",
        "description": "Project weekly, monthly, and annual CI evaluation spend.",
        "inputSchema": {
            "type": "object",
            "required": ["single_run_cost_usd"],
            "properties": {
                "single_run_cost_usd": {"type": "number", "minimum": 0},
                "runs_per_week": {"type": "number", "default": 20.0},
                "nightly_full_multiplier": {"type": "number", "default": 0.0},
                "nightly_runs_per_week": {"type": "number", "default": 0.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the eval cost estimator functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "estimate_eval_sweep_cost":
        return estimate_eval_sweep_cost(**args)
    if name == "plan_budget_constrained_eval":
        return plan_budget_constrained_eval(**args)
    if name == "compare_judge_strategies":
        return compare_judge_strategies(**args)
    if name == "annualize_ci_eval_budget":
        return annualize_ci_eval_budget(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Offline Benchmark & Judge Run Cost Planner")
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
