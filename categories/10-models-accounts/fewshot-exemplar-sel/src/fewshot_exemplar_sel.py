"""Pure-stdlib dynamic few-shot exemplar selector using BM25, MMR, and label balance."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-fewshot-exemplar-sel"

_WORD_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")
_TOK_EST_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "select_exemplars",
        "description": "Select diverse, relevant, label-balanced exemplars under a strict token budget via BM25 + MMR.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "exemplars": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
                "max_tokens": {"type": "integer"},
                "lambda_mmr": {"type": "number"},
                "max_per_label": {"type": "integer"},
                "output_format": {"type": "string", "enum": ["plain", "xml", "messages"]},
            },
            "required": ["query", "exemplars"],
        },
    },
    {
        "name": "score_bm25",
        "description": "Rank candidate exemplars against a query using BM25 relevance scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "exemplars": {"type": "array", "items": {"type": "object"}},
                "k1": {"type": "number"},
                "b": {"type": "number"},
            },
            "required": ["query", "exemplars"],
        },
    },
    {
        "name": "check_label_balance",
        "description": "Inspect label counts and normalized Shannon entropy across an exemplar list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exemplars": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["exemplars"],
        },
    },
    {
        "name": "format_fewshot_block",
        "description": "Render exemplars as a plain, xml, or messages few-shot prompt block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exemplars": {"type": "array", "items": {"type": "object"}},
                "output_format": {"type": "string", "enum": ["plain", "xml", "messages"]},
            },
            "required": ["exemplars"],
        },
    },
    {
        "name": "audit_redundancy",
        "description": "Find near-duplicate exemplar pairs above a Jaccard similarity threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exemplars": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["exemplars"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _WORD_RE.findall(text)]


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOK_EST_RE.findall(text)) * 0.85))


def _normalize_exemplars(exemplars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(exemplars, list) or not exemplars:
        raise ValueError("exemplars must be a non-empty list of objects")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(exemplars):
        if not isinstance(raw, dict):
            raise ValueError(f"exemplar at index {idx} must be an object")
        inp = str(raw.get("input", ""))
        out = str(raw.get("output", ""))
        label = str(raw.get("label", out if out and len(out) <= 24 else "unlabeled"))
        combined = f"{inp} {out}".strip()
        toks = int(raw["tokens"]) if raw.get("tokens") is not None else _estimate_tokens(combined) + 6
        norm.append({
            "id": str(raw.get("id", f"ex-{idx}")),
            "input": inp,
            "output": out,
            "label": label,
            "tokens": max(0, toks),
            "terms": _tokenize(inp),
            "term_set": set(_tokenize(inp)),
        })
    return norm


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def _compute_bm25_scores(
    query: str,
    docs: list[dict[str, Any]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    q_terms = _tokenize(query)
    n_docs = len(docs)
    if not q_terms or n_docs == 0:
        return [0.0] * n_docs
    avg_dl = sum(len(d["terms"]) for d in docs) / n_docs or 1.0
    df: Counter[str] = Counter()
    for d in docs:
        for term in d["term_set"]:
            df[term] += 1

    scores: list[float] = []
    for d in docs:
        tf = Counter(d["terms"])
        dl = len(d["terms"])
        score = 0.0
        for qt in q_terms:
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            doc_freq = df.get(qt, 0)
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / avg_dl)
            score += idf * (freq * (k1 + 1.0) / denom)
        scores.append(score)
    return scores


def score_bm25(query: str, exemplars: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> dict[str, Any]:
    """Rank candidate exemplars against a query using BM25."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    norm = _normalize_exemplars(exemplars)
    scores = _compute_bm25_scores(query, norm, k1=k1, b=b)
    ranked = [
        {"id": d["id"], "label": d["label"], "tokens": d["tokens"], "bm25": round(sc, 4)}
        for d, sc in zip(norm, scores)
    ]
    ranked.sort(key=lambda item: (-item["bm25"], item["tokens"], item["id"]))
    return {"query": query, "count": len(ranked), "ranked": ranked}


