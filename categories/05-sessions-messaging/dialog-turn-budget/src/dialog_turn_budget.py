"""Pure-stdlib bilingual conversation token estimator, tool-pair validator, and budget trimmer."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dialog-turn-budget"

STRATEGIES: tuple[str, ...] = (
    "sliding_window",
    "keep_pinned_head",
    "priority_score",
    "tool_pair_safe",
)

_DEFAULT_OVERHEAD: dict[str, int] = {
    "per_message": 4,
    "per_name": 1,
    "per_tool_call": 6,
    "reply_priming": 3,
}

_CJK_RE = re.compile(
    r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff00-\uffef]"
)
_QUESTION_HINT_RE = re.compile(r"[?？]|\b(?:how|what|why|when|where|can you|please|must|require|constraint)\b|请问|如何|为什么|必须|要求", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_tokens",
        "description": "Estimate bilingual CJK/Latin token usage across conversation messages with role and tool overhead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "model_overhead": {"type": "object"},
                "chars_per_latin_token": {"type": "number"},
                "chars_per_cjk_token": {"type": "number"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "validate_tool_pairs",
        "description": "Check assistant tool_calls and tool result pairing invariants across a conversation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "plan_turn_budget",
        "description": "Simulate budget trimming without mutating input and return projected telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "max_tokens": {"type": "integer"},
                "reserve_output_tokens": {"type": "integer"},
                "strategy": {"type": "string", "enum": list(STRATEGIES)},
                "keep_recent": {"type": "integer"},
                "preserve_system": {"type": "boolean"},
                "model_overhead": {"type": "object"},
            },
            "required": ["messages", "max_tokens"],
        },
    },
    {
        "name": "trim_conversation",
        "description": "Trim a conversation to fit a token budget while protecting system and tool-pair invariants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "max_tokens": {"type": "integer"},
                "reserve_output_tokens": {"type": "integer"},
                "strategy": {"type": "string", "enum": list(STRATEGIES)},
                "keep_recent": {"type": "integer"},
                "preserve_system": {"type": "boolean"},
                "model_overhead": {"type": "object"},
            },
            "required": ["messages", "max_tokens"],
        },
    },
    {
        "name": "compare_strategies",
        "description": "Run all four truncation strategies on the same budget and recommend the best fit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "max_tokens": {"type": "integer"},
                "reserve_output_tokens": {"type": "integer"},
                "keep_recent": {"type": "integer"},
                "preserve_system": {"type": "boolean"},
                "model_overhead": {"type": "object"},
            },
            "required": ["messages", "max_tokens"],
        },
    },
]


def _resolve_overhead(model_overhead: dict[str, Any] | None) -> dict[str, int]:
    merged = dict(_DEFAULT_OVERHEAD)
    if model_overhead is None:
        return merged
    if not isinstance(model_overhead, dict):
        raise ValueError("model_overhead must be an object")
    for key in _DEFAULT_OVERHEAD:
        if key in model_overhead:
            val = int(model_overhead[key])
            if val < 0:
                raise ValueError(f"model_overhead.{key} must be >= 0")
            merged[key] = val
    return merged


def _validate_messages(messages: Any) -> list[dict[str, Any]]:
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of message objects")
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict) or "role" not in msg:
            raise ValueError(f"message at index {idx} must be an object containing 'role'")
    return messages


def _extract_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif item.get("type") in ("image_url", "image"):
                    parts.append(" " * 200)
                else:
                    parts.append(json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return " ".join(parts)
    if isinstance(content, dict):
        return json.dumps(content, ensure_ascii=False)
    return str(content)


def _estimate_text_tokens(
    text: str,
    chars_per_latin_token: float = 4.0,
    chars_per_cjk_token: float = 1.6,
) -> tuple[int, int, int]:
    if not text:
        return 0, 0, 0
    cjk_matches = _CJK_RE.findall(text)
    cjk_chars = len(cjk_matches)
    other_text = _CJK_RE.sub("", text)
    latin_chars = len(other_text.strip())
    if cjk_chars == 0 and latin_chars == 0:
        return 0, 0, 0
    tokens = math.ceil((cjk_chars / chars_per_cjk_token) + (latin_chars / chars_per_latin_token))
    return max(1, tokens), cjk_chars, latin_chars


def estimate_tokens(
    messages: list[dict[str, Any]],
    model_overhead: dict[str, Any] | None = None,
    chars_per_latin_token: float = 4.0,
    chars_per_cjk_token: float = 1.6,
) -> dict[str, Any]:
    """Estimate bilingual token usage with role, name, and tool-call overhead."""
    msgs = _validate_messages(messages)
    if chars_per_latin_token <= 0 or chars_per_cjk_token <= 0:
        raise ValueError("chars_per_*_token ratios must be positive")
    overhead = _resolve_overhead(model_overhead)

    per_turn: list[dict[str, Any]] = []
    total_content = 0
    total_overhead = 0
    total_cjk = 0
    total_latin = 0
    tool_pair_count = 0

    for idx, msg in enumerate(msgs):
        text = _extract_text(msg.get("content"))
        c_toks, cjk_n, latin_n = _estimate_text_tokens(text, chars_per_latin_token, chars_per_cjk_token)
        msg_overhead = overhead["per_message"]
        if msg.get("name"):
            name_toks, n_cjk, n_latin = _estimate_text_tokens(str(msg["name"]), chars_per_latin_token, chars_per_cjk_token)
            c_toks += name_toks
            cjk_n += n_cjk
            latin_n += n_latin
            msg_overhead += overhead["per_name"]
        tool_calls = msg.get("tool_calls")
        if isinstance(tool_calls, list) and tool_calls:
            tool_pair_count += len(tool_calls)
            tc_json = json.dumps(tool_calls, ensure_ascii=False)
            tc_toks, tc_cjk, tc_latin = _estimate_text_tokens(tc_json, chars_per_latin_token, chars_per_cjk_token)
            c_toks += tc_toks
            cjk_n += tc_cjk
            latin_n += tc_latin
            msg_overhead += overhead["per_tool_call"] * len(tool_calls)
        if msg.get("role") == "tool" and msg.get("tool_call_id"):
            id_toks, id_cjk, id_latin = _estimate_text_tokens(str(msg["tool_call_id"]), chars_per_latin_token, chars_per_cjk_token)
            c_toks += id_toks
            cjk_n += id_cjk
            latin_n += id_latin

        total_content += c_toks
        total_overhead += msg_overhead
        total_cjk += cjk_n
        total_latin += latin_n
        per_turn.append({
            "index": idx,
            "role": str(msg.get("role")),
            "content_tokens": c_toks,
            "overhead_tokens": msg_overhead,
            "total_tokens": c_toks + msg_overhead,
            "cjk_chars": cjk_n,
            "latin_chars": latin_n,
        })

    reply_overhead = overhead["reply_priming"] if msgs else 0
    return {
        "turn_count": len(msgs),
        "content_tokens": total_content,
        "overhead_tokens": total_overhead,
        "reply_overhead": reply_overhead,
        "total_tokens": total_content + total_overhead + reply_overhead,
        "cjk_chars": total_cjk,
        "latin_chars": total_latin,
        "tool_call_count": tool_pair_count,
        "per_turn": per_turn,
    }


def validate_tool_pairs(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate assistant tool_calls and tool result pairing invariants."""
    msgs = _validate_messages(messages)
    pending: dict[str, int] = {}
    seen_call_ids: set[str] = set()
    duplicate_call_ids: list[str] = []
    orphan_tool_results: list[dict[str, Any]] = []
    out_of_order_results: list[dict[str, Any]] = []
    pair_groups: list[dict[str, Any]] = []
    active_group: dict[str, Any] | None = None
    complete_pairs = 0

    for idx, msg in enumerate(msgs):
        role = str(msg.get("role"))
        tool_calls = msg.get("tool_calls")
        if role == "assistant" and isinstance(tool_calls, list) and tool_calls:
            call_ids: list[str] = []
            for tc in tool_calls:
                cid = str(tc.get("id", "")) if isinstance(tc, dict) else ""
                if not cid:
                    continue
                if cid in seen_call_ids:
                    duplicate_call_ids.append(cid)
                seen_call_ids.add(cid)
                pending[cid] = idx
                call_ids.append(cid)
            active_group = {"assistant_index": idx, "call_ids": call_ids, "result_indices": []}
            pair_groups.append(active_group)
        elif role == "tool":
            cid = str(msg.get("tool_call_id", ""))
            if not cid or cid not in pending:
                orphan_tool_results.append({"index": idx, "tool_call_id": cid or None})
                continue
            call_idx = pending.pop(cid)
            if active_group is None or active_group["assistant_index"] != call_idx:
                out_of_order_results.append({"index": idx, "tool_call_id": cid, "call_index": call_idx})
            else:
                active_group["result_indices"].append(idx)
            complete_pairs += 1
        else:
            active_group = None

    orphan_tool_calls = [
        {"index": call_idx, "tool_call_id": cid}
        for cid, call_idx in pending.items()
    ]
    valid = not orphan_tool_calls and not orphan_tool_results and not duplicate_call_ids and not out_of_order_results
    return {
        "valid": valid,
        "complete_pairs": complete_pairs,
        "orphan_tool_calls": orphan_tool_calls,
        "orphan_tool_results": orphan_tool_results,
        "duplicate_call_ids": duplicate_call_ids,
        "out_of_order_results": out_of_order_results,
        "pair_groups": pair_groups,
    }


