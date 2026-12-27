"""Pure-stdlib offline LLM response-vs-context grounding and claim verifier."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-citation-halluc-qa"

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*|[\u4e00-\u9fff]")
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])\$?\d+(?:[.,]\d+)?%?(?![A-Za-z0-9_])")
_DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|(?:19|20)\d{2})\b")
_CITATION_RE = re.compile(r"\[([A-Za-z0-9_-]{1,20})\]")
_ENTITY_RE = re.compile(r"(?<![.!?\n]\s)\b([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})*)\b")

_NEGATION_WORDS: frozenset[str] = frozenset({
    "not", "no", "never", "none", "neither", "cannot", "can't", "won't",
    "didn't", "doesn't", "isn't", "aren't", "wasn't", "weren't", "without",
    "failed", "disabled", "denied", "rejected",
})
_NEGATION_ZH: tuple[str, ...] = ("没有", "并非", "不是", "不能", "禁止", "未", "无", "不")

_STOPWORDS: frozenset[str] = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to", "for",
    "and", "or", "by", "with", "that", "this", "it", "as", "at", "be", "from",
    "has", "have", "had", "been", "will", "would", "can", "may", "but",
})

_COMMON_CAPS: frozenset[str] = frozenset({
    "The", "This", "That", "These", "Those", "However", "Therefore", "Summary",
    "Note", "First", "Second", "Third", "Overall", "Also", "Yes", "No",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_grounding",
        "description": "Verify an LLM response against source passages for fabricated facts, negation flips, and citations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "response": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "require_citations": {"type": "boolean"},
            },
            "required": ["response", "sources"],
        },
    },
    {
        "name": "check_citations",
        "description": "Validate inline citation markers against source IDs and identify uncited claims.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "response": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["response", "sources"],
        },
    },
    {
        "name": "extract_facts",
        "description": "Extract numbers, dates, and capitalized entity cues from a text snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_claims",
        "description": "Align response sentences to closest source sentences and flag negation inversions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "response": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "overlap_threshold": {"type": "number"},
            },
            "required": ["response", "sources"],
        },
    },
]


def _normalize_sources(sources: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(sources, list) or not sources:
        raise ValueError("sources must be a non-empty list of objects")
    out: list[dict[str, str]] = []
    for idx, src in enumerate(sources):
        if isinstance(src, str):
            out.append({"id": str(idx + 1), "text": src})
        elif isinstance(src, dict):
            out.append({"id": str(src.get("id", idx + 1)), "text": str(src.get("text", src.get("content", "")))})
        else:
            raise ValueError(f"source[{idx}] must be an object or string")
    return out


def _content_tokens(text: str) -> set[str]:
    return {t.lower() for t in _WORD_RE.findall(text) if t.lower() not in _STOPWORDS and len(t) > 1}


def _norm_num(val: str) -> str:
    return val.replace(",", "").replace("$", "").strip().lower()


def _has_negation(text: str) -> bool:
    words = {w.lower() for w in re.findall(r"[A-Za-z']+", text)}
    if words & _NEGATION_WORDS:
        return True
    return any(z in text for z in _NEGATION_ZH)


def extract_facts(text: str) -> dict[str, Any]:
    """Extract numeric tokens, dates, and capitalized entity mentions."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    dates = sorted(set(_DATE_RE.findall(text)))
    raw_nums = [_norm_num(n) for n in _NUMBER_RE.findall(text)]
    # Exclude bracketed citation numbers like [1] by filtering numbers that match standalone citations only.
    cit_nums = set(_CITATION_RE.findall(text))
    numbers = sorted({n for n in raw_nums if n and n not in cit_nums or ("%" in text and n.endswith("%"))})
    # Better: strip citation markers before extracting numbers.
    no_cit = _CITATION_RE.sub(" ", text)
    numbers = sorted({_norm_num(n) for n in _NUMBER_RE.findall(no_cit) if _norm_num(n)})
    entities = sorted({e.strip() for e in _ENTITY_RE.findall(no_cit) if e.strip() not in _COMMON_CAPS})
    return {
        "numbers": numbers,
        "dates": dates,
        "entities": entities,
        "fact_count": len(numbers) + len(dates) + len(entities),
    }


