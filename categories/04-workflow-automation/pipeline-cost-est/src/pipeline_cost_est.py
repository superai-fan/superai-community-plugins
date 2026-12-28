"""Pure-stdlib automation workflow compute, retry, and storage cost forecaster."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-pipeline-cost-est"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_run_cost",
        "description": "Compute expected, p95, and worst-case cost per workflow run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "storage_rate_per_gb": {"type": "number", "minimum": 0},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "forecast_monthly_cost",
        "description": "Forecast monthly and annual workflow costs given run volume and discounts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "runs_per_day": {"type": "number", "minimum": 0.1},
                "days_per_month": {"type": "number", "minimum": 1},
                "discount_pct": {"type": "number", "minimum": 0, "maximum": 90},
                "storage_rate_per_gb": {"type": "number", "minimum": 0},
            },
            "required": ["steps", "runs_per_day"],
        },
    },
    {
        "name": "rank_cost_hotspots",
        "description": "Rank workflow steps by cost share and identify Pareto 80% drivers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "storage_rate_per_gb": {"type": "number", "minimum": 0},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "compare_scenarios",
        "description": "Compare baseline workflow spend against optimization scenarios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_steps": {"type": "array", "items": {"type": "object"}},
                "scenarios": {"type": "array", "items": {"type": "object"}},
                "runs_per_day": {"type": "number", "minimum": 0.1},
            },
            "required": ["baseline_steps", "scenarios"],
        },
    },
    {
        "name": "check_budget_gate",
        "description": "Check forecasted monthly spend against a budget ceiling and warning ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "runs_per_day": {"type": "number", "minimum": 0.1},
                "monthly_budget": {"type": "number", "minimum": 0.01},
                "warn_pct": {"type": "number", "minimum": 1, "maximum": 100},
            },
            "required": ["steps", "runs_per_day", "monthly_budget"],
        },
    },
]


def _round(val: float, digits: int = 6) -> float:
    return round(float(val), digits)


def _calc_step_cost(step: dict[str, Any], idx: int, storage_rate_per_gb: float) -> dict[str, Any]:
    if not isinstance(step, dict):
        raise ValueError(f"step[{idx}] must be an object")
    sid = str(step.get("id") or f"step_{idx + 1}")
    dur_sec = float(step.get("duration_sec", 0.0))
    rate_per_min = float(step.get("rate_per_min", 0.008))
    parallelism = max(1, int(step.get("parallelism", 1)))
    fail_p = float(step.get("failure_prob", 0.0))
    max_retries = max(0, int(step.get("max_retries", 0)))
    artifact_gb = max(0.0, float(step.get("artifact_gb", 0.0)))
    api_cost = max(0.0, float(step.get("api_cost", 0.0)))

    if dur_sec < 0 or rate_per_min < 0 or not (0.0 <= fail_p <= 1.0):
        raise ValueError(f"step '{sid}': invalid duration, rate, or failure_prob")

    base_compute = (dur_sec / 60.0) * rate_per_min * parallelism
    base_storage = artifact_gb * storage_rate_per_gb
    expected_attempts = sum(fail_p ** k for k in range(max_retries + 1)) if max_retries > 0 else 1.0
    max_attempts = max_retries + 1
    retry_multiplier = expected_attempts - 1.0

    # Variance of geometric-truncated attempts for simple p95 upper estimate.
    probs = []
    rem = 1.0
    for k in range(max_retries + 1):
        if k < max_retries:
            p_k = rem * (1.0 - fail_p)
            rem -= p_k
        else:
            p_k = rem
        probs.append((k + 1, p_k))
    var = sum(p * ((att - expected_attempts) ** 2) for att, p in probs)
    std = math.sqrt(var)

    exp_compute = base_compute * expected_attempts
    exp_api = api_cost * expected_attempts
    exp_storage = base_storage * expected_attempts
    exp_total = exp_compute + exp_api + exp_storage
    worst_total = (base_compute + api_cost + base_storage) * max_attempts
    unit_var = (base_compute + api_cost + base_storage) ** 2 * var

    return {
        "id": sid,
        "parallelism": parallelism,
        "expected_attempts": _round(expected_attempts, 4),
        "compute_cost": _round(exp_compute),
        "storage_cost": _round(exp_storage),
        "api_cost": _round(exp_api),
        "retry_overhead_cost": _round((base_compute + api_cost + base_storage) * retry_multiplier),
        "expected_cost": _round(exp_total),
        "worst_case_cost": _round(worst_total),
        "cost_variance": unit_var,
        "attempts_std": _round(std, 4),
    }


def estimate_run_cost(
    steps: list[dict[str, Any]],
    storage_rate_per_gb: float = 0.023,
) -> dict[str, Any]:
    """Estimate expected, p95, and worst-case cost per workflow run."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    if storage_rate_per_gb < 0:
        raise ValueError("storage_rate_per_gb must be >= 0")

    breakdown = [_calc_step_cost(s, i, storage_rate_per_gb) for i, s in enumerate(steps)]
    expected_total = sum(b["expected_cost"] for b in breakdown)
    worst_total = sum(b["worst_case_cost"] for b in breakdown)
    total_var = sum(b["cost_variance"] for b in breakdown)
    p95_total = min(worst_total, expected_total + 1.645 * math.sqrt(total_var))

    clean_steps = [{k: v for k, v in b.items() if k != "cost_variance"} for b in breakdown]
    return {
        "step_count": len(steps),
        "compute_cost": _round(sum(b["compute_cost"] for b in breakdown)),
        "storage_cost": _round(sum(b["storage_cost"] for b in breakdown)),
        "api_cost": _round(sum(b["api_cost"] for b in breakdown)),
        "retry_overhead_cost": _round(sum(b["retry_overhead_cost"] for b in breakdown)),
        "expected_cost": _round(expected_total),
        "p95_cost": _round(p95_total),
        "worst_case_cost": _round(worst_total),
        "steps": clean_steps,
    }


