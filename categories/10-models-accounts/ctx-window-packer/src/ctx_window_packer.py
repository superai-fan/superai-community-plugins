"""Pure-stdlib greedy and knapsack-style context window packer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ctx-window-packer"

_SECTION_ORDER: tuple[str, ...] = (
    "system",
    "instructions",
    "tools",
    "retrieved",
    "history",
    "user",
)
_SECTION_RANK: dict[str, int] = {sec: idx for idx, sec in enumerate(_SECTION_ORDER)}
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_context",
        "description": "Pack candidate context items under a strict token budget with priorities, caps, and dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "budget": {"type": "integer", "description": "Total context window token limit."},
                "reserve_output": {"type": "integer", "description": "Tokens reserved for model output."},
                "overhead_per_item": {"type": "integer", "description": "Fixed framing token overhead per packed item."},
                "strategy": {"type": "string", "enum": ["greedy", "knapsack"]},
                "section_caps": {"type": "object", "description": "Optional per-section maximum token caps."},
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["budget", "items"],
        },
    },
    {
        "name": "estimate_items",
        "description": "Estimate token counts and section totals for candidate context items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "overhead_per_item": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "validate_dependencies",
        "description": "Validate depends_on references and detect dependency cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "simulate_budgets",
        "description": "Sweep multiple context budgets and compare utilization and retained priority value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "budgets": {"type": "array", "items": {"type": "integer"}},
                "items": {"type": "array", "items": {"type": "object"}},
                "reserve_output": {"type": "integer"},
                "strategy": {"type": "string", "enum": ["greedy", "knapsack"]},
                "section_caps": {"type": "object"},
            },
            "required": ["budgets", "items"],
        },
    },
    {
        "name": "format_packed_prompt",
        "description": "Render packed items from pack_context into ordered plain text or message entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packed": {"type": "array", "items": {"type": "object"}},
                "output_format": {"type": "string", "enum": ["text", "messages"]},
            },
            "required": ["packed"],
        },
    },
]


def estimate_tokens(text: str) -> int:
    """Estimate token count for mixed English and CJK text."""
    if not text:
        return 0
    chunks = _TOKEN_RE.findall(text)
    return max(1, math.ceil(len(chunks) * 0.85))


def _normalize_items(items: list[dict[str, Any]], overhead_per_item: int = 0) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("items must be a list of objects")
    if overhead_per_item < 0:
        raise ValueError("overhead_per_item must be >= 0")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError("each item must be an object")
        item_id = str(raw.get("id", f"item-{idx}")).strip()
        if not item_id:
            raise ValueError(f"item at index {idx} has an empty id")
        if item_id in seen_ids:
            raise ValueError(f"duplicate item id: '{item_id}'")
        seen_ids.add(item_id)

        section = str(raw.get("section", "retrieved")).strip().lower()
        content = str(raw.get("content", ""))
        raw_toks = raw.get("tokens")
        if raw_toks is None:
            base_tokens = estimate_tokens(content)
        else:
            base_tokens = int(raw_toks)
            if base_tokens < 0:
                raise ValueError(f"negative tokens on item '{item_id}'")
        effective_tokens = base_tokens + overhead_per_item
        priority = float(raw.get("priority", 1.0))
        if priority < 0:
            raise ValueError(f"negative priority on item '{item_id}'")
        deps_raw = raw.get("depends_on", [])
        if deps_raw is None:
            deps: list[str] = []
        elif isinstance(deps_raw, list):
            deps = [str(d) for d in deps_raw]
        else:
            raise ValueError(f"depends_on for '{item_id}' must be a list")

        normalized.append({
            "id": item_id,
            "section": section,
            "content": content,
            "base_tokens": base_tokens,
            "tokens": effective_tokens,
            "priority": priority,
            "pinned": bool(raw.get("pinned", False)),
            "depends_on": deps,
            "order": int(raw.get("order", idx)),
        })
    return normalized


def validate_dependencies(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Check for missing depends_on targets and circular dependencies."""
    norm = _normalize_items(items)
    known = {it["id"]: it for it in norm}
    missing: list[dict[str, str]] = []
    for it in norm:
        for dep in it["depends_on"]:
            if dep not in known:
                missing.append({"item_id": it["id"], "missing_dep": dep})

    # DFS cycle detection (0=unvisited, 1=visiting, 2=done).
    state: dict[str, int] = {}
    cycles: list[list[str]] = []
    stack: list[str] = []

    def _dfs(node_id: str) -> None:
        state[node_id] = 1
        stack.append(node_id)
        for dep in known[node_id]["depends_on"]:
            if dep not in known:
                continue
            st = state.get(dep, 0)
            if st == 1:
                idx = stack.index(dep)
                cycles.append(stack[idx:] + [dep])
            elif st == 0:
                _dfs(dep)
        stack.pop()
        state[node_id] = 2

    for node_id in known:
        if state.get(node_id, 0) == 0:
            _dfs(node_id)

    return {
        "valid": len(missing) == 0 and len(cycles) == 0,
        "missing_dependencies": missing,
        "cycles": cycles,
    }


