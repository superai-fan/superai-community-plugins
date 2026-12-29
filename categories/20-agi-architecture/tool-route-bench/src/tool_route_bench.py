"""Keyword, BM25, and TF-IDF intent-to-tool router accuracy benchmarker and overlap auditor."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-tool-route-bench"

STOPWORDS = frozenset({"the", "a", "an", "and", "or", "to", "for", "of", "in", "on", "with", "by", "from", "is", "are"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "route_query",
        "description": "Rank candidate tools for a query using keyword, tfidf, or bm25 scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tools": {"type": "array", "items": {"type": "object"}},
                "algorithm": {"type": "string", "enum": ["keyword", "tfidf", "bm25"], "default": "bm25"},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["query", "tools"],
        },
    },
    {
        "name": "score_router",
        "description": "Benchmark a tool router against labeled {query, expected_tool} cases with accuracy, MRR, and confusion matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "cases": {"type": "array", "items": {"type": "object"}},
                "algorithm": {"type": "string", "enum": ["keyword", "tfidf", "bm25"], "default": "bm25"},
                "k": {"type": "integer", "default": 3},
            },
            "required": ["tools", "cases"],
        },
    },
    {
        "name": "compare_routers",
        "description": "Compare keyword, tfidf, and bm25 routing accuracy on the same labeled benchmark dataset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "cases": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer", "default": 3},
            },
            "required": ["tools", "cases"],
        },
    },
    {
        "name": "detect_tool_overlap",
        "description": "Detect overlapping tool descriptions/tags that increase routing confusion risk.",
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
    ascii_t = [t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in STOPWORDS and len(t) > 1]
    cjk_t: list[str] = []
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.append(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.append(run[i : i + 2])
    return ascii_t + cjk_t


def _tool_doc(tool: dict[str, Any]) -> str:
    name = str(tool.get("name", "")).replace("_", " ").replace("-", " ")
    desc = str(tool.get("description", ""))
    tags = " ".join(str(t) for t in tool.get("tags", []))
    return f"{name} {name} {tags} {desc}"


def _build_tfidf(docs_tokens: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, float]]:
    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for t in set(toks):
            df[t] += 1
    idf = {t: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for t, freq in df.items()}
    vecs = []
    for toks in docs_tokens:
        tf = Counter(toks)
        total = max(1, len(toks))
        vecs.append({t: (c / total) * idf[t] for t, c in tf.items()})
    return vecs, idf


def _cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
    na = math.sqrt(sum(v * v for v in vec_a.values()))
    nb = math.sqrt(sum(v * v for v in vec_b.values()))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def _score_query_against_tools(
    query: str,
    tools: list[dict[str, Any]],
    algorithm: str,
    docs_tokens: list[list[str]],
    vecs: list[dict[str, float]],
    idf: dict[str, float],
    df: Counter[str],
    avgdl: float,
) -> list[tuple[str, float]]:
    qtoks = _tokenize(query)
    if algorithm == "keyword":
        qset = set(qtoks)
        scored = []
        for tool, toks in zip(tools, docs_tokens):
            tset = set(toks)
            score = (len(qset & tset) / len(qset)) if qset else 0.0
            scored.append((str(tool["name"]), score))
    elif algorithm == "tfidf":
        qtf = Counter(qtoks)
        qlen = max(1, len(qtoks))
        qvec = {t: (c / qlen) * idf.get(t, 1.0) for t, c in qtf.items()}
        scored = [(str(tool["name"]), _cosine(qvec, v)) for tool, v in zip(tools, vecs)]
    elif algorithm == "bm25":
        n_docs = len(docs_tokens)
        k1, b = 1.5, 0.75
        scored = []
        for tool, toks in zip(tools, docs_tokens):
            tf = Counter(toks)
            dl = len(toks)
            total = 0.0
            for t in qtoks:
                f = tf.get(t, 0)
                if f == 0:
                    continue
                b_idf = math.log((n_docs - df[t] + 0.5) / (df[t] + 0.5) + 1.0)
                denom = f + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
                total += b_idf * ((f * (k1 + 1.0)) / denom)
            scored.append((str(tool["name"]), total))
    else:
        raise ValueError(f"unsupported algorithm: '{algorithm}'")

    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored


def _prepare_index(tools: list[dict[str, Any]]) -> tuple[list[list[str]], list[dict[str, float]], dict[str, float], Counter[str], float]:
    docs_tokens = [_tokenize(_tool_doc(t)) for t in tools]
    vecs, idf = _build_tfidf(docs_tokens)
    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for t in set(toks):
            df[t] += 1
    avgdl = sum(len(t) for t in docs_tokens) / max(1, len(docs_tokens))
    return docs_tokens, vecs, idf, df, avgdl


def route_query(query: str, tools: list[dict[str, Any]], algorithm: str = "bm25", top_k: int = 3) -> dict[str, Any]:
    """Rank candidate tools for a query using the specified routing algorithm."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    docs_tokens, vecs, idf, df, avgdl = _prepare_index(tools)
    ranked = _score_query_against_tools(query, tools, algorithm, docs_tokens, vecs, idf, df, avgdl)
    hits = [{"tool": name, "score": round(score, 4)} for name, score in ranked[: max(1, top_k)]]
    return {"plugin_id": PLUGIN_ID, "query": query, "algorithm": algorithm, "selected": hits[0]["tool"], "ranking": hits}


