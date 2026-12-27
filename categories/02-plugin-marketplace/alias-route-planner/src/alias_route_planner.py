"""Pure-stdlib plugin intent-tag collision analyzer and dynamic-router disambiguator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-alias-route-planner"

_LATIN_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_STOP_WORDS: frozenset[str] = frozenset({
    "a", "an", "the", "and", "or", "for", "with", "from", "into", "of", "to", "in", "on", "by",
    "via", "is", "are", "this", "that", "tool", "plugin", "superai", "pure", "offline", "python",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_tag_overlap_matrix",
        "description": "Compute pairwise Jaccard similarity and shared intent tags across a plugin catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "min_jaccard": {"type": "number"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "detect_query_ambiguity",
        "description": "Score sample queries against plugins and flag ambiguous queries with narrow top-1/top-2 margins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
                "margin_threshold": {"type": "number"},
                "top_k": {"type": "integer"},
            },
            "required": ["catalog", "queries"],
        },
    },
    {
        "name": "suggest_disambiguating_tags",
        "description": "Suggest differentiating tags for colliding plugins from slugs and summaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "min_jaccard": {"type": "number"},
                "max_suggestions": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "evaluate_routing_accuracy",
        "description": "Evaluate Top-1, Top-K hit rate, and MRR on labeled query-to-plugin test cases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "labeled_queries": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["catalog", "labeled_queries"],
        },
    },
    {
        "name": "build_alias_route_table",
        "description": "Build a deterministic alias -> plugin_id routing table flagging unresolved collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
]


def _plugin_id(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def _tag_set(entry: dict[str, Any]) -> set[str]:
    tags = entry.get("intent_tags") or []
    return {str(t).strip().lower() for t in tags if str(t).strip()}


def _tokenize(text: str) -> set[str]:
    low = text.lower()
    tokens: set[str] = set()
    for tok in _LATIN_TOKEN_RE.findall(low):
        if len(tok) >= 2 and tok not in _STOP_WORDS:
            tokens.add(tok)
            for part in re.split(r"[-_]", tok):
                if len(part) >= 2 and part not in _STOP_WORDS:
                    tokens.add(part)
    for chunk in _CJK_RE.findall(low):
        if len(chunk) == 1:
            tokens.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                tokens.add(chunk[i : i + 2])
    return tokens


def _score_plugin(query: str, entry: dict[str, Any]) -> float:
    q_low = query.strip().lower()
    if not q_low:
        return 0.0
    q_tokens = _tokenize(q_low)
    tags = _tag_set(entry)
    score = 0.0
    slug = str(entry.get("slug", "")).lower()
    pid = _plugin_id(entry).lower()
    if slug and (q_low == slug or q_low == pid):
        score += 10.0
    elif slug and slug in q_low:
        score += 4.0

    for tag in tags:
        if q_low == tag:
            score += 5.0
        elif tag in q_low or q_low in tag:
            score += 2.0
        t_toks = _tokenize(tag)
        if t_toks and q_tokens:
            score += len(q_tokens & t_toks) * 1.2

    summary = " ".join([
        str(entry.get("name_en", "")),
        str(entry.get("name_zh", "")),
        str(entry.get("summary_en", "")),
        str(entry.get("summary_zh", "")),
    ])
    s_toks = _tokenize(summary)
    if s_toks and q_tokens:
        score += len(q_tokens & s_toks) * 0.6
    return round(score, 4)


def compute_tag_overlap_matrix(
    catalog: list[dict[str, Any]],
    min_jaccard: float = 0.2,
) -> dict[str, Any]:
    """Compute pairwise Jaccard similarity and shared tags across plugins."""
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("catalog must be a non-empty list of plugin objects")
    threshold = max(0.0, min(1.0, float(min_jaccard)))
    pairs: list[dict[str, Any]] = []
    for i in range(len(catalog)):
        pi, ti = _plugin_id(catalog[i]), _tag_set(catalog[i])
        for j in range(i + 1, len(catalog)):
            pj, tj = _plugin_id(catalog[j]), _tag_set(catalog[j])
            union = ti | tj
            shared = sorted(ti & tj)
            jacc = (len(shared) / len(union)) if union else 0.0
            if jacc >= threshold and shared:
                pairs.append({
                    "plugin_a": pi,
                    "plugin_b": pj,
                    "jaccard": round(jacc, 4),
                    "shared_tags": shared,
                })
    pairs.sort(key=lambda p: p["jaccard"], reverse=True)
    return {
        "plugin_count": len(catalog),
        "min_jaccard": threshold,
        "collision_pair_count": len(pairs),
        "collisions": pairs,
    }


def _rank_query(catalog: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    ranked = [{"plugin_id": _plugin_id(entry), "score": _score_plugin(query, entry)} for entry in catalog]
    ranked.sort(key=lambda item: (-item["score"], item["plugin_id"]))
    return ranked


def detect_query_ambiguity(
    catalog: list[dict[str, Any]],
    queries: list[str],
    margin_threshold: float = 1.0,
    top_k: int = 3,
) -> dict[str, Any]:
    """Identify queries whose top-1 vs top-2 routing scores are too close."""
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("catalog must be a non-empty list")
    if not isinstance(queries, list):
        raise ValueError("queries must be a list of strings")
    k = max(1, int(top_k))
    results: list[dict[str, Any]] = []
    ambiguous_count = 0

    for raw_q in queries:
        q = str(raw_q)
        ranked = _rank_query(catalog, q)
        top = ranked[:k]
        top1 = ranked[0]["score"] if ranked else 0.0
        top2 = ranked[1]["score"] if len(ranked) > 1 else 0.0
        margin = round(top1 - top2, 4)
        no_match = top1 == 0.0
        ambiguous = (not no_match) and (len(ranked) > 1) and (margin <= margin_threshold)
        if ambiguous:
            ambiguous_count += 1
        results.append({
            "query": q,
            "no_match": no_match,
            "ambiguous": ambiguous,
            "margin": margin,
            "candidates": top,
        })

    return {
        "query_count": len(queries),
        "ambiguous_count": ambiguous_count,
        "results": results,
    }


def suggest_disambiguating_tags(
    catalog: list[dict[str, Any]],
    min_jaccard: float = 0.2,
    max_suggestions: int = 4,
) -> dict[str, Any]:
    """Suggest unique differentiating tags for plugins in colliding pairs."""
    overlap = compute_tag_overlap_matrix(catalog, min_jaccard=min_jaccard)
    by_id = {_plugin_id(e): e for e in catalog}
    all_tags_freq: dict[str, int] = {}
    for e in catalog:
        for t in _tag_set(e):
            all_tags_freq[t] = all_tags_freq.get(t, 0) + 1

    suggestions: dict[str, list[str]] = {}
    for pair in overlap["collisions"]:
        a_id, b_id = pair["plugin_a"], pair["plugin_b"]
        for me_id, other_id in ((a_id, b_id), (b_id, a_id)):
            me, other = by_id[me_id], by_id[other_id]
            me_terms = _tokenize(
                " ".join([
                    str(me.get("slug", "")),
                    str(me.get("name_en", "")),
                    str(me.get("summary_en", "")),
                    str(me.get("summary_zh", "")),
                ])
            )
            other_terms = _tokenize(
                " ".join([
                    str(other.get("slug", "")),
                    str(other.get("name_en", "")),
                    str(other.get("summary_en", "")),
                    str(other.get("summary_zh", "")),
                ])
            )
            existing = _tag_set(me)
            unique = sorted(
                t for t in (me_terms - other_terms - existing)
                if all_tags_freq.get(t, 0) == 0
            )
            bucket = suggestions.setdefault(me_id, [])
            for tok in unique:
                if tok not in bucket and len(bucket) < max_suggestions:
                    bucket.append(tok)

    return {
        "colliding_pairs": overlap["collision_pair_count"],
        "suggestions": suggestions,
    }


def evaluate_routing_accuracy(
    catalog: list[dict[str, Any]],
    labeled_queries: list[dict[str, str]],
    top_k: int = 3,
) -> dict[str, Any]:
    """Compute Top-1, Top-K accuracy, and MRR on labeled query pairs."""
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("catalog must be a non-empty list")
    if not isinstance(labeled_queries, list) or not labeled_queries:
        raise ValueError("labeled_queries must be a non-empty list")
    k = max(1, int(top_k))
    top1_hits = 0
    topk_hits = 0
    rr_sum = 0.0
    failures: list[dict[str, Any]] = []

    for item in labeled_queries:
        q = str(item["query"])
        expected = str(item["expected_plugin"])
        ranked = _rank_query(catalog, q)
        ids = [r["plugin_id"] for r in ranked]
        rank = (ids.index(expected) + 1) if expected in ids and ranked[ids.index(expected)]["score"] > 0 else 0
        if rank == 1:
            top1_hits += 1
        if 0 < rank <= k:
            topk_hits += 1
        if rank > 0:
            rr_sum += 1.0 / rank
        if rank != 1:
            failures.append({
                "query": q,
                "expected": expected,
                "rank": rank or None,
                "predicted": ids[0] if ids else None,
            })

    total = len(labeled_queries)
    return {
        "total": total,
        "top_k": k,
        "top1_accuracy": round(top1_hits / total, 4),
        "topk_accuracy": round(topk_hits / total, 4),
        "mrr": round(rr_sum / total, 4),
        "failures": failures,
    }


def build_alias_route_table(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a deterministic alias -> plugin_id table and report unresolved collisions."""
    if not isinstance(catalog, list) or not catalog:
        raise ValueError("catalog must be a non-empty list")
    owners: dict[str, list[str]] = {}
    for entry in catalog:
        pid = _plugin_id(entry)
        aliases = set(_tag_set(entry))
        if entry.get("slug"):
            aliases.add(str(entry["slug"]).strip().lower())
        for alias in aliases:
            owners.setdefault(alias, []).append(pid)

    unique_routes: dict[str, str] = {}
    collisions: dict[str, list[str]] = {}
    for alias, pid_list in sorted(owners.items()):
        uniq_pids = sorted(set(pid_list))
        if len(uniq_pids) == 1:
            unique_routes[alias] = uniq_pids[0]
        else:
            collisions[alias] = uniq_pids

    return {
        "plugin_count": len(catalog),
        "unique_alias_count": len(unique_routes),
        "collision_count": len(collisions),
        "routes": unique_routes,
        "collisions": collisions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_tag_overlap_matrix":
            res = compute_tag_overlap_matrix(args["catalog"], min_jaccard=float(args.get("min_jaccard", 0.2)))
        elif tool_name == "detect_query_ambiguity":
            res = detect_query_ambiguity(
                args["catalog"],
                args["queries"],
                margin_threshold=float(args.get("margin_threshold", 1.0)),
                top_k=int(args.get("top_k", 3)),
            )
        elif tool_name == "suggest_disambiguating_tags":
            res = suggest_disambiguating_tags(
                args["catalog"],
                min_jaccard=float(args.get("min_jaccard", 0.2)),
                max_suggestions=int(args.get("max_suggestions", 4)),
            )
        elif tool_name == "evaluate_routing_accuracy":
            res = evaluate_routing_accuracy(
                args["catalog"],
                args["labeled_queries"],
                top_k=int(args.get("top_k", 3)),
            )
        elif tool_name == "build_alias_route_table":
            res = build_alias_route_table(args["catalog"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin intent-tag collision and route planner")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
