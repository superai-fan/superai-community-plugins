"""Pure-stdlib multi-turn agent context-partition budget allocator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-mem-budget"

_PARTITIONS: tuple[str, ...] = ("system", "tools", "rag", "scratchpad", "history")

_PROFILES: dict[str, dict[str, float]] = {
    "chat": {"system": 0.12, "tools": 0.10, "rag": 0.18, "scratchpad": 0.10, "history": 0.50},
    "rag": {"system": 0.10, "tools": 0.08, "rag": 0.48, "scratchpad": 0.12, "history": 0.22},
    "coding": {"system": 0.12, "tools": 0.22, "rag": 0.28, "scratchpad": 0.18, "history": 0.20},
    "research": {"system": 0.10, "tools": 0.12, "rag": 0.42, "scratchpad": 0.20, "history": 0.16},
}

_BORROW_PRIORITY: tuple[str, ...] = ("system", "tools", "rag", "scratchpad", "history")
_DONOR_PRIORITY: tuple[str, ...] = ("scratchpad", "history", "rag", "tools", "system")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_budget",
        "description": "Compute token ceilings across system, tools, rag, scratchpad, and history partitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window_tokens": {"type": "integer"},
                "output_reserve": {"type": "integer"},
                "profile": {"type": "string", "enum": ["chat", "rag", "coding", "research"]},
                "weights": {"type": "object"},
                "min_floors": {"type": "object"},
            },
            "required": ["window_tokens"],
        },
    },
    {
        "name": "rebalance_usage",
        "description": "Rebalance actual partition usage via slack transfers and report trims or warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window_tokens": {"type": "integer"},
                "usage": {"type": "object"},
                "output_reserve": {"type": "integer"},
                "profile": {"type": "string", "enum": ["chat", "rag", "coding", "research"]},
                "weights": {"type": "object"},
                "allow_spill": {"type": "boolean"},
            },
            "required": ["window_tokens", "usage"],
        },
    },
    {
        "name": "simulate_turns",
        "description": "Simulate multi-turn partition growth and report compaction/eviction trigger turns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window_tokens": {"type": "integer"},
                "turns": {"type": "integer"},
                "output_reserve": {"type": "integer"},
                "system_tokens": {"type": "integer"},
                "tools_tokens": {"type": "integer"},
                "rag_tokens_per_turn": {"type": "integer"},
                "scratchpad_per_turn": {"type": "integer"},
                "history_per_turn": {"type": "integer"},
                "profile": {"type": "string", "enum": ["chat", "rag", "coding", "research"]},
            },
            "required": ["window_tokens", "turns"],
        },
    },
    {
        "name": "recommend_profile",
        "description": "Return recommended partition weight ratios for an agent workload archetype.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": ["chat", "rag", "coding", "research"]},
                "window_tokens": {"type": "integer"},
            },
        },
    },
]


def _resolve_weights(profile: str = "chat", weights: dict[str, Any] | None = None) -> dict[str, float]:
    if isinstance(weights, dict) and weights:
        raw = {p: max(0.0, float(weights.get(p, 0.0))) for p in _PARTITIONS}
    else:
        if profile not in _PROFILES:
            raise ValueError(f"profile must be one of {sorted(_PROFILES.keys())}")
        raw = dict(_PROFILES[profile])
    total = sum(raw.values())
    if total <= 0:
        raise ValueError("partition weights must sum to > 0")
    return {p: raw[p] / total for p in _PARTITIONS}


def allocate_budget(
    window_tokens: int,
    output_reserve: int | None = None,
    profile: str = "chat",
    weights: dict[str, Any] | None = None,
    min_floors: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Allocate a total context window across agent partitions with protected output reserve."""
    if window_tokens < 256:
        raise ValueError("window_tokens must be >= 256")
    reserve = int(output_reserve) if output_reserve is not None else max(256, int(window_tokens * 0.15))
    if reserve < 0 or reserve >= window_tokens:
        raise ValueError("output_reserve must be in [0, window_tokens)")

    usable = window_tokens - reserve
    norm_w = _resolve_weights(profile=profile, weights=weights)
    floors = {p: max(0, int((min_floors or {}).get(p, 0))) for p in _PARTITIONS}
    if sum(floors.values()) > usable:
        raise ValueError("sum of min_floors exceeds usable input tokens")

    alloc: dict[str, int] = {}
    used = 0
    for p in _PARTITIONS:
        target = max(floors[p], int(usable * norm_w[p]))
        alloc[p] = target
        used += target

    # Fix integer rounding drift or floor overrun by adjusting highest-share partition.
    diff = usable - used
    if diff != 0:
        target_p = max(_PARTITIONS, key=lambda p: (alloc[p] - floors[p], norm_w[p]))
        alloc[target_p] = max(floors[target_p], alloc[target_p] + diff)

    warnings: list[str] = []
    if reserve / window_tokens < 0.08:
        warnings.append("output_reserve is below 8% of window_tokens; long responses may truncate.")

    return {
        "window_tokens": window_tokens,
        "output_reserve": reserve,
        "usable_input_tokens": usable,
        "profile": profile if not weights else "custom",
        "weights": {p: round(norm_w[p], 4) for p in _PARTITIONS},
        "allocations": alloc,
        "warnings": warnings,
    }