def _build_atomic_units(messages: list[dict[str, Any]]) -> list[list[int]]:
    """Group assistant tool_calls with their matching subsequent tool result messages."""
    units: list[list[int]] = []
    idx = 0
    total = len(messages)
    while idx < total:
        msg = messages[idx]
        role = str(msg.get("role"))
        tool_calls = msg.get("tool_calls")
        if role == "assistant" and isinstance(tool_calls, list) and tool_calls:
            expected_ids = {
                str(tc.get("id")) for tc in tool_calls
                if isinstance(tc, dict) and tc.get("id")
            }
            group = [idx]
            probe = idx + 1
            while probe < total and messages[probe].get("role") == "tool":
                cid = str(messages[probe].get("tool_call_id", ""))
                if not expected_ids or cid in expected_ids:
                    group.append(probe)
                    expected_ids.discard(cid)
                    probe += 1
                else:
                    break
            units.append(group)
            idx = probe
        else:
            units.append([idx])
            idx += 1
    return units


def _turn_priority(msg: dict[str, Any], index: int, total: int) -> float:
    score = 1.0
    if msg.get("pinned"):
        score += 100.0
    if "priority" in msg:
        try:
            score += float(msg["priority"]) * 10.0
        except (TypeError, ValueError):
            pass
    role = str(msg.get("role"))
    text = _extract_text(msg.get("content"))
    if role == "user":
        score += 4.0
        if _QUESTION_HINT_RE.search(text):
            score += 2.5
    elif role == "assistant":
        score += 3.0 if not msg.get("tool_calls") else 1.5
    elif role == "tool":
        score += 0.5
    recency_bonus = (index / max(1, total - 1)) * 3.0
    return score + recency_bonus


