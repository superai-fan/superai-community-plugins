"""Pure-stdlib prompt-caching and KV-prefix reuse optimizer."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-kv-prefix-planner"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")

_VOLATILE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("iso_timestamp", re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b")),
    ("date", re.compile(r"\b\d{4}-\d{2}-\d{2}\b")),
    ("uuid", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")),
    ("hex_id", re.compile(r"\b(?:req|trace|run|id)[_-]?[0-9a-fA-F]{8,}\b", re.IGNORECASE)),
    ("unix_epoch", re.compile(r"\b1[6-9]\d{8}(?:\d{3})?\b")),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_prefix_reuse",
        "description": "Compute shared stable prefix, dynamic suffixes, and cache-hit token ratio across prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompts": {"type": "array", "items": {"type": "string"}},
                "min_cache_tokens": {"type": "integer"},
            },
            "required": ["prompts"],
        },
    },
    {
        "name": "detect_cache_breakers",
        "description": "Detect volatile tokens (timestamps, UUIDs, hex IDs, epochs) that break prefix caching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "prefix_chars": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "optimize_block_order",
        "description": "Reorder prompt blocks so stable blocks precede volatile ones and place cache breakpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blocks": {"type": "array", "items": {"type": "object"}},
                "min_cache_tokens": {"type": "integer"},
            },
            "required": ["blocks"],
        },
    },
    {
        "name": "estimate_cache_savings",
        "description": "Estimate cost and effective input token savings with KV-prefix caching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix_tokens": {"type": "integer"},
                "suffix_tokens": {"type": "integer"},
                "num_requests": {"type": "integer"},
                "input_cost_per_1m": {"type": "number"},
                "cache_read_multiplier": {"type": "number"},
                "cache_write_multiplier": {"type": "number"},
                "min_cache_tokens": {"type": "integer"},
            },
            "required": ["prefix_tokens", "suffix_tokens", "num_requests"],
        },
    },
    {
        "name": "segment_messages",
        "description": "Split a multi-turn message list into a cacheable prefix and dynamic tail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "min_cache_tokens": {"type": "integer"},
            },
            "required": ["messages"],
        },
    },
]


def estimate_tokens(text: str) -> int:
    """Estimate token count for mixed English and CJK text."""
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _longest_common_prefix(strings: list[str]) -> str:
    if not strings:
        return ""
    shortest = min(strings, key=len)
    for idx, ch in enumerate(shortest):
        if any(s[idx] != ch for s in strings):
            return shortest[:idx]
    return shortest


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def detect_cache_breakers(text: str, prefix_chars: int | None = None) -> dict[str, Any]:
    """Scan prompt text (or its leading prefix) for volatile cache-breaking tokens."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    window = text if prefix_chars is None else text[: max(0, int(prefix_chars))]
    findings: list[dict[str, Any]] = []

    for kind, pattern in _VOLATILE_PATTERNS:
        for match in pattern.finditer(window):
            findings.append({
                "kind": kind,
                "value": match.group(0),
                "start": match.start(),
                "end": match.end(),
                "relative_pos": round((match.start() / len(text)) if text else 0.0, 4),
            })

    findings.sort(key=lambda item: (item["start"], item["kind"]))
    early_breakers = [f for f in findings if f["relative_pos"] < 0.35]
    return {
        "scanned_chars": len(window),
        "finding_count": len(findings),
        "early_breaker_count": len(early_breakers),
        "cache_safe_prefix": len(early_breakers) == 0,
        "findings": findings,
    }


