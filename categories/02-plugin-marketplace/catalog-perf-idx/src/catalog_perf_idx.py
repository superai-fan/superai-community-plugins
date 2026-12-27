"""Marketplace search-index latency and memory profiler.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-perf-idx"

_BYTES_PER_MB = 1024.0 * 1024.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_index_footprint",
        "description": "Estimate inverted-index postings, dictionary, doc-store, and replica footprint.",
        "inputSchema": {
            "type": "object",
            "required": ["doc_count"],
            "properties": {
                "doc_count": {"type": "integer"},
                "avg_terms_per_doc": {"type": "number"},
                "avg_doc_bytes": {"type": "number"},
                "compression_ratio": {"type": "number"},
                "replicas": {"type": "integer"},
            },
        },
    },
    {
        "name": "model_query_latency",
        "description": "Model search query p50, p95, and p99 latency across shards and cache hit ratios.",
        "inputSchema": {
            "type": "object",
            "required": ["doc_count"],
            "properties": {
                "doc_count": {"type": "integer"},
                "shard_count": {"type": "integer"},
                "avg_query_terms": {"type": "number"},
                "cache_hit_ratio": {"type": "number"},
                "qps": {"type": "number"},
            },
        },
    },
    {
        "name": "evaluate_shard_rebalance",
        "description": "Detect shard skew hotspots and recommend rebalance actions.",
        "inputSchema": {
            "type": "object",
            "required": ["shards"],
            "properties": {
                "shards": {"type": "array"},
                "max_skew_ratio": {"type": "number"},
                "max_disk_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "recommend_shard_count",
        "description": "Select the optimal shard count meeting latency and memory budgets.",
        "inputSchema": {
            "type": "object",
            "required": ["doc_count"],
            "properties": {
                "doc_count": {"type": "integer"},
                "target_p95_ms": {"type": "number"},
                "max_docs_per_shard": {"type": "integer"},
                "max_shards": {"type": "integer"},
                "cache_hit_ratio": {"type": "number"},
            },
        },
    },
    {
        "name": "render_perf_idx_report",
        "description": "Render a Markdown search-index footprint, latency, and shard-balance report.",
        "inputSchema": {
            "type": "object",
            "required": ["doc_count"],
            "properties": {
                "doc_count": {"type": "integer"},
                "shard_count": {"type": "integer"},
                "shards": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _tool_estimate_index_footprint(args: dict[str, Any]) -> dict[str, Any]:
    doc_count = max(0, int(args.get("doc_count", 0)))
    avg_terms = max(1.0, float(args.get("avg_terms_per_doc", 140.0)))
    avg_doc_bytes = max(64.0, float(args.get("avg_doc_bytes", 2048.0)))
    comp_ratio = float(args.get("compression_ratio", 0.42))
    if not (0.05 <= comp_ratio <= 1.0):
        raise ValueError("compression_ratio must be in [0.05, 1.0].")
    replicas = max(1, int(args.get("replicas", 2)))

    # Postings assume 6 bytes/posting raw (doc-id delta + tf) compressed by comp_ratio
    postings_mb = (doc_count * avg_terms * 6.0 * comp_ratio) / _BYTES_PER_MB
    # Vocab growth follows sublinear Heaps' law approximation
    est_vocab = int(round(35.0 * (max(1, doc_count) ** 0.55))) if doc_count > 0 else 0
    dict_mb = (est_vocab * 36.0) / _BYTES_PER_MB
    doc_store_mb = (doc_count * avg_doc_bytes * comp_ratio) / _BYTES_PER_MB
    primary_mb = postings_mb + dict_mb + doc_store_mb
    replicated_mb = primary_mb * replicas
    return {
        "doc_count": doc_count,
        "estimated_vocab_size": est_vocab,
        "layers_mb": {
            "postings_mb": round(postings_mb, 3),
            "dictionary_mb": round(dict_mb, 3),
            "doc_store_mb": round(doc_store_mb, 3),
        },
        "total_primary_mb": round(primary_mb, 3),
        "total_replicated_mb": round(replicated_mb, 3),
        "replicas": replicas,
    }


def _model_latency(
    doc_count: int,
    shard_count: int,
    avg_query_terms: float,
    cache_hit_ratio: float,
    qps: float,
) -> dict[str, Any]:
    shards = max(1, shard_count)
    docs_per_shard = doc_count / shards
    # Per-shard scan cost grows sublinearly with postings + coordination overhead per shard
    shard_compute_ms = 2.0 + math.log1p(docs_per_shard) * 1.45 * (0.6 + 0.25 * avg_query_terms)
    fanout_ms = 0.8 * math.log1p(shards)
    miss_p50_ms = shard_compute_ms + fanout_ms
    hit_p50_ms = 1.6 + 0.2 * math.log1p(shards)
    p50_ms = cache_hit_ratio * hit_p50_ms + (1.0 - cache_hit_ratio) * miss_p50_ms
    queue_factor = 1.0 + min(2.5, (qps / max(1.0, shards * 45.0)) ** 1.3)
    p95_ms = (miss_p50_ms * 1.55 if cache_hit_ratio < 0.92 else p50_ms * 1.35) * queue_factor
    p99_ms = p95_ms * 1.38
    return {
        "doc_count": doc_count,
        "shard_count": shards,
        "docs_per_shard": round(docs_per_shard, 1),
        "cache_hit_ratio": cache_hit_ratio,
        "p50_ms": round(p50_ms, 2),
        "p95_ms": round(p95_ms, 2),
        "p99_ms": round(p99_ms, 2),
    }


def _tool_model_query_latency(args: dict[str, Any]) -> dict[str, Any]:
    doc_count = max(0, int(args.get("doc_count", 0)))
    shard_count = max(1, int(args.get("shard_count", 2)))
    avg_terms = max(1.0, float(args.get("avg_query_terms", 3.0)))
    cache_hit = float(args.get("cache_hit_ratio", 0.7))
    if not (0.0 <= cache_hit <= 1.0):
        raise ValueError("cache_hit_ratio must be in [0, 1].")
    qps = max(0.0, float(args.get("qps", 20.0)))
    return _model_latency(doc_count, shard_count, avg_terms, cache_hit, qps)


def _tool_evaluate_shard_rebalance(args: dict[str, Any]) -> dict[str, Any]:
    shards = args.get("shards")
    if not isinstance(shards, list) or not shards:
        raise ValueError("'shards' must be a non-empty list.")
    max_skew = max(1.05, float(args.get("max_skew_ratio", 1.35)))
    max_disk_pct = float(args.get("max_disk_pct", 80.0))

    parsed: list[dict[str, Any]] = []
    for idx, sh in enumerate(shards):
        if not isinstance(sh, dict):
            raise ValueError(f"Shard #{idx} must be an object.")
        sid = str(sh.get("id") or f"shard-{idx + 1}").strip()
        docs = max(0, int(sh.get("doc_count", 0)))
        disk_pct = float(sh.get("disk_pct", 0.0))
        parsed.append({"id": sid, "doc_count": docs, "disk_pct": disk_pct})

    counts = [s["doc_count"] for s in parsed]
    mean_docs = statistics.fmean(counts) if counts else 0.0
    max_docs = max(counts) if counts else 0
    skew_ratio = (max_docs / mean_docs) if mean_docs > 0 else 1.0
    hot_shards = [s["id"] for s in parsed if (mean_docs > 0 and s["doc_count"] / mean_docs > max_skew) or s["disk_pct"] > max_disk_pct]
    needs_rebalance = skew_ratio > max_skew or any(s["disk_pct"] > max_disk_pct for s in parsed)
    action = "split_or_rebalance" if any(s["disk_pct"] > max_disk_pct for s in parsed) else ("rebalance_shards" if needs_rebalance else "none")
    return {
        "shard_count": len(parsed),
        "mean_docs": round(mean_docs, 1),
        "skew_ratio": round(skew_ratio, 3),
        "needs_rebalance": needs_rebalance,
        "recommended_action": action,
        "hot_shards": hot_shards,
    }


def _tool_recommend_shard_count(args: dict[str, Any]) -> dict[str, Any]:
    doc_count = max(1, int(args.get("doc_count", 1)))
    target_p95 = max(1.0, float(args.get("target_p95_ms", 40.0)))
    max_docs_per_shard = max(100, int(args.get("max_docs_per_shard", 25000)))
    max_shards = max(1, int(args.get("max_shards", 32)))
    cache_hit = float(args.get("cache_hit_ratio", 0.7))

    min_by_size = max(1, int(math.ceil(doc_count / max_docs_per_shard)))
    evaluated: list[dict[str, Any]] = []
    chosen: dict[str, Any] | None = None
    for s_count in range(1, max_shards + 1):
        lat = _model_latency(doc_count, s_count, 3.0, cache_hit, qps=20.0)
        ok = s_count >= min_by_size and lat["p95_ms"] <= target_p95
        entry = {"shard_count": s_count, "docs_per_shard": lat["docs_per_shard"], "p95_ms": lat["p95_ms"], "feasible": ok}
        evaluated.append(entry)
        if ok and chosen is None:
            chosen = entry
    if chosen is None:
        chosen = evaluated[-1]
    return {"recommended": chosen, "min_by_size": min_by_size, "target_p95_ms": target_p95}


def _tool_render_perf_idx_report(args: dict[str, Any]) -> dict[str, Any]:
    foot = _tool_estimate_index_footprint(args)
    lat = _tool_model_query_latency(args)
    title = str(args.get("title") or "Search Index Performance Profile").strip()
    lines = [
        f"# {title}",
        "",
        f"- Docs: **{foot['doc_count']}** | Vocab est: **{foot['estimated_vocab_size']}**",
        f"- Footprint: primary **{foot['total_primary_mb']} MB** | replicated (**x{foot['replicas']}**) **{foot['total_replicated_mb']} MB**",
        f"- Query latency (`{lat['shard_count']}` shards): p50 `{lat['p50_ms']}ms`, p95 `{lat['p95_ms']}ms`, p99 `{lat['p99_ms']}ms`",
    ]
    rebal = None
    if args.get("shards"):
        rebal = _tool_evaluate_shard_rebalance({"shards": args["shards"]})
        lines.extend(
            [
                "",
                "## Shard Balance",
                "",
                f"- Skew ratio: `{rebal['skew_ratio']}` | Action: **{rebal['recommended_action']}**",
            ]
        )
    return {"markdown": "\n".join(lines) + "\n", "footprint": foot, "latency": lat, "rebalance": rebal}


_DISPATCH = {
    "estimate_index_footprint": _tool_estimate_index_footprint,
    "model_query_latency": _tool_model_query_latency,
    "evaluate_shard_rebalance": _tool_evaluate_shard_rebalance,
    "recommend_shard_count": _tool_recommend_shard_count,
    "render_perf_idx_report": _tool_render_perf_idx_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="catalog-perf-idx")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
