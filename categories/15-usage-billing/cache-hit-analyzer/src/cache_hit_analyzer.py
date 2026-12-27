"""Prompt Cache Hit Analyzer — pure-Python 3.12 stdlib cache efficiency & TTL tool."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cache-hit-analyzer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_cache_hits",
        "description": "Compute prompt-cache hit rate, gross savings, write overhead, and net ROI breakdown from request events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "input_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "default": 0.1},
                "cache_write_multiplier": {"type": "number", "minimum": 0, "default": 1.25},
            },
            "required": ["events"],
        },
    },
    {
        "name": "diagnose_miss_causes",
        "description": "Compare prompt prefixes to pinpoint divergence indices and volatile tokens causing cache misses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prompts"],
        },
    },
    {
        "name": "recommend_cache_ttl",
        "description": "Simulate inter-request idle gaps across candidate TTL tiers to recommend the optimal TTL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "idle_gaps_seconds": {"type": "array", "items": {"type": "number"}},
                "avg_prefix_tokens": {"type": "number", "minimum": 1, "default": 2000},
                "input_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "ttl_tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["idle_gaps_seconds"],
        },
    },
]

_VOLATILE_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "iso_timestamp",
        re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"),
        "Move ISO timestamps to the trailing user message or round them to hourly/daily buckets.",
    ),
    (
        "unix_epoch",
        re.compile(r"\b1[5-9]\d{8}(?:\d{3})?\b"),
        "Strip Unix epoch timestamps from the cached system prefix.",
    ),
    (
        "uuid",
        re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE),
        "Relocate per-request UUIDs out of the static prefix block.",
    ),
    (
        "request_or_trace_id",
        re.compile(r"\b(?:req|trace|span|session|nonce)[_-][A-Za-z0-9]{6,}\b", re.IGNORECASE),
        "Pass request/trace identifiers in trailing metadata instead of leading instructions.",
    ),
    (
        "date_literal",
        re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
        "Avoid embedding live calendar dates at the top of system prompts when not required.",
    ),
    (
        "hex_token",
        re.compile(r"\b[0-9a-f]{16,}\b", re.IGNORECASE),
        "Move dynamic hashes or tokens after the cache breakpoint.",
    ),
)

_DEFAULT_TTL_TIERS: list[dict[str, Any]] = [
    {"name": "5m", "ttl_seconds": 300, "write_multiplier": 1.25, "read_multiplier": 0.1},
    {"name": "15m", "ttl_seconds": 900, "write_multiplier": 1.4, "read_multiplier": 0.1},
    {"name": "1h", "ttl_seconds": 3600, "write_multiplier": 2.0, "read_multiplier": 0.1},
    {"name": "6h", "ttl_seconds": 21600, "write_multiplier": 2.5, "read_multiplier": 0.1},
]


def _num(value: Any, name: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and >= {minimum}")
    return float(value)


def _analyze_cache_hits(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of objects")
    input_per_1m = _num(args.get("input_per_1m", 3.0), "input_per_1m", 0.0)
    read_mult = _num(args.get("cache_read_multiplier", 0.1), "cache_read_multiplier", 0.0)
    write_mult = _num(args.get("cache_write_multiplier", 1.25), "cache_write_multiplier", 0.0)

    total_prompt = 0.0
    total_cached = 0.0
    total_write = 0.0
    full_hits = 0
    partial_hits = 0
    misses = 0
    by_model: dict[str, dict[str, float]] = {}

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event at index {idx} must be an object")
        pt = _num(ev.get("prompt_tokens", 0), "prompt_tokens", 0.0)
        ct = min(pt, _num(ev.get("cached_tokens", 0), "cached_tokens", 0.0))
        wt = _num(ev.get("cache_write_tokens", 0), "cache_write_tokens", 0.0)
        total_prompt += pt
        total_cached += ct
        total_write += wt

        if pt > 0 and ct >= pt * 0.9:
            full_hits += 1
        elif ct > 0:
            partial_hits += 1
        else:
            misses += 1

        model = str(ev.get("model") or "default")
        bucket = by_model.setdefault(model, {"requests": 0, "prompt_tokens": 0.0, "cached_tokens": 0.0, "cache_write_tokens": 0.0})
        bucket["requests"] += 1
        bucket["prompt_tokens"] += pt
        bucket["cached_tokens"] += ct
        bucket["cache_write_tokens"] += wt

    rate = input_per_1m / 1_000_000.0
    uncached_cost = total_prompt * rate
    gross_read_savings = total_cached * rate * (1.0 - read_mult)
    write_overhead = total_write * rate * max(0.0, write_mult - 1.0)
    net_savings = gross_read_savings - write_overhead
    cached_bill = uncached_cost - net_savings
    hit_rate = (total_cached / total_prompt) if total_prompt > 0 else 0.0
    roi_ratio = (gross_read_savings / write_overhead) if write_overhead > 0 else (999.0 if gross_read_savings > 0 else 0.0)
    net_roi_pct = ((net_savings / write_overhead) * 100.0) if write_overhead > 0 else (100.0 if gross_read_savings > 0 else 0.0)

    model_breakdown = []
    for model, b in sorted(by_model.items()):
        m_hit = (b["cached_tokens"] / b["prompt_tokens"]) if b["prompt_tokens"] > 0 else 0.0
        m_gross = b["cached_tokens"] * rate * (1.0 - read_mult)
        m_over = b["cache_write_tokens"] * rate * max(0.0, write_mult - 1.0)
        model_breakdown.append(
            {
                "model": model,
                "requests": int(b["requests"]),
                "hit_rate": round(m_hit, 4),
                "net_savings_usd": round(m_gross - m_over, 6),
            }
        )

    return {
        "requests": len(events),
        "tokens": {
            "prompt_tokens": int(round(total_prompt)),
            "cached_tokens": int(round(total_cached)),
            "cache_write_tokens": int(round(total_write)),
            "uncached_read_tokens": int(round(max(0.0, total_prompt - total_cached))),
        },
        "classification": {"full_hits": full_hits, "partial_hits": partial_hits, "misses": misses},
        "hit_rate": round(hit_rate, 4),
        "roi": {
            "uncached_cost_usd": round(uncached_cost, 6),
            "cached_cost_usd": round(cached_bill, 6),
            "gross_savings_usd": round(gross_read_savings, 6),
            "write_overhead_usd": round(write_overhead, 6),
            "net_savings_usd": round(net_savings, 6),
            "savings_pct": round((net_savings / uncached_cost * 100.0) if uncached_cost > 0 else 0.0, 2),
            "gross_to_overhead_ratio": round(roi_ratio, 3),
            "net_roi_pct": round(net_roi_pct, 2),
        },
        "by_model": model_breakdown,
    }


def _common_prefix_len(a: str, b: str) -> int:
    limit = min(len(a), len(b))
    idx = 0
    while idx < limit and a[idx] == b[idx]:
        idx += 1
    return idx


def _diagnose_miss_causes(args: dict[str, Any]) -> dict[str, Any]:
    prompts = args.get("prompts")
    if not isinstance(prompts, list) or not all(isinstance(p, str) for p in prompts):
        raise ValueError("'prompts' must be a list of strings")
    if not prompts:
        return {"prompt_count": 0, "common_prefix_chars": 0, "prefix_stability_ratio": 0.0, "findings": [], "pairwise_divergences": []}

    common = prompts[0]
    for p in prompts[1:]:
        plen = _common_prefix_len(common, p)
        common = common[:plen]

    avg_len = sum(len(p) for p in prompts) / len(prompts)
    stability = (len(common) / avg_len) if avg_len > 0 else 0.0

    pattern_hits: Counter[str] = Counter()
    advice_map: dict[str, str] = {}
    for prompt in prompts:
        head = prompt[:2000]
        for label, rx, hint in _VOLATILE_PATTERNS:
            if rx.search(head):
                pattern_hits[label] += 1
                advice_map[label] = hint

    pairwise = []
    for i in range(len(prompts) - 1):
        div = _common_prefix_len(prompts[i], prompts[i + 1])
        a_snip = prompts[i][max(0, div - 12) : div + 24]
        b_snip = prompts[i + 1][max(0, div - 12) : div + 24]
        pairwise.append({"pair": [i, i + 1], "shared_prefix_chars": div, "divergence_index": div, "left_excerpt": a_snip, "right_excerpt": b_snip})

    json_order_suspect = False
    json_keys_seen: list[tuple[str, ...]] = []
    for p in prompts:
        stripped = p.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                json_keys_seen.append(tuple(parsed.keys()))
    if len(json_keys_seen) >= 2:
        if any(set(k) == set(json_keys_seen[0]) and k != json_keys_seen[0] for k in json_keys_seen[1:]):
            json_order_suspect = True

    findings = [
        {"cause": label, "affected_prompts": count, "recommendation": advice_map[label]}
        for label, count in pattern_hits.most_common()
    ]
    if json_order_suspect:
        findings.append(
            {
                "cause": "json_key_order_drift",
                "affected_prompts": len(json_keys_seen),
                "recommendation": "Serialize JSON prefixes with deterministic sorted keys (sort_keys=True).",
            }
        )
    if len(prompts) >= 2 and stability < 0.5 and not findings:
        findings.append(
            {
                "cause": "early_prefix_divergence",
                "affected_prompts": len(prompts),
                "recommendation": "Place static instructions and tool definitions before dynamic user/session context.",
            }
        )

    return {
        "prompt_count": len(prompts),
        "common_prefix_chars": len(common),
        "prefix_stability_ratio": round(stability, 4),
        "findings": findings,
        "pairwise_divergences": pairwise,
    }


def _recommend_cache_ttl(args: dict[str, Any]) -> dict[str, Any]:
    gaps_raw = args.get("idle_gaps_seconds")
    if not isinstance(gaps_raw, list) or not gaps_raw:
        raise ValueError("'idle_gaps_seconds' must be a non-empty list of numbers")
    gaps = [_num(g, "idle_gap_seconds", 0.0) for g in gaps_raw]
    avg_prefix = _num(args.get("avg_prefix_tokens", 2000), "avg_prefix_tokens", 1.0)
    input_per_1m = _num(args.get("input_per_1m", 3.0), "input_per_1m", 0.0)
    tiers_raw = args.get("ttl_tiers") or _DEFAULT_TTL_TIERS
    if not isinstance(tiers_raw, list) or not tiers_raw:
        raise ValueError("'ttl_tiers' must be a non-empty list of tier objects")

    base_cost_per_req = avg_prefix * (input_per_1m / 1_000_000.0)
    total_reqs = len(gaps) + 1
    uncached_total = total_reqs * base_cost_per_req

    evaluations = []
    for tier in tiers_raw:
        if not isinstance(tier, dict):
            raise ValueError("Each TTL tier must be an object")
        name = str(tier.get("name") or f"{tier.get('ttl_seconds')}s")
        ttl_sec = _num(tier.get("ttl_seconds"), "ttl_seconds", 1.0)
        write_mult = _num(tier.get("write_multiplier", 1.25), "write_multiplier", 0.0)
        read_mult = _num(tier.get("read_multiplier", 0.1), "read_multiplier", 0.0)

        hits = sum(1 for gap in gaps if gap <= ttl_sec)
        writes = total_reqs - hits
        sim_cost = (writes * base_cost_per_req * write_mult) + (hits * base_cost_per_req * read_mult)
        savings = uncached_total - sim_cost
        evaluations.append(
            {
                "tier": name,
                "ttl_seconds": int(round(ttl_sec)),
                "projected_hit_rate": round(hits / len(gaps), 4),
                "projected_writes": writes,
                "projected_hits": hits,
                "projected_cost_usd": round(sim_cost, 6),
                "net_savings_usd": round(savings, 6),
                "savings_pct": round((savings / uncached_total * 100.0) if uncached_total > 0 else 0.0, 2),
            }
        )

    best = max(evaluations, key=lambda x: (x["net_savings_usd"], -x["ttl_seconds"]))
    recommended = best["tier"] if best["net_savings_usd"] > 0 else "no_cache"
    return {
        "requests_simulated": total_reqs,
        "uncached_baseline_usd": round(uncached_total, 6),
        "recommended_tier": recommended,
        "recommended_ttl_seconds": best["ttl_seconds"] if recommended != "no_cache" else 0,
        "evaluations": evaluations,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_cache_hits":
            return {"ok": True, "result": _analyze_cache_hits(args)}
        if tool_name == "diagnose_miss_causes":
            return {"ok": True, "result": _diagnose_miss_causes(args)}
        if tool_name == "recommend_cache_ttl":
            return {"ok": True, "result": _recommend_cache_ttl(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Prompt Cache Hit Analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(args.tool, parsed)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