def _can_add(
    item: dict[str, Any],
    used_tokens: int,
    available: int,
    section_used: dict[str, int],
    section_caps: dict[str, int],
) -> str | None:
    sec = item["section"]
    if sec in section_caps and section_used.get(sec, 0) + item["tokens"] > section_caps[sec]:
        return "section_cap_exceeded"
    if used_tokens + item["tokens"] > available:
        return "budget_exceeded"
    return None


def _knapsack_select(candidates: list[dict[str, Any]], capacity: int) -> set[str]:
    """Select optimal subset maximizing total priority within capacity via scaled 0/1 DP."""
    if capacity <= 0 or not candidates:
        return set()
    # Scale weights down if capacity is large to keep DP bounded and fast.
    scale = 1
    while capacity // scale > 1000:
        scale *= 2
    scaled_cap = capacity // scale
    weights = [max(0, math.ceil(c["tokens"] / scale)) for c in candidates]
    values = [c["priority"] for c in candidates]

    n = len(candidates)
    dp = [0.0] * (scaled_cap + 1)
    keep: list[list[bool]] = [[False] * (scaled_cap + 1) for _ in range(n)]

    for i in range(n):
        w = weights[i]
        v = values[i]
        if w > scaled_cap:
            continue
        for cap in range(scaled_cap, w - 1, -1):
            cand_val = dp[cap - w] + v
            if cand_val > dp[cap] + 1e-9:
                dp[cap] = cand_val
                keep[i][cap] = True

    chosen: set[str] = set()
    rem = scaled_cap
    for i in range(n - 1, -1, -1):
        if keep[i][rem]:
            chosen.add(candidates[i]["id"])
            rem -= weights[i]
    return chosen


