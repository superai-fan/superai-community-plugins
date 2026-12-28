"""Glossary Extract: bilingual EN/ZH domain-term, acronym, PMI/C-value/TF-IDF, and definition miner."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-glossary-extract"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_acronyms",
        "description": "Extract uppercase acronyms and pair inline parenthetical expansions from EN/ZH documents.",
        "parameters": {
            "type": "object",
            "properties": {"documents": {"type": "array", "description": "List of document or transcript strings."}},
            "required": ["documents"],
        },
    },
    {
        "name": "score_term_candidates",
        "description": "Rank EN/ZH domain terms and multi-word phrases using PMI, C-value, and TF-IDF.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of document strings."},
                "top_k": {"type": "integer", "description": "Maximum terms to return (default 15)."},
                "min_freq": {"type": "integer", "description": "Minimum corpus frequency (default 2)."},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "pair_definitions",
        "description": "Pair given target terms with definition sentences extracted from documents.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of document strings."},
                "terms": {"type": "array", "description": "Target term strings."},
            },
            "required": ["documents", "terms"],
        },
    },
    {
        "name": "build_glossary_draft",
        "description": "Run acronym extraction, term scoring, and definition pairing into a glossary draft.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of document strings."},
                "top_k": {"type": "integer", "description": "Max terms in draft (default 12)."},
                "min_freq": {"type": "integer", "description": "Minimum frequency for phrase terms (default 2)."},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "render_glossary_report",
        "description": "Render the generated glossary draft as Markdown table or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of document strings."},
                "top_k": {"type": "integer", "description": "Max terms (default 12)."},
                "min_freq": {"type": "integer", "description": "Minimum frequency (default 2)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["documents"],
        },
    },
]

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,8}")
_ACRONYM_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,6})\b")
_ACR_FIRST_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,6})\s*[（(]\s*([A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff\s/-]{2,60})\s*[）)]")
_EXP_FIRST_RE = re.compile(r"([A-Za-z][A-Za-z0-9\s-]{3,60}?)\s*[（(]\s*([A-Z][A-Z0-9]{1,6})\s*[）)]")
_DEF_CUE_RE = re.compile(r"(?:\b(?:is\s+(?:a|an|the)|means|refers\s+to|stands\s+for|defined\s+as)\b|[:：]|是指|指的是|定义为|用于)", re.IGNORECASE)
_STOP_EN = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "been", "will", "would", "can", "could", "our", "your", "their",
    "about", "into", "over", "after", "before", "when", "where", "which", "while",
    "is", "to", "in", "on", "of", "by", "as", "at", "an", "or", "be", "it", "we",
    "also", "very", "more", "some", "each", "both", "such", "than", "then",
}
_STOP_ACR = {"THE", "AND", "FOR", "NOT", "ALL", "NEW", "OLD", "YES", "TBD", "USA", "FYI"}


def _clean_docs(documents: list[Any]) -> list[str]:
    if not isinstance(documents, list) or not documents:
        raise ValueError("documents must be a non-empty list of strings.")
    docs = [str(d).strip() for d in documents if str(d).strip()]
    if not docs:
        raise ValueError("documents must contain at least one non-empty string.")
    return docs


def _trim_expansion(raw_exp: str, acr: str) -> str:
    words = raw_exp.strip().split()
    n = len(acr)
    if len(words) > n:
        tail = words[-n:]
        if "".join(w[0].upper() for w in tail if w) == acr:
            return " ".join(tail)
        return " ".join(words[-(n + 1) :])
    return raw_exp.strip()


def extract_acronyms(documents: list[Any]) -> dict[str, Any]:
    docs = _clean_docs(documents)
    counts: Counter[str] = Counter()
    expansions: dict[str, str] = {}
    for doc in docs:
        for m in _ACR_FIRST_RE.finditer(doc):
            acr, exp = m.group(1), m.group(2).strip()
            if acr not in _STOP_ACR:
                expansions.setdefault(acr, exp)
        for m in _EXP_FIRST_RE.finditer(doc):
            exp, acr = _trim_expansion(m.group(1), m.group(2)), m.group(2)
            if acr not in _STOP_ACR and len(exp) >= 4:
                expansions.setdefault(acr, exp)
        for acr in _ACRONYM_RE.findall(doc):
            if acr not in _STOP_ACR:
                counts[acr] += 1

    items = [
        {"acronym": acr, "count": cnt, "expansion": expansions.get(acr)}
        for acr, cnt in counts.most_common()
    ]
    return {"acronym_count": len(items), "expanded_count": sum(1 for i in items if i["expansion"]), "acronyms": items}


def _extract_doc_ngrams(doc: str) -> tuple[list[str], list[str]]:
    en_words = [w.lower() for w in _WORD_RE.findall(doc)]
    unigrams: list[str] = []
    phrases: list[str] = []
    for w in en_words:
        if len(w) >= 3 and w not in _STOP_EN:
            unigrams.append(w)
    for size in (2, 3):
        for i in range(len(en_words) - size + 1):
            window = en_words[i : i + size]
            if window[0] in _STOP_EN or window[-1] in _STOP_EN:
                continue
            if any(len(w) < 2 for w in window):
                continue
            if size == 3 and window[1] in _STOP_EN:
                continue
            phrases.append(" ".join(window))
    for run in _CJK_RUN_RE.findall(doc):
        if 2 <= len(run) <= 4:
            unigrams.append(run)
        for size in (2, 3, 4):
            for i in range(len(run) - size + 1):
                seg = run[i : i + size]
                if seg not in {"我们", "你们", "他们", "可以", "这个", "那个", "进行", "需要"}:
                    phrases.append(seg)
    return unigrams, phrases


def score_term_candidates(documents: list[Any], top_k: int = 15, min_freq: int = 2) -> dict[str, Any]:
    docs = _clean_docs(documents)
    n_docs = len(docs)
    uni_counts: Counter[str] = Counter()
    phrase_counts: Counter[str] = Counter()
    doc_freq: Counter[str] = Counter()
    total_uni = 0

    for doc in docs:
        unis, phrs = _extract_doc_ngrams(doc)
        total_uni += len(unis)
        uni_counts.update(unis)
        phrase_counts.update(phrs)
        for term in set(unis) | set(phrs):
            doc_freq[term] += 1

    # Nesting frequency for C-value approximation
    nested_freq: Counter[str] = Counter()
    nested_containers: Counter[str] = Counter()
    frequent_phrases = [p for p, c in phrase_counts.items() if c >= max(1, int(min_freq))]
    for longer in frequent_phrases:
        l_cnt = phrase_counts[longer]
        for shorter in frequent_phrases:
            if shorter != longer and shorter in longer and len(shorter) < len(longer):
                nested_freq[shorter] += l_cnt
                nested_containers[shorter] += 1

    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for term in frequent_phrases:
        if term in seen:
            continue
        seen.add(term)
        freq = phrase_counts[term]
        df = doc_freq[term]
        idf = math.log((n_docs + 1.0) / (df + 0.5)) + 1.0
        tfidf = freq * idf

        parts = term.split()
        if len(parts) >= 2:
            p_phrase = freq / max(1, total_uni)
            p_prod = 1.0
            for pt in parts:
                p_prod *= max(1, uni_counts[pt]) / max(1, total_uni)
            pmi = max(0.0, math.log2(max(1e-9, p_phrase / max(1e-12, p_prod))))
            token_len = len(parts)
        else:
            pmi = 1.5 if len(term) >= 2 else 0.0
            token_len = len(term)

        if nested_containers[term] > 0:
            adj_freq = max(0.5, freq - (nested_freq[term] / nested_containers[term]))
        else:
            adj_freq = float(freq)
        c_value = math.log2(max(2.0, token_len + 1.0)) * adj_freq
        composite = round(0.40 * c_value + 0.35 * tfidf + 0.25 * pmi, 3)
        candidates.append({
            "term": term,
            "freq": freq,
            "doc_freq": df,
            "pmi": round(pmi, 3),
            "c_value": round(c_value, 3),
            "tfidf": round(tfidf, 3),
            "score": composite,
        })

    # Include strong single technical terms if few phrases meet min_freq
    if len(candidates) < max(3, int(top_k) // 2):
        for term, freq in uni_counts.most_common(top_k * 2):
            if term in seen or freq < max(1, int(min_freq)):
                continue
            df = doc_freq[term]
            idf = math.log((n_docs + 1.0) / (df + 0.5)) + 1.0
            tfidf = round(freq * idf, 3)
            candidates.append({
                "term": term, "freq": freq, "doc_freq": df,
                "pmi": 0.0, "c_value": round(float(freq), 3), "tfidf": tfidf,
                "score": round(0.6 * tfidf + 0.4 * freq, 3),
            })

    candidates.sort(key=lambda c: (-c["score"], -c["freq"], c["term"]))
    return {"doc_count": n_docs, "candidate_count": len(candidates), "terms": candidates[: max(1, int(top_k))]}


def pair_definitions(documents: list[Any], terms: list[str]) -> dict[str, Any]:
    docs = _clean_docs(documents)
    if not isinstance(terms, list) or not terms:
        raise ValueError("terms must be a non-empty list of strings.")
    sentences: list[str] = []
    for doc in docs:
        sentences.extend(s.strip() for s in re.split(r"(?<=[.!?。！？\n])\s*", doc) if len(s.strip()) >= 8)

    paired: list[dict[str, Any]] = []
    for raw_term in terms:
        term = str(raw_term).strip()
        if not term:
            continue
        t_low = term.lower()
        best_sent = None
        for sent in sentences:
            if t_low in sent.lower() and _DEF_CUE_RE.search(sent):
                best_sent = sent[:180]
                break
        if best_sent is None:
            for sent in sentences:
                if t_low in sent.lower():
                    best_sent = sent[:180]
                    break
        paired.append({"term": term, "definition_hint": best_sent, "has_explicit_cue": bool(best_sent and _DEF_CUE_RE.search(best_sent))})
    return {"term_count": len(paired), "paired_count": sum(1 for p in paired if p["definition_hint"]), "definitions": paired}


def build_glossary_draft(documents: list[Any], top_k: int = 12, min_freq: int = 2) -> dict[str, Any]:
    acrs = extract_acronyms(documents)
    scored = score_term_candidates(documents, top_k=top_k, min_freq=min_freq)
    lookup_terms = [a["acronym"] for a in acrs["acronyms"][:8]] + [t["term"] for t in scored["terms"][:top_k]]
    unique_lookup = list(dict.fromkeys(lookup_terms))
    defs = pair_definitions(documents, unique_lookup) if unique_lookup else {"definitions": []}
    def_map = {d["term"]: d["definition_hint"] for d in defs["definitions"]}

    entries: list[dict[str, Any]] = []
    for a in acrs["acronyms"]:
        entries.append({"term": a["acronym"], "kind": "acronym", "expansion": a["expansion"], "freq": a["count"], "definition": def_map.get(a["acronym"])})
    for t in scored["terms"]:
        entries.append({"term": t["term"], "kind": "phrase", "expansion": None, "freq": t["freq"], "score": t["score"], "definition": def_map.get(t["term"])})
    return {"entry_count": len(entries), "acronyms": acrs["acronyms"], "terms": scored["terms"], "entries": entries}


def render_glossary_report(documents: list[Any], top_k: int = 12, min_freq: int = 2, output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    draft = build_glossary_draft(documents, top_k=top_k, min_freq=min_freq)
    if fmt == "json":
        return {"format": "json", "report": draft}
    lines = ["# Bilingual Glossary Draft", "", f"- **Entries**: {draft['entry_count']}", "", "| Term | Kind | Freq | Expansion / Definition |", "| --- | --- | --- | --- |"]
    for e in draft["entries"]:
        desc = e["expansion"] or e["definition"] or "-"
        lines.append(f"| {e['term']} | {e['kind']} | {e['freq']} | {desc[:90]} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": draft}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_acronyms":
            res = extract_acronyms(params.get("documents", []))
        elif name == "score_term_candidates":
            res = score_term_candidates(params.get("documents", []), int(params.get("top_k", 15)), int(params.get("min_freq", 2)))
        elif name == "pair_definitions":
            res = pair_definitions(params.get("documents", []), params.get("terms", []))
        elif name == "build_glossary_draft":
            res = build_glossary_draft(params.get("documents", []), int(params.get("top_k", 12)), int(params.get("min_freq", 2)))
        elif name == "render_glossary_report":
            res = render_glossary_report(params.get("documents", []), int(params.get("top_k", 12)), int(params.get("min_freq", 2)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Glossary Extract CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
