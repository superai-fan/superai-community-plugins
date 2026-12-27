"""Historical Test-Timing CI Shard Balancer (ci-shard-balancer).

Pure Python 3.12 stdlib implementation providing:
- Longest-Processing-Time-first (LPT) CI test shard packing
- Default timing estimation for newly added tests
- Comparison benchmark against naive alphabetical round-robin sharding
- Optimal shard-count recommender for target wall-clock SLA
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-ci-shard-balancer"


def _normalize_items(
    timings: dict[str, float | int],
    new_tests: list[str] | None = None,
    default_duration_s: float = 2.0,
) -> list[tuple[str, float]]:
    if not isinstance(timings, dict) or (not timings and not new_tests):
        raise ValueError("'timings' must be a non-empty mapping of test_id -> duration_seconds.")
    if default_duration_s < 0:
        raise ValueError("'default_duration_s' cannot be negative.")

    items: dict[str, float] = {}
    for k, v in timings.items():
        name = str(k).strip()
        if not name:
            continue
        dur = float(v)
        if dur < 0:
            raise ValueError(f"Duration for '{name}' cannot be negative.")
        items[name] = dur

    for nt in new_tests or []:
        name = str(nt).strip()
        if name and name not in items:
            items[name] = float(default_duration_s)

    return sorted(items.items(), key=lambda kv: (-kv[1], kv[0]))


def _summarize_shards(shards: list[dict[str, Any]], overhead_s: float = 0.0) -> dict[str, Any]:
    totals = [round(sh["test_seconds"] + overhead_s, 3) for sh in shards]
    for sh, tot in zip(shards, totals):
        sh["total_seconds"] = tot
    test_sum = round(sum(sh["test_seconds"] for sh in shards), 3)
    makespan = max(totals) if totals else 0.0
    ideal = (test_sum / len(shards)) + overhead_s if shards else 0.0
    efficiency = round((ideal / makespan) * 100.0, 1) if makespan > 0 else 100.0
    speedup = round((test_sum + overhead_s) / makespan, 2) if makespan > 0 else 1.0
    return {
        "serial_seconds": round(test_sum + overhead_s, 3),
        "test_seconds": test_sum,
        "makespan_seconds": round(makespan, 3),
        "speedup_factor": speedup,
        "balance_efficiency_pct": efficiency,
        "shards": shards,
    }


def balance_ci_shards(
    timings: dict[str, float | int],
    shard_count: int = 3,
    new_tests: list[str] | None = None,
    default_duration_s: float = 2.0,
    boot_overhead_s: float = 0.0,
) -> dict[str, Any]:
    """Partition tests across N CI shards using LPT duration bin-packing."""
    if shard_count < 1:
        raise ValueError("'shard_count' must be >= 1.")
    if boot_overhead_s < 0:
        raise ValueError("'boot_overhead_s' cannot be negative.")

    items = _normalize_items(timings, new_tests=new_tests, default_duration_s=default_duration_s)
    shards: list[dict[str, Any]] = [
        {"shard": i + 1, "test_seconds": 0.0, "test_count": 0, "tests": []}
        for i in range(shard_count)
    ]

    for name, dur in items:
        target = min(shards, key=lambda sh: (sh["test_seconds"], sh["shard"]))
        target["tests"].append(name)
        target["test_seconds"] = round(target["test_seconds"] + dur, 3)
        target["test_count"] += 1

    summary = _summarize_shards(shards, overhead_s=boot_overhead_s)
    return {
        "strategy": "lpt",
        "shard_count": shard_count,
        "total_tests": len(items),
        "boot_overhead_s": boot_overhead_s,
        **summary,
    }


def compare_with_round_robin(
    timings: dict[str, float | int],
    shard_count: int = 3,
    boot_overhead_s: float = 0.0,
) -> dict[str, Any]:
    """Compare LPT bin-packing makespan against naive alphabetical round-robin."""
    lpt = balance_ci_shards(timings, shard_count=shard_count, boot_overhead_s=boot_overhead_s)
    alpha_items = sorted(_normalize_items(timings), key=lambda kv: kv[0])
    rr_shards: list[dict[str, Any]] = [
        {"shard": i + 1, "test_seconds": 0.0, "test_count": 0, "tests": []}
        for i in range(shard_count)
    ]
    for idx, (name, dur) in enumerate(alpha_items):
        target = rr_shards[idx % shard_count]
        target["tests"].append(name)
        target["test_seconds"] = round(target["test_seconds"] + dur, 3)
        target["test_count"] += 1

    rr = _summarize_shards(rr_shards, overhead_s=boot_overhead_s)
    saved = round(rr["makespan_seconds"] - lpt["makespan_seconds"], 3)
    saved_pct = round((saved / rr["makespan_seconds"]) * 100.0, 1) if rr["makespan_seconds"] > 0 else 0.0
    return {
        "shard_count": shard_count,
        "lpt_makespan_s": lpt["makespan_seconds"],
        "round_robin_makespan_s": rr["makespan_seconds"],
        "time_saved_seconds": saved,
        "improvement_pct": saved_pct,
        "lpt_efficiency_pct": lpt["balance_efficiency_pct"],
        "round_robin_efficiency_pct": rr["balance_efficiency_pct"],
    }


def recommend_shard_count(
    timings: dict[str, float | int],
    target_seconds: float,
    max_shards: int = 8,
    boot_overhead_s: float = 5.0,
) -> dict[str, Any]:
    """Sweep shard counts to find the smallest runner count hitting target_seconds."""
    if target_seconds <= 0 or max_shards < 1:
        raise ValueError("'target_seconds' must be positive and 'max_shards' >= 1.")

    sweep: list[dict[str, Any]] = []
    chosen: int | None = None
    for n in range(1, max_shards + 1):
        res = balance_ci_shards(timings, shard_count=n, boot_overhead_s=boot_overhead_s)
        meets = res["makespan_seconds"] <= target_seconds
        if meets and chosen is None:
            chosen = n
        sweep.append(
            {
                "shard_count": n,
                "makespan_seconds": res["makespan_seconds"],
                "efficiency_pct": res["balance_efficiency_pct"],
                "meets_target": meets,
            }
        )

    best_possible = min(sweep, key=lambda row: row["makespan_seconds"])["shard_count"]
    return {
        "target_seconds": target_seconds,
        "recommended_shards": chosen if chosen is not None else best_possible,
        "meets_target": chosen is not None,
        "sweep": sweep,
    }


def render_shard_plan_md(
    timings: dict[str, float | int],
    shard_count: int = 3,
    boot_overhead_s: float = 0.0,
) -> dict[str, Any]:
    """Render a Markdown CI shard allocation plan with round-robin comparison."""
    plan = balance_ci_shards(timings, shard_count=shard_count, boot_overhead_s=boot_overhead_s)
    comp = compare_with_round_robin(timings, shard_count=shard_count, boot_overhead_s=boot_overhead_s)

    lines = [
        f"## CI Shard Plan ({shard_count} Runners)",
        "",
        f"- **LPT Makespan**: `{plan['makespan_seconds']}s` vs Serial `{plan['serial_seconds']}s` (speedup `{plan['speedup_factor']}x`)",
        f"- **Balance Efficiency**: `{plan['balance_efficiency_pct']}%` (vs round-robin `{comp['round_robin_efficiency_pct']}%`, saved `{comp['time_saved_seconds']}s`)",
        "",
        "| Shard | Tests | Total (s) |",
        "| --- | --- | --- |",
    ]
    for sh in plan["shards"]:
        lines.append(f"| #{sh['shard']} | {sh['test_count']} | {sh['total_seconds']} |")

    return {
        "plan": plan,
        "comparison": comp,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "balance_ci_shards",
        "description": "Partition test files across N CI runners using LPT duration bin-packing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timings": {"type": "object"},
                "shard_count": {"type": "integer", "default": 3},
                "new_tests": {"type": ["array", "null"]},
                "default_duration_s": {"type": "number", "default": 2.0},
                "boot_overhead_s": {"type": "number", "default": 0.0},
            },
            "required": ["timings"],
        },
    },
    {
        "name": "compare_with_round_robin",
        "description": "Compare LPT shard makespan and efficiency against naive round-robin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timings": {"type": "object"},
                "shard_count": {"type": "integer", "default": 3},
                "boot_overhead_s": {"type": "number", "default": 0.0},
            },
            "required": ["timings"],
        },
    },
    {
        "name": "recommend_shard_count",
        "description": "Sweep shard counts to recommend the smallest runner pool hitting a target SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timings": {"type": "object"},
                "target_seconds": {"type": "number"},
                "max_shards": {"type": "integer", "default": 8},
                "boot_overhead_s": {"type": "number", "default": 5.0},
            },
            "required": ["timings", "target_seconds"],
        },
    },
    {
        "name": "render_shard_plan_md",
        "description": "Render a Markdown CI shard allocation plan and round-robin benchmark.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timings": {"type": "object"},
                "shard_count": {"type": "integer", "default": 3},
                "boot_overhead_s": {"type": "number", "default": 0.0},
            },
            "required": ["timings"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "balance_ci_shards":
        return balance_ci_shards(
            timings=args["timings"],
            shard_count=int(args.get("shard_count", 3)),
            new_tests=args.get("new_tests"),
            default_duration_s=float(args.get("default_duration_s", 2.0)),
            boot_overhead_s=float(args.get("boot_overhead_s", 0.0)),
        )
    if name == "compare_with_round_robin":
        return compare_with_round_robin(
            timings=args["timings"],
            shard_count=int(args.get("shard_count", 3)),
            boot_overhead_s=float(args.get("boot_overhead_s", 0.0)),
        )
    if name == "recommend_shard_count":
        return recommend_shard_count(
            timings=args["timings"],
            target_seconds=float(args["target_seconds"]),
            max_shards=int(args.get("max_shards", 8)),
            boot_overhead_s=float(args.get("boot_overhead_s", 5.0)),
        )
    if name == "render_shard_plan_md":
        return render_shard_plan_md(
            timings=args["timings"],
            shard_count=int(args.get("shard_count", 3)),
            boot_overhead_s=float(args.get("boot_overhead_s", 0.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Historical Test-Timing CI Shard Balancer MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
