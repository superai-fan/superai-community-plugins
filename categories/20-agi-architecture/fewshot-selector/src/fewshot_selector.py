"""TF-IDF Maximal Marginal Relevance (MMR) few-shot exemplar selector, deduplicator, and pool auditor."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-fewshot-selector"

STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "at",
        "by", "from", "is", "are", "was", "were", "be", "this", "that", "it",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "select_mmr",
        "description": "Select diverse, relevant, class-balanced few-shot examples via TF-IDF MMR under a token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "examples": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer", "default": 4},
                "lambda_param": {"type": "number", "default": 0.65},
                "max_tokens": {"type": "integer"},
                "balance_labels": {"type": "boolean", "default": False},
            },
            "required": ["query", "examples"],
        },
    },
    {
        "name": "prune_near_duplicates",
        "description": "Deduplicate near-identical exemplars above a TF-IDF cosine similarity threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "default": 0.8},
            },
            "required": ["examples"],
        },
    },
    {
        "name": "audit_example_pool",
        "description": "Audit class balance, token stats, and pairwise diversity across a few-shot example pool.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["examples"],
        },
    },
    {
        "name": "format_fewshot_block",
        "description": "Format selected few-shot exemplars as markdown, xml, or jsonl prompt text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "examples": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "xml", "jsonl"], "default": "xml"},
            },
            "required": ["examples"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    ascii_t = [t for t in re.findall(r"[a-z0-9_]+", lowered) if t not in STOPWORDS and len(t) > 1]
    cjk_t: list[str] = []
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.append(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.append(run[i : i + 2])
    return ascii_t + cjk_t


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _example_text(ex: dict[str, Any]) -> str:
    return f"{ex.get('input', '')} {ex.get('output', '')}".strip()


def _build_tfidf(docs_tokens: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, float]]:
    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for term in set(toks):
            df[term] += 1
    idf = {term: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for term, freq in df.items()}
    vectors = []
    for toks in docs_tokens:
        tf = Counter(toks)
        total = max(1, len(toks))
        vectors.append({term: (cnt / total) * idf[term] for term, cnt in tf.items()})
    return vectors, idf


def _cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
    na = math.sqrt(sum(v * v for v in vec_a.values()))
    nb = math.sqrt(sum(v * v for v in vec_b.values()))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def select_mmr(
    query: str,
    examples: list[dict[str, Any]],
    k: int = 4,
    lambda_param: float = 0.65,
    max_tokens: int | None = None,
    balance_labels: bool = False,
) -> dict[str, Any]:
    """Select diverse and relevant few-shot exemplars using TF-IDF MMR."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(examples, list) or not examples:
        raise ValueError("examples must be a non-empty list")
    if k < 1:
        raise ValueError("k must be at least 1")
    if not (0.0 <= lambda_param <= 1.0):
        raise ValueError("lambda_param must be in [0, 1]")

    docs_tokens = [_tokenize(str(ex.get("input", ""))) for ex in examples]
    vectors, idf = _build_tfidf(docs_tokens)
    qtoks = _tokenize(query)
    qtf = Counter(qtoks)
    qlen = max(1, len(qtoks))
    qvec = {t: (cnt / qlen) * idf.get(t, 1.0) for t, cnt in qtf.items()}
    relevances = [_cosine(qvec, v) for v in vectors]
    token_costs = [int(ex["tokens"]) if "tokens" in ex else _estimate_tokens(_example_text(ex)) for ex in examples]

    selected_idx: list[int] = []
    remaining = set(range(len(examples)))
    label_counts: Counter[str] = Counter()
    used_tokens = 0
    per_label_cap = max(1, math.ceil(k / max(1, len({str(e.get("label", "unlabeled")) for e in examples})))) if balance_labels else None

    while len(selected_idx) < k and remaining:
        best_idx = None
        best_score = -1e9
        for idx in sorted(remaining):
            if max_tokens is not None and used_tokens + token_costs[idx] > max_tokens:
                continue
            lbl = str(examples[idx].get("label", "unlabeled"))
            if per_label_cap is not None and label_counts[lbl] >= per_label_cap:
                if any(label_counts[str(examples[r].get("label", "unlabeled"))] < per_label_cap for r in remaining if max_tokens is None or used_tokens + token_costs[r] <= max_tokens):
                    continue
            max_sim = max((_cosine(vectors[idx], vectors[s]) for s in selected_idx), default=0.0)
            mmr = lambda_param * relevances[idx] - (1.0 - lambda_param) * max_sim
            if mmr > best_score:
                best_score = mmr
                best_idx = idx
        if best_idx is None:
            break
        selected_idx.append(best_idx)
        remaining.discard(best_idx)
        used_tokens += token_costs[best_idx]
        label_counts[str(examples[best_idx].get("label", "unlabeled"))] += 1

    chosen = []
    for rank, idx in enumerate(selected_idx, start=1):
        ex = examples[idx]
        chosen.append(
            {
                "rank": rank,
                "id": str(ex.get("id", f"ex_{idx}")),
                "label": str(ex.get("label", "unlabeled")),
                "input": ex.get("input", ""),
                "output": ex.get("output", ""),
                "tokens": token_costs[idx],
                "relevance": round(relevances[idx], 4),
            }
        )

    diversity = 0.0
    if len(selected_idx) > 1:
        sims = []
        for i in range(len(selected_idx)):
            for j in range(i + 1, len(selected_idx)):
                sims.append(_cosine(vectors[selected_idx[i]], vectors[selected_idx[j]]))
        diversity = round(1.0 - (sum(sims) / len(sims)), 4)

    return {
        "plugin_id": PLUGIN_ID,
        "query": query,
        "lambda_param": lambda_param,
        "selected_count": len(chosen),
        "tokens_used": used_tokens,
        "diversity_score": diversity,
        "label_distribution": dict(label_counts),
        "selected": chosen,
    }


