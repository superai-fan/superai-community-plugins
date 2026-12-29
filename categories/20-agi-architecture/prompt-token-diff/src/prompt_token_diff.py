"""Prompt revision token-delta analyzer and exact prefix-cache invalidation offset auditor."""

from __future__ import annotations

import argparse
import difflib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-token-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_prompt_cache",
        "description": "Locate exact character and token offset where prefix caching breaks between prompt_v1 and prompt_v2.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
    {
        "name": "estimate_invalidation_cost",
        "description": "Estimate cache-bust and steady-state token cost delta between two prompt revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
                "daily_calls": {"type": "integer", "default": 5000},
                "input_price_per_million": {"type": "number", "default": 3.0},
                "cache_read_multiplier": {"type": "number", "default": 0.1},
                "cache_write_multiplier": {"type": "number", "default": 1.25},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
    {
        "name": "audit_edit_safety",
        "description": "Classify a prompt edit as cache_friendly, partial_invalidation, or full_cache_bust.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
    {
        "name": "suggest_tail_relocation",
        "description": "Detect newly inserted head lines and project cache retention if moved to the suffix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _compute_line_change_stats(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    lines_1 = prompt_v1.splitlines()
    lines_2 = prompt_v2.splitlines()
    matcher = difflib.SequenceMatcher(None, lines_1, lines_2)
    added = 0
    removed = 0
    replaced = 0
    earliest_line: int | None = None
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if earliest_line is None:
            earliest_line = i1 + 1
        if tag == "insert":
            added += j2 - j1
        elif tag == "delete":
            removed += i2 - i1
        elif tag == "replace":
            replaced += max(i2 - i1, j2 - j1)
    return {
        "lines_v1": len(lines_1),
        "lines_v2": len(lines_2),
        "added_lines": added,
        "removed_lines": removed,
        "replaced_lines": replaced,
        "earliest_changed_line": earliest_line,
    }


def _classify_break_zone(break_char: int | None, total_len: int) -> str:
    if break_char is None:
        return "none"
    if total_len <= 0:
        return "head"
    pos = break_char / total_len
    if pos < 0.25:
        return "head"
    if pos < 0.75:
        return "middle"
    return "tail"


def diff_prompt_cache(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Find exact char and token break point where two prompt revisions diverge."""
    if not isinstance(prompt_v1, str) or not isinstance(prompt_v2, str):
        raise ValueError("prompt_v1 and prompt_v2 must be strings")

    min_len = min(len(prompt_v1), len(prompt_v2))
    break_char = min_len
    for i in range(min_len):
        if prompt_v1[i] != prompt_v2[i]:
            break_char = i
            break

    identical = (prompt_v1 == prompt_v2)
    shared_prefix = prompt_v1[:break_char]
    tok_v1 = _estimate_tokens(prompt_v1)
    tok_v2 = _estimate_tokens(prompt_v2)
    preserved_tokens = _estimate_tokens(shared_prefix)
    invalidated_v2_tokens = max(0, tok_v2 - preserved_tokens)
    retained_ratio = round(preserved_tokens / max(1, tok_v1), 4) if tok_v1 > 0 else 1.0
    break_line = shared_prefix.count("\n") + 1

    excerpt = prompt_v2[max(0, break_char - 20) : break_char + 30] if not identical else ""
    line_stats = _compute_line_change_stats(prompt_v1, prompt_v2)
    return {
        "plugin_id": PLUGIN_ID,
        "identical": identical,
        "tokens_v1": tok_v1,
        "tokens_v2": tok_v2,
        "token_delta": tok_v2 - tok_v1,
        "break_char_offset": None if identical else break_char,
        "break_line": None if identical else break_line,
        "break_zone": _classify_break_zone(None if identical else break_char, len(prompt_v1)),
        "preserved_prefix_tokens": preserved_tokens,
        "invalidated_v2_tokens": 0 if identical else invalidated_v2_tokens,
        "cache_retained_ratio": 1.0 if identical else retained_ratio,
        "break_excerpt": excerpt,
        "line_stats": line_stats,
    }


def estimate_invalidation_cost(
    prompt_v1: str,
    prompt_v2: str,
    daily_calls: int = 5000,
    input_price_per_million: float = 3.0,
    cache_read_multiplier: float = 0.1,
    cache_write_multiplier: float = 1.25,
) -> dict[str, Any]:
    """Model one-time cache rewrite and daily steady-state token cost delta."""
    if daily_calls < 1:
        raise ValueError("daily_calls must be positive")
    diff = diff_prompt_cache(prompt_v1, prompt_v2)
    unit = input_price_per_million / 1_000_000.0
    one_time_bust = diff["invalidated_v2_tokens"] * cache_write_multiplier * unit
    daily_delta = diff["token_delta"] * cache_read_multiplier * daily_calls * unit
    return {
        "plugin_id": PLUGIN_ID,
        "token_delta": diff["token_delta"],
        "invalidated_tokens": diff["invalidated_v2_tokens"],
        "cache_retained_ratio": diff["cache_retained_ratio"],
        "one_time_rewrite_cost_usd": round(one_time_bust, 6),
        "daily_steady_cost_delta_usd": round(daily_delta, 6),
        "monthly_steady_cost_delta_usd": round(daily_delta * 30.0, 4),
    }


def audit_edit_safety(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Classify prompt revision impact on prefix caching."""
    diff = diff_prompt_cache(prompt_v1, prompt_v2)
    ratio = diff["cache_retained_ratio"]
    if diff["identical"] or ratio >= 0.85:
        grade = "cache_friendly"
        advice = "Edit sits near the tail; existing prefix cache stays mostly warm."
    elif ratio >= 0.35:
        grade = "partial_invalidation"
        advice = "Move volatile edits below stable policy/schema blocks when possible."
    else:
        grade = "full_cache_bust"
        advice = "Early-prefix change invalidates nearly the entire cache; batch with scheduled prompt releases."
    return {
        "plugin_id": PLUGIN_ID,
        "grade": grade,
        "break_zone": diff["break_zone"],
        "cache_retained_ratio": ratio,
        "token_delta": diff["token_delta"],
        "break_char_offset": diff["break_char_offset"],
        "advice": advice,
    }


def suggest_tail_relocation(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Detect inserted head lines and estimate cache retention gain if relocated to tail."""
    lines_1 = prompt_v1.splitlines()
    lines_2 = prompt_v2.splitlines()
    matcher = difflib.SequenceMatcher(None, lines_1, lines_2)
    moved_lines = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "insert" and i1 < max(1, len(lines_1) // 2):
            moved_lines.extend(lines_2[j1:j2])

    before_diff = diff_prompt_cache(prompt_v1, prompt_v2)
    if not moved_lines:
        return {
            "plugin_id": PLUGIN_ID,
            "relocation_applicable": False,
            "current_retained_ratio": before_diff["cache_retained_ratio"],
            "projected_retained_ratio": before_diff["cache_retained_ratio"],
            "lines_to_move": [],
        }

    # Simulate keeping original head intact and appending new lines at the tail.
    reordered = "\n".join(lines_1 + moved_lines)
    after_diff = diff_prompt_cache(prompt_v1, reordered)
    return {
        "plugin_id": PLUGIN_ID,
        "relocation_applicable": True,
        "current_retained_ratio": before_diff["cache_retained_ratio"],
        "projected_retained_ratio": after_diff["cache_retained_ratio"],
        "retention_gain": round(after_diff["cache_retained_ratio"] - before_diff["cache_retained_ratio"], 4),
        "lines_to_move": moved_lines,
        "suggested_prompt": reordered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_prompt_cache":
        return diff_prompt_cache(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    if name == "estimate_invalidation_cost":
        return estimate_invalidation_cost(
            prompt_v1=args["prompt_v1"],
            prompt_v2=args["prompt_v2"],
            daily_calls=int(args.get("daily_calls", 5000)),
            input_price_per_million=float(args.get("input_price_per_million", 3.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
            cache_write_multiplier=float(args.get("cache_write_multiplier", 1.25)),
        )
    if name == "audit_edit_safety":
        return audit_edit_safety(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    if name == "suggest_tail_relocation":
        return suggest_tail_relocation(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Edit Token-Delta & Cache-Break QA CLI")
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