def check_label_balance(exemplars: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute label distribution and normalized Shannon entropy."""
    norm = _normalize_exemplars(exemplars)
    counts = Counter(d["label"] for d in norm)
    total = len(norm)
    num_labels = len(counts)
    if num_labels <= 1:
        entropy_norm = 0.0 if num_labels == 1 else 0.0
    else:
        entropy = -sum((c / total) * math.log2(c / total) for c in counts.values())
        entropy_norm = entropy / math.log2(num_labels)
    return {
        "total": total,
        "unique_labels": num_labels,
        "counts": dict(sorted(counts.items())),
        "normalized_entropy": round(entropy_norm, 4),
        "balanced": num_labels > 1 and entropy_norm >= 0.85,
    }


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_fewshot_block(exemplars: list[dict[str, Any]], output_format: str = "plain") -> dict[str, Any]:
    """Format selected exemplars into plain, xml, or messages prompt content."""
    if output_format not in ("plain", "xml", "messages"):
        raise ValueError("output_format must be 'plain', 'xml', or 'messages'")
    if not isinstance(exemplars, list):
        raise ValueError("exemplars must be a list")

    if output_format == "messages":
        msgs: list[dict[str, str]] = []
        for ex in exemplars:
            msgs.append({"role": "user", "content": str(ex.get("input", ""))})
            msgs.append({"role": "assistant", "content": str(ex.get("output", ""))})
        return {"output_format": "messages", "count": len(exemplars), "messages": msgs}

    if output_format == "xml":
        blocks = [
            f'<example id="{_xml_escape(str(ex.get("id", idx)))}" label="{_xml_escape(str(ex.get("label", "")))}">\n'
            f'  <input>{_xml_escape(str(ex.get("input", "")))}</input>\n'
            f'  <output>{_xml_escape(str(ex.get("output", "")))}</output>\n'
            f"</example>"
            for idx, ex in enumerate(exemplars)
        ]
        return {"output_format": "xml", "count": len(exemplars), "text": "\n".join(blocks)}

    blocks = [
        f"Example {idx + 1} Input: {ex.get('input', '')}\nExample {idx + 1} Output: {ex.get('output', '')}"
        for idx, ex in enumerate(exemplars)
    ]
    return {"output_format": "plain", "count": len(exemplars), "text": "\n\n".join(blocks)}


def audit_redundancy(exemplars: list[dict[str, Any]], threshold: float = 0.7) -> dict[str, Any]:
    """Identify near-duplicate exemplar pairs above a Jaccard threshold."""
    if not (0.0 < threshold <= 1.0):
        raise ValueError("threshold must be in (0.0, 1.0]")
    norm = _normalize_exemplars(exemplars)
    pairs: list[dict[str, Any]] = []
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            sim = _jaccard(norm[i]["term_set"], norm[j]["term_set"])
            if sim >= threshold:
                pairs.append({
                    "id_a": norm[i]["id"],
                    "id_b": norm[j]["id"],
                    "similarity": round(sim, 4),
                })
    pairs.sort(key=lambda item: -item["similarity"])
    return {"threshold": threshold, "duplicate_pair_count": len(pairs), "pairs": pairs}


def select_exemplars(
    query: str,
    exemplars: list[dict[str, Any]],
    k: int = 3,
    max_tokens: int = 2000,
    lambda_mmr: float = 0.7,
    max_per_label: int | None = None,
    output_format: str = "plain",
) -> dict[str, Any]:
    """Select optimal few-shot exemplars using BM25 + MMR + label balance + token budget."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    if k < 1:
        raise ValueError("k must be >= 1")
    if max_tokens <= 0:
        raise ValueError("max_tokens must be > 0")
    if not (0.0 <= lambda_mmr <= 1.0):
        raise ValueError("lambda_mmr must be in [0.0, 1.0]")
    if max_per_label is not None and max_per_label < 1:
        raise ValueError("max_per_label must be >= 1")

    norm = _normalize_exemplars(exemplars)
    raw_bm25 = _compute_bm25_scores(query, norm)
    max_bm25 = max(raw_bm25) if raw_bm25 else 0.0
    rel_scores = [(s / max_bm25) if max_bm25 > 0 else 0.0 for s in raw_bm25]

    selected_indices: list[int] = []
    remaining = list(range(len(norm)))
    label_counts: Counter[str] = Counter()
    skipped: dict[int, str] = {}
    used_tokens = 0
    explanations: list[dict[str, Any]] = []

    while remaining and len(selected_indices) < k:
        best_idx: int | None = None
        best_mmr = -1e9
        best_sim_pen = 0.0

        for idx in remaining:
            doc = norm[idx]
            if used_tokens + doc["tokens"] > max_tokens:
                skipped[idx] = "budget_exceeded"
                continue
            if max_per_label is not None and label_counts[doc["label"]] >= max_per_label:
                skipped[idx] = "label_cap_exceeded"
                continue
            max_sim = max((_jaccard(doc["term_set"], norm[s]["term_set"]) for s in selected_indices), default=0.0)
            mmr = lambda_mmr * rel_scores[idx] - (1.0 - lambda_mmr) * max_sim
            if mmr > best_mmr + 1e-9 or (abs(mmr - best_mmr) <= 1e-9 and best_idx is not None and doc["tokens"] < norm[best_idx]["tokens"]):
                best_mmr = mmr
                best_idx = idx
                best_sim_pen = max_sim

        if best_idx is None:
            break
        remaining.remove(best_idx)
        chosen = norm[best_idx]
        selected_indices.append(best_idx)
        label_counts[chosen["label"]] += 1
        used_tokens += chosen["tokens"]
        skipped.pop(best_idx, None)
        explanations.append({
            "id": chosen["id"],
            "label": chosen["label"],
            "tokens": chosen["tokens"],
            "bm25": round(raw_bm25[best_idx], 4),
            "norm_relevance": round(rel_scores[best_idx], 4),
            "max_similarity_to_selected": round(best_sim_pen, 4),
            "mmr_score": round(best_mmr, 4),
        })

    selected_payload = [
        {"id": norm[i]["id"], "input": norm[i]["input"], "output": norm[i]["output"], "label": norm[i]["label"], "tokens": norm[i]["tokens"]}
        for i in selected_indices
    ]
    formatted = format_fewshot_block(selected_payload, output_format=output_format)
    return {
        "query": query,
        "requested_k": k,
        "selected_count": len(selected_payload),
        "selected_ids": [x["id"] for x in selected_payload],
        "used_tokens": used_tokens,
        "max_tokens": max_tokens,
        "label_distribution": dict(sorted(label_counts.items())),
        "explanations": explanations,
        "skipped": [
            {"id": norm[i]["id"], "reason": skipped.get(i, "rank_cutoff")}
            for i in range(len(norm))
            if i not in selected_indices
        ],
        "formatted": formatted,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "select_exemplars":
            result = select_exemplars(
                query=args["query"],
                exemplars=args["exemplars"],
                k=int(args.get("k", 3)),
                max_tokens=int(args.get("max_tokens", 2000)),
                lambda_mmr=float(args.get("lambda_mmr", 0.7)),
                max_per_label=int(args["max_per_label"]) if args.get("max_per_label") is not None else None,
                output_format=str(args.get("output_format", "plain")),
            )
        elif tool_name == "score_bm25":
            result = score_bm25(
                query=args["query"],
                exemplars=args["exemplars"],
                k1=float(args.get("k1", 1.5)),
                b=float(args.get("b", 0.75)),
            )
        elif tool_name == "check_label_balance":
            result = check_label_balance(args["exemplars"])
        elif tool_name == "format_fewshot_block":
            result = format_fewshot_block(args["exemplars"], output_format=str(args.get("output_format", "plain")))
        elif tool_name == "audit_redundancy":
            result = audit_redundancy(args["exemplars"], threshold=float(args.get("threshold", 0.7)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Dynamic few-shot exemplar selector")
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
