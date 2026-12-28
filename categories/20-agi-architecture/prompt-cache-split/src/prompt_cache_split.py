"""Prompt prefix/suffix cache layout optimizer, cache-breaker detector, LCP meter, and savings estimator."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-cache-split"

BREAKER_PATTERNS: list[tuple[str, str]] = [
    ("ISO_TIMESTAMP", r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?Z?\b"),
    ("DATE_LITERAL", r"\b\d{4}-\d{2}-\d{2}\b"),
    ("UUID_TOKEN", r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"),
    ("TEMPLATE_SLOT", r"\{\{\s*[A-Za-z_][A-Za-z0-9_.-]*\s*\}\}|\{\s*[A-Za-z_][A-Za-z0-9_.-]*\s*\}"),
    ("REQUEST_ID", r"\b(?:req|trace|run)_[A-Za-z0-9]{6,}\b"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "optimize_layout",
        "description": "Reorder prompt sections into a stable cacheable prefix followed by a volatile dynamic suffix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sections": {"type": "array", "items": {"type": "object"}, "description": "List of {id, kind, text, volatility}."},
                "min_cache_tokens": {"type": "integer", "default": 64},
            },
            "required": ["sections"],
        },
    },
    {
        "name": "detect_cache_breakers",
        "description": "Scan a prompt prefix for dynamic tokens (timestamps, UUIDs, slots) that break prefix cache hits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "prefix_chars": {"type": "integer", "default": 600},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "measure_common_prefix",
        "description": "Measure token-level longest common prefix across rendered prompts to gauge cacheable ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prompts"],
        },
    },
    {
        "name": "estimate_cache_savings",
        "description": "Estimate cost savings from prefix caching given token split, call volume, and cache pricing factors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix_tokens": {"type": "integer"},
                "suffix_tokens": {"type": "integer"},
                "calls": {"type": "integer", "default": 1000},
                "hit_rate": {"type": "number", "default": 0.85},
                "input_price_per_million": {"type": "number", "default": 3.0},
                "cache_read_multiplier": {"type": "number", "default": 0.1},
                "cache_write_multiplier": {"type": "number", "default": 1.25},
            },
            "required": ["prefix_tokens", "suffix_tokens"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(0, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _has_dynamic_markers(text: str) -> bool:
    return any(re.search(pat, text, re.IGNORECASE) is not None for _, pat in BREAKER_PATTERNS)


def optimize_layout(sections: list[dict[str, Any]], min_cache_tokens: int = 64) -> dict[str, Any]:
    """Partition and reorder prompt sections into static prefix and dynamic suffix."""
    if not isinstance(sections, list) or not sections:
        raise ValueError("sections must be a non-empty list")

    role_rank = {"system": 0, "policy": 1, "tools": 2, "schema": 3, "fewshot": 4, "docs": 5, "memory": 6, "query": 7, "timestamp": 8}
    prefix_sections: list[dict[str, Any]] = []
    suffix_sections: list[dict[str, Any]] = []
    moved: list[str] = []

    for idx, sec in enumerate(sections):
        sid = str(sec.get("id", f"sec_{idx + 1}"))
        kind = str(sec.get("kind", "docs")).lower()
        text = str(sec.get("text", ""))
        toks = int(sec["tokens"]) if "tokens" in sec else _estimate_tokens(text)
        explicit_vol = sec.get("volatility")
        if explicit_vol is not None:
            is_dynamic = str(explicit_vol).lower() in {"high", "dynamic", "volatile"}
        else:
            is_dynamic = kind in {"query", "timestamp", "user_input", "context"} or _has_dynamic_markers(text)

        entry = {"id": sid, "kind": kind, "tokens": toks, "text": text, "original_index": idx, "rank": role_rank.get(kind, 5)}
        if is_dynamic:
            suffix_sections.append(entry)
        else:
            prefix_sections.append(entry)

    prefix_sections.sort(key=lambda s: (s["rank"], s["original_index"]))
    suffix_sections.sort(key=lambda s: (s["rank"], s["original_index"]))
    ordered = prefix_sections + suffix_sections

    for new_idx, sec in enumerate(ordered):
        if new_idx != sec["original_index"]:
            moved.append(sec["id"])

    prefix_tokens = sum(s["tokens"] for s in prefix_sections)
    suffix_tokens = sum(s["tokens"] for s in suffix_sections)
    total_tokens = prefix_tokens + suffix_tokens
    cacheable_ratio = round(prefix_tokens / total_tokens, 4) if total_tokens > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "prefix_tokens": prefix_tokens,
        "suffix_tokens": suffix_tokens,
        "total_tokens": total_tokens,
        "cacheable_ratio": cacheable_ratio,
        "meets_min_cache_threshold": prefix_tokens >= min_cache_tokens,
        "cache_breakpoint_after": prefix_sections[-1]["id"] if prefix_sections else None,
        "moved_section_ids": moved,
        "prefix_order": [s["id"] for s in prefix_sections],
        "suffix_order": [s["id"] for s in suffix_sections],
        "assembled_prefix": "\n\n".join(s["text"] for s in prefix_sections),
        "assembled_suffix": "\n\n".join(s["text"] for s in suffix_sections),
    }


def detect_cache_breakers(prompt: str, prefix_chars: int = 600) -> dict[str, Any]:
    """Find dynamic patterns near the start of a prompt that break prefix caching."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    window = prompt[: max(1, prefix_chars)]
    breakers = []
    earliest_pos: int | None = None

    for code, pat in BREAKER_PATTERNS:
        for match in re.finditer(pat, window, re.IGNORECASE):
            pos = match.start()
            if earliest_pos is None or pos < earliest_pos:
                earliest_pos = pos
            breakers.append({"code": code, "position": pos, "excerpt": match.group(0)[:50]})

    breakers.sort(key=lambda b: b["position"])
    stable_prefix_chars = earliest_pos if earliest_pos is not None else len(prompt)
    return {
        "plugin_id": PLUGIN_ID,
        "breaker_count": len(breakers),
        "earliest_breaker_pos": earliest_pos,
        "stable_prefix_chars": stable_prefix_chars,
        "stable_prefix_tokens": _estimate_tokens(prompt[:stable_prefix_chars]),
        "breakers": breakers,
    }