def prune_near_duplicates(examples: list[dict[str, Any]], similarity_threshold: float = 0.8) -> dict[str, Any]:
    """Remove near-duplicate exemplars exceeding a TF-IDF cosine threshold."""
    if not isinstance(examples, list) or not examples:
        raise ValueError("examples must be a non-empty list")
    if not (0.0 < similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be in (0, 1]")

    docs_tokens = [_tokenize(str(ex.get("input", ""))) for ex in examples]
    vectors, _ = _build_tfidf(docs_tokens)
    order = sorted(range(len(examples)), key=lambda i: (-float(examples[i].get("quality", 1.0)), -len(str(examples[i].get("output", ""))), i))
    kept_idx: list[int] = []
    removed: list[dict[str, Any]] = []

    for idx in order:
        dup_of = None
        dup_sim = 0.0
        for k_idx in kept_idx:
            sim = _cosine(vectors[idx], vectors[k_idx])
            if sim >= similarity_threshold:
                dup_of = str(examples[k_idx].get("id", f"ex_{k_idx}"))
                dup_sim = sim
                break
        if dup_of is not None:
            removed.append({"id": str(examples[idx].get("id", f"ex_{idx}")), "duplicate_of": dup_of, "similarity": round(dup_sim, 4)})
        else:
            kept_idx.append(idx)

    kept_idx.sort()
    return {
        "plugin_id": PLUGIN_ID,
        "input_count": len(examples),
        "kept_count": len(kept_idx),
        "removed_count": len(removed),
        "kept": [examples[i] for i in kept_idx],
        "removed": removed,
    }


def audit_example_pool(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit label balance, token stats, and pairwise diversity of an example pool."""
    if not isinstance(examples, list) or not examples:
        raise ValueError("examples must be a non-empty list")

    labels = Counter(str(ex.get("label", "unlabeled")) for ex in examples)
    toks = [int(ex["tokens"]) if "tokens" in ex else _estimate_tokens(_example_text(ex)) for ex in examples]
    vectors, _ = _build_tfidf([_tokenize(str(ex.get("input", ""))) for ex in examples])
    sims = [_cosine(vectors[i], vectors[j]) for i in range(len(vectors)) for j in range(i + 1, len(vectors))]
    diversity = round(1.0 - (sum(sims) / len(sims)), 4) if sims else 1.0

    counts = list(labels.values())
    balance_ratio = round(min(counts) / max(counts), 4) if counts and max(counts) > 0 else 1.0
    warnings = []
    if len(labels) > 1 and balance_ratio < 0.5:
        warnings.append("Class distribution is imbalanced (min/max ratio < 0.5).")
    if labels.get("unlabeled", 0) > 0:
        warnings.append("Some examples are missing a 'label' field.")

    return {
        "plugin_id": PLUGIN_ID,
        "example_count": len(examples),
        "label_counts": dict(labels),
        "balance_ratio": balance_ratio,
        "mean_pairwise_diversity": diversity,
        "total_tokens": sum(toks),
        "mean_tokens": round(sum(toks) / len(toks), 2),
        "max_tokens": max(toks),
        "warnings": warnings,
    }


def format_fewshot_block(examples: list[dict[str, Any]], fmt: str = "xml") -> dict[str, Any]:
    """Render selected exemplars as markdown, xml, or jsonl prompt text."""
    if not isinstance(examples, list):
        raise ValueError("examples must be a list")
    if fmt not in {"markdown", "xml", "jsonl"}:
        raise ValueError("fmt must be 'markdown', 'xml', or 'jsonl'")

    lines: list[str] = []
    if fmt == "xml":
        for idx, ex in enumerate(examples, start=1):
            lines.append(f'<example id="{idx}" label="{ex.get("label", "unlabeled")}">')
            lines.append(f"  <input>{ex.get('input', '')}</input>")
            lines.append(f"  <output>{ex.get('output', '')}</output>")
            lines.append("</example>")
    elif fmt == "markdown":
        for idx, ex in enumerate(examples, start=1):
            lines.append(f"### Example {idx} ({ex.get('label', 'unlabeled')})")
            lines.append(f"- Input: {ex.get('input', '')}")
            lines.append(f"- Output: {ex.get('output', '')}")
    else:
        for ex in examples:
            lines.append(json.dumps({"input": ex.get("input", ""), "output": ex.get("output", ""), "label": ex.get("label", "unlabeled")}, ensure_ascii=False))

    rendered = "\n".join(lines)
    return {"plugin_id": PLUGIN_ID, "format": fmt, "count": len(examples), "tokens": _estimate_tokens(rendered) if rendered else 0, "text": rendered}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "select_mmr":
        return select_mmr(
            query=args["query"],
            examples=args["examples"],
            k=int(args.get("k", 4)),
            lambda_param=float(args.get("lambda_param", 0.65)),
            max_tokens=int(args["max_tokens"]) if args.get("max_tokens") is not None else None,
            balance_labels=bool(args.get("balance_labels", False)),
        )
    if name == "prune_near_duplicates":
        return prune_near_duplicates(examples=args["examples"], similarity_threshold=float(args.get("similarity_threshold", 0.8)))
    if name == "audit_example_pool":
        return audit_example_pool(examples=args["examples"])
    if name == "format_fewshot_block":
        return format_fewshot_block(examples=args["examples"], fmt=str(args.get("fmt", "xml")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Diverse Few-Shot Example Selector & Pruner CLI")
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