def analyze_prefix_reuse(prompts: list[str], min_cache_tokens: int = 16) -> dict[str, Any]:
    """Analyze common prefix reuse and cache-hit ratios across a batch of prompts."""
    if not isinstance(prompts, list) or len(prompts) < 2:
        raise ValueError("prompts must be a list of at least two strings")
    if min_cache_tokens < 0:
        raise ValueError("min_cache_tokens must be >= 0")
    str_prompts = [str(p) for p in prompts]

    lcp = _longest_common_prefix(str_prompts)
    # Trim prefix back to clean whitespace boundary if mid-word.
    if lcp and not any(len(p) == len(lcp) for p in str_prompts):
        last_ws = max(lcp.rfind(" "), lcp.rfind("\n"), lcp.rfind("\t"))
        if last_ws > 0 and not lcp[-1].isspace():
            lcp = lcp[: last_ws + 1]

    prefix_bytes = len(lcp.encode("utf-8"))
    total_bytes = sum(len(p.encode("utf-8")) for p in str_prompts)
    prefix_tokens = estimate_tokens(lcp)
    total_tokens = sum(estimate_tokens(p) for p in str_prompts)
    suffix_tokens = [estimate_tokens(p[len(lcp) :]) for p in str_prompts]
    cache_eligible = prefix_tokens >= min_cache_tokens
    hit_tokens = (prefix_tokens * (len(str_prompts) - 1)) if cache_eligible else 0

    breakers = detect_cache_breakers(lcp) if lcp else {"findings": [], "early_breaker_count": 0}
    return {
        "prompt_count": len(str_prompts),
        "prefix_hash": _fingerprint(lcp),
        "prefix_chars": len(lcp),
        "prefix_bytes": prefix_bytes,
        "prefix_tokens": prefix_tokens,
        "cache_eligible": cache_eligible,
        "min_cache_tokens": min_cache_tokens,
        "cache_hit_byte_ratio": round((prefix_bytes * (len(str_prompts) - 1) / total_bytes) if total_bytes else 0.0, 4),
        "cache_hit_token_ratio": round((hit_tokens / total_tokens) if total_tokens else 0.0, 4),
        "suffix_tokens": suffix_tokens,
        "prefix_preview": lcp[:120],
        "prefix_breakers": breakers["findings"],
    }


def optimize_block_order(blocks: list[dict[str, Any]], min_cache_tokens: int = 16) -> dict[str, Any]:
    """Reorder labeled prompt blocks to maximize stable KV-prefix length."""
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("blocks must be a non-empty list of objects")
    if min_cache_tokens < 0:
        raise ValueError("min_cache_tokens must be >= 0")

    enriched: list[dict[str, Any]] = []
    for idx, raw in enumerate(blocks):
        if not isinstance(raw, dict):
            raise ValueError("each block must be an object")
        content = str(raw.get("content", ""))
        toks = int(raw["tokens"]) if raw.get("tokens") is not None else estimate_tokens(content)
        volatility = detect_cache_breakers(content)
        explicit_stable = raw.get("stable")
        if explicit_stable is None:
            is_stable = volatility["finding_count"] == 0
        else:
            is_stable = bool(explicit_stable)
        enriched.append({
            "id": str(raw.get("id", f"block-{idx}")),
            "role": str(raw.get("role", "context")),
            "content": content,
            "tokens": toks,
            "stable": is_stable,
            "volatile_hits": volatility["finding_count"],
            "original_index": idx,
        })

    # Place stable blocks first (preserving original relative order), volatile last.
    reordered = sorted(enriched, key=lambda b: (0 if b["stable"] else 1, b["original_index"]))
    moved = sum(1 for pos, b in enumerate(reordered) if pos != b["original_index"])

    stable_tokens = 0
    breakpoint_index = -1
    for pos, b in enumerate(reordered):
        if not b["stable"]:
            break
        stable_tokens += b["tokens"]
        breakpoint_index = pos

    cacheable = stable_tokens >= min_cache_tokens and breakpoint_index >= 0
    return {
        "block_count": len(reordered),
        "reordered_count": moved,
        "stable_prefix_tokens": stable_tokens,
        "total_tokens": sum(b["tokens"] for b in reordered),
        "recommended_breakpoint_index": breakpoint_index if cacheable else None,
        "cache_eligible": cacheable,
        "ordered_ids": [b["id"] for b in reordered],
        "blocks": reordered,
    }


