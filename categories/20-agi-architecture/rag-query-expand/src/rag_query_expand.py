"""Offline query decomposition, domain synonym expansion, HyDE template spec, and retrieval planner."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-query-expand"

DEFAULT_LEXICON: dict[str, list[str]] = {
    "latency": ["response time", "delay", "p95"],
    "cost": ["pricing", "spend", "billing"],
    "cache": ["caching", "prefix cache", "memoization"],
    "rag": ["retrieval augmented generation", "vector search"],
    "error": ["failure", "exception", "fault"],
    "security": ["zero trust", "isolation", "access control"],
    "延迟": ["响应时间", "耗时"],
    "成本": ["费用", "定价", "开销"],
    "缓存": ["前缀缓存", "复用"],
}

SPLIT_PATTERNS = (
    r"\s+and\s+then\s+",
    r"\s+and\s+also\s+",
    r"\s+as\s+well\s+as\s+",
    r"\s+compared\s+to\s+",
    r"\s+versus\s+",
    r"\s+vs\.?\s+",
    r"\s+and\s+",
    r"[;；]",
    r"\s*以及\s*",
    r"\s*并且\s*",
    r"\s*同时\s*",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decompose_query",
        "description": "Split a multi-hop or comparative query into clean atomic sub-queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_subqueries": {"type": "integer", "default": 4},
            },
            "required": ["query"],
        },
    },
    {
        "name": "expand_synonyms",
        "description": "Expand query keywords using built-in and optional custom domain synonym lexicons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "lexicon": {"type": "object"},
                "max_variants": {"type": "integer", "default": 4},
            },
            "required": ["query"],
        },
    },
    {
        "name": "build_hyde_spec",
        "description": "Construct a deterministic offline HyDE hypothetical-passage template spec for retrieval.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "domain": {"type": "string", "default": "technical"},
                "target_words": {"type": "integer", "default": 90},
            },
            "required": ["query"],
        },
    },
    {
        "name": "compile_retrieval_plan",
        "description": "Combine decomposition, synonym expansion, and RRF fusion weights into one retrieval plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "lexicon": {"type": "object"},
                "top_k_per_query": {"type": "integer", "default": 6},
                "max_subqueries": {"type": "integer", "default": 4},
            },
            "required": ["query"],
        },
    },
]


def _detect_query_intent(query: str) -> str:
    low = query.lower()
    if any(k in low for k in ("compare", "versus", "vs", "difference", "对比", "区别")):
        return "comparison"
    if any(k in low for k in ("how", "steps", "guide", "如何", "怎么", "步骤")):
        return "procedural"
    if any(k in low for k in ("why", "cause", "reason", "为什么", "原因")):
        return "causal"
    if any(k in low for k in ("list", "top", "best", "哪些", "推荐")):
        return "enumeration"
    return "factoid"


def decompose_query(query: str, max_subqueries: int = 4) -> dict[str, Any]:
    """Decompose compound or comparative queries into atomic retrieval sub-queries."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    clean = query.strip().rstrip("?!。？！")
    intent = _detect_query_intent(clean)
    cap = max(1, int(max_subqueries))

    parts = [clean]
    if intent == "comparison":
        m = re.match(r"^(?:compare\s+)?(.+?)\s+(?:vs\.?|versus|compared\s+to)\s+(.+)$", clean, flags=re.IGNORECASE)
        if m:
            left = m.group(1).strip()
            right = m.group(2).strip()
            parts = [f"{left} overview and characteristics", f"{right} overview and characteristics", clean]
    if len(parts) == 1:
        working = [clean]
        for pat in SPLIT_PATTERNS:
            nxt: list[str] = []
            for item in working:
                splits = [s.strip(" ,，") for s in re.split(pat, item, flags=re.IGNORECASE) if s.strip(" ,，")]
                if len(splits) > 1 and all(len(s) >= 4 for s in splits):
                    nxt.extend(splits)
                else:
                    nxt.append(item)
            working = nxt
        parts = working

    deduped: list[str] = []
    seen: set[str] = set()
    for p in parts:
        key = p.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(p)
    subqueries = deduped[:cap]
    return {
        "plugin_id": PLUGIN_ID,
        "original_query": query.strip(),
        "intent": intent,
        "is_multi_hop": len(subqueries) > 1,
        "subquery_count": len(subqueries),
        "subqueries": subqueries,
    }