def measure_common_prefix(prompts: list[str]) -> dict[str, Any]:
    """Compute token-level longest common prefix across a batch of rendered prompts."""
    if not isinstance(prompts, list) or len(prompts) < 2:
        raise ValueError("prompts must be a list of at least 2 strings")
    tokenized = [re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w\u4e00-\u9fff]+", str(p)) for p in prompts]
    min_len = min(len(t) for t in tokenized)
    lcp_len = 0
    for idx in range(min_len):
        if len({t[idx] for t in tokenized}) == 1:
            lcp_len += 1
        else:
            break
    avg_len = sum(len(t) for t in tokenized) / len(tokenized)
    ratio = round(lcp_len / avg_len, 4) if avg_len > 0 else 0.0
    lcp_preview = " ".join(tokenized[0][: min(lcp_len, 30)])
    return {
        "plugin_id": PLUGIN_ID,
        "prompt_count": len(prompts),
        "lcp_unit_count": lcp_len,
        "avg_prompt_unit_count": round(avg_len, 2),
        "cacheable_prefix_ratio": ratio,
        "lcp_preview": lcp_preview,
    }


def estimate_cache_savings(
    prefix_tokens: int,
    suffix_tokens: int,
    calls: int = 1000,
    hit_rate: float = 0.85,
    input_price_per_million: float = 3.0,
    cache_read_multiplier: float = 0.1,
    cache_write_multiplier: float = 1.25,
) -> dict[str, Any]:
    """Model baseline vs cached input token spend across call volume."""
    if prefix_tokens < 0 or suffix_tokens < 0 or calls < 1:
        raise ValueError("prefix_tokens/suffix_tokens must be non-negative and calls positive")
    if not (0.0 <= hit_rate <= 1.0):
        raise ValueError("hit_rate must be in [0, 1]")

    unit_price = input_price_per_million / 1_000_000.0
    baseline_cost = calls * (prefix_tokens + suffix_tokens) * unit_price
    cache_hits = calls * hit_rate
    cache_misses = calls * (1.0 - hit_rate)
    cached_cost = (
        cache_hits * (prefix_tokens * cache_read_multiplier + suffix_tokens)
        + cache_misses * (prefix_tokens * cache_write_multiplier + suffix_tokens)
    ) * unit_price
    savings = baseline_cost - cached_cost
    pct = round((savings / baseline_cost) * 100.0, 2) if baseline_cost > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "calls": calls,
        "hit_rate": hit_rate,
        "baseline_cost_usd": round(baseline_cost, 4),
        "cached_cost_usd": round(cached_cost, 4),
        "net_savings_usd": round(savings, 4),
        "savings_percent": pct,
        "worth_caching": savings > 0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "optimize_layout":
        return optimize_layout(sections=args["sections"], min_cache_tokens=int(args.get("min_cache_tokens", 64)))
    if name == "detect_cache_breakers":
        return detect_cache_breakers(prompt=args["prompt"], prefix_chars=int(args.get("prefix_chars", 600)))
    if name == "measure_common_prefix":
        return measure_common_prefix(prompts=args["prompts"])
    if name == "estimate_cache_savings":
        return estimate_cache_savings(
            prefix_tokens=int(args["prefix_tokens"]),
            suffix_tokens=int(args["suffix_tokens"]),
            calls=int(args.get("calls", 1000)),
            hit_rate=float(args.get("hit_rate", 0.85)),
            input_price_per_million=float(args.get("input_price_per_million", 3.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
            cache_write_multiplier=float(args.get("cache_write_multiplier", 1.25)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Prefix/Suffix Cache Layout Optimizer CLI")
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
