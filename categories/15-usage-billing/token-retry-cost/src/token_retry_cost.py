"""API Error-Retry Cost Amplification Model (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-retry-cost"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_pct(value: Any, field: str, high: float = 100.0) -> float:
    num = _require_non_negative(value, field)
    if num > high:
        raise ValueError(f"{field} must be between 0 and {high}")
    return num


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def model_retry_amplification(
    monthly_tasks: float,
    base_cost_per_call_usd: float,
    failure_rate_pct: float = 10.0,
    max_retries: int = 3,
    billed_failure_fraction_pct: float = 70.0,
    retry_prompt_growth_pct: float = 0.0,
) -> dict[str, Any]:
    """Compute expected attempts, billed waste, and effective cost per completed task."""
    tasks = _require_non_negative(monthly_tasks, "monthly_tasks")
    base_cost = _require_non_negative(base_cost_per_call_usd, "base_cost_per_call_usd")
    p = _require_pct(failure_rate_pct, "failure_rate_pct", 99.9) / 100.0
    retries = _require_non_negative_int(max_retries, "max_retries")
    billed_frac = _require_pct(billed_failure_fraction_pct, "billed_failure_fraction_pct", 100.0) / 100.0
    growth = _require_pct(retry_prompt_growth_pct, "retry_prompt_growth_pct", 200.0) / 100.0

    # Total allowed attempts = 1 + max_retries
    total_attempts_cap = 1 + retries
    expected_attempts = 0.0
    expected_billed_cost_per_task = 0.0
    expected_waste_per_task = 0.0
    completion_prob = 0.0

    for k in range(total_attempts_cap):
        prob_reach_k = p ** k
        expected_attempts += prob_reach_k
        attempt_cost = base_cost * ((1.0 + growth) ** k)
        prob_succeed_k = prob_reach_k * (1.0 - p)
        prob_fail_k = prob_reach_k * p
        completion_prob += prob_succeed_k
        expected_billed_cost_per_task += prob_succeed_k * attempt_cost + prob_fail_k * attempt_cost * billed_frac
        expected_waste_per_task += prob_fail_k * attempt_cost * billed_frac

    ideal_cost = tasks * base_cost
    actual_cost = tasks * expected_billed_cost_per_task
    waste_cost = tasks * expected_waste_per_task
    completed_tasks = tasks * completion_prob
    effective_per_completed = (actual_cost / completed_tasks) if completed_tasks > 0.0 else 0.0
    amplification = (effective_per_completed / base_cost) if base_cost > 0.0 else 1.0

    return {
        "plugin_id": PLUGIN_ID,
        "max_retries": retries,
        "expected_attempts_per_task": round(expected_attempts, 4),
        "completion_rate_pct": round(completion_prob * 100.0, 2),
        "amplification_multiplier": round(amplification, 4),
        "base_cost_per_call_usd": round(base_cost, 6),
        "effective_cost_per_completed_task_usd": round(effective_per_completed, 6),
        "monthly_projection": {
            "submitted_tasks": round(tasks),
            "completed_tasks": round(completed_tasks),
            "ideal_cost_usd": round(ideal_cost, 2),
            "total_billed_cost_usd": round(actual_cost, 2),
            "wasted_retry_cost_usd": round(waste_cost, 2),
            "waste_share_pct": round((waste_cost / actual_cost) * 100.0, 2) if actual_cost > 0.0 else 0.0,
        },
    }


def simulate_agent_loop_cost(
    steps_per_task: int,
    base_cost_per_step_usd: float,
    self_correct_rate_pct: float = 20.0,
    max_loops_per_step: int = 2,
    loop_context_growth_pct: float = 25.0,
    monthly_tasks: float = 10_000.0,
) -> dict[str, Any]:
    """Model multi-step agent workflow cost under per-step self-correction loops."""
    steps = _require_positive_int(steps_per_task, "steps_per_task")
    step_cost = _require_non_negative(base_cost_per_step_usd, "base_cost_per_step_usd")
    loop_res = model_retry_amplification(
        monthly_tasks=monthly_tasks * steps,
        base_cost_per_call_usd=step_cost,
        failure_rate_pct=self_correct_rate_pct,
        max_retries=max_loops_per_step,
        billed_failure_fraction_pct=100.0,
        retry_prompt_growth_pct=loop_context_growth_pct,
    )
    step_success = loop_res["completion_rate_pct"] / 100.0
    e2e_success = (step_success ** steps) * 100.0
    ideal_task_cost = steps * step_cost
    actual_task_cost = loop_res["monthly_projection"]["total_billed_cost_usd"] / max(1.0, monthly_tasks)
    return {
        "plugin_id": PLUGIN_ID,
        "steps_per_task": steps,
        "avg_calls_per_step": loop_res["expected_attempts_per_task"],
        "step_success_rate_pct": loop_res["completion_rate_pct"],
        "end_to_end_success_rate_pct": round(e2e_success, 2),
        "ideal_cost_per_task_usd": round(ideal_task_cost, 6),
        "actual_cost_per_task_usd": round(actual_task_cost, 6),
        "cost_amplification_multiplier": round(actual_task_cost / ideal_task_cost, 3) if ideal_task_cost > 0.0 else 1.0,
        "monthly_total_cost_usd": loop_res["monthly_projection"]["total_billed_cost_usd"],
        "monthly_loop_waste_usd": loop_res["monthly_projection"]["wasted_retry_cost_usd"],
    }


def compare_retry_caps(
    monthly_tasks: float,
    base_cost_per_call_usd: float,
    failure_rate_pct: float = 15.0,
    billed_failure_fraction_pct: float = 70.0,
    candidate_caps: list[int] | None = None,
) -> dict[str, Any]:
    """Compare task completion rate and wasted spend across candidate retry caps."""
    if candidate_caps is None:
        caps = [0, 1, 2, 3, 4, 5]
    else:
        if not isinstance(candidate_caps, list) or not candidate_caps:
            raise ValueError("candidate_caps must be a non-empty list")
        caps = [_require_non_negative_int(c, "candidate_caps[]") for c in candidate_caps]

    rows: list[dict[str, Any]] = []
    for cap in caps:
        res = model_retry_amplification(
            monthly_tasks=monthly_tasks,
            base_cost_per_call_usd=base_cost_per_call_usd,
            failure_rate_pct=failure_rate_pct,
            max_retries=cap,
            billed_failure_fraction_pct=billed_failure_fraction_pct,
        )
        rows.append(
            {
                "max_retries": cap,
                "completion_rate_pct": res["completion_rate_pct"],
                "amplification_multiplier": res["amplification_multiplier"],
                "total_billed_cost_usd": res["monthly_projection"]["total_billed_cost_usd"],
                "wasted_retry_cost_usd": res["monthly_projection"]["wasted_retry_cost_usd"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "caps_tested": len(rows),
        "results": rows,
    }


def analyze_error_code_waste(error_logs: list[dict[str, Any]]) -> dict[str, Any]:
    """Group API error retry records by error code to pinpoint biggest waste sources."""
    if not isinstance(error_logs, list) or not error_logs:
        raise ValueError("error_logs must be a non-empty list")
    grouped: dict[str, dict[str, Any]] = {}
    total_waste = 0.0
    total_retries = 0
    for idx, entry in enumerate(error_logs):
        if not isinstance(entry, dict):
            raise ValueError(f"error_logs[{idx}] must be an object")
        code = str(entry.get("error_code", "unknown")).strip() or "unknown"
        count = _require_non_negative_int(entry.get("retry_count", 0), f"error_logs[{idx}].retry_count")
        cost = _require_non_negative(entry.get("billed_cost_usd", 0.0), f"error_logs[{idx}].billed_cost_usd")
        total_waste += cost
        total_retries += count
        bucket = grouped.setdefault(
            code, {"error_code": code, "retry_count": 0, "billed_cost_usd": 0.0}
        )
        bucket["retry_count"] += count
        bucket["billed_cost_usd"] += cost

    rows = [
        {
            "error_code": b["error_code"],
            "retry_count": b["retry_count"],
            "billed_cost_usd": round(b["billed_cost_usd"], 2),
            "share_of_waste_pct": round((b["billed_cost_usd"] / total_waste) * 100.0, 2) if total_waste > 0.0 else 0.0,
        }
        for b in grouped.values()
    ]
    rows.sort(key=lambda r: (-r["billed_cost_usd"], -r["retry_count"], r["error_code"]))
    return {
        "plugin_id": PLUGIN_ID,
        "total_retries": total_retries,
        "total_wasted_usd": round(total_waste, 2),
        "by_error_code": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_retry_amplification",
        "description": "Compute expected attempts, wasted retry spend, and effective cost per completed task.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_tasks", "base_cost_per_call_usd"],
            "properties": {
                "monthly_tasks": {"type": "number", "minimum": 0},
                "base_cost_per_call_usd": {"type": "number", "minimum": 0},
                "failure_rate_pct": {"type": "number", "default": 10.0},
                "max_retries": {"type": "integer", "default": 3},
                "billed_failure_fraction_pct": {"type": "number", "default": 70.0},
                "retry_prompt_growth_pct": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "simulate_agent_loop_cost",
        "description": "Model multi-step agent cost amplification from per-step self-correction loops.",
        "inputSchema": {
            "type": "object",
            "required": ["steps_per_task", "base_cost_per_step_usd"],
            "properties": {
                "steps_per_task": {"type": "integer", "minimum": 1},
                "base_cost_per_step_usd": {"type": "number", "minimum": 0},
                "self_correct_rate_pct": {"type": "number", "default": 20.0},
                "max_loops_per_step": {"type": "integer", "default": 2},
                "loop_context_growth_pct": {"type": "number", "default": 25.0},
                "monthly_tasks": {"type": "number", "default": 10000.0},
            },
        },
    },
    {
        "name": "compare_retry_caps",
        "description": "Compare completion rate and wasted spend across candidate max_retries caps.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_tasks", "base_cost_per_call_usd"],
            "properties": {
                "monthly_tasks": {"type": "number", "minimum": 0},
                "base_cost_per_call_usd": {"type": "number", "minimum": 0},
                "failure_rate_pct": {"type": "number", "default": 15.0},
                "candidate_caps": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "analyze_error_code_waste",
        "description": "Aggregate wasted retry cost grouped by API error code.",
        "inputSchema": {
            "type": "object",
            "required": ["error_logs"],
            "properties": {"error_logs": {"type": "array", "minItems": 1}},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the retry cost amplification modeler."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "model_retry_amplification":
        return model_retry_amplification(**args)
    if name == "simulate_agent_loop_cost":
        return simulate_agent_loop_cost(**args)
    if name == "compare_retry_caps":
        return compare_retry_caps(**args)
    if name == "analyze_error_code_waste":
        return analyze_error_code_waste(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="API Error-Retry Cost Amplification Model")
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