def check_citations(response: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate inline citation markers against source IDs and report uncited sentences."""
    if not isinstance(response, str):
        raise ValueError("response must be a string")
    norm_sources = _normalize_sources(sources)
    valid_ids = {s["id"] for s in norm_sources}
    cited_ids = _CITATION_RE.findall(response)
    invalid_citations = sorted({cid for cid in cited_ids if cid not in valid_ids})
    used_valid = sorted({cid for cid in cited_ids if cid in valid_ids})

    sentences = [s.strip() for s in _SENT_SPLIT_RE.split(response.strip()) if s.strip()]
    uncited_claims: list[str] = []
    for sent in sentences:
        has_fact = bool(_NUMBER_RE.search(_CITATION_RE.sub(" ", sent)) or _DATE_RE.search(sent))
        if has_fact and not _CITATION_RE.search(sent):
            uncited_claims.append(sent)

    cited_sents = sum(1 for s in sentences if _CITATION_RE.search(s))
    return {
        "sentence_count": len(sentences),
        "cited_sentence_count": cited_sents,
        "citation_coverage": round((cited_sents / len(sentences)) if sentences else 0.0, 4),
        "valid_citations_used": used_valid,
        "invalid_citations": invalid_citations,
        "uncited_factual_claims": uncited_claims,
        "all_citations_valid": len(invalid_citations) == 0,
    }


def compare_claims(
    response: str,
    sources: list[dict[str, Any]],
    overlap_threshold: float = 0.25,
) -> dict[str, Any]:
    """Align each response sentence to its closest source sentence and flag negation inversions."""
    if not isinstance(response, str):
        raise ValueError("response must be a string")
    norm_sources = _normalize_sources(sources)
    src_sents: list[dict[str, Any]] = []
    for src in norm_sources:
        for ss in _SENT_SPLIT_RE.split(src["text"].strip()):
            cleaned = ss.strip()
            if cleaned:
                src_sents.append({
                    "source_id": src["id"],
                    "text": cleaned,
                    "tokens": _content_tokens(cleaned),
                    "negated": _has_negation(cleaned),
                })

    claims_out: list[dict[str, Any]] = []
    inversions = 0
    unsupported = 0
    resp_sents = [s.strip() for s in _SENT_SPLIT_RE.split(response.strip()) if s.strip()]

    for idx, sent in enumerate(resp_sents):
        clean_sent = _CITATION_RE.sub("", sent).strip()
        c_toks = _content_tokens(clean_sent)
        c_neg = _has_negation(clean_sent)
        best: dict[str, Any] | None = None
        best_score = 0.0
        for ss in src_sents:
            if not c_toks or not ss["tokens"]:
                continue
            ov = len(c_toks & ss["tokens"]) / len(c_toks)
            if ov > best_score:
                best_score = ov
                best = ss

        neg_inverted = False
        if best is not None and best_score >= overlap_threshold and c_neg != best["negated"]:
            neg_inverted = True
            inversions += 1
        supported = best is not None and best_score >= overlap_threshold and not neg_inverted
        if not supported:
            unsupported += 1

        claims_out.append({
            "index": idx,
            "claim": sent,
            "best_source_id": best["source_id"] if best else None,
            "best_overlap": round(best_score, 4),
            "negation_inverted": neg_inverted,
            "supported": supported,
        })

    return {
        "claim_count": len(claims_out),
        "unsupported_count": unsupported,
        "negation_inversion_count": inversions,
        "claims": claims_out,
    }


def verify_grounding(
    response: str,
    sources: list[dict[str, Any]],
    require_citations: bool = False,
) -> dict[str, Any]:
    """Run full grounding check combining fact matching, citation audit, and negation inversion."""
    if not isinstance(response, str) or not response.strip():
        raise ValueError("response must be a non-empty string")
    norm_sources = _normalize_sources(sources)
    combined_ctx = "\n".join(s["text"] for s in norm_sources)

    resp_facts = extract_facts(response)
    ctx_facts = extract_facts(combined_ctx)
    ctx_low = combined_ctx.lower()

    ungrounded_numbers = [n for n in resp_facts["numbers"] if n not in set(ctx_facts["numbers"])]
    ungrounded_dates = [d for d in resp_facts["dates"] if d not in set(ctx_facts["dates"]) and d not in combined_ctx]
    ungrounded_entities = [e for e in resp_facts["entities"] if e.lower() not in ctx_low]

    cit_audit = check_citations(response, norm_sources)
    claim_audit = compare_claims(response, norm_sources)

    findings: list[dict[str, str]] = []
    score = 100.0

    for n in ungrounded_numbers:
        findings.append({"severity": "high", "code": "ungrounded_number", "detail": f"Number '{n}' not found in sources."})
        score -= 18.0
    for d in ungrounded_dates:
        findings.append({"severity": "high", "code": "ungrounded_date", "detail": f"Date '{d}' not found in sources."})
        score -= 15.0
    for e in ungrounded_entities:
        findings.append({"severity": "medium", "code": "ungrounded_entity", "detail": f"Entity '{e}' not found in sources."})
        score -= 10.0
    for inv in cit_audit["invalid_citations"]:
        findings.append({"severity": "high", "code": "invalid_citation", "detail": f"Citation '[{inv}]' does not match any source ID."})
        score -= 15.0
    if claim_audit["negation_inversion_count"] > 0:
        findings.append({"severity": "high", "code": "negation_inversion", "detail": f"Detected {claim_audit['negation_inversion_count']} polarity inversion(s)."})
        score -= 25.0 * claim_audit["negation_inversion_count"]
    if require_citations and cit_audit["uncited_factual_claims"]:
        findings.append({"severity": "warning", "code": "uncited_claim", "detail": f"{len(cit_audit['uncited_factual_claims'])} factual claim(s) lack citation markers."})
        score -= min(20.0, 8.0 * len(cit_audit["uncited_factual_claims"]))

    score = round(max(0.0, min(100.0, score)), 1)
    verdict = "grounded" if score >= 85.0 and not any(f["severity"] == "high" for f in findings) else ("partial" if score >= 55.0 else "hallucination_risk")
    return {
        "verdict": verdict,
        "groundedness_score": score,
        "ungrounded_numbers": ungrounded_numbers,
        "ungrounded_dates": ungrounded_dates,
        "ungrounded_entities": ungrounded_entities,
        "citations": cit_audit,
        "claims": claim_audit,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "verify_grounding":
            result = verify_grounding(
                response=args["response"],
                sources=args["sources"],
                require_citations=bool(args.get("require_citations", False)),
            )
        elif tool_name == "check_citations":
            result = check_citations(args["response"], args["sources"])
        elif tool_name == "extract_facts":
            result = extract_facts(args["text"])
        elif tool_name == "compare_claims":
            result = compare_claims(
                response=args["response"],
                sources=args["sources"],
                overlap_threshold=float(args.get("overlap_threshold", 0.25)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline LLM citation & grounding verifier")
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