def _select_indices(
    messages: list[dict[str, Any]],
    effective_budget: int,
    strategy: str,
    keep_recent: int,
    preserve_system: bool,
    overhead: dict[str, int],
) -> tuple[list[int], list[str]]:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'; expected one of {STRATEGIES}")
    warnings: list[str] = []
    if not messages:
        return [], warnings

    est = estimate_tokens(messages, model_overhead=overhead)
    turn_tokens = [t["total_tokens"] for t in est["per_turn"]]
    reply_cost = overhead["reply_priming"]

    def cost_of(indices: set[int]) -> int:
        if not indices:
            return 0
        return sum(turn_tokens[i] for i in indices) + reply_cost

    system_indices = {i for i, m in enumerate(messages) if m.get("role") == "system"} if preserve_system else set()
    kept: set[int] = set(system_indices)

    if cost_of(kept) > effective_budget:
        warnings.append("system_messages_exceed_budget")

    non_system_units = [
        unit for unit in _build_atomic_units(messages)
        if not any(i in system_indices for i in unit)
    ]

    if not non_system_units:
        return sorted(kept), warnings

    def unit_cost(unit: list[int]) -> int:
        return sum(turn_tokens[i] for i in unit)

    if strategy == "sliding_window":
        for unit in reversed(non_system_units):
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
            else:
                break
    elif strategy == "tool_pair_safe":
        pinned_units = [u for u in non_system_units if any(messages[i].get("pinned") for i in u)]
        other_units = [u for u in non_system_units if not any(messages[i].get("pinned") for i in u)]
        for unit in pinned_units:
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
            else:
                warnings.append(f"pinned_unit_dropped:{unit}")
        for unit in reversed(other_units):
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
    elif strategy == "keep_pinned_head":
        anchor_units: list[list[int]] = []
        remaining_units: list[list[int]] = []
        head_taken = False
        for unit in non_system_units:
            is_pinned = any(messages[i].get("pinned") for i in unit)
            if is_pinned or not head_taken:
                anchor_units.append(unit)
                head_taken = True
            else:
                remaining_units.append(unit)
        for unit in anchor_units:
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
            else:
                warnings.append(f"anchor_unit_dropped:{unit}")
        for unit in reversed(remaining_units):
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
            else:
                break
    elif strategy == "priority_score":
        recent_count = max(0, keep_recent)
        recent_units = non_system_units[-recent_count:] if recent_count > 0 else []
        middle_units = non_system_units[:-recent_count] if recent_count > 0 else list(non_system_units)
        for unit in reversed(recent_units):
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)
            else:
                warnings.append(f"recent_unit_dropped:{unit}")
        scored = sorted(
            middle_units,
            key=lambda u: max(_turn_priority(messages[i], i, len(messages)) for i in u),
            reverse=True,
        )
        for unit in scored:
            if cost_of(kept) + unit_cost(unit) <= effective_budget:
                kept.update(unit)

    keep_indices = sorted(kept)
    if not keep_indices and non_system_units:
        warnings.append("no_messages_fit_budget")
    return keep_indices, warnings