def estimate_cache_savings(
    prefix_tokens: int,
    suffix_tokens: int,
    num_requests: int,
    input_cost_per_1m: float = 3.0,
    cache_read_multiplier: float = 0.1,
    cache_write_multiplier: float = 1.25,
    min_cache_tokens: int = 16,
) -> dict[str, Any]:
    """Estimate cost and effective input tokens for repeated cached vs uncached requests."""
    if prefix_tokens < 0 or suffix_tokens < 0 or num_requests < 1:
        raise ValueError("token counts must be >= 0 and num_requests >= 1")
    if input_cost_per_1m < 0 or cache_read_multiplier < 0 or cache_write_multiplier < 0:
        raise ValueError("cost parameters must be >= 0")

    uncached_tokens = (prefix_tokens + suffix_tokens) * num_requests
    uncached_cost = uncached_tokens / 1_000_000.0 * input_cost_per_1m

    if prefix_tokens < min_cache_tokens or num_requests == 1:
        return {
            "cache_activated": False,
            "uncached_tokens": uncached_tokens,
            "effective_cached_tokens": float(uncached_tokens),
            "uncached_cost_usd": round(uncached_cost, 6),
            "cached_cost_usd": round(uncached_cost, 6),
            "savings_usd": 0.0,
            "savings_pct": 0.0,
        }

    write_equiv = prefix_tokens * cache_write_multiplier
    read_equiv = prefix_tokens * cache_read_multiplier * (num_requests - 1)
    suffix_total = suffix_tokens * num_requests
    effective_tokens = write_equiv + read_equiv + suffix_total
    cached_cost = effective_tokens / 1_000_000.0 * input_cost_per_1m
    savings = uncached_cost - cached_cost
    savings_pct = (savings / uncached_cost * 100.0) if uncached_cost > 0 else 0.0

    return {
        "cache_activated": True,
        "uncached_tokens": uncached_tokens,
        "effective_cached_tokens": round(effective_tokens, 2),
        "uncached_cost_usd": round(uncached_cost, 6),
        "cached_cost_usd": round(cached_cost, 6),
        "savings_usd": round(savings, 6),
        "savings_pct": round(savings_pct, 2),
    }


def segment_messages(messages: list[dict[str, Any]], min_cache_tokens: int = 16) -> dict[str, Any]:
    """Partition a multi-turn message list into stable prefix vs dynamic tail."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    prefix: list[dict[str, Any]] = []
    tail: list[dict[str, Any]] = []
    prefix_tokens = 0
    hit_dynamic = False

    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            raise ValueError("each message must be an object")
        role = str(msg.get("role", "user")).lower()
        content = str(msg.get("content", ""))
        toks = int(msg["tokens"]) if msg.get("tokens") is not None else estimate_tokens(content)
        is_pinned = bool(msg.get("cache_control") or msg.get("stable"))
        volatile = detect_cache_breakers(content)["finding_count"] > 0

        if not hit_dynamic and (is_pinned or (role == "system" and not volatile) or (idx < len(messages) - 1 and not volatile and role != "user")):
            prefix.append({"index": idx, "role": role, "tokens": toks})
            prefix_tokens += toks
        else:
            hit_dynamic = True
            tail.append({"index": idx, "role": role, "tokens": toks})

    tail_tokens = sum(m["tokens"] for m in tail)
    total = prefix_tokens + tail_tokens
    return {
        "prefix_count": len(prefix),
        "tail_count": len(tail),
        "prefix_tokens": prefix_tokens,
        "tail_tokens": tail_tokens,
        "cache_eligible": prefix_tokens >= min_cache_tokens,
        "prefix_ratio": round((prefix_tokens / total) if total else 0.0, 4),
        "prefix_messages": prefix,
        "tail_messages": tail,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "analyze_prefix_reuse":
            result = analyze_prefix_reuse(args["prompts"], min_cache_tokens=int(args.get("min_cache_tokens", 16)))
        elif tool_name == "detect_cache_breakers":
            result = detect_cache_breakers(args["text"], prefix_chars=args.get("prefix_chars"))
        elif tool_name == "optimize_block_order":
            result = optimize_block_order(args["blocks"], min_cache_tokens=int(args.get("min_cache_tokens", 16)))
        elif tool_name == "estimate_cache_savings":
            result = estimate_cache_savings(
                prefix_tokens=int(args["prefix_tokens"]),
                suffix_tokens=int(args["suffix_tokens"]),
                num_requests=int(args["num_requests"]),
                input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
                cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
                cache_write_multiplier=float(args.get("cache_write_multiplier", 1.25)),
                min_cache_tokens=int(args.get("min_cache_tokens", 16)),
            )
        elif tool_name == "segment_messages":
            result = segment_messages(args["messages"], min_cache_tokens=int(args.get("min_cache_tokens", 16)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="KV-prefix prompt caching optimizer")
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
