"""Distance-aware context-position and chunk-reordering planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rope-pos-budget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_attention_curve",
        "description": "Compute positional attention-decay weights across context slots for a chosen curve profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_slots": {"type": "integer", "default": 8},
                "profile": {"type": "string", "default": "u_shaped"},
                "decay_rate": {"type": "number", "default": 2.4},
                "trough_floor": {"type": "number", "default": 0.25},
                "rope_base": {"type": "number", "default": 10000.0},
            },
        },
    },
    {
        "name": "reorder_for_recall",
        "description": "Reorder passages to place high-salience items at peak head/tail attention anchors.",
        "parameters": {
            "type": "object",
            "properties": {
                "passages": {"type": "array", "description": "List of {id, salience, tokens, pinned_slot?} objects."},
                "profile": {"type": "string", "default": "u_shaped"},
                "decay_rate": {"type": "number", "default": 2.4},
                "trough_floor": {"type": "number", "default": 0.25},
            },
            "required": ["passages"],
        },
    },
    {
        "name": "allocate_token_budget",
        "description": "Select and position passages under a strict max_tokens ceiling to maximize recall score.",
        "parameters": {
            "type": "object",
            "properties": {
                "passages": {"type": "array"},
                "max_tokens": {"type": "integer"},
                "profile": {"type": "string", "default": "u_shaped"},
            },
            "required": ["passages", "max_tokens"],
        },
    },
    {
        "name": "compare_orderings",
        "description": "Compare original, salience_desc, recency_asc, and u_anchor_optimal layouts.",
        "parameters": {
            "type": "object",
            "properties": {
                "passages": {"type": "array"},
                "profile": {"type": "string", "default": "u_shaped"},
            },
            "required": ["passages"],
        },
    },
    {
        "name": "audit_lost_in_middle",
        "description": "Identify high-salience passages buried in low-attention middle slots and recommend swaps.",
        "parameters": {
            "type": "object",
            "properties": {
                "passages": {"type": "array"},
                "profile": {"type": "string", "default": "u_shaped"},
                "salience_threshold": {"type": "number", "default": 0.65},
                "attention_threshold": {"type": "number", "default": 0.55},
            },
            "required": ["passages"],
        },
    },
]


def _normalize_passages(raw_list: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list) or not raw_list:
        raise ValueError("passages must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(raw_list):
        if not isinstance(item, dict):
            raise ValueError(f"passages[{idx}] must be an object")
        pid = str(item.get("id", f"p_{idx}")).strip()
        if not pid or pid in seen:
            raise ValueError(f"invalid or duplicate passage id at index {idx}")
        seen.add(pid)
        salience = float(item.get("salience", 0.5))
        if salience < 0.0:
            raise ValueError(f"passages[{idx}].salience must be >= 0")
        tokens = int(item.get("tokens", max(1, len(str(item.get("text", "")).split()) * 2 or 64)))
        if tokens <= 0:
            raise ValueError(f"passages[{idx}].tokens must be positive")
        pinned_slot = item.get("pinned_slot")
        if pinned_slot is not None:
            pinned_slot = int(pinned_slot)
        normalized.append({
            "id": pid,
            "salience": round(salience, 4),
            "tokens": tokens,
            "pinned_slot": pinned_slot,
            "tag": str(item.get("tag", "")),
        })
    return normalized


def _compute_curve(
    num_slots: int,
    profile: str = "u_shaped",
    decay_rate: float = 2.4,
    trough_floor: float = 0.25,
    rope_base: float = 10000.0,
) -> list[float]:
    if num_slots <= 0:
        raise ValueError("num_slots must be positive")
    if num_slots == 1:
        return [1.0]
    floor = max(0.01, min(0.95, float(trough_floor)))
    weights: list[float] = []
    for i in range(num_slots):
        u = i / float(num_slots - 1)  # 0.0 = head (oldest), 1.0 = tail (most recent)
        if profile == "u_shaped":
            dist_from_edge = min(u, 1.0 - u) * 2.0  # 0 at edges, 1 at center
            w = floor + (1.0 - floor) * math.exp(-decay_rate * dist_from_edge)
            if u > 0.5:
                w = min(1.0, w + 0.04 * (u - 0.5))
        elif profile == "recency_bias":
            w = floor + (1.0 - floor) * math.pow(u, max(0.5, decay_rate * 0.6))
        elif profile == "primacy_bias":
            w = floor + (1.0 - floor) * math.pow(1.0 - u, max(0.5, decay_rate * 0.6))
        elif profile == "rope_decay":
            # Distance from the query at the tail using log-scaled RoPE cosine envelope.
            rel_dist = (num_slots - 1 - i) / float(num_slots - 1)
            theta = rel_dist * math.pi * 0.5 * (1.0 + math.log10(max(10.0, rope_base)) / 8.0)
            decay = math.exp(-decay_rate * 0.5 * rel_dist)
            primacy_bump = 0.18 * math.exp(-6.0 * u)
            w = max(floor, min(1.0, decay * (0.6 + 0.4 * math.cos(min(theta, math.pi * 0.48))) + primacy_bump))
        else:
            raise ValueError("profile must be 'u_shaped', 'recency_bias', 'primacy_bias', or 'rope_decay'")
        weights.append(round(w, 4))
    return weights


def _score_layout(order: list[dict[str, Any]], curve: list[float]) -> float:
    if not order:
        return 0.0
    total_sal = sum(p["salience"] for p in order)
    if total_sal <= 0.0:
        return 0.0
    weighted = sum(p["salience"] * curve[i] for i, p in enumerate(order))
    return round(weighted / total_sal, 4)


def _optimal_place(passages: list[dict[str, Any]], curve: list[float]) -> list[dict[str, Any]]:
    n = len(passages)
    slots: list[dict[str, Any] | None] = [None] * n
    free_items: list[dict[str, Any]] = []
    for p in passages:
        ps = p.get("pinned_slot")
        if ps is not None and 0 <= ps < n and slots[ps] is None:
            slots[ps] = p
        else:
            free_items.append(p)
    free_slot_indices = [i for i in range(n) if slots[i] is None]
    # Pair highest-attention free slots with highest-salience free passages (rearrangement inequality).
    free_slot_indices.sort(key=lambda idx: (-curve[idx], -idx))
    free_items.sort(key=lambda p: (-p["salience"], p["id"]))
    for s_idx, item in zip(free_slot_indices, free_items):
        slots[s_idx] = item
    return [item for item in slots if item is not None]


def _tool_model_attention_curve(args: dict[str, Any]) -> dict[str, Any]:
    num_slots = int(args.get("num_slots", 8))
    profile = str(args.get("profile", "u_shaped"))
    decay_rate = float(args.get("decay_rate", 2.4))
    trough_floor = float(args.get("trough_floor", 0.25))
    rope_base = float(args.get("rope_base", 10000.0))
    weights = _compute_curve(num_slots, profile, decay_rate, trough_floor, rope_base)
    peak_w = max(weights)
    min_w = min(weights)
    return {
        "num_slots": num_slots,
        "profile": profile,
        "weights": weights,
        "peak_slot": weights.index(peak_w),
        "trough_slot": weights.index(min_w),
        "peak_to_trough_ratio": round(peak_w / max(0.001, min_w), 4),
    }


def _tool_reorder_for_recall(args: dict[str, Any]) -> dict[str, Any]:
    passages = _normalize_passages(args.get("passages"))
    profile = str(args.get("profile", "u_shaped"))
    curve = _compute_curve(
        len(passages),
        profile,
        float(args.get("decay_rate", 2.4)),
        float(args.get("trough_floor", 0.25)),
    )
    orig_score = _score_layout(passages, curve)
    ordered = _optimal_place(passages, curve)
    opt_score = _score_layout(ordered, curve)
    lift_pct = round(((opt_score - orig_score) / max(0.0001, orig_score)) * 100.0, 2) if orig_score else 0.0
    placement = [
        {"slot": i, "id": p["id"], "salience": p["salience"], "attention_weight": curve[i], "tokens": p["tokens"]}
        for i, p in enumerate(ordered)
    ]
    return {
        "profile": profile,
        "original_recall_score": orig_score,
        "optimized_recall_score": opt_score,
        "lift_pct": lift_pct,
        "ordered_ids": [p["id"] for p in ordered],
        "placement": placement,
    }


def _tool_allocate_token_budget(args: dict[str, Any]) -> dict[str, Any]:
    passages = _normalize_passages(args.get("passages"))
    max_tokens = int(args.get("max_tokens", 0))
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    profile = str(args.get("profile", "u_shaped"))

    # Select passages by salience-per-token density (respecting pinned items first).
    ranked = sorted(passages, key=lambda p: (0 if p["pinned_slot"] is not None else 1, -(p["salience"] / p["tokens"]), -p["salience"]))
    selected: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    used = 0
    for p in ranked:
        if used + p["tokens"] <= max_tokens:
            selected.append(p)
            used += p["tokens"]
        else:
            dropped.append(p)

    curve = _compute_curve(len(selected), profile) if selected else []
    ordered = _optimal_place(selected, curve) if selected else []
    score = _score_layout(ordered, curve) if selected else 0.0
    return {
        "max_tokens": max_tokens,
        "used_tokens": used,
        "utilization": round(used / float(max_tokens), 4),
        "selected_count": len(ordered),
        "dropped_count": len(dropped),
        "recall_score": score,
        "ordered_ids": [p["id"] for p in ordered],
        "dropped_ids": [p["id"] for p in dropped],
    }


def _tool_compare_orderings(args: dict[str, Any]) -> dict[str, Any]:
    passages = _normalize_passages(args.get("passages"))
    profile = str(args.get("profile", "u_shaped"))
    curve = _compute_curve(len(passages), profile)

    layouts = {
        "original": list(passages),
        "salience_desc": sorted(passages, key=lambda p: (-p["salience"], p["id"])),
        "recency_asc": sorted(passages, key=lambda p: (p["salience"], p["id"])),
        "u_anchor_optimal": _optimal_place(passages, curve),
    }
    rows = []
    for name, seq in layouts.items():
        rows.append({
            "strategy": name,
            "recall_score": _score_layout(seq, curve),
            "ordered_ids": [p["id"] for p in seq],
        })
    rows.sort(key=lambda r: (-r["recall_score"], r["strategy"]))
    return {"profile": profile, "winner": rows[0]["strategy"], "results": rows}


def _tool_audit_lost_in_middle(args: dict[str, Any]) -> dict[str, Any]:
    passages = _normalize_passages(args.get("passages"))
    profile = str(args.get("profile", "u_shaped"))
    sal_th = float(args.get("salience_threshold", 0.65))
    att_th = float(args.get("attention_threshold", 0.55))
    curve = _compute_curve(len(passages), profile)

    trapped = []
    for i, p in enumerate(passages):
        if p["salience"] >= sal_th and curve[i] < att_th:
            trapped.append({
                "slot": i,
                "id": p["id"],
                "salience": p["salience"],
                "attention_weight": curve[i],
                "recommendation": "promote_to_head_or_tail_anchor",
            })
    orig_score = _score_layout(passages, curve)
    opt_score = _score_layout(_optimal_place(passages, curve), curve)
    return {
        "profile": profile,
        "passage_count": len(passages),
        "trapped_count": len(trapped),
        "original_recall_score": orig_score,
        "optimal_recall_score": opt_score,
        "recoverable_gain": round(opt_score - orig_score, 4),
        "trapped_passages": trapped,
    }


_HANDLERS = {
    "model_attention_curve": _tool_model_attention_curve,
    "reorder_for_recall": _tool_reorder_for_recall,
    "allocate_token_budget": _tool_allocate_token_budget,
    "compare_orderings": _tool_compare_orderings,
    "audit_lost_in_middle": _tool_audit_lost_in_middle,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RoPE Position Budget Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