def _build_telemetry(
    messages: list[dict[str, Any]],
    trimmed: list[dict[str, Any]],
    effective_budget: int,
    strategy: str,
    overhead: dict[str, int],
    warnings: list[str],
) -> dict[str, Any]:
    before = estimate_tokens(messages, model_overhead=overhead)["total_tokens"]
    after = estimate_tokens(trimmed, model_overhead=overhead)["total_tokens"]
    pair_check = validate_tool_pairs(trimmed)
    saved = max(0, before - after)
    ratio = round(saved / before, 4) if before > 0 else 0.0
    return {
        "strategy": strategy,
        "effective_budget": effective_budget,
        "tokens_before": before,
        "tokens_after": after,
        "tokens_saved": saved,
        "savings_ratio": ratio,
        "turns_before": len(messages),
        "turns_after": len(trimmed),
        "dropped_count": len(messages) - len(trimmed),
        "preserved_system_count": sum(1 for m in trimmed if m.get("role") == "system"),
        "preserved_tool_pairs": pair_check["complete_pairs"],
        "tool_pairs_valid": pair_check["valid"],
        "truncated_to_fit": after <= effective_budget,
        "warnings": warnings,
    }


def plan_turn_budget(
    messages: list[dict[str, Any]],
    max_tokens: int,
    reserve_output_tokens: int = 0,
    strategy: str = "tool_pair_safe",
    keep_recent: int = 2,
    preserve_system: bool = True,
    model_overhead: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Plan conversation compaction without mutating input messages."""
    msgs = _validate_messages(messages)
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if reserve_output_tokens < 0 or reserve_output_tokens >= max_tokens:
        raise ValueError("reserve_output_tokens must be >= 0 and < max_tokens")
    overhead = _resolve_overhead(model_overhead)
    effective_budget = max_tokens - reserve_output_tokens
    current = estimate_tokens(msgs, model_overhead=overhead)["total_tokens"]
    keep_indices, warnings = _select_indices(msgs, effective_budget, strategy, keep_recent, preserve_system, overhead)
    drop_indices = [i for i in range(len(msgs)) if i not in set(keep_indices)]
    projected_msgs = [msgs[i] for i in keep_indices]
    projected = estimate_tokens(projected_msgs, model_overhead=overhead)["total_tokens"]
    return {
        "strategy": strategy,
        "max_tokens": max_tokens,
        "reserve_output_tokens": reserve_output_tokens,
        "effective_budget": effective_budget,
        "current_tokens": current,
        "projected_tokens": projected,
        "overflow_tokens": max(0, current - effective_budget),
        "utilization_ratio": round(projected / effective_budget, 4) if effective_budget else 0.0,
        "fits_without_trim": current <= effective_budget,
        "keep_indices": keep_indices,
        "drop_indices": drop_indices,
        "tool_pairs_valid_after": validate_tool_pairs(projected_msgs)["valid"],
        "warnings": warnings,
    }


def trim_conversation(
    messages: list[dict[str, Any]],
    max_tokens: int,
    reserve_output_tokens: int = 0,
    strategy: str = "tool_pair_safe",
    keep_recent: int = 2,
    preserve_system: bool = True,
    model_overhead: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Trim conversation messages to fit budget and return compaction telemetry."""
    msgs = _validate_messages(messages)
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if reserve_output_tokens < 0 or reserve_output_tokens >= max_tokens:
        raise ValueError("reserve_output_tokens must be >= 0 and < max_tokens")
    overhead = _resolve_overhead(model_overhead)
    effective_budget = max_tokens - reserve_output_tokens
    keep_indices, warnings = _select_indices(msgs, effective_budget, strategy, keep_recent, preserve_system, overhead)
    keep_set = set(keep_indices)
    trimmed = [copy.deepcopy(msgs[i]) for i in keep_indices]
    dropped = [copy.deepcopy(msgs[i]) for i in range(len(msgs)) if i not in keep_set]
    telemetry = _build_telemetry(msgs, trimmed, effective_budget, strategy, overhead, warnings)
    return {
        "messages": trimmed,
        "dropped_messages": dropped,
        "keep_indices": keep_indices,
        "telemetry": telemetry,
    }


def compare_strategies(
    messages: list[dict[str, Any]],
    max_tokens: int,
    reserve_output_tokens: int = 0,
    keep_recent: int = 2,
    preserve_system: bool = True,
    model_overhead: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate all four truncation strategies side-by-side."""
    results: list[dict[str, Any]] = []
    for strat in STRATEGIES:
        trimmed = trim_conversation(
            messages=messages,
            max_tokens=max_tokens,
            reserve_output_tokens=reserve_output_tokens,
            strategy=strat,
            keep_recent=keep_recent,
            preserve_system=preserve_system,
            model_overhead=model_overhead,
        )
        results.append(trimmed["telemetry"])
    ranked = sorted(
        results,
        key=lambda r: (
            int(r["tool_pairs_valid"]),
            int(r["truncated_to_fit"]),
            r["turns_after"],
            r["tokens_after"],
        ),
        reverse=True,
    )
    return {
        "effective_budget": max_tokens - reserve_output_tokens,
        "recommended_strategy": ranked[0]["strategy"] if ranked else "tool_pair_safe",
        "strategies": results,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "estimate_tokens":
            result = estimate_tokens(
                payload["messages"],
                payload.get("model_overhead"),
                float(payload.get("chars_per_latin_token", 4.0)),
                float(payload.get("chars_per_cjk_token", 1.6)),
            )
        elif name == "validate_tool_pairs":
            result = validate_tool_pairs(payload["messages"])
        elif name == "plan_turn_budget":
            result = plan_turn_budget(
                payload["messages"],
                int(payload["max_tokens"]),
                int(payload.get("reserve_output_tokens", 0)),
                str(payload.get("strategy", "tool_pair_safe")),
                int(payload.get("keep_recent", 2)),
                bool(payload.get("preserve_system", True)),
                payload.get("model_overhead"),
            )
        elif name == "trim_conversation":
            result = trim_conversation(
                payload["messages"],
                int(payload["max_tokens"]),
                int(payload.get("reserve_output_tokens", 0)),
                str(payload.get("strategy", "tool_pair_safe")),
                int(payload.get("keep_recent", 2)),
                bool(payload.get("preserve_system", True)),
                payload.get("model_overhead"),
            )
        elif name == "compare_strategies":
            result = compare_strategies(
                payload["messages"],
                int(payload["max_tokens"]),
                int(payload.get("reserve_output_tokens", 0)),
                int(payload.get("keep_recent", 2)),
                bool(payload.get("preserve_system", True)),
                payload.get("model_overhead"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Dialog turn token budget planner and trimmer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
