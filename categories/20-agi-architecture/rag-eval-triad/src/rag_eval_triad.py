"""Offline RAG triad scorer for faithfulness, answer relevance, and context precision/recall."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-eval-triad"

STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "what", "when", "where", "how", "who", "why", "into",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_rag_triad",
        "description": "Score faithfulness, answer relevance, context precision, and optional context recall for one RAG case.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "contexts": {"type": "array", "items": {"type": "string"}},
                "answer": {"type": "string"},
                "reference": {"type": "string"},
            },
            "required": ["query", "contexts", "answer"],
        },
    },
    {
        "name": "batch_score_triad",
        "description": "Score a batch of RAG cases and report macro-averaged triad metrics and failure modes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "find_evidence_spans",
        "description": "Align each answer sentence to its best-supporting context chunk and flag unverified numbers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "contexts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["answer", "contexts"],
        },
    },
    {
        "name": "diagnose_failure_mode",
        "description": "Classify a RAG failure mode (retrieval_miss, context_noise, hallucination, off_topic, healthy).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triad_score": {"type": "object"},
                "threshold": {"type": "number", "default": 0.55},
            },
            "required": ["triad_score"],
        },
    },
]


def _terms(text: str) -> set[str]:
    ascii_t = {w.lower() for w in re.findall(r"[A-Za-z0-9_]+", text) if w.lower() not in STOPWORDS and len(w) > 1}
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?(?![A-Za-z0-9_])", text))


def _coverage(src_terms: set[str], target_terms: set[str]) -> float:
    if not src_terms:
        return 1.0
    return len(src_terms & target_terms) / len(src_terms)


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", text.strip()) if s.strip()]


def find_evidence_spans(answer: str, contexts: list[str]) -> dict[str, Any]:
    """Match each answer sentence to its best-supporting context index."""
    if not isinstance(answer, str) or not isinstance(contexts, list):
        raise ValueError("answer must be a string and contexts a list")
    ctx_terms = [_terms(str(c)) for c in contexts]
    ctx_blob = "\n".join(str(c) for c in contexts)
    alignments = []

    for idx, sent in enumerate(_split_sentences(answer), start=1):
        st = _terms(sent)
        best_i = None
        best_score = 0.0
        for ci, ct in enumerate(ctx_terms):
            sc = _coverage(st, ct)
            if sc > best_score:
                best_score = sc
                best_i = ci
        missing_nums = sorted(n for n in _numbers(sent) if n not in ctx_blob)
        alignments.append(
            {
                "sentence_index": idx,
                "sentence": sent,
                "best_context_index": best_i,
                "support_score": round(best_score, 4),
                "unsupported_numbers": missing_nums,
            }
        )
    return {"plugin_id": PLUGIN_ID, "sentence_count": len(alignments), "alignments": alignments}


def score_rag_triad(
    query: str,
    contexts: list[str],
    answer: str,
    reference: str | None = None,
) -> dict[str, Any]:
    """Compute offline RAG triad scores for a single query/contexts/answer tuple."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(contexts, list):
        raise ValueError("contexts must be a list")
    if not isinstance(answer, str):
        raise ValueError("answer must be a string")

    q_terms = _terms(query)
    a_terms = _terms(answer)
    ctx_all_text = "\n".join(str(c) for c in contexts)
    ctx_all_terms = _terms(ctx_all_text)

    # Faithfulness: answer content terms + numbers grounded in contexts.
    ans_lex_cov = _coverage(a_terms, ctx_all_terms)
    a_nums = _numbers(answer)
    num_cov = _coverage(a_nums, _numbers(ctx_all_text)) if a_nums else 1.0
    faithfulness = round((0.65 * ans_lex_cov + 0.35 * num_cov) if a_nums else ans_lex_cov, 4)

    # Answer relevance: query terms addressed by answer.
    answer_relevance = round(_coverage(q_terms, a_terms), 4)

    # Context precision: fraction of retrieved chunks relevant to query or answer.
    if not contexts:
        context_precision = 0.0
    else:
        rel_chunks = sum(1 for c in contexts if _coverage(q_terms, _terms(str(c))) >= 0.25)
        context_precision = round(rel_chunks / len(contexts), 4)

    # Context recall: reference or query terms covered by contexts.
    recall_target = _terms(reference) if (reference and reference.strip()) else q_terms
    context_recall = round(_coverage(recall_target, ctx_all_terms), 4)

    overall = round(0.35 * faithfulness + 0.25 * answer_relevance + 0.20 * context_precision + 0.20 * context_recall, 4)
    return {
        "plugin_id": PLUGIN_ID,
        "overall_score": overall,
        "faithfulness": faithfulness,
        "answer_relevance": answer_relevance,
        "context_precision": context_precision,
        "context_recall": context_recall,
        "unsupported_numbers": sorted(a_nums - _numbers(ctx_all_text)),
        "evidence": find_evidence_spans(answer, contexts)["alignments"],
    }


