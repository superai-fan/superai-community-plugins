"""Sentence-to-source alignment matrix builder using pure-stdlib TF-IDF and numeric/lexical overlap."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-citation-map"

STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "to", "of", "in",
    "on", "at", "for", "and", "or", "with", "that", "this", "it", "as",
    "by", "from", "has", "have", "had", "not", "but", "will", "can",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "align_answer_to_sources",
        "description": "Map every answer sentence to retrieved source chunks via TF-IDF and lexical overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "support_threshold": {"type": "number", "default": 0.28},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "find_ungrounded_sentences",
        "description": "Extract answer sentences whose best source support score falls below the threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "support_threshold": {"type": "number", "default": 0.28},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "check_citation_tags",
        "description": "Audit inline [id] citation markers against actual lexical support in the referenced source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "min_tag_support": {"type": "number", "default": 0.20},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "render_alignment_markdown",
        "description": "Render a sentence-by-source alignment score matrix as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "support_threshold": {"type": "number", "default": 0.28},
            },
            "required": ["answer", "sources"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    low = text.lower()
    latin = [w for w in re.findall(r"[a-z0-9]+", low) if w not in STOPWORDS and len(w) > 1 or w.isdigit()]
    cjk = re.findall(r"[\u4e00-\u9fff]", low)
    bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
    return latin + cjk + bigrams


def _split_sentences(text: str) -> list[str]:
    raw_parts = re.split(r"(?<=[.!?。！？])\s+|\n+", text.strip())
    return [p.strip() for p in raw_parts if p and p.strip()]


def _normalize_sources(sources: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(sources, list) or not sources:
        raise ValueError("sources must be a non-empty list")
    out: list[dict[str, str]] = []
    for idx, raw in enumerate(sources):
        if isinstance(raw, str):
            out.append({"id": f"s{idx + 1}", "text": raw})
        elif isinstance(raw, dict):
            out.append({"id": str(raw.get("id", f"s{idx + 1}")), "text": str(raw.get("text", ""))})
        else:
            raise ValueError(f"source at index {idx} must be a dict or string")
    return out


def _build_tfidf(docs: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = max(1, len(docs))
    df: Counter[str] = Counter()
    for d in docs:
        for tok in set(d):
            df[tok] += 1
    idf = {tok: math.log((n + 1.0) / (cnt + 1.0)) + 1.0 for tok, cnt in df.items()}
    vectors: list[dict[str, float]] = []
    for d in docs:
        tf = Counter(d)
        denom = max(1, len(d))
        vec = {tok: (cnt / denom) * idf[tok] for tok, cnt in tf.items()}
        vectors.append(vec)
    return vectors, idf


def _cosine(va: dict[str, float], vb: dict[str, float]) -> float:
    if not va or not vb:
        return 0.0
    common = set(va) & set(vb)
    if not common:
        return 0.0
    dot = sum(va[k] * vb[k] for k in common)
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / (na * nb)


def _support_score(sent_tokens: list[str], src_tokens: list[str], sent_vec: dict[str, float], src_vec: dict[str, float]) -> float:
    cos = _cosine(sent_vec, src_vec)
    s_set = set(sent_tokens)
    c_set = set(src_tokens)
    cov = len(s_set & c_set) / max(1, len(s_set))
    sent_nums = {t for t in s_set if re.fullmatch(r"\d+", t)}
    num_penalty = 0.0
    if sent_nums:
        missing = sent_nums - c_set
        num_penalty = 0.25 * (len(missing) / len(sent_nums))
    blended = 0.55 * cos + 0.45 * cov - num_penalty
    return round(max(0.0, min(1.0, blended)), 4)


def align_answer_to_sources(
    answer: str,
    sources: list[dict[str, Any]],
    support_threshold: float = 0.28,
) -> dict[str, Any]:
    """Align every answer sentence against all sources and return coverage matrix."""
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("answer must be a non-empty string")
    norm_src = _normalize_sources(sources)
    sentences = _split_sentences(answer)
    thresh = max(0.0, min(1.0, float(support_threshold)))

    sent_toks = [_tokenize(s) for s in sentences]
    src_toks = [_tokenize(src["text"]) for src in norm_src]
    vectors, _ = _build_tfidf(sent_toks + src_toks)
    sent_vecs = vectors[: len(sentences)]
    src_vecs = vectors[len(sentences) :]

    rows: list[dict[str, Any]] = []
    grounded_count = 0
    for idx, sent in enumerate(sentences):
        scores_map: dict[str, float] = {}
        best_id = None
        best_score = -1.0
        for s_idx, src in enumerate(norm_src):
            sc = _support_score(sent_toks[idx], src_toks[s_idx], sent_vecs[idx], src_vecs[s_idx])
            scores_map[src["id"]] = sc
            if sc > best_score:
                best_score = sc
                best_id = src["id"]
        grounded = best_score >= thresh
        if grounded:
            grounded_count += 1
        rows.append({
            "index": idx + 1,
            "sentence": sent,
            "best_source_id": best_id,
            "best_score": best_score,
            "grounded": grounded,
            "scores": scores_map,
        })

    ratio = round(grounded_count / max(1, len(rows)), 4)
    return {
        "plugin_id": PLUGIN_ID,
        "sentence_count": len(rows),
        "source_count": len(norm_src),
        "grounded_count": grounded_count,
        "grounding_ratio": ratio,
        "support_threshold": thresh,
        "source_ids": [s["id"] for s in norm_src],
        "alignments": rows,
    }


def find_ungrounded_sentences(
    answer: str,
    sources: list[dict[str, Any]],
    support_threshold: float = 0.28,
) -> dict[str, Any]:
    """Filter aligned sentences down to those lacking sufficient source support."""
    aligned = align_answer_to_sources(answer=answer, sources=sources, support_threshold=support_threshold)
    ungrounded = [r for r in aligned["alignments"] if not r["grounded"]]
    return {
        "plugin_id": PLUGIN_ID,
        "grounding_ratio": aligned["grounding_ratio"],
        "ungrounded_count": len(ungrounded),
        "ungrounded_sentences": ungrounded,
    }


def check_citation_tags(
    answer: str,
    sources: list[dict[str, Any]],
    min_tag_support: float = 0.20,
) -> dict[str, Any]:
    """Verify inline [source_id] citation markers match actual supporting source chunks."""
    aligned = align_answer_to_sources(answer=answer, sources=sources, support_threshold=min_tag_support)
    valid_ids = set(aligned["source_ids"])
    issues: list[dict[str, Any]] = []
    checked = 0

    for row in aligned["alignments"]:
        tags = re.findall(r"\[([A-Za-z0-9_.-]+)\]", row["sentence"])
        for tag in tags:
            checked += 1
            if tag not in valid_ids:
                issues.append({"sentence_index": row["index"], "tag": tag, "issue": "unknown_source_id"})
            elif row["scores"].get(tag, 0.0) < float(min_tag_support):
                issues.append({
                    "sentence_index": row["index"],
                    "tag": tag,
                    "issue": "weak_tag_support",
                    "score": row["scores"].get(tag, 0.0),
                    "suggested_source": row["best_source_id"],
                })

    return {
        "plugin_id": PLUGIN_ID,
        "tags_checked": checked,
        "issue_count": len(issues),
        "citations_valid": len(issues) == 0,
        "issues": issues,
    }


def render_alignment_markdown(
    answer: str,
    sources: list[dict[str, Any]],
    support_threshold: float = 0.28,
) -> dict[str, Any]:
    """Render sentence-by-source alignment scores as a compact Markdown table."""
    aligned = align_answer_to_sources(answer=answer, sources=sources, support_threshold=support_threshold)
    sids = aligned["source_ids"]
    header = "| # | Sentence | " + " | ".join(sids) + " | Status |"
    sep = "| --- | --- | " + " | ".join("---" for _ in sids) + " | --- |"
    lines = [header, sep]
    for row in aligned["alignments"]:
        snippet = row["sentence"].replace("|", "/")
        if len(snippet) > 48:
            snippet = snippet[:45] + "..."
        score_cells = " | ".join(f"{row['scores'][sid]:.2f}" for sid in sids)
        status = "grounded" if row["grounded"] else "ungrounded"
        lines.append(f"| {row['index']} | {snippet} | {score_cells} | {status} |")
    return {
        "plugin_id": PLUGIN_ID,
        "grounding_ratio": aligned["grounding_ratio"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "align_answer_to_sources":
        return align_answer_to_sources(
            answer=args["answer"],
            sources=args["sources"],
            support_threshold=float(args.get("support_threshold", 0.28)),
        )
    if name == "find_ungrounded_sentences":
        return find_ungrounded_sentences(
            answer=args["answer"],
            sources=args["sources"],
            support_threshold=float(args.get("support_threshold", 0.28)),
        )
    if name == "check_citation_tags":
        return check_citation_tags(
            answer=args["answer"],
            sources=args["sources"],
            min_tag_support=float(args.get("min_tag_support", 0.20)),
        )
    if name == "render_alignment_markdown":
        return render_alignment_markdown(
            answer=args["answer"],
            sources=args["sources"],
            support_threshold=float(args.get("support_threshold", 0.28)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Sentence-to-Source Alignment Matrix Lab CLI")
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