def forecast_monthly_cost(
    steps: list[dict[str, Any]],
    runs_per_day: float,
    days_per_month: float = 30.0,
    discount_pct: float = 0.0,
    storage_rate_per_gb: float = 0.023,
) -> dict[str, Any]:
    """Extrapolate monthly and annual costs from per-run estimates."""
    if runs_per_day <= 0 or days_per_month <= 0 or not (0.0 <= discount_pct <= 90.0):
        raise ValueError("invalid runs_per_day, days_per_month, or discount_pct")
    run_est = estimate_run_cost(steps, storage_rate_per_gb=storage_rate_per_gb)
    monthly_runs = runs_per_day * days_per_month
    mult = 1.0 - (discount_pct / 100.0)
    monthly_gross = run_est["expected_cost"] * monthly_runs
    monthly_net = monthly_gross * mult
    return {
        "runs_per_day": runs_per_day,
        "monthly_runs": round(monthly_runs, 2),
        "discount_pct": discount_pct,
        "per_run_expected": run_est["expected_cost"],
        "monthly_gross_cost": _round(monthly_gross, 4),
        "monthly_expected_cost": _round(monthly_net, 4),
        "monthly_p95_cost": _round(run_est["p95_cost"] * monthly_runs * mult, 4),
        "annual_expected_cost": _round(monthly_net * 12.0, 2),
        "category_breakdown_monthly": {
            "compute": _round(run_est["compute_cost"] * monthly_runs * mult, 4),
            "storage": _round(run_est["storage_cost"] * monthly_runs * mult, 4),
            "api": _round(run_est["api_cost"] * monthly_runs * mult, 4),
            "retry_overhead": _round(run_est["retry_overhead_cost"] * monthly_runs * mult, 4),
        },
    }