def pack_context(
    budget: int,
    items: list[dict[str, Any]],
    reserve_output: int = 0,
    overhead_per_item: int = 0,
    strategy: str = "greedy",
    section_caps: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Pack candidate context items under strict budget, section caps, and dependencies."""
    if budget <= 0:
        raise ValueError("budget must be > 0")
    if reserve_output < 0:
        raise ValueError("reserve_output must be >= 0")
    if strategy not in ("greedy", "knapsack"):
        raise ValueError("strategy must be 'greedy' or 'knapsack'")

    available = budget - reserve_output
    if available < 0:
        raise ValueError("reserve_output exceeds budget")

    caps = {str(k).lower(): int(v) for k, v in (section_caps or {}).items()}
    for sec, cap in caps.items():
        if cap < 0:
            raise ValueError(f"negative section cap for '{sec}'")

    norm = _normalize_items(items, overhead_per_item=overhead_per_item)
    dep_check = validate_dependencies(items)
    if dep_check["cycles"]:
        raise ValueError(f"circular dependencies detected: {dep_check['cycles'][0]}")

    by_id = {it["id"]: it for it in norm}
    packed_ids: set[str] = set()
    dropped: dict[str, str] = {}
    used_tokens = 0
    section_used: dict[str, int] = {}

    def _try_pack(it: dict[str, Any]) -> bool:
        nonlocal used_tokens
        if it["id"] in packed_ids:
            return True
        missing = [d for d in it["depends_on"] if d not in by_id]
        if missing:
            dropped[it["id"]] = f"missing_dependency:{missing[0]}"
            return False
        unmet = [d for d in it["depends_on"] if d not in packed_ids]
        if unmet:
            dropped[it["id"]] = f"dependency_dropped:{unmet[0]}"
            return False
        reason = _can_add(it, used_tokens, available, section_used, caps)
        if reason is not None:
            dropped[it["id"]] = reason
            return False
        packed_ids.add(it["id"])
        used_tokens += it["tokens"]
        section_used[it["section"]] = section_used.get(it["section"], 0) + it["tokens"]
        dropped.pop(it["id"], None)
        return True

    # Phase 1: Pack pinned items first (and pull in their dependencies recursively).
    def _pack_with_deps(it: dict[str, Any]) -> bool:
        for dep in it["depends_on"]:
            if dep not in by_id:
                dropped[it["id"]] = f"missing_dependency:{dep}"
                return False
            if dep not in packed_ids and not _pack_with_deps(by_id[dep]):
                dropped[it["id"]] = f"dependency_dropped:{dep}"
                return False
        return _try_pack(it)

    pinned_items = sorted(
        [it for it in norm if it["pinned"]],
        key=lambda x: (_SECTION_RANK.get(x["section"], 99), -x["priority"], x["order"]),
    )
    for it in pinned_items:
        _pack_with_deps(it)

    # Phase 2: Pack optional items with chosen strategy.
    optional = [it for it in norm if it["id"] not in packed_ids and it["id"] not in dropped]
    if strategy == "knapsack":
        free_optional = [it for it in optional if not it["depends_on"] or all(d in packed_ids for d in it["depends_on"])]
        chosen_ids = _knapsack_select(free_optional, available - used_tokens)
        ordered_chosen = sorted(
            [it for it in free_optional if it["id"] in chosen_ids],
            key=lambda x: (-x["priority"], x["tokens"], x["order"]),
        )
        for it in ordered_chosen:
            _try_pack(it)
        # Try remaining dependents whose deps may now be satisfied.
        for it in sorted(optional, key=lambda x: (-(x["priority"] / max(1, x["tokens"])), x["order"])):
            if it["id"] not in packed_ids:
                _try_pack(it)
    else:
        pending = list(optional)
        progressed = True
        while pending and progressed:
            progressed = False
            pending.sort(key=lambda x: (-(x["priority"] / max(1, x["tokens"])), -x["priority"], x["tokens"], x["order"]))
            next_pending: list[dict[str, Any]] = []
            for it in pending:
                if any(d not in by_id for d in it["depends_on"]):
                    dropped[it["id"]] = f"missing_dependency:{next(d for d in it['depends_on'] if d not in by_id)}"
                    progressed = True
                    continue
                if all(d in packed_ids for d in it["depends_on"]):
                    _try_pack(it)
                    progressed = True
                else:
                    next_pending.append(it)
            pending = next_pending
        for it in pending:
            unmet = next((d for d in it["depends_on"] if d not in packed_ids), "unknown")
            dropped[it["id"]] = f"dependency_dropped:{unmet}"

    packed = sorted(
        [by_id[item_id] for item_id in packed_ids],
        key=lambda x: (_SECTION_RANK.get(x["section"], 99), x["order"]),
    )
    dropped_list = [
        {"id": it["id"], "section": it["section"], "tokens": it["tokens"], "priority": it["priority"], "reason": dropped.get(it["id"], "not_selected")}
        for it in norm
        if it["id"] not in packed_ids
    ]
    total_priority = sum(it["priority"] for it in packed)
    return {
        "strategy": strategy,
        "budget": budget,
        "reserve_output": reserve_output,
        "available_tokens": available,
        "used_tokens": used_tokens,
        "remaining_tokens": available - used_tokens,
        "utilization_pct": round((used_tokens / available * 100.0) if available > 0 else 0.0, 2),
        "retained_priority": round(total_priority, 4),
        "section_tokens": section_used,
        "packed_ids": [it["id"] for it in packed],
        "packed": packed,
        "dropped_count": len(dropped_list),
        "dropped": dropped_list,
    }


def estimate_items(items: list[dict[str, Any]], overhead_per_item: int = 0) -> dict[str, Any]:
    """Estimate tokens per item and aggregate by section."""
    norm = _normalize_items(items, overhead_per_item=overhead_per_item)
    by_section: dict[str, int] = {}
    total = 0
    for it in norm:
        by_section[it["section"]] = by_section.get(it["section"], 0) + it["tokens"]
        total += it["tokens"]
    return {
        "item_count": len(norm),
        "total_tokens": total,
        "section_tokens": by_section,
        "items": [{"id": it["id"], "section": it["section"], "tokens": it["tokens"], "pinned": it["pinned"]} for it in norm],
    }


def simulate_budgets(
    budgets: list[int],
    items: list[dict[str, Any]],
    reserve_output: int = 0,
    strategy: str = "greedy",
    section_caps: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Sweep multiple token budgets and summarize packing efficiency."""
    if not isinstance(budgets, list) or not budgets:
        raise ValueError("budgets must be a non-empty list of integers")
    results: list[dict[str, Any]] = []
    for b in budgets:
        packed = pack_context(
            budget=int(b),
            items=items,
            reserve_output=reserve_output,
            strategy=strategy,
            section_caps=section_caps,
        )
        results.append({
            "budget": int(b),
            "available_tokens": packed["available_tokens"],
            "used_tokens": packed["used_tokens"],
            "utilization_pct": packed["utilization_pct"],
            "packed_count": len(packed["packed_ids"]),
            "dropped_count": packed["dropped_count"],
            "retained_priority": packed["retained_priority"],
        })
    return {"strategy": strategy, "scenarios": results}


def format_packed_prompt(packed: list[dict[str, Any]], output_format: str = "text") -> dict[str, Any]:
    """Render packed items into ordered text or message entries."""
    if not isinstance(packed, list):
        raise ValueError("packed must be a list of item dicts")
    if output_format not in ("text", "messages"):
        raise ValueError("output_format must be 'text' or 'messages'")
    ordered = sorted(
        packed,
        key=lambda x: (_SECTION_RANK.get(str(x.get("section", "retrieved")).lower(), 99), int(x.get("order", 0))),
    )
    if output_format == "messages":
        msgs = []
        for it in ordered:
            sec = str(it.get("section", "retrieved")).lower()
            role = "system" if sec in ("system", "instructions") else ("user" if sec == "user" else "assistant")
            msgs.append({"role": role, "section": sec, "id": it.get("id", ""), "content": str(it.get("content", ""))})
        return {"output_format": "messages", "count": len(msgs), "messages": msgs}

    blocks = [f"[{str(it.get('section', 'retrieved')).upper()}:{it.get('id', '')}]\n{it.get('content', '')}" for it in ordered]
    return {"output_format": "text", "count": len(blocks), "text": "\n\n".join(blocks)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "pack_context":
            result = pack_context(
                budget=int(args["budget"]),
                items=args["items"],
                reserve_output=int(args.get("reserve_output", 0)),
                overhead_per_item=int(args.get("overhead_per_item", 0)),
                strategy=str(args.get("strategy", "greedy")),
                section_caps=args.get("section_caps"),
            )
        elif tool_name == "estimate_items":
            result = estimate_items(args["items"], overhead_per_item=int(args.get("overhead_per_item", 0)))
        elif tool_name == "validate_dependencies":
            result = validate_dependencies(args["items"])
        elif tool_name == "simulate_budgets":
            result = simulate_budgets(
                budgets=args["budgets"],
                items=args["items"],
                reserve_output=int(args.get("reserve_output", 0)),
                strategy=str(args.get("strategy", "greedy")),
                section_caps=args.get("section_caps"),
            )
        elif tool_name == "format_packed_prompt":
            result = format_packed_prompt(args["packed"], output_format=str(args.get("output_format", "text")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Greedy & knapsack context window packer")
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
