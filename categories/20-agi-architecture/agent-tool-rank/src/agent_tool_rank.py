"""Dynamic MCP tool shortlist selector using pure-stdlib BM25, intent-tag boost, and ambiguity audits."""

from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-rank"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "select_tool_shortlist",
        "description": "Select top-K relevant tools for a query using BM25 plus intent-tag boosts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tools": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "default": 5},
                "token_budget": {"type": "integer"},
                "pinned_tools": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["query", "tools"],
        },
    },
    {
        "name": "estimate_schema_savings",
        "description": "Measure schema token savings achieved by routing a shortlist instead of the full catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tools": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "default": 5},
                "daily_calls": {"type": "integer", "default": 1000},
                "input_price_per_million": {"type": "number", "default": 3.0},
            },
            "required": ["query", "tools"],
        },
    },
    {
        "name": "batch_route_queries",
        "description": "Measure recall@K and MRR of BM25 shortlist routing across labeled query cases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["cases", "tools"],
        },
    },
    {
        "name": "audit_catalog_ambiguity",
        "description": "Detect pairs of tools with high description/tag overlap that risk mis-routing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "default": 0.45},
            },
            "required": ["tools"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    low = text.lower()
    latin = re.findall(r"[a-z0-9]+", low)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", low)
    cjk_bigrams = [cjk_chars[i] + cjk_chars[i + 1] for i in range(len(cjk_chars) - 1)]
    return latin + cjk_chars + cjk_bigrams


def _estimate_schema_tokens(tool: dict[str, Any]) -> int:
    raw = json.dumps(tool, ensure_ascii=False)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", raw))
    words = len(re.findall(r"[A-Za-z0-9_]+", raw))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", raw))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.35)))


def _tool_doc_tokens(tool: dict[str, Any]) -> list[str]:
    name = str(tool.get("name", "")).replace("_", " ").replace("-", " ")
    desc = str(tool.get("description", ""))
    tags = " ".join(str(t) for t in tool.get("tags", []))
    schema = tool.get("inputSchema", {})
    props = " ".join(str(k).replace("_", " ") for k in schema.get("properties", {})) if isinstance(schema, dict) else ""
    return _tokenize(f"{name} {name} {tags} {desc} {props}")


def _bm25_scores(query: str, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    q_tokens = _tokenize(query)
    if not q_tokens or not docs:
        return [0.0 for _ in docs]
    n_docs = len(docs)
    avgdl = sum(len(d) for d in docs) / max(1, n_docs)
    df: Counter[str] = Counter()
    for d in docs:
        for tok in set(d):
            df[tok] += 1

    scores: list[float] = []
    for d in docs:
        tf = Counter(d)
        dl = len(d)
        score = 0.0
        for qt in q_tokens:
            f = tf.get(qt, 0)
            if f == 0:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            denom = f + k1 * (1.0 - b + b * (dl / max(1e-9, avgdl)))
            score += idf * ((f * (k1 + 1.0)) / denom)
        scores.append(score)
    return scores


def _tag_boost(query: str, tool: dict[str, Any]) -> float:
    q_low = query.lower()
    boost = 0.0
    for tag in tool.get("tags", []):
        t_low = str(tag).lower().strip()
        if t_low and t_low in q_low:
            boost += 1.25
    t_name = str(tool.get("name", "")).lower()
    if t_name and t_name in q_low:
        boost += 2.0
    return boost


def select_tool_shortlist(
    query: str,
    tools: list[dict[str, Any]],
    top_k: int = 5,
    token_budget: int | None = None,
    pinned_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Rank MCP tools via BM25 and intent tags, returning a budgeted shortlist."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")

    docs = [_tool_doc_tokens(t) for t in tools]
    bm25 = _bm25_scores(query, docs)
    pinned = set(str(n) for n in (pinned_tools or []))

    ranked: list[dict[str, Any]] = []
    for tool, base_score in zip(tools, bm25):
        name = str(tool.get("name", ""))
        boost = _tag_boost(query, tool)
        total = round(base_score + boost, 4)
        ranked.append({
            "name": name,
            "score": total,
            "bm25_score": round(base_score, 4),
            "tag_boost": round(boost, 4),
            "pinned": name in pinned,
            "schema_tokens": _estimate_schema_tokens(tool),
        })

    ranked.sort(key=lambda r: (0 if r["pinned"] else 1, -r["score"], r["name"]))
    cap_k = max(1, int(top_k))
    budget = int(token_budget) if token_budget is not None else None
    selected: list[dict[str, Any]] = []
    used_tokens = 0
    non_pinned_count = 0
    for item in ranked:
        if item["pinned"]:
            selected.append(item)
            used_tokens += item["schema_tokens"]
            continue
        if non_pinned_count >= cap_k:
            continue
        if budget is not None and used_tokens + item["schema_tokens"] > budget:
            continue
        selected.append(item)
        used_tokens += item["schema_tokens"]
        non_pinned_count += 1

    full_tokens = sum(r["schema_tokens"] for r in ranked)
    return {
        "plugin_id": PLUGIN_ID,
        "query": query,
        "catalog_size": len(tools),
        "shortlist_size": len(selected),
        "full_schema_tokens": full_tokens,
        "shortlist_schema_tokens": used_tokens,
        "token_savings_pct": round((1.0 - used_tokens / max(1, full_tokens)) * 100.0, 2),
        "selected_names": [s["name"] for s in selected],
        "shortlist": selected,
    }


def estimate_schema_savings(
    query: str,
    tools: list[dict[str, Any]],
    top_k: int = 5,
    daily_calls: int = 1000,
    input_price_per_million: float = 3.0,
) -> dict[str, Any]:
    """Quantify daily and monthly dollar savings from routing a tool shortlist."""
    res = select_tool_shortlist(query=query, tools=tools, top_k=top_k)
    saved_per_call = max(0, res["full_schema_tokens"] - res["shortlist_schema_tokens"])
    unit = float(input_price_per_million) / 1_000_000.0
    daily_saved_usd = saved_per_call * max(1, int(daily_calls)) * unit
    return {
        "plugin_id": PLUGIN_ID,
        "full_schema_tokens": res["full_schema_tokens"],
        "shortlist_schema_tokens": res["shortlist_schema_tokens"],
        "saved_tokens_per_call": saved_per_call,
        "token_savings_pct": res["token_savings_pct"],
        "daily_savings_usd": round(daily_saved_usd, 4),
        "monthly_savings_usd": round(daily_saved_usd * 30.0, 2),
        "selected_names": res["selected_names"],
    }


def batch_route_queries(
    cases: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    top_k: int = 3,
) -> dict[str, Any]:
    """Measure routing hit-rate@K and MRR over labeled query-to-tool test cases."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    recalls: list[float] = []
    mrrs: list[float] = []
    details: list[dict[str, Any]] = []

    for case in cases:
        query = str(case.get("query", ""))
        expected = set(str(n) for n in case.get("expected_tools", []))
        res = select_tool_shortlist(query=query, tools=tools, top_k=top_k)
        picked = res["selected_names"]
        hits = [n for n in picked if n in expected]
        recall = len(hits) / max(1, len(expected)) if expected else 1.0
        rr = 0.0
        for idx, name in enumerate(picked, start=1):
            if name in expected:
                rr = 1.0 / idx
                break
        recalls.append(recall)
        mrrs.append(rr)
        details.append({
            "query": query,
            "expected": sorted(expected),
            "selected": picked,
            "recall_at_k": round(recall, 4),
            "reciprocal_rank": round(rr, 4),
        })

    return {
        "plugin_id": PLUGIN_ID,
        "case_count": len(cases),
        "top_k": max(1, int(top_k)),
        "mean_recall_at_k": round(sum(recalls) / len(recalls), 4),
        "mrr": round(sum(mrrs) / len(mrrs), 4),
        "cases": details,
    }


def audit_catalog_ambiguity(
    tools: list[dict[str, Any]],
    similarity_threshold: float = 0.45,
) -> dict[str, Any]:
    """Find tool pairs with high Jaccard token overlap that may cause routing collisions."""
    if not isinstance(tools, list) or len(tools) < 2:
        raise ValueError("tools must contain at least 2 entries")
    token_sets = [(str(t.get("name", "")), set(_tool_doc_tokens(t))) for t in tools]
    collisions: list[dict[str, Any]] = []
    for (na, sa), (nb, sb) in itertools.combinations(token_sets, 2):
        union = sa | sb
        if not union:
            continue
        inter = sa & sb
        jaccard = len(inter) / len(union)
        if jaccard >= float(similarity_threshold):
            collisions.append({
                "tool_a": na,
                "tool_b": nb,
                "jaccard_similarity": round(jaccard, 4),
                "shared_terms": sorted(inter)[:10],
            })
    collisions.sort(key=lambda c: (-c["jaccard_similarity"], c["tool_a"], c["tool_b"]))
    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(tools),
        "similarity_threshold": float(similarity_threshold),
        "collision_count": len(collisions),
        "collisions": collisions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "select_tool_shortlist":
        return select_tool_shortlist(
            query=args["query"],
            tools=args["tools"],
            top_k=int(args.get("top_k", 5)),
            token_budget=int(args["token_budget"]) if args.get("token_budget") is not None else None,
            pinned_tools=args.get("pinned_tools"),
        )
    if name == "estimate_schema_savings":
        return estimate_schema_savings(
            query=args["query"],
            tools=args["tools"],
            top_k=int(args.get("top_k", 5)),
            daily_calls=int(args.get("daily_calls", 1000)),
            input_price_per_million=float(args.get("input_price_per_million", 3.0)),
        )
    if name == "batch_route_queries":
        return batch_route_queries(
            cases=args["cases"],
            tools=args["tools"],
            top_k=int(args.get("top_k", 3)),
        )
    if name == "audit_catalog_ambiguity":
        return audit_catalog_ambiguity(
            tools=args["tools"],
            similarity_threshold=float(args.get("similarity_threshold", 0.45)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Dynamic Tool-Subset Shortlist Selector CLI")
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