def score_router(tools: list[dict[str, Any]], cases: list[dict[str, Any]], algorithm: str = "bm25", k: int = 3) -> dict[str, Any]:
    """Benchmark a routing algorithm across labeled query cases."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    docs_tokens, vecs, idf, df, avgdl = _prepare_index(tools)

    top1 = 0
    topk = 0
    rr_list: list[float] = []
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    misses: list[dict[str, Any]] = []

    for case in cases:
        query = str(case["query"])
        expected = str(case["expected_tool"])
        ranked = _score_query_against_tools(query, tools, algorithm, docs_tokens, vecs, idf, df, avgdl)
        names = [n for n, _ in ranked]
        predicted = names[0]
        confusion[expected][predicted] += 1
        if predicted == expected:
            top1 += 1
        if expected in names[:k]:
            topk += 1
        rank = names.index(expected) + 1 if expected in names else None
        rr_list.append((1.0 / rank) if rank is not None else 0.0)
        if predicted != expected:
            misses.append({"query": query, "expected": expected, "predicted": predicted, "expected_rank": rank})

    n = len(cases)
    return {
        "plugin_id": PLUGIN_ID,
        "algorithm": algorithm,
        "case_count": n,
        "top1_accuracy": round(top1 / n, 4),
        f"top{k}_accuracy": round(topk / n, 4),
        "mrr": round(statistics.mean(rr_list), 4),
        "miss_count": len(misses),
        "confusion_matrix": {exp: dict(preds) for exp, preds in sorted(confusion.items())},
        "misses": misses,
    }


def compare_routers(tools: list[dict[str, Any]], cases: list[dict[str, Any]], k: int = 3) -> dict[str, Any]:
    """Compare keyword, tfidf, and bm25 routing algorithms on the same benchmark."""
    rows = []
    for algo in ("keyword", "tfidf", "bm25"):
        res = score_router(tools, cases, algorithm=algo, k=k)
        rows.append(
            {
                "algorithm": algo,
                "top1_accuracy": res["top1_accuracy"],
                f"top{k}_accuracy": res[f"top{k}_accuracy"],
                "mrr": res["mrr"],
                "miss_count": res["miss_count"],
            }
        )
    rows.sort(key=lambda r: (-r["top1_accuracy"], -r["mrr"], r["algorithm"]))
    return {"plugin_id": PLUGIN_ID, "recommended": rows[0]["algorithm"], "comparison": rows}


def detect_tool_overlap(tools: list[dict[str, Any]], similarity_threshold: float = 0.45) -> dict[str, Any]:
    """Find pairs of tools whose descriptions/tags overlap heavily."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    docs_tokens = [_tokenize(_tool_doc(t)) for t in tools]
    vecs, _ = _build_tfidf(docs_tokens)
    overlaps = []
    for i in range(len(tools)):
        for j in range(i + 1, len(tools)):
            sim = _cosine(vecs[i], vecs[j])
            if sim >= similarity_threshold:
                overlaps.append({"tool_a": str(tools[i]["name"]), "tool_b": str(tools[j]["name"]), "similarity": round(sim, 4)})
    overlaps.sort(key=lambda p: -p["similarity"])
    return {"plugin_id": PLUGIN_ID, "tool_count": len(tools), "overlap_count": len(overlaps), "overlaps": overlaps}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "route_query":
        return route_query(
            query=args["query"],
            tools=args["tools"],
            algorithm=str(args.get("algorithm", "bm25")),
            top_k=int(args.get("top_k", 3)),
        )
    if name == "score_router":
        return score_router(
            tools=args["tools"],
            cases=args["cases"],
            algorithm=str(args.get("algorithm", "bm25")),
            k=int(args.get("k", 3)),
        )
    if name == "compare_routers":
        return compare_routers(tools=args["tools"], cases=args["cases"], k=int(args.get("k", 3)))
    if name == "detect_tool_overlap":
        return detect_tool_overlap(tools=args["tools"], similarity_threshold=float(args.get("similarity_threshold", 0.45)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Intent-to-Tool Router Accuracy Benchmarker CLI")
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
