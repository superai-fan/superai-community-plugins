"""Coordinator + N-worker swarm concurrency, fan-out wave, rework loop, and turn-budget simulator."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-multi-agent-sla"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_swarm",
        "description": "Simulate coordinator + N-worker swarm wall-clock time, tokens, and rework overhead against an SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "number"}, "description": "Task durations in seconds."},
                "workers": {"type": "integer", "default": 4},
                "coord_overhead_s": {"type": "number", "default": 5.0},
                "qa_gate_s": {"type": "number", "default": 12.0},
                "rework_rate": {"type": "number", "default": 0.1},
                "tokens_per_task": {"type": "integer", "default": 4000},
                "sla_seconds": {"type": "number"},
                "token_budget": {"type": "integer"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "recommend_worker_count",
        "description": "Sweep worker counts to find the smallest swarm fleet meeting sla_seconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "number"}},
                "sla_seconds": {"type": "number"},
                "max_workers": {"type": "integer", "default": 16},
                "coord_overhead_s": {"type": "number", "default": 5.0},
                "qa_gate_s": {"type": "number", "default": 12.0},
            },
            "required": ["tasks", "sla_seconds"],
        },
    },
    {
        "name": "estimate_rework_impact",
        "description": "Model turn, token, and latency amplification across verifier rework probabilities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_count": {"type": "integer"},
                "base_tokens_per_task": {"type": "integer", "default": 4000},
                "rework_rates": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["task_count"],
        },
    },
    {
        "name": "build_turn_budget",
        "description": "Allocate total turn and token ceilings across coordinator, workers, and verifier roles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_turns": {"type": "integer"},
                "total_tokens": {"type": "integer"},
                "worker_count": {"type": "integer", "default": 4},
            },
            "required": ["total_turns", "total_tokens"],
        },
    },
]


def simulate_swarm(
    tasks: list[float],
    workers: int = 4,
    coord_overhead_s: float = 5.0,
    qa_gate_s: float = 12.0,
    rework_rate: float = 0.1,
    tokens_per_task: int = 4000,
    sla_seconds: float | None = None,
    token_budget: int | None = None,
) -> dict[str, Any]:
    """Simulate LPT scheduling of tasks across N workers plus coordinator/QA/rework overhead."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    if workers < 1:
        raise ValueError("workers must be at least 1")
    if not (0.0 <= rework_rate < 1.0):
        raise ValueError("rework_rate must be in [0, 1)")

    durations = sorted((max(0.0, float(t)) for t in tasks), reverse=True)
    heap = [0.0 for _ in range(min(workers, len(durations)))]
    heapq.heapify(heap)
    for dur in durations:
        earliest = heapq.heappop(heap)
        heapq.heappush(heap, earliest + dur)

    worker_makespan = max(heap)
    rework_tasks = int(math.ceil(len(durations) * rework_rate))
    rework_duration = sum(durations[:rework_tasks]) / max(1, min(workers, max(1, rework_tasks))) if rework_tasks else 0.0
    total_wall = coord_overhead_s + worker_makespan + qa_gate_s + (rework_duration + qa_gate_s if rework_tasks else 0.0)
    serial_time = sum(durations)
    total_tokens = int(round((len(durations) + rework_tasks) * tokens_per_task * 1.08))
    util = serial_time / max(1e-6, workers * worker_makespan) if worker_makespan > 0 else 1.0

    return {
        "plugin_id": PLUGIN_ID,
        "task_count": len(durations),
        "workers": workers,
        "rework_tasks_expected": rework_tasks,
        "worker_makespan_s": round(worker_makespan, 2),
        "wall_clock_s": round(total_wall, 2),
        "serial_duration_s": round(serial_time, 2),
        "speedup_vs_serial": round(serial_time / max(1e-6, total_wall), 3),
        "worker_utilization": round(min(1.0, util), 4),
        "estimated_tokens": total_tokens,
        "sla_met": (sla_seconds is None) or (total_wall <= sla_seconds),
        "token_budget_met": (token_budget is None) or (total_tokens <= token_budget),
    }