def rebalance_usage(
    window_tokens: int,
    usage: dict[str, Any],
    output_reserve: int | None = None,
    profile: str = "chat",
    weights: dict[str, Any] | None = None,
    allow_spill: bool = True,
) -> dict[str, Any]:
    """Rebalance actual partition usage via donor-to-borrower slack transfers."""
    if not isinstance(usage, dict):
        raise ValueError("usage must be an object")
    plan = allocate_budget(window_tokens=window_tokens, output_reserve=output_reserve, profile=profile, weights=weights)
    caps = dict(plan["allocations"])
    actual = {p: max(0, int(usage.get(p, 0))) for p in _PARTITIONS}

    slack = {p: max(0, caps[p] - actual[p]) for p in _PARTITIONS}
    deficit = {p: max(0, actual[p] - caps[p]) for p in _PARTITIONS}
    transfers: list[dict[str, Any]] = []

    if allow_spill:
        for borrower in _BORROW_PRIORITY:
            need = deficit[borrower]
            if need <= 0:
                continue
            for donor in _DONOR_PRIORITY:
                if donor == borrower or slack[donor] <= 0:
                    continue
                move = min(need, slack[donor])
                slack[donor] -= move
                caps[donor] -= move
                caps[borrower] += move
                deficit[borrower] -= move
                need -= move
                transfers.append({"from": donor, "to": borrower, "tokens": move})
                if need <= 0:
                    break

    trims = {p: max(0, actual[p] - caps[p]) for p in _PARTITIONS if actual[p] > caps[p]}
    total_used = sum(actual.values())
    usable = plan["usable_input_tokens"]
    utilization_pct = round((total_used / usable * 100.0) if usable else 0.0, 2)

    warnings: list[str] = list(plan["warnings"])
    if total_used > usable:
        warnings.append(f"Total usage ({total_used}) exceeds usable window ({usable}) by {total_used - usable} tokens.")
    elif utilization_pct >= 85.0:
        warnings.append(f"Context utilization is high ({utilization_pct}%); consider compacting history or RAG.")
    if actual["tools"] > usable * 0.30:
        warnings.append("tools partition exceeds 30% of usable context; consider pruning TOOL_SPEC descriptions.")

    status = "over_budget" if trims else ("warning" if utilization_pct >= 85.0 else "ok")
    return {
        "status": status,
        "window_tokens": window_tokens,
        "output_reserve": plan["output_reserve"],
        "usable_input_tokens": usable,
        "total_used_tokens": total_used,
        "utilization_pct": utilization_pct,
        "effective_caps": caps,
        "actual_usage": actual,
        "transfers": transfers,
        "trims_needed": trims,
        "total_trim_tokens": sum(trims.values()),
        "warnings": warnings,
    }


def simulate_turns(
    window_tokens: int,
    turns: int,
    output_reserve: int | None = None,
    system_tokens: int = 800,
    tools_tokens: int = 1000,
    rag_tokens_per_turn: int = 400,
    scratchpad_per_turn: int = 200,
    history_per_turn: int = 350,
    profile: str = "chat",
) -> dict[str, Any]:
    """Simulate partition growth across turns and pinpoint compaction trigger turns."""
    if turns < 1:
        raise ValueError("turns must be >= 1")
    first_warn_turn: int | None = None
    first_overflow_turn: int | None = None
    timeline: list[dict[str, Any]] = []

    for t in range(1, turns + 1):
        usage = {
            "system": system_tokens,
            "tools": tools_tokens,
            "rag": rag_tokens_per_turn * t,
            "scratchpad": scratchpad_per_turn * t,
            "history": history_per_turn * t,
        }
        reb = rebalance_usage(window_tokens=window_tokens, usage=usage, output_reserve=output_reserve, profile=profile)
        if reb["status"] in ("warning", "over_budget") and first_warn_turn is None:
            first_warn_turn = t
        if reb["status"] == "over_budget" and first_overflow_turn is None:
            first_overflow_turn = t
        timeline.append({
            "turn": t,
            "total_used": reb["total_used_tokens"],
            "utilization_pct": reb["utilization_pct"],
            "status": reb["status"],
            "trim_tokens": reb["total_trim_tokens"],
        })

    return {
        "window_tokens": window_tokens,
        "turns_simulated": turns,
        "first_warning_turn": first_warn_turn,
        "first_overflow_turn": first_overflow_turn,
        "timeline": timeline,
    }


def recommend_profile(profile: str = "chat", window_tokens: int = 32000) -> dict[str, Any]:
    """Return recommended partition weights and example token caps for an archetype."""
    alloc = allocate_budget(window_tokens=window_tokens, profile=profile)
    return {"profile": profile, "available_profiles": sorted(_PROFILES.keys()), **alloc}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "allocate_budget":
            result = allocate_budget(**args)
        elif tool_name == "rebalance_usage":
            result = rebalance_usage(**args)
        elif tool_name == "simulate_turns":
            result = simulate_turns(**args)
        elif tool_name == "recommend_profile":
            result = recommend_profile(**args)
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Agent memory partition budget allocator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
