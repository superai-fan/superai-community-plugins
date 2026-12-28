"""Multi-Turn Chat Quadratic Token Cost Model (superai-llm-context-cost).

Pure Python 3.12 stdlib MCP plugin simulating cumulative token growth across
full-history, sliding-window, summary-compaction, and prefix-cached multi-turn
chat strategies.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-context-cost"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_conversation_cost",
        "description": (
            "Simulate per-turn and cumulative token usage and USD cost across "
            "full_history, sliding_window, summary_compaction, or prefix_cached strategies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "integer", "minimum": 1, "maximum": 500},
                "strategy": {
                    "type": "string",
                    "enum": ["full_history", "sliding_window", "summary_compaction", "prefix_cached"],
                    "default": "full_history",
                },
                "system_tokens": {"type": "number", "minimum": 0, "default": 1200},
                "avg_user_tokens": {"type": "number", "minimum": 0, "default": 150},
                "avg_assistant_tokens": {"type": "number", "minimum": 0, "default": 300},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "output_cost_per_1m": {"type": "number", "minimum": 0, "default": 15.0},
                "window_turns": {"type": "integer", "minimum": 1, "default": 6},
                "compact_every": {"type": "integer", "minimum": 2, "default": 6},
                "summary_tokens": {"type": "number", "minimum": 0, "default": 400},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.1},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "compare_history_strategies",
        "description": (
            "Compare full_history, sliding_window, summary_compaction, and "
            "prefix_cached strategies on the same multi-turn conversation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "integer", "minimum": 1, "maximum": 500},
                "system_tokens": {"type": "number", "minimum": 0, "default": 1200},
                "avg_user_tokens": {"type": "number", "minimum": 0, "default": 150},
                "avg_assistant_tokens": {"type": "number", "minimum": 0, "default": 300},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "output_cost_per_1m": {"type": "number", "minimum": 0, "default": 15.0},
                "window_turns": {"type": "integer", "minimum": 1, "default": 6},
                "compact_every": {"type": "integer", "minimum": 2, "default": 6},
                "summary_tokens": {"type": "number", "minimum": 0, "default": 400},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.1},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "find_compaction_trigger",
        "description": (
            "Sweep summary compaction intervals (every K turns) to minimize total "
            "conversation cost including summarizer overhead."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "integer", "minimum": 4, "maximum": 500},
                "system_tokens": {"type": "number", "minimum": 0, "default": 1200},
                "avg_user_tokens": {"type": "number", "minimum": 0, "default": 150},
                "avg_assistant_tokens": {"type": "number", "minimum": 0, "default": 300},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "output_cost_per_1m": {"type": "number", "minimum": 0, "default": 15.0},
                "summary_tokens": {"type": "number", "minimum": 0, "default": 400},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "estimate_monthly_chat_budget",
        "description": (
            "Scale multi-turn chat cost modeling across monthly conversation "
            "volumes and report annual savings vs full history."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_conversations": {"type": "number", "minimum": 0},
                "turns_per_conversation": {"type": "integer", "minimum": 1, "maximum": 500},
                "strategy": {
                    "type": "string",
                    "enum": ["full_history", "sliding_window", "summary_compaction", "prefix_cached"],
                    "default": "prefix_cached",
                },
                "system_tokens": {"type": "number", "minimum": 0, "default": 1200},
                "avg_user_tokens": {"type": "number", "minimum": 0, "default": 150},
                "avg_assistant_tokens": {"type": "number", "minimum": 0, "default": 300},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "output_cost_per_1m": {"type": "number", "minimum": 0, "default": 15.0},
            },
            "required": ["monthly_conversations", "turns_per_conversation"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def simulate_conversation_cost(
    turns: int,
    strategy: str = "full_history",
    system_tokens: float = 1200.0,
    avg_user_tokens: float = 150.0,
    avg_assistant_tokens: float = 300.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    window_turns: int = 6,
    compact_every: int = 6,
    summary_tokens: float = 400.0,
    cache_read_multiplier: float = 0.1,
) -> dict[str, Any]:
    """Simulate token accumulation and USD cost for N conversation turns."""
    n_turns = int(_num(turns, "turns", minimum=1, maximum=500))
    if strategy not in {"full_history", "sliding_window", "summary_compaction", "prefix_cached"}:
        raise ValueError(f"Unsupported strategy: {strategy!r}.")
    sys_t = _num(system_tokens, "system_tokens", minimum=0.0)
    usr_t = _num(avg_user_tokens, "avg_user_tokens", minimum=0.0)
    ast_t = _num(avg_assistant_tokens, "avg_assistant_tokens", minimum=0.0)
    in_r = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_r = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)
    win = max(1, int(window_turns))
    comp_k = max(2, int(compact_every))
    sum_t = _num(summary_tokens, "summary_tokens", minimum=0.0)
    cache_mult = _num(cache_read_multiplier, "cache_read_multiplier", minimum=0.0, maximum=1.0)

    turn_size = usr_t + ast_t
    total_input = 0.0
    total_output = 0.0
    total_cost = 0.0
    cached_tokens_total = 0.0
    compactions = 0

    active_history_turns = 0
    has_summary = False
    prev_full_prefix = 0.0

    for t in range(1, n_turns + 1):
        extra_in = 0.0
        extra_out = 0.0
        cached_this = 0.0

        if strategy == "full_history":
            in_tok = sys_t + (t - 1) * turn_size + usr_t
        elif strategy == "sliding_window":
            kept = min(t - 1, win)
            in_tok = sys_t + kept * turn_size + usr_t
        elif strategy == "summary_compaction":
            if active_history_turns >= comp_k:
                compactions += 1
                extra_in += (sum_t if has_summary else 0.0) + active_history_turns * turn_size
                extra_out += sum_t
                has_summary = True
                active_history_turns = 1
            in_tok = sys_t + (sum_t if has_summary else 0.0) + active_history_turns * turn_size + usr_t
            active_history_turns += 1
        else:  # prefix_cached
            full_in = sys_t + (t - 1) * turn_size + usr_t
            cached_this = prev_full_prefix if t > 1 else 0.0
            in_tok = full_in
            prev_full_prefix = sys_t + (t - 1) * turn_size + usr_t + ast_t

        uncached_in = max(0.0, in_tok - cached_this) + extra_in
        out_tok = ast_t + extra_out
        turn_cost = (
            (uncached_in / 1_000_000.0) * in_r
            + (cached_this / 1_000_000.0) * in_r * cache_mult
            + (out_tok / 1_000_000.0) * out_r
        )
        total_input += in_tok + extra_in
        total_output += out_tok
        cached_tokens_total += cached_this
        total_cost += turn_cost

    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "turns": n_turns,
        "total_input_tokens": round(total_input, 0),
        "total_cached_read_tokens": round(cached_tokens_total, 0),
        "total_output_tokens": round(total_output, 0),
        "compaction_calls": compactions,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_turn_usd": round(total_cost / n_turns, 6),
    }


def compare_history_strategies(
    turns: int,
    system_tokens: float = 1200.0,
    avg_user_tokens: float = 150.0,
    avg_assistant_tokens: float = 300.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    window_turns: int = 6,
    compact_every: int = 6,
    summary_tokens: float = 400.0,
    cache_read_multiplier: float = 0.1,
) -> dict[str, Any]:
    """Benchmark all four history strategies on the same conversation."""
    strategies = ["full_history", "sliding_window", "summary_compaction", "prefix_cached"]
    results: list[dict[str, Any]] = []
    baseline_cost = 0.0

    for strat in strategies:
        sim = simulate_conversation_cost(
            turns=turns,
            strategy=strat,
            system_tokens=system_tokens,
            avg_user_tokens=avg_user_tokens,
            avg_assistant_tokens=avg_assistant_tokens,
            input_cost_per_1m=input_cost_per_1m,
            output_cost_per_1m=output_cost_per_1m,
            window_turns=window_turns,
            compact_every=compact_every,
            summary_tokens=summary_tokens,
            cache_read_multiplier=cache_read_multiplier,
        )
        if strat == "full_history":
            baseline_cost = sim["total_cost_usd"]
        results.append(sim)

    for row in results:
        saved = baseline_cost - row["total_cost_usd"]
        row["savings_vs_full_usd"] = round(saved, 6)
        row["savings_vs_full_pct"] = round((saved / baseline_cost * 100.0), 2) if baseline_cost > 0 else 0.0

    cheapest = min(results, key=lambda r: r["total_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "turns": int(turns),
        "cheapest_strategy": cheapest["strategy"],
        "max_savings_pct": cheapest["savings_vs_full_pct"],
        "strategies": results,
    }


def find_compaction_trigger(
    turns: int,
    system_tokens: float = 1200.0,
    avg_user_tokens: float = 150.0,
    avg_assistant_tokens: float = 300.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    summary_tokens: float = 400.0,
) -> dict[str, Any]:
    """Sweep compact_every values to find the cheapest compaction trigger."""
    n_turns = int(_num(turns, "turns", minimum=4, maximum=500))
    candidates = sorted({2, 3, 4, 6, 8, 10, 12, 16, 20, max(2, n_turns // 2)})
    candidates = [k for k in candidates if k < n_turns]

    sweep: list[dict[str, Any]] = []
    for k in candidates:
        sim = simulate_conversation_cost(
            turns=n_turns,
            strategy="summary_compaction",
            system_tokens=system_tokens,
            avg_user_tokens=avg_user_tokens,
            avg_assistant_tokens=avg_assistant_tokens,
            input_cost_per_1m=input_cost_per_1m,
            output_cost_per_1m=output_cost_per_1m,
            compact_every=k,
            summary_tokens=summary_tokens,
        )
        sweep.append({"compact_every_turns": k, "compaction_calls": sim["compaction_calls"], "total_cost_usd": sim["total_cost_usd"]})

    best = min(sweep, key=lambda r: r["total_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "turns": n_turns,
        "optimal_compact_every_turns": best["compact_every_turns"],
        "optimal_cost_usd": best["total_cost_usd"],
        "sweep": sweep,
    }


def estimate_monthly_chat_budget(
    monthly_conversations: float,
    turns_per_conversation: int,
    strategy: str = "prefix_cached",
    system_tokens: float = 1200.0,
    avg_user_tokens: float = 150.0,
    avg_assistant_tokens: float = 300.0,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
) -> dict[str, Any]:
    """Scale single-conversation cost to monthly and annual budgets."""
    convs = _num(monthly_conversations, "monthly_conversations", minimum=0.0)
    base = simulate_conversation_cost(
        turns=turns_per_conversation,
        strategy="full_history",
        system_tokens=system_tokens,
        avg_user_tokens=avg_user_tokens,
        avg_assistant_tokens=avg_assistant_tokens,
        input_cost_per_1m=input_cost_per_1m,
        output_cost_per_1m=output_cost_per_1m,
    )
    opt = simulate_conversation_cost(
        turns=turns_per_conversation,
        strategy=strategy,
        system_tokens=system_tokens,
        avg_user_tokens=avg_user_tokens,
        avg_assistant_tokens=avg_assistant_tokens,
        input_cost_per_1m=input_cost_per_1m,
        output_cost_per_1m=output_cost_per_1m,
    )
    base_m = base["total_cost_usd"] * convs
    opt_m = opt["total_cost_usd"] * convs
    savings_m = base_m - opt_m
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "monthly_conversations": round(convs, 0),
        "baseline_monthly_usd": round(base_m, 2),
        "optimized_monthly_usd": round(opt_m, 2),
        "monthly_savings_usd": round(savings_m, 2),
        "annual_savings_usd": round(savings_m * 12.0, 2),
        "savings_pct": round((savings_m / base_m * 100.0), 2) if base_m > 0 else 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_conversation_cost":
        return simulate_conversation_cost(
            turns=int(args.get("turns", 1)),
            strategy=str(args.get("strategy", "full_history")),
            system_tokens=float(args.get("system_tokens", 1200.0)),
            avg_user_tokens=float(args.get("avg_user_tokens", 150.0)),
            avg_assistant_tokens=float(args.get("avg_assistant_tokens", 300.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
            window_turns=int(args.get("window_turns", 6)),
            compact_every=int(args.get("compact_every", 6)),
            summary_tokens=float(args.get("summary_tokens", 400.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
        )
    if name == "compare_history_strategies":
        return compare_history_strategies(
            turns=int(args.get("turns", 1)),
            system_tokens=float(args.get("system_tokens", 1200.0)),
            avg_user_tokens=float(args.get("avg_user_tokens", 150.0)),
            avg_assistant_tokens=float(args.get("avg_assistant_tokens", 300.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
            window_turns=int(args.get("window_turns", 6)),
            compact_every=int(args.get("compact_every", 6)),
            summary_tokens=float(args.get("summary_tokens", 400.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
        )
    if name == "find_compaction_trigger":
        return find_compaction_trigger(
            turns=int(args.get("turns", 10)),
            system_tokens=float(args.get("system_tokens", 1200.0)),
            avg_user_tokens=float(args.get("avg_user_tokens", 150.0)),
            avg_assistant_tokens=float(args.get("avg_assistant_tokens", 300.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
            summary_tokens=float(args.get("summary_tokens", 400.0)),
        )
    if name == "estimate_monthly_chat_budget":
        return estimate_monthly_chat_budget(
            monthly_conversations=args.get("monthly_conversations", 0),
            turns_per_conversation=int(args.get("turns_per_conversation", 1)),
            strategy=str(args.get("strategy", "prefix_cached")),
            system_tokens=float(args.get("system_tokens", 1200.0)),
            avg_user_tokens=float(args.get("avg_user_tokens", 150.0)),
            avg_assistant_tokens=float(args.get("avg_assistant_tokens", 300.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Multi-Turn Chat Quadratic Token Cost Model CLI")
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
