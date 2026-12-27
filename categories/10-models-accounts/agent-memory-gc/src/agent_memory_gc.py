"""Offline agent memory garbage collector and compaction planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-agent-memory-gc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_memory_items",
        "description": "Score memory entries by recency decay, citations, goal links, and value per token.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "half_life_turns": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "plan_gc_compaction",
        "description": "Assign keep, summarize, or evict actions to fit memory within a strict token budget.",
        "inputSchema": {
            "type": "object",
            "required": ["items", "token_budget"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "token_budget": {"type": "integer"},
                "half_life_turns": {"type": "number", "default": 10.0},
                "summary_ratio": {"type": "number", "default": 0.25},
                "min_summary_score": {"type": "number", "default": 0.25},
            },
        },
    },
    {
        "name": "simulate_gc_rounds",
        "description": "Simulate multi-turn memory accumulation with automatic GC compaction sweeps.",
        "inputSchema": {
            "type": "object",
            "required": ["rounds", "token_budget"],
            "properties": {
                "rounds": {"type": "array", "items": {"type": "array"}},
                "token_budget": {"type": "integer"},
                "half_life_turns": {"type": "number", "default": 8.0},
                "summary_ratio": {"type": "number", "default": 0.25},
            },
        },
    },
    {
        "name": "audit_memory_pins",
        "description": "Detect over-pinned memory budgets and stale pinned entries with zero citations.",
        "inputSchema": {
            "type": "object",
            "required": ["items", "token_budget"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "token_budget": {"type": "integer"},
                "pin_budget_cap_pct": {"type": "number", "default": 40.0},
                "stale_age_turns": {"type": "integer", "default": 20},
            },
        },
    },
]


def _score_items(items: Any, half_life: float) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValueError("'items' must be a non-empty array.")
    if half_life <= 0:
        raise ValueError("'half_life_turns' must be > 0.")

    scored: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"Item at index {idx} must be an object.")
        mid = str(raw.get("id", f"mem_{idx + 1}")).strip()
        tokens = max(1, int(raw.get("tokens", 1)))
        age = max(0.0, float(raw.get("age_turns", 0.0)))
        citations = max(0, int(raw.get("citations", 0)))
        goal_linked = bool(raw.get("goal_linked", False))
        pinned = bool(raw.get("pinned", False))
        kind = str(raw.get("kind", "note")).strip().lower()

        recency = math.exp(-math.log(2.0) * age / half_life)
        cite_score = min(1.0, math.log1p(citations) / math.log1p(10.0))
        goal_bonus = 0.35 if goal_linked else 0.0
        kind_bonus = 0.1 if kind in ("constraint", "decision", "fact") else 0.0
        utility = min(1.5, 0.45 * recency + 0.35 * cite_score + goal_bonus + kind_bonus)
        if pinned:
            utility = max(utility, 1.5)
        density = utility / math.sqrt(tokens / 100.0)
        scored.append(
            {
                "id": mid,
                "tokens": tokens,
                "age_turns": age,
                "citations": citations,
                "goal_linked": goal_linked,
                "pinned": pinned,
                "kind": kind,
                "recency_factor": round(recency, 4),
                "utility_score": round(utility, 4),
                "value_density": round(density, 4),
            }
        )
    scored.sort(key=lambda r: (not r["pinned"], -r["value_density"], -r["utility_score"], r["id"]))
    return scored


def _compact_core(
    items: list[dict[str, Any]],
    token_budget: int,
    half_life: float,
    summary_ratio: float,
    min_summary_score: float,
) -> dict[str, Any]:
    if token_budget < 1:
        raise ValueError("'token_budget' must be >= 1.")
    if not (0.05 <= summary_ratio < 1.0):
        raise ValueError("'summary_ratio' must be within [0.05, 1.0).")

    ranked = _score_items(items, half_life)
    used = 0
    total_before = sum(r["tokens"] for r in ranked)
    actions: list[dict[str, Any]] = []
    kept_ids: list[str] = []
    summarized_ids: list[str] = []
    evicted_ids: list[str] = []
    pin_overflow = False

    for row in ranked:
        toks = row["tokens"]
        if row["pinned"]:
            used += toks
            kept_ids.append(row["id"])
            if used > token_budget:
                pin_overflow = True
            actions.append({"id": row["id"], "action": "keep", "reason": "pinned", "retained_tokens": toks, "saved_tokens": 0})
            continue

        if used + toks <= token_budget:
            used += toks
            kept_ids.append(row["id"])
            actions.append({"id": row["id"], "action": "keep", "reason": "fits_budget", "retained_tokens": toks, "saved_tokens": 0})
            continue

        comp_tokens = max(1, int(math.ceil(toks * summary_ratio)))
        if row["utility_score"] >= min_summary_score and used + comp_tokens <= token_budget:
            used += comp_tokens
            summarized_ids.append(row["id"])
            actions.append(
                {
                    "id": row["id"],
                    "action": "summarize",
                    "reason": "compressed_high_utility",
                    "retained_tokens": comp_tokens,
                    "saved_tokens": toks - comp_tokens,
                }
            )
        else:
            evicted_ids.append(row["id"])
            actions.append(
                {
                    "id": row["id"],
                    "action": "evict",
                    "reason": "over_budget_low_density",
                    "retained_tokens": 0,
                    "saved_tokens": toks,
                }
            )

    reclaimed = total_before - used
    return {
        "token_budget": token_budget,
        "tokens_before": total_before,
        "tokens_after": used,
        "tokens_reclaimed": reclaimed,
        "reclaim_pct": round((reclaimed / total_before) * 100.0, 2) if total_before > 0 else 0.0,
        "within_budget": used <= token_budget,
        "pin_overflow": pin_overflow,
        "kept_ids": kept_ids,
        "summarized_ids": summarized_ids,
        "evicted_ids": evicted_ids,
        "actions": actions,
    }


def _tool_score_memory_items(args: dict[str, Any]) -> dict[str, Any]:
    ranked = _score_items(args.get("items"), float(args.get("half_life_turns", 10.0)))
    return {"item_count": len(ranked), "total_tokens": sum(r["tokens"] for r in ranked), "items": ranked}


def _tool_plan_gc_compaction(args: dict[str, Any]) -> dict[str, Any]:
    return _compact_core(
        args.get("items"),
        int(args["token_budget"]),
        float(args.get("half_life_turns", 10.0)),
        float(args.get("summary_ratio", 0.25)),
        float(args.get("min_summary_score", 0.25)),
    )


def _tool_simulate_gc_rounds(args: dict[str, Any]) -> dict[str, Any]:
    rounds = args.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        raise ValueError("'rounds' must be a non-empty array of item lists.")
    budget = int(args["token_budget"])
    half_life = float(args.get("half_life_turns", 8.0))
    summary_ratio = float(args.get("summary_ratio", 0.25))

    live: list[dict[str, Any]] = []
    history_stats: list[dict[str, Any]] = []
    total_reclaimed = 0
    for r_idx, new_items in enumerate(rounds, start=1):
        if not isinstance(new_items, list):
            raise ValueError(f"Round {r_idx} must be an array of items.")
        for entry in live:
            entry["age_turns"] = float(entry.get("age_turns", 0.0)) + 1.0
        for entry in new_items:
            if isinstance(entry, dict):
                live.append(dict(entry))
        if not live:
            history_stats.append({"round": r_idx, "tokens_after": 0, "reclaimed": 0, "live_count": 0})
            continue
        plan = _compact_core(live, budget, half_life, summary_ratio, 0.25)
        total_reclaimed += plan["tokens_reclaimed"]
        action_map = {a["id"]: a for a in plan["actions"]}
        next_live: list[dict[str, Any]] = []
        for entry in live:
            eid = str(entry.get("id", ""))
            act = action_map.get(eid)
            if act is None or act["action"] == "evict":
                continue
            updated = dict(entry)
            if act["action"] == "summarize":
                updated["tokens"] = act["retained_tokens"]
            next_live.append(updated)
        live = next_live
        history_stats.append(
            {
                "round": r_idx,
                "tokens_before": plan["tokens_before"],
                "tokens_after": plan["tokens_after"],
                "reclaimed": plan["tokens_reclaimed"],
                "evicted_count": len(plan["evicted_ids"]),
                "summarized_count": len(plan["summarized_ids"]),
                "live_count": len(live),
            }
        )

    return {
        "round_count": len(rounds),
        "total_tokens_reclaimed": total_reclaimed,
        "final_live_count": len(live),
        "final_tokens": sum(int(e.get("tokens", 1)) for e in live),
        "rounds": history_stats,
    }


def _tool_audit_memory_pins(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    budget = int(args["token_budget"])
    if not isinstance(items, list) or budget < 1:
        raise ValueError("'items' array and positive 'token_budget' required.")
    cap_pct = float(args.get("pin_budget_cap_pct", 40.0))
    stale_age = int(args.get("stale_age_turns", 20))

    pinned = [i for i in items if isinstance(i, dict) and bool(i.get("pinned", False))]
    pin_tokens = sum(max(0, int(i.get("tokens", 0))) for i in pinned)
    pin_pct = (pin_tokens / budget) * 100.0
    stale_pins = [
        str(i.get("id", ""))
        for i in pinned
        if int(i.get("age_turns", 0)) >= stale_age and int(i.get("citations", 0)) == 0
    ]
    return {
        "pinned_count": len(pinned),
        "pinned_tokens": pin_tokens,
        "token_budget": budget,
        "pinned_budget_pct": round(pin_pct, 2),
        "over_pin_cap": pin_pct > cap_pct,
        "stale_pin_ids": stale_pins,
        "healthy": pin_pct <= cap_pct and not stale_pins,
    }


_DISPATCH = {
    "score_memory_items": _tool_score_memory_items,
    "plan_gc_compaction": _tool_plan_gc_compaction,
    "simulate_gc_rounds": _tool_simulate_gc_rounds,
    "audit_memory_pins": _tool_audit_memory_pins,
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
    parser = argparse.ArgumentParser(description="Agent Memory GC Planner CLI")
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