def _merge_lexicon(custom: dict[str, Any] | None) -> dict[str, list[str]]:
    merged = {k.lower(): list(v) for k, v in DEFAULT_LEXICON.items()}
    if isinstance(custom, dict):
        for term, syns in custom.items():
            if isinstance(syns, list):
                merged[str(term).lower()] = [str(s) for s in syns if str(s).strip()]
    return merged


def expand_synonyms(
    query: str,
    lexicon: dict[str, Any] | None = None,
    max_variants: int = 4,
) -> dict[str, Any]:
    """Generate lexical synonym expansions for a query using built-in and custom lexicons."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    lex = _merge_lexicon(lexicon)
    low = query.lower()
    matched: dict[str, list[str]] = {}
    variants: list[str] = [query.strip()]

    for term, syns in sorted(lex.items()):
        if term in low:
            matched[term] = syns
            for syn in syns:
                replaced = re.sub(re.escape(term), syn, query.strip(), count=1, flags=re.IGNORECASE)
                if replaced.lower() != low and replaced not in variants:
                    variants.append(replaced)

    cap = max(1, int(max_variants))
    expanded_terms = sorted({s for vals in matched.values() for s in vals})
    return {
        "plugin_id": PLUGIN_ID,
        "original_query": query.strip(),
        "matched_terms": matched,
        "expanded_terms": expanded_terms,
        "variant_count": len(variants[:cap]),
        "variants": variants[:cap],
    }


def build_hyde_spec(
    query: str,
    domain: str = "technical",
    target_words: int = 90,
) -> dict[str, Any]:
    """Emit a structured offline HyDE prompt and embedding-fusion spec."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    intent = _detect_query_intent(query)
    words = max(30, min(300, int(target_words)))
    prompt = (
        f"Write a concise {domain} passage (~{words} words) that directly answers the following "
        f"{intent} question with concrete terminology and factual structure.\n"
        f"Question: {query.strip()}"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "domain": domain,
        "intent": intent,
        "target_words": words,
        "hyde_prompt": prompt,
        "embedding_weight": 0.45 if intent in ("factoid", "causal") else 0.35,
        "original_query_weight": 0.55 if intent in ("factoid", "causal") else 0.65,
        "suggested_temperature": 0.2,
    }


def compile_retrieval_plan(
    query: str,
    lexicon: dict[str, Any] | None = None,
    top_k_per_query: int = 6,
    max_subqueries: int = 4,
) -> dict[str, Any]:
    """Compile decomposition, synonym variants, and RRF fusion parameters into a retrieval plan."""
    decomp = decompose_query(query, max_subqueries=max_subqueries)
    expanded = expand_synonyms(query, lexicon=lexicon, max_variants=4)
    hyde = build_hyde_spec(query)

    plan_queries: list[dict[str, Any]] = []
    for idx, sq in enumerate(decomp["subqueries"], start=1):
        plan_queries.append({
            "slot": f"sub_{idx}",
            "text": sq,
            "kind": "subquery",
            "weight": 1.0,
            "top_k": max(1, int(top_k_per_query)),
        })
    for idx, var in enumerate(expanded["variants"][1:], start=1):
        plan_queries.append({
            "slot": f"exp_{idx}",
            "text": var,
            "kind": "synonym_expansion",
            "weight": 0.7,
            "top_k": max(1, int(top_k_per_query) - 1),
        })

    return {
        "plugin_id": PLUGIN_ID,
        "original_query": query.strip(),
        "intent": decomp["intent"],
        "strategy": "multi_hop_rrf" if decomp["is_multi_hop"] else "expanded_rrf",
        "fusion_method": "reciprocal_rank_fusion",
        "rrf_k": 60,
        "total_retrieval_calls": len(plan_queries),
        "hyde_enabled": len(decomp["subqueries"]) == 1,
        "hyde_prompt": hyde["hyde_prompt"],
        "queries": plan_queries,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "decompose_query":
        return decompose_query(query=args["query"], max_subqueries=int(args.get("max_subqueries", 4)))
    if name == "expand_synonyms":
        return expand_synonyms(
            query=args["query"],
            lexicon=args.get("lexicon"),
            max_variants=int(args.get("max_variants", 4)),
        )
    if name == "build_hyde_spec":
        return build_hyde_spec(
            query=args["query"],
            domain=str(args.get("domain", "technical")),
            target_words=int(args.get("target_words", 90)),
        )
    if name == "compile_retrieval_plan":
        return compile_retrieval_plan(
            query=args["query"],
            lexicon=args.get("lexicon"),
            top_k_per_query=int(args.get("top_k_per_query", 6)),
            max_subqueries=int(args.get("max_subqueries", 4)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Offline Query Decomposition & HyDE Spec CLI")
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