def recommend_worker_count(
    tasks: list[float],
    sla_seconds: float,
    max_workers: int = 16,
    coord_overhead_s: float = 5.0,
    qa_gate_s: float = 12.0,
) -> dict[str, Any]:
    """Find the smallest worker count meeting sla_seconds."""
    if sla_seconds <= 0 or max_workers < 1:
        raise ValueError("sla_seconds and max_workers must be positive")
    sweep = []
    chosen = None
    for w in range(1, min(max_workers, len(tasks)) + 1):
        sim = simulate_swarm(tasks, workers=w, coord_overhead_s=coord_overhead_s, qa_gate_s=qa_gate_s, rework_rate=0.0, sla_seconds=sla_seconds)
        sweep.append({"workers": w, "wall_clock_s": sim["wall_clock_s"], "utilization": sim["worker_utilization"], "sla_met": sim["sla_met"]})
        if chosen is None and sim["sla_met"]:
            chosen = w
    return {
        "plugin_id": PLUGIN_ID,
        "sla_seconds": sla_seconds,
        "achievable": chosen is not None,
        "recommended_workers": chosen,
        "sweep": sweep,
    }


def estimate_rework_impact(
    task_count: int,
    base_tokens_per_task: int = 4000,
    rework_rates: list[float] | None = None,
) -> dict[str, Any]:
    """Model expected amplification from verifier rework loops."""
    if task_count < 1:
        raise ValueError("task_count must be positive")
    rates = rework_rates or [0.0, 0.1, 0.2, 0.35, 0.5]
    rows = []
    for r in rates:
        rate = max(0.0, min(0.9, float(r)))
        mult = 1.0 / (1.0 - rate)
        rows.append(
            {
                "rework_rate": rate,
                "expected_multiplier": round(mult, 3),
                "expected_task_passes": round(task_count * mult, 2),
                "expected_tokens": int(round(task_count * base_tokens_per_task * mult)),
            }
        )
    return {"plugin_id": PLUGIN_ID, "task_count": task_count, "scenarios": rows}


def build_turn_budget(total_turns: int, total_tokens: int, worker_count: int = 4) -> dict[str, Any]:
    """Allocate turn and token budgets across coordinator, workers, and verifier."""
    if total_turns < 3 or total_tokens < 100 or worker_count < 1:
        raise ValueError("invalid turn/token/worker inputs")
    coord_turns = max(1, int(round(total_turns * 0.15)))
    qa_turns = max(1, int(round(total_turns * 0.15)))
    worker_pool_turns = max(1, total_turns - coord_turns - qa_turns)

    coord_toks = int(total_tokens * 0.12)
    qa_toks = int(total_tokens * 0.13)
    worker_pool_toks = total_tokens - coord_toks - qa_toks
    return {
        "plugin_id": PLUGIN_ID,
        "total_turns": total_turns,
        "total_tokens": total_tokens,
        "worker_count": worker_count,
        "allocations": {
            "coordinator": {"turns": coord_turns, "tokens": coord_toks},
            "verifier": {"turns": qa_turns, "tokens": qa_toks},
            "workers_pool": {"turns": worker_pool_turns, "tokens": worker_pool_toks},
            "per_worker": {"turns": max(1, worker_pool_turns // worker_count), "tokens": worker_pool_toks // worker_count},
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_swarm":
        return simulate_swarm(
            tasks=args["tasks"],
            workers=int(args.get("workers", 4)),
            coord_overhead_s=float(args.get("coord_overhead_s", 5.0)),
            qa_gate_s=float(args.get("qa_gate_s", 12.0)),
            rework_rate=float(args.get("rework_rate", 0.1)),
            tokens_per_task=int(args.get("tokens_per_task", 4000)),
            sla_seconds=float(args["sla_seconds"]) if args.get("sla_seconds") is not None else None,
            token_budget=int(args["token_budget"]) if args.get("token_budget") is not None else None,
        )
    if name == "recommend_worker_count":
        return recommend_worker_count(
            tasks=args["tasks"],
            sla_seconds=float(args["sla_seconds"]),
            max_workers=int(args.get("max_workers", 16)),
            coord_overhead_s=float(args.get("coord_overhead_s", 5.0)),
            qa_gate_s=float(args.get("qa_gate_s", 12.0)),
        )
    if name == "estimate_rework_impact":
        return estimate_rework_impact(
            task_count=int(args["task_count"]),
            base_tokens_per_task=int(args.get("base_tokens_per_task", 4000)),
            rework_rates=args.get("rework_rates"),
        )
    if name == "build_turn_budget":
        return build_turn_budget(
            total_turns=int(args["total_turns"]),
            total_tokens=int(args["total_tokens"]),
            worker_count=int(args.get("worker_count", 4)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Swarm Concurrency, Fan-Out & Turn Budgeter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
