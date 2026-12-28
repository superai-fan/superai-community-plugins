"""RAG inline citation grounding, dangling-reference detector, numeric verifier, and attribution suggester."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-halluc-cite-check"

STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "into", "about", "there", "their", "which", "when",
        "where", "will", "would", "could", "should", "been", "being", "than", "then",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_citations",
        "description": "Verify inline [1] and [doc-id] citations in an answer against source chunks for lexical and numeric support.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}, "description": "List of {id, text, title}."},
                "min_overlap": {"type": "number", "default": 0.35},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "suggest_citations",
        "description": "Suggest matching source IDs for uncited sentences based on lexical and numeric overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "min_overlap": {"type": "number", "default": 0.3},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "audit_numeric_claims",
        "description": "Audit numeric values and percentages in an answer against cited/available source chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["answer", "sources"],
        },
    },
    {
        "name": "build_bibliography",
        "description": "Build a normalized Markdown bibliography with citation usage counts and unused source IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["answer", "sources"],
        },
    },
]


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?。！？])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _extract_cites(sentence: str) -> list[str]:
    return [m.strip() for m in re.findall(r"\[([A-Za-z0-9_.:-]+)\]", sentence)]


def _strip_cites(sentence: str) -> str:
    return re.sub(r"\s*\[[A-Za-z0-9_.:-]+\]", "", sentence).strip()


def _content_terms(text: str) -> set[str]:
    ascii_t = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", text) if w.lower() not in STOPWORDS}
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _extract_numbers(text: str) -> list[str]:
    return re.findall(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?(?![A-Za-z0-9_])", text)


def _support_score(claim_text: str, source_text: str) -> tuple[float, list[str]]:
    claim_terms = _content_terms(claim_text)
    source_terms = _content_terms(source_text)
    lex_ratio = (len(claim_terms & source_terms) / len(claim_terms)) if claim_terms else 1.0

    nums = _extract_numbers(claim_text)
    missing_nums = [n for n in nums if n not in source_text]
    num_ratio = ((len(nums) - len(missing_nums)) / len(nums)) if nums else 1.0
    score = round(0.55 * lex_ratio + 0.45 * num_ratio, 4) if nums else round(lex_ratio, 4)
    return score, missing_nums


def _index_sources(sources: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(sources, list):
        raise ValueError("sources must be a list")
    src_map: dict[str, dict[str, Any]] = {}
    for idx, src in enumerate(sources, start=1):
        sid = str(src.get("id", idx))
        src_map[sid] = {"id": sid, "title": str(src.get("title", f"Source {sid}")), "text": str(src.get("text", ""))}
    return src_map


def verify_citations(answer: str, sources: list[dict[str, Any]], min_overlap: float = 0.35) -> dict[str, Any]:
    """Verify inline citations against source texts sentence by sentence."""
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("answer must be a non-empty string")
    src_map = _index_sources(sources)
    sentences = _split_sentences(answer)
    reports: list[dict[str, Any]] = []
    dangling: list[str] = []
    cited_ids: set[str] = set()
    supported_count = 0
    weak_count = 0
    uncited_count = 0

    for idx, sent in enumerate(sentences, start=1):
        cites = _extract_cites(sent)
        claim = _strip_cites(sent)
        if not cites:
            uncited_count += 1
            reports.append({"sentence_index": idx, "claim": claim, "citations": [], "status": "uncited", "support_score": 0.0, "missing_numbers": _extract_numbers(claim)})
            continue

        valid_texts = []
        missing_refs = []
        for cid in cites:
            if cid in src_map:
                valid_texts.append(src_map[cid]["text"])
                cited_ids.add(cid)
            else:
                missing_refs.append(cid)
                dangling.append(cid)

        if missing_refs and not valid_texts:
            reports.append({"sentence_index": idx, "claim": claim, "citations": cites, "status": "dangling_citation", "dangling_ids": missing_refs, "support_score": 0.0, "missing_numbers": _extract_numbers(claim)})
            continue

        combined = "\n".join(valid_texts)
        score, missing_nums = _support_score(claim, combined)
        if score >= min_overlap and not missing_nums and not missing_refs:
            status = "supported"
            supported_count += 1
        elif missing_refs:
            status = "partial_dangling"
            weak_count += 1
        else:
            status = "weak_support"
            weak_count += 1

        reports.append(
            {
                "sentence_index": idx,
                "claim": claim,
                "citations": cites,
                "status": status,
                "support_score": score,
                "missing_numbers": missing_nums,
                "dangling_ids": missing_refs,
            }
        )

    total_sents = max(1, len(sentences))
    cited_sents = total_sents - uncited_count
    grounding_rate = round(supported_count / cited_sents, 4) if cited_sents > 0 else 0.0
    coverage_rate = round(cited_sents / total_sents, 4)
    trust_score = round(100.0 * (0.55 * grounding_rate + 0.35 * coverage_rate + 0.10 * (1.0 if not dangling else 0.0)), 2)

    return {
        "plugin_id": PLUGIN_ID,
        "sentence_count": len(sentences),
        "supported_count": supported_count,
        "weak_or_partial_count": weak_count,
        "uncited_count": uncited_count,
        "dangling_citations": sorted(set(dangling)),
        "unused_source_ids": sorted(set(src_map.keys()) - cited_ids),
        "grounding_rate": grounding_rate,
        "citation_coverage": coverage_rate,
        "trust_score": trust_score,
        "sentences": reports,
    }


def suggest_citations(answer: str, sources: list[dict[str, Any]], min_overlap: float = 0.3) -> dict[str, Any]:
    """Suggest source IDs for uncited sentences based on lexical and numeric overlap."""
    src_map = _index_sources(sources)
    suggestions: list[dict[str, Any]] = []
    for idx, sent in enumerate(_split_sentences(answer), start=1):
        if _extract_cites(sent):
            continue
        claim = _strip_cites(sent)
        ranked = []
        for sid, info in src_map.items():
            score, missing_nums = _support_score(claim, info["text"])
            if score >= min_overlap:
                ranked.append({"source_id": sid, "title": info["title"], "score": score, "missing_numbers": missing_nums})
        ranked.sort(key=lambda r: (-r["score"], r["source_id"]))
        suggestions.append({"sentence_index": idx, "claim": claim, "recommended_sources": ranked[:3]})
    return {"plugin_id": PLUGIN_ID, "uncited_checked": len(suggestions), "suggestions": suggestions}


def audit_numeric_claims(answer: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract numeric claims from an answer and check support across sources."""
    src_map = _index_sources(sources)
    all_src_text = "\n".join(s["text"] for s in src_map.values())
    cleaned = _strip_cites(answer)
    nums = _extract_numbers(cleaned)
    verified = []
    unverified = []
    for num in nums:
        matched_ids = sorted(sid for sid, info in src_map.items() if num in info["text"])
        if matched_ids:
            verified.append({"value": num, "source_ids": matched_ids})
        elif num not in all_src_text:
            unverified.append(num)
    ratio = round(len(verified) / len(nums), 4) if nums else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "total_numbers": len(nums),
        "verified_count": len(verified),
        "unverified_numbers": unverified,
        "numeric_grounding_ratio": ratio,
        "verified": verified,
    }


def build_bibliography(answer: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a normalized Markdown bibliography with usage counts."""
    src_map = _index_sources(sources)
    cite_counts: Counter[str] = Counter(_extract_cites(answer))
    lines = ["## References"]
    unused = []
    for sid in sorted(src_map.keys()):
        info = src_map[sid]
        cnt = cite_counts.get(sid, 0)
        if cnt == 0:
            unused.append(sid)
        lines.append(f"- [{sid}] {info['title']} (cited {cnt}x)")
    return {
        "plugin_id": PLUGIN_ID,
        "total_sources": len(src_map),
        "cited_sources": len(src_map) - len(unused),
        "unused_source_ids": unused,
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "verify_citations":
        return verify_citations(answer=args["answer"], sources=args["sources"], min_overlap=float(args.get("min_overlap", 0.35)))
    if name == "suggest_citations":
        return suggest_citations(answer=args["answer"], sources=args["sources"], min_overlap=float(args.get("min_overlap", 0.3)))
    if name == "audit_numeric_claims":
        return audit_numeric_claims(answer=args["answer"], sources=args["sources"])
    if name == "build_bibliography":
        return build_bibliography(answer=args["answer"], sources=args["sources"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="RAG Citation Grounding & Attribution Auditor CLI")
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
