"""Multi-Model Portfolio Cost-Quality Solver (superai-model-mix-optimizer).

Pure Python 3.12 stdlib MCP plugin solving constrained task-to-model routing
portfolios maximizing weighted quality under monthly USD and p95 latency caps.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-model-mix-optimizer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_model_portfolio",
        "description": (
            "Assign each task class to a model maximizing weighted quality under "
            "a strict monthly USD budget and per-task p95 latency limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "models": {"type": "array", "items": {"type": "object"}},
                "monthly_budget_usd": {"type": "number", "minimum": 0},
            },
            "required": ["tasks", "models", "monthly_budget_usd"],
        },
    },
    {
        "name": "evaluate_portfolio",
        "description": (
            "Evaluate total monthly cost, weighted quality, and latency compliance "
            "for an explicit task-to-model assignment map."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "models": {"type": "array", "items": {"type": "object"}},
                "assignments": {"type": "object"},
            },
            "required": ["tasks", "models", "assignments"],
        },
    },
    {
        "name": "sweep_budget_quality_curve",
        "description": (
            "Sweep candidate monthly budget levels to build the attainable "
            "cost-vs-quality frontier."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "models": {"type": "array", "items": {"type": "object"}},
                "budgets": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["tasks", "models", "budgets"],
        },
    },
    {
        "name": "recommend_model_downgrades",
        "description": (
            "Rank task downgrades by monthly USD saved per unit of quality lost "
            "starting from an explicit or all-best assignment."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "models": {"type": "array", "items": {"type": "object"}},
                "assignments": {"type": "object"},
            },
            "required": ["tasks", "models"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _task_model_cost(task: dict[str, Any], model: dict[str, Any]) -> float:
    reqs = _num(task.get("monthly_requests", 0.0), "monthly_requests", minimum=0.0)
    in_tok = _num(task.get("avg_input_tokens", 0.0), "avg_input_tokens", minimum=0.0)
    out_tok = _num(task.get("avg_output_tokens", 0.0), "avg_output_tokens", minimum=0.0)
    in_p = _num(model.get("input_per_1m", 0.0), "input_per_1m", minimum=0.0)
    out_p = _num(model.get("output_per_1m", 0.0), "output_per_1m", minimum=0.0)
    return (reqs * in_tok / 1_000_000.0) * in_p + (reqs * out_tok / 1_000_000.0) * out_p


def _task_model_quality(task: dict[str, Any], model: dict[str, Any]) -> float:
    overrides = task.get("quality_by_model") or {}
    m_name = str(model["name"])
    if m_name in overrides:
        return _num(overrides[m_name], f"quality_by_model.{m_name}", minimum=0.0)
    return _num(model.get("quality", 0.8), f"{m_name}.quality", minimum=0.0)


def _eligible_models_for_task(task: dict[str, Any], models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    max_lat = task.get("max_p95_ms")
    if max_lat is None:
        return list(models)
    cap = _num(max_lat, "max_p95_ms", minimum=0.0)
    fit = [m for m in models if _num(m.get("p95_ms", 0.0), "p95_ms", minimum=0.0) <= cap]
    return fit if fit else list(models)


def evaluate_portfolio(
    tasks: list[dict[str, Any]],
    models: list[dict[str, Any]],
    assignments: dict[str, str],
) -> dict[str, Any]:
    """Evaluate a task-to-model assignment map."""
    if not tasks or not models:
        raise ValueError("'tasks' and 'models' must be non-empty lists.")
    model_map = {str(m["name"]): m for m in models}
    total_cost = 0.0
    weighted_q = 0.0
    weight_sum = 0.0
    latency_violations = 0
    rows: list[dict[str, Any]] = []

    for idx, task in enumerate(tasks):
        tid = str(task.get("id", f"task_{idx}"))
        m_name = str(assignments.get(tid, ""))
        if m_name not in model_map:
            raise ValueError(f"Assignment for task {tid!r} references unknown model {m_name!r}.")
        model = model_map[m_name]
        w = _num(task.get("weight", 1.0), f"{tid}.weight", minimum=0.0)
        cost = _task_model_cost(task, model)
        qual = _task_model_quality(task, model)
        p95 = _num(model.get("p95_ms", 0.0), f"{m_name}.p95_ms", minimum=0.0)
        max_lat = task.get("max_p95_ms")
        lat_ok = True if max_lat is None else (p95 <= float(max_lat))
        if not lat_ok:
            latency_violations += 1

        total_cost += cost
        weighted_q += qual * w
        weight_sum += w
        rows.append(
            {
                "task_id": tid,
                "model": m_name,
                "monthly_cost_usd": round(cost, 4),
                "quality": round(qual, 4),
                "p95_ms": round(p95, 1),
                "latency_compliant": lat_ok,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "total_monthly_cost_usd": round(total_cost, 2),
        "weighted_quality": round(weighted_q / weight_sum, 4) if weight_sum > 0 else 0.0,
        "latency_violations": latency_violations,
        "tasks": rows,
    }


def solve_model_portfolio(
    tasks: list[dict[str, Any]],
    models: list[dict[str, Any]],
    monthly_budget_usd: float,
) -> dict[str, Any]:
    """Solve task-to-model assignment maximizing weighted quality under budget."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("'tasks' must be a non-empty list.")
    if not isinstance(models, list) or not models:
        raise ValueError("'models' must be a non-empty list.")
    budget = _num(monthly_budget_usd, "monthly_budget_usd", minimum=0.0)

    # Start every task on its cheapest latency-eligible model.
    chosen: dict[str, dict[str, Any]] = {}
    eligible_map: dict[str, list[dict[str, Any]]] = {}
    current_cost = 0.0
    flagship_cost = 0.0

    for idx, task in enumerate(tasks):
        tid = str(task.get("id", f"task_{idx}"))
        elig = _eligible_models_for_task(task, models)
        eligible_map[tid] = elig
        cheapest = min(elig, key=lambda m: _task_model_cost(task, m))
        best_q = max(elig, key=lambda m: _task_model_quality(task, m))
        chosen[tid] = cheapest
        current_cost += _task_model_cost(task, cheapest)
        flagship_cost += _task_model_cost(task, best_q)

    # Greedy marginal-gain upgrades (quality gain * weight / extra cost).
    while True:
        best_upgrade: tuple[float, str, dict[str, Any], float] | None = None
        for idx, task in enumerate(tasks):
            tid = str(task.get("id", f"task_{idx}"))
            cur_m = chosen[tid]
            cur_c = _task_model_cost(task, cur_m)
            cur_q = _task_model_quality(task, cur_m)
            w = _num(task.get("weight", 1.0), "weight", minimum=0.0)
            for cand in eligible_map[tid]:
                if cand["name"] == cur_m["name"]:
                    continue
                cand_c = _task_model_cost(task, cand)
                cand_q = _task_model_quality(task, cand)
                if cand_q <= cur_q:
                    continue
                delta_c = cand_c - cur_c
                if current_cost + delta_c > budget + 1e-9:
                    continue
                ratio = ((cand_q - cur_q) * w) / max(1e-6, delta_c)
                if delta_c <= 0:
                    ratio = float("inf")
                if best_upgrade is None or ratio > best_upgrade[0]:
                    best_upgrade = (ratio, tid, cand, delta_c)
        if best_upgrade is None:
            break
        _, up_tid, up_model, delta_c = best_upgrade
        chosen[up_tid] = up_model
        current_cost += delta_c

    assignments = {tid: str(m["name"]) for tid, m in chosen.items()}
    eval_res = evaluate_portfolio(tasks, models, assignments)
    savings = max(0.0, flagship_cost - eval_res["total_monthly_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "monthly_budget_usd": round(budget, 2),
        "within_budget": eval_res["total_monthly_cost_usd"] <= budget + 0.01,
        "flagship_baseline_cost_usd": round(flagship_cost, 2),
        "savings_vs_flagship_usd": round(savings, 2),
        "savings_pct": round((savings / flagship_cost * 100.0), 2) if flagship_cost > 0 else 0.0,
        "assignments": assignments,
        "evaluation": eval_res,
    }


def sweep_budget_quality_curve(
    tasks: list[dict[str, Any]],
    models: list[dict[str, Any]],
    budgets: list[float],
) -> dict[str, Any]:
    """Evaluate portfolio quality across multiple budget targets."""
    if not isinstance(budgets, list) or not budgets:
        raise ValueError("'budgets' must be a non-empty list.")
    points: list[dict[str, Any]] = []
    for b in sorted(_num(x, "budget", minimum=0.0) for x in budgets):
        sol = solve_model_portfolio(tasks, models, b)
        points.append(
            {
                "budget_usd": round(b, 2),
                "spend_usd": sol["evaluation"]["total_monthly_cost_usd"],
                "weighted_quality": sol["evaluation"]["weighted_quality"],
                "within_budget": sol["within_budget"],
            }
        )
    return {"plugin_id": PLUGIN_ID, "points": points}


def recommend_model_downgrades(
    tasks: list[dict[str, Any]],
    models: list[dict[str, Any]],
    assignments: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Rank task downgrades by USD saved per quality point sacrificed."""
    if not tasks or not models:
        raise ValueError("'tasks' and 'models' must be non-empty lists.")
    model_map = {str(m["name"]): m for m in models}
    current = (
        dict(assignments)
        if assignments
        else {str(t.get("id", f"task_{i}")): str(max(_eligible_models_for_task(t, models), key=lambda m: _task_model_quality(t, m))["name"]) for i, t in enumerate(tasks)}
    )

    candidates: list[dict[str, Any]] = []
    for idx, task in enumerate(tasks):
        tid = str(task.get("id", f"task_{idx}"))
        cur_m = model_map[current[tid]]
        cur_c = _task_model_cost(task, cur_m)
        cur_q = _task_model_quality(task, cur_m)
        w = max(0.01, _num(task.get("weight", 1.0), "weight", minimum=0.0))

        for alt in _eligible_models_for_task(task, models):
            if alt["name"] == cur_m["name"]:
                continue
            alt_c = _task_model_cost(task, alt)
            alt_q = _task_model_quality(task, alt)
            saved = cur_c - alt_c
            if saved <= 0:
                continue
            q_drop = max(0.0001, (cur_q - alt_q) * w)
            candidates.append(
                {
                    "task_id": tid,
                    "from_model": cur_m["name"],
                    "to_model": alt["name"],
                    "monthly_savings_usd": round(saved, 2),
                    "quality_drop": round(max(0.0, cur_q - alt_q), 4),
                    "usd_saved_per_quality_point": round(saved / q_drop, 2),
                }
            )

    candidates.sort(key=lambda item: item["usd_saved_per_quality_point"], reverse=True)
    return {"plugin_id": PLUGIN_ID, "downgrade_count": len(candidates), "recommendations": candidates}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "solve_model_portfolio":
        return solve_model_portfolio(
            tasks=args.get("tasks", []),
            models=args.get("models", []),
            monthly_budget_usd=args.get("monthly_budget_usd", 0),
        )
    if name == "evaluate_portfolio":
        return evaluate_portfolio(
            tasks=args.get("tasks", []),
            models=args.get("models", []),
            assignments=args.get("assignments", {}),
        )
    if name == "sweep_budget_quality_curve":
        return sweep_budget_quality_curve(
            tasks=args.get("tasks", []),
            models=args.get("models", []),
            budgets=args.get("budgets", []),
        )
    if name == "recommend_model_downgrades":
        return recommend_model_downgrades(
            tasks=args.get("tasks", []),
            models=args.get("models", []),
            assignments=args.get("assignments"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Multi-Model Portfolio Cost-Quality Solver CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
