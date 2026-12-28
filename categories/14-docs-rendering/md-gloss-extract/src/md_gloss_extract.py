"""Candidate technical-term extractor using n-gram, pattern, and TF-IDF scoring."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-gloss-extract"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "can", "will", "should", "must", "may",
        "use", "used", "using", "into", "over", "under", "when", "where", "which",
        "their", "there", "then", "than", "also", "more", "some", "such", "each",
        "all", "any", "only", "both", "one", "two", "new", "via", "per",
    }
)
_CAMEL_PAT = r"(?<![A-Za-z0-9_])([A-Z][a-z]+[A-Z][A-Za-z0-9]*)(?![A-Za-z0-9_])"
_KEBAB_PAT = r"(?<![A-Za-z0-9_-])([a-z][a-z0-9]*(?:-[a-z0-9]+){1,3})(?![A-Za-z0-9_-])"
_ACR_PAT = r"(?<![A-Za-z0-9_])([A-Z]{2,7})(?![A-Za-z0-9_])"
_WORD_PAT = r"\b([A-Za-z]{3,})\b"
_CJK_PHRASE_PAT = r"([\u4e00-\u9fff]{2,6})"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_candidate_terms",
        "description": "Extract ranked CamelCase, kebab-case, acronym, phrase, and CJK terms from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_count": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "rank_terms_tfidf",
        "description": "Score distinctive terms across a multi-document Markdown corpus via smoothed TF-IDF.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "object"},
                "top_k": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "diff_against_glossary",
        "description": "Compare extracted terms against an existing glossary to surface undocumented terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "existing_terms": {"type": "array", "items": {"type": "string"}},
                "min_count": {"type": "integer"},
            },
            "required": ["markdown", "existing_terms"],
        },
    },
    {
        "name": "render_glossary_stub",
        "description": "Generate a starter Markdown glossary table populated with top extracted terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "top_k": {"type": "integer"},
                "heading": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _strip_code_and_urls(markdown: str) -> str:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    kept: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in markdown.splitlines():
        fm = re.match(_FENCE_PAT, line)
        if fm:
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        clean = re.sub(r"https?://\S+", " ", line)
        clean = re.sub(r"`+[^`]*`+", " ", clean)
        kept.append(clean)
    return "\n".join(kept)


def extract_candidate_terms(
    markdown: str,
    min_count: int = 1,
    top_k: int = 20,
) -> dict[str, Any]:
    """Extract and score candidate domain terms from a Markdown document."""
    if min_count < 1:
        raise ValueError("min_count must be >= 1")
    text = _strip_code_and_urls(markdown)
    counts: Counter[tuple[str, str]] = Counter()
    weights = {"camelcase": 2.2, "kebab": 2.0, "acronym": 1.8, "phrase": 1.6, "cjk": 1.4}

    for m in re.findall(_CAMEL_PAT, text):
        counts[(m, "camelcase")] += 1
    for m in re.findall(_KEBAB_PAT, text):
        counts[(m, "kebab")] += 1
    for m in re.findall(_ACR_PAT, text):
        counts[(m, "acronym")] += 1
    for m in re.findall(_CJK_PHRASE_PAT, text):
        counts[(m, "cjk")] += 1

    words = [w.lower() for w in re.findall(_WORD_PAT, text)]
    for i in range(len(words) - 1):
        w1, w2 = words[i], words[i + 1]
        if w1 not in _STOPWORDS and w2 not in _STOPWORDS and w1 != w2:
            counts[(f"{w1} {w2}", "phrase")] += 1

    items: list[dict[str, Any]] = []
    for (term, kind), cnt in counts.items():
        if cnt < min_count:
            continue
        score = round(cnt * weights[kind], 3)
        items.append({"term": term, "kind": kind, "count": cnt, "score": score})

    items.sort(key=lambda r: (-r["score"], -r["count"], r["term"]))
    limited = items[: max(1, top_k)]
    return {
        "total_candidates": len(items),
        "returned_count": len(limited),
        "terms": limited,
    }


def _tokenize_tfidf(markdown: str) -> list[str]:
    text = _strip_code_and_urls(markdown)
    toks = [w.lower() for w in re.findall(_WORD_PAT, text) if w.lower() not in _STOPWORDS]
    toks.extend(re.findall(_CJK_PHRASE_PAT, text))
    return toks


def rank_terms_tfidf(documents: dict[str, str], top_k: int = 8) -> dict[str, Any]:
    """Compute smoothed TF-IDF scores per document in a corpus map."""
    if not isinstance(documents, dict) or not documents:
        raise ValueError("documents must be a non-empty dict")
    doc_tokens = {doc_id: _tokenize_tfidf(text) for doc_id, text in documents.items()}
    n_docs = len(doc_tokens)
    df: Counter[str] = Counter()
    for toks in doc_tokens.values():
        for t in set(toks):
            df[t] += 1

    results: dict[str, list[dict[str, Any]]] = {}
    for doc_id, toks in sorted(doc_tokens.items()):
        if not toks:
            results[doc_id] = []
            continue
        tf = Counter(toks)
        total = float(len(toks))
        scored = []
        for term, cnt in tf.items():
            idf = math.log((1.0 + n_docs) / (1.0 + df[term])) + 1.0
            val = (cnt / total) * idf
            scored.append({"term": term, "count": cnt, "tfidf": round(val, 4)})
        scored.sort(key=lambda r: (-r["tfidf"], r["term"]))
        results[doc_id] = scored[: max(1, top_k)]
    return {"document_count": n_docs, "top_terms_by_doc": results}


def diff_against_glossary(
    markdown: str,
    existing_terms: list[str],
    min_count: int = 1,
) -> dict[str, Any]:
    """Return candidate terms missing from an existing glossary list."""
    if not isinstance(existing_terms, list):
        raise ValueError("existing_terms must be a list")
    known = {str(t).strip().lower() for t in existing_terms if str(t).strip()}
    extracted = extract_candidate_terms(markdown, min_count=min_count, top_k=100)
    missing = [item for item in extracted["terms"] if item["term"].lower() not in known]
    covered = [item for item in extracted["terms"] if item["term"].lower() in known]
    return {
        "missing_count": len(missing),
        "covered_count": len(covered),
        "missing_terms": missing,
    }


def render_glossary_stub(
    markdown: str,
    top_k: int = 12,
    heading: str = "## Glossary (Draft)",
) -> dict[str, Any]:
    """Render a starter Markdown glossary table with top extracted terms."""
    extracted = extract_candidate_terms(markdown, min_count=1, top_k=top_k)
    lines = [heading.strip(), "", "| Term | Kind | Count | Definition |", "| --- | :---: | ---: | --- |"]
    for item in extracted["terms"]:
        lines.append(f"| **{item['term']}** | `{item['kind']}` | {item['count']} | _TBD_ |")
    return {"term_count": len(extracted["terms"]), "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_candidate_terms":
        return extract_candidate_terms(
            args.get("markdown", ""),
            min_count=int(args.get("min_count", 1)),
            top_k=int(args.get("top_k", 20)),
        )
    if name == "rank_terms_tfidf":
        return rank_terms_tfidf(args.get("documents", {}), top_k=int(args.get("top_k", 8)))
    if name == "diff_against_glossary":
        return diff_against_glossary(
            args.get("markdown", ""),
            args.get("existing_terms", []),
            min_count=int(args.get("min_count", 1)),
        )
    if name == "render_glossary_stub":
        return render_glossary_stub(
            args.get("markdown", ""),
            top_k=int(args.get("top_k", 12)),
            heading=str(args.get("heading", "## Glossary (Draft)")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown candidate term extractor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