def diagnose_failure_mode(triad_score: dict[str, Any], threshold: float = 0.55) -> dict[str, Any]:
    """Classify the primary RAG failure mode and suggest targeted improvements."""
    faith = float(triad_score.get("faithfulness", 0.0))
    rel = float(triad_score.get("answer_relevance", 0.0))
    prec = float(triad_score.get("context_precision", 0.0))
    rec = float(triad_score.get("context_recall", 0.0))

    if rec < threshold:
        mode = "retrieval_miss"
        fix = "Improve chunking, query expansion, or increase retrieval top-k."
    elif prec < threshold:
        mode = "context_noise"
        fix = "Add reranking or tighter relevance thresholds to drop noisy chunks."
    elif faith < threshold:
        mode = "hallucination"
        fix = "Strengthen grounding instructions and enforce inline citation checks."
    elif rel < threshold:
        mode = "off_topic"
        fix = "Refine synthesis prompt to answer all parts of the user query directly."
    else:
        mode = "healthy"
        fix = "No major triad failure detected."

    return {"plugin_id": PLUGIN_ID, "failure_mode": mode, "recommendation": fix}


def batch_score_triad(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Score a batch of RAG cases and compute macro averages and failure modes."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    results = []
    mode_counts: Counter[str] = Counter()
    for idx, case in enumerate(cases):
        cid = str(case.get("id", f"case_{idx + 1}"))
        scored = score_rag_triad(
            query=str(case["query"]),
            contexts=list(case.get("contexts", [])),
            answer=str(case.get("answer", "")),
            reference=case.get("reference"),
        )
        diag = diagnose_failure_mode(scored)
        mode_counts[diag["failure_mode"]] += 1
        results.append(
            {
                "id": cid,
                "overall_score": scored["overall_score"],
                "faithfulness": scored["faithfulness"],
                "answer_relevance": scored["answer_relevance"],
                "context_precision": scored["context_precision"],
                "context_recall": scored["context_recall"],
                "failure_mode": diag["failure_mode"],
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "case_count": len(results),
        "macro_overall": round(statistics.mean(r["overall_score"] for r in results), 4),
        "macro_faithfulness": round(statistics.mean(r["faithfulness"] for r in results), 4),
        "macro_answer_relevance": round(statistics.mean(r["answer_relevance"] for r in results), 4),
        "macro_context_precision": round(statistics.mean(r["context_precision"] for r in results), 4),
        "macro_context_recall": round(statistics.mean(r["context_recall"] for r in results), 4),
        "failure_mode_counts": dict(mode_counts),
        "results": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "score_rag_triad":
        return score_rag_triad(query=args["query"], contexts=args["contexts"], answer=args["answer"], reference=args.get("reference"))
    if name == "batch_score_triad":
        return batch_score_triad(cases=args["cases"])
    if name == "find_evidence_spans":
        return find_evidence_spans(answer=args["answer"], contexts=args["contexts"])
    if name == "diagnose_failure_mode":
        return diagnose_failure_mode(triad_score=args["triad_score"], threshold=float(args.get("threshold", 0.55)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="RAG Faithfulness, Relevance & Context QA CLI")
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
