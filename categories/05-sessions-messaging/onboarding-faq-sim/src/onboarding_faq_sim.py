"""Pure-stdlib FAQ knowledge-base coverage simulator with bilingual BM25 and blind-spot clustering."""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-onboarding-faq-sim"

_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "be",
    "do", "does", "did", "can", "how", "what", "why", "where", "when", "my", "i", "we", "you",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_faq_coverage",
        "description": "Match sample queries against FAQ entries via bilingual BM25 and report hit/partial/miss rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
                "hit_threshold": {"type": "number"},
                "partial_threshold": {"type": "number"},
            },
            "required": ["faqs", "queries"],
        },
    },
    {
        "name": "cluster_blind_spots",
        "description": "Cluster missed user queries into ranked missing-topic blind spots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "missed_queries": {"type": "array", "items": {"type": "string"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["missed_queries"],
        },
    },
    {
        "name": "compare_faq_revisions",
        "description": "Compare FAQ coverage metrics before and after adding or editing entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_faqs": {"type": "array", "items": {"type": "object"}},
                "candidate_faqs": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["baseline_faqs", "candidate_faqs", "queries"],
        },
    },
    {
        "name": "find_unused_faqs",
        "description": "Identify FAQ entries that never matched any sample user query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
                "partial_threshold": {"type": "number"},
            },
            "required": ["faqs", "queries"],
        },
    },
    {
        "name": "render_coverage_report",
        "description": "Render a coverage simulation result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "simulation": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["simulation"],
        },
    },
]


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.append(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.append(run)
        else:
            for i in range(len(run) - 1):
                out.append(run[i : i + 2])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _bm25_scores(query_toks: list[str], doc_toks_list: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    n = len(doc_toks_list)
    if n == 0 or not query_toks:
        return [0.0] * n
    df: collections.Counter[str] = collections.Counter()
    lengths: list[int] = []
    for toks in doc_toks_list:
        lengths.append(len(toks))
        for tok in set(toks):
            df[tok] += 1
    avgdl = sum(lengths) / max(1, n)
    scores: list[float] = []
    for d_idx, toks in enumerate(doc_toks_list):
        tf = collections.Counter(toks)
        dl = lengths[d_idx]
        total = 0.0
        for qt in set(query_toks):
            f = tf.get(qt, 0)
            if f == 0:
                continue
            idf = math.log((n - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            denom = f + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            total += idf * (f * (k1 + 1.0) / denom)
        scores.append(total)
    return scores


def simulate_faq_coverage(
    faqs: list[dict[str, Any]],
    queries: list[str],
    hit_threshold: float = 0.5,
    partial_threshold: float = 0.25,
) -> dict[str, Any]:
    """Match sample queries to FAQ entries via BM25 + query-term overlap and classify coverage."""
    if not isinstance(faqs, list) or not faqs:
        raise ValueError("faqs must be a non-empty list of objects")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list of strings")
    if not (0.0 < partial_threshold <= hit_threshold <= 1.0):
        raise ValueError("Require 0 < partial_threshold <= hit_threshold <= 1.0")

    doc_ids: list[str] = []
    doc_toks: list[list[str]] = []
    for idx, f in enumerate(faqs, start=1):
        if not isinstance(f, dict):
            continue
        doc_ids.append(str(f.get("id", f"FAQ-{idx:03d}")))
        kws = " ".join(str(k) for k in f.get("keywords", [])) if isinstance(f.get("keywords"), list) else ""
        doc_toks.append(_tokens(f"{f.get('question', '')} {kws} {f.get('answer', '')}"))

    hit_count = 0
    partial_count = 0
    miss_count = 0
    missed: list[str] = []
    results: list[dict[str, Any]] = []

    for raw_q in queries:
        q = str(raw_q).strip()
        if not q:
            continue
        qt = _tokens(q)
        bm_vals = _bm25_scores(qt, doc_toks)
        best_idx = 0
        best_conf = 0.0
        q_set = set(qt)
        for i, bms in enumerate(bm_vals):
            overlap = (len(q_set & set(doc_toks[i])) / len(q_set)) if q_set else 0.0
            conf = min(1.0, overlap * 0.65 + min(1.0, bms / 2.2) * 0.35)
            if conf > best_conf:
                best_conf = conf
                best_idx = i

        if best_conf >= hit_threshold:
            status = "hit"
            hit_count += 1
        elif best_conf >= partial_threshold:
            status = "partial"
            partial_count += 1
        else:
            status = "miss"
            miss_count += 1
            missed.append(q)

        results.append({
            "query": q,
            "status": status,
            "best_faq_id": doc_ids[best_idx] if best_conf > 0 else None,
            "confidence": round(best_conf, 3),
        })

    total = max(1, len(results))
    coverage_pct = round(((hit_count + partial_count * 0.5) / total) * 100.0, 1)
    return {
        "faq_count": len(doc_ids),
        "query_count": len(results),
        "hit_count": hit_count,
        "partial_count": partial_count,
        "miss_count": miss_count,
        "coverage_pct": coverage_pct,
        "missed_queries": missed,
        "results": results,
    }


def cluster_blind_spots(
    missed_queries: list[str],
    similarity_threshold: float = 0.3,
) -> dict[str, Any]:
    """Group uncovered queries into ranked blind-spot topic clusters."""
    if not isinstance(missed_queries, list):
        raise ValueError("missed_queries must be a list of strings")
    clusters: list[dict[str, Any]] = []
    for raw in missed_queries:
        q = str(raw).strip()
        if not q:
            continue
        tset = set(_tokens(q))
        best_idx = -1
        best_sim = 0.0
        for idx, cl in enumerate(clusters):
            sim = _jaccard(tset, cl["_tokens"])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx
        if best_idx == -1:
            clusters.append({"queries": [q], "_tokens": tset, "_freq": collections.Counter(tset)})
        else:
            cl = clusters[best_idx]
            cl["queries"].append(q)
            cl["_tokens"] |= tset
            cl["_freq"].update(tset)

    out = [
        {
            "cluster_id": f"GAP-{idx:02d}",
            "query_count": len(cl["queries"]),
            "topic_keywords": [k for k, _ in cl["_freq"].most_common(4)],
            "sample_queries": cl["queries"][:5],
        }
        for idx, cl in enumerate(clusters, start=1)
    ]
    out.sort(key=lambda c: (-c["query_count"], c["cluster_id"]))
    return {"cluster_count": len(out), "clusters": out}


def compare_faq_revisions(
    baseline_faqs: list[dict[str, Any]],
    candidate_faqs: list[dict[str, Any]],
    queries: list[str],
) -> dict[str, Any]:
    """Compare coverage metrics before and after FAQ catalog edits."""
    base = simulate_faq_coverage(baseline_faqs, queries)
    cand = simulate_faq_coverage(candidate_faqs, queries)
    return {
        "baseline_coverage_pct": base["coverage_pct"],
        "candidate_coverage_pct": cand["coverage_pct"],
        "coverage_delta_pct": round(cand["coverage_pct"] - base["coverage_pct"], 1),
        "misses_resolved": max(0, base["miss_count"] - cand["miss_count"]),
        "verdict": "improved" if cand["coverage_pct"] > base["coverage_pct"] else ("regressed" if cand["coverage_pct"] < base["coverage_pct"] else "unchanged"),
    }


def find_unused_faqs(
    faqs: list[dict[str, Any]],
    queries: list[str],
    partial_threshold: float = 0.25,
) -> dict[str, Any]:
    """Identify FAQ entries never matched by any sample query."""
    sim = simulate_faq_coverage(faqs, queries, partial_threshold=partial_threshold)
    used_ids = {r["best_faq_id"] for r in sim["results"] if r["status"] in ("hit", "partial") and r["best_faq_id"]}
    all_ids = [str(f.get("id", f"FAQ-{idx:03d}")) for idx, f in enumerate(faqs, start=1) if isinstance(f, dict)]
    unused = [fid for fid in all_ids if fid not in used_ids]
    return {"faq_count": len(all_ids), "used_count": len(used_ids), "unused_count": len(unused), "unused_faq_ids": unused}


def render_coverage_report(
    simulation: dict[str, Any],
    fmt: str = "markdown",
    title: str = "FAQ Coverage Simulation Report",
) -> dict[str, Any]:
    """Render coverage simulation telemetry as Markdown or JSON."""
    if not isinstance(simulation, dict):
        raise ValueError("simulation must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **simulation}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Coverage**: **{simulation.get('coverage_pct', 0)}%** | **Queries**: {simulation.get('query_count', 0)}",
        f"- **Hit**: {simulation.get('hit_count', 0)} | **Partial**: {simulation.get('partial_count', 0)} | **Miss**: {simulation.get('miss_count', 0)}",
    ]
    missed = simulation.get("missed_queries", [])
    if missed:
        lines.extend(["", "## Uncovered Queries"])
        for mq in missed[:10]:
            lines.append(f"- {mq}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "simulate_faq_coverage":
            result = simulate_faq_coverage(
                payload["faqs"],
                payload["queries"],
                float(payload.get("hit_threshold", 0.5)),
                float(payload.get("partial_threshold", 0.25)),
            )
        elif name == "cluster_blind_spots":
            result = cluster_blind_spots(payload["missed_queries"], float(payload.get("similarity_threshold", 0.3)))
        elif name == "compare_faq_revisions":
            result = compare_faq_revisions(payload["baseline_faqs"], payload["candidate_faqs"], payload["queries"])
        elif name == "find_unused_faqs":
            result = find_unused_faqs(payload["faqs"], payload["queries"], float(payload.get("partial_threshold", 0.25)))
        elif name == "render_coverage_report":
            result = render_coverage_report(
                payload["simulation"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "FAQ Coverage Simulation Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="FAQ knowledge-base coverage simulator")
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