def rank_cost_hotspots(
    steps: list[dict[str, Any]],
    storage_rate_per_gb: float = 0.023,
) -> dict[str, Any]:
    """Rank steps by expected cost share and flag Pareto 80% drivers."""
    est = estimate_run_cost(steps, storage_rate_per_gb=storage_rate_per_gb)
    total = est["expected_cost"]
    ordered = sorted(est["steps"], key=lambda s: -s["expected_cost"])
    cum = 0.0
    hotspots: list[dict[str, Any]] = []
    pareto_ids: list[str] = []

    for s in ordered:
        share = (s["expected_cost"] / total * 100.0) if total > 0 else 0.0
        in_pareto = cum < 80.0 and share > 0
        cum += share
        if in_pareto:
            pareto_ids.append(s["id"])
        hint = "reduce duration or switch to smaller runner"
        if s["retry_overhead_cost"] > s["expected_cost"] * 0.2:
            hint = "reduce failure_prob or cap retries"
        elif s["storage_cost"] > s["expected_cost"] * 0.4:
            hint = "compress artifacts or shorten retention"
        elif s["api_cost"] > s["expected_cost"] * 0.4:
            hint = "batch or cache external API calls"
        hotspots.append({
            "id": s["id"],
            "expected_cost": s["expected_cost"],
            "cost_share_pct": round(share, 2),
            "cumulative_pct": round(min(100.0, cum), 2),
            "in_pareto_80": in_pareto,
            "optimization_hint": hint,
        })

    return {"total_expected_cost": total, "pareto_80_steps": pareto_ids, "hotspots": hotspots}


def compare_scenarios(
    baseline_steps: list[dict[str, Any]],
    scenarios: list[dict[str, Any]],
    runs_per_day: float = 100.0,
) -> dict[str, Any]:
    """Compare baseline monthly spend against optimization scenarios."""
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty list")
    base = forecast_monthly_cost(baseline_steps, runs_per_day=runs_per_day)
    base_m = base["monthly_expected_cost"]
    comps: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenarios):
        name = str(sc.get("name") or f"scenario_{idx + 1}")
        sc_m = forecast_monthly_cost(sc["steps"], runs_per_day=runs_per_day)["monthly_expected_cost"]
        delta = sc_m - base_m
        pct = (delta / base_m * 100.0) if base_m > 0 else 0.0
        comps.append({
            "name": name,
            "monthly_expected_cost": sc_m,
            "monthly_delta": _round(delta, 4),
            "delta_pct": round(pct, 2),
            "saves_money": delta < 0,
        })
    best = min(comps, key=lambda c: c["monthly_expected_cost"])
    return {
        "baseline_monthly_cost": base_m,
        "runs_per_day": runs_per_day,
        "best_scenario": best["name"],
        "comparisons": comps,
    }


def check_budget_gate(
    steps: list[dict[str, Any]],
    runs_per_day: float,
    monthly_budget: float,
    warn_pct: float = 80.0,
) -> dict[str, Any]:
    """Evaluate forecasted monthly spend against a budget ceiling."""
    if monthly_budget <= 0:
        raise ValueError("monthly_budget must be > 0")
    fc = forecast_monthly_cost(steps, runs_per_day=runs_per_day)
    spend = fc["monthly_expected_cost"]
    util_pct = (spend / monthly_budget) * 100.0
    if spend > monthly_budget:
        verdict = "block"
    elif util_pct >= warn_pct:
        verdict = "warn"
    else:
        verdict = "pass"
    return {
        "verdict": verdict,
        "monthly_budget": round(monthly_budget, 2),
        "monthly_expected_cost": spend,
        "utilization_pct": round(util_pct, 2),
        "overage": _round(max(0.0, spend - monthly_budget), 4),
        "headroom": _round(max(0.0, monthly_budget - spend), 4),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "estimate_run_cost":
            result = estimate_run_cost(args["steps"], float(args.get("storage_rate_per_gb", 0.023)))
        elif tool_name == "forecast_monthly_cost":
            result = forecast_monthly_cost(
                args["steps"],
                float(args["runs_per_day"]),
                float(args.get("days_per_month", 30.0)),
                float(args.get("discount_pct", 0.0)),
                float(args.get("storage_rate_per_gb", 0.023)),
            )
        elif tool_name == "rank_cost_hotspots":
            result = rank_cost_hotspots(args["steps"], float(args.get("storage_rate_per_gb", 0.023)))
        elif tool_name == "compare_scenarios":
            result = compare_scenarios(args["baseline_steps"], args["scenarios"], float(args.get("runs_per_day", 100.0)))
        elif tool_name == "check_budget_gate":
            result = check_budget_gate(
                args["steps"],
                float(args["runs_per_day"]),
                float(args["monthly_budget"]),
                float(args.get("warn_pct", 80.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Automation workflow cost forecaster")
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
