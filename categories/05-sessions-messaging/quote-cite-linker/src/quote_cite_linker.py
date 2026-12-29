"""Pure-stdlib citation grounding verifier, quote matcher, renumberer, and bibliography builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-quote-cite-linker"

_CITE_BRACKET_RE = re.compile(r"\[(\d+)\]")
_CITE_KEY_RE = re.compile(r"\[\[([A-Za-z0-9_.\-]+)\]\]")
_QUOTE_RE = re.compile(r'"([^"\n]{8,240})"|“([^”\n]{6,240})”')
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+")
_NUM_CLAIM_RE = re.compile(r"\b\d+(?:\.\d+)?%|\b\d{2,}\b")
_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "were", "be", "with", "at", "by", "from", "that", "this", "it", "as", "we", "after",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_citations",
        "description": "Verify [N] and [[key]] citation markers against source chunks and score claim overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "min_overlap": {"type": "number"},
            },
            "required": ["text", "sources"],
        },
    },
    {
        "name": "match_quoted_claims",
        "description": "Verify inline quoted spans against source chunks using exact and fuzzy bilingual overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "fuzzy_threshold": {"type": "number"},
            },
            "required": ["text", "sources"],
        },
    },
    {
        "name": "find_unsupported_claims",
        "description": "Identify factual/numeric sentences that lack any citation marker.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "renumber_citations",
        "description": "Renumber sparse or out-of-order [N] citation markers sequentially by first appearance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_bibliography",
        "description": "Generate a Markdown or JSON bibliography listing cited sources in citation order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["text", "sources"],
        },
    },
]


def _normalize_sources(sources: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(sources, list):
        raise ValueError("sources must be a list of objects")
    index: dict[str, dict[str, Any]] = {}
    for pos, src in enumerate(sources, start=1):
        if not isinstance(src, dict):
            raise ValueError("each source must be an object")
        sid = str(src.get("id", pos)).strip()
        index[sid] = {
            "id": sid,
            "title": str(src.get("title", f"Source {sid}")).strip(),
            "content": str(src.get("content", "")).strip(),
            "url": str(src.get("url", "")).strip(),
        }
    return index


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _overlap_ratio(claim: str, source_text: str) -> float:
    c_toks = _tokens(claim)
    s_toks = _tokens(source_text)
    if not c_toks:
        return 0.0
    return len(c_toks & s_toks) / len(c_toks)


def _extract_refs(segment: str) -> list[str]:
    refs: list[str] = []
    for m in _CITE_BRACKET_RE.finditer(segment):
        refs.append(m.group(1))
    for m in _CITE_KEY_RE.finditer(segment):
        refs.append(m.group(1))
    return refs


def verify_citations(
    text: str,
    sources: list[dict[str, Any]],
    min_overlap: float = 0.45,
) -> dict[str, Any]:
    """Audit citation markers in text against source chunks and flag broken or weak refs."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if not (0.05 <= min_overlap <= 1.0):
        raise ValueError("min_overlap must be between 0.05 and 1.0")
    src_map = _normalize_sources(sources)

    broken_refs: list[str] = []
    checks: list[dict[str, Any]] = []
    cited_ids: list[str] = []

    for sent in _SENT_SPLIT_RE.split(text.strip()):
        sentence = sent.strip()
        if not sentence:
            continue
        refs = _extract_refs(sentence)
        if not refs:
            continue
        clean_claim = _CITE_KEY_RE.sub("", _CITE_BRACKET_RE.sub("", sentence)).strip()
        for ref in refs:
            if ref not in cited_ids:
                cited_ids.append(ref)
            if ref not in src_map:
                if ref not in broken_refs:
                    broken_refs.append(ref)
                checks.append({
                    "ref": ref,
                    "claim": clean_claim[:140],
                    "status": "broken_ref",
                    "overlap": 0.0,
                })
                continue
            ov = round(_overlap_ratio(clean_claim, src_map[ref]["content"]), 3)
            checks.append({
                "ref": ref,
                "claim": clean_claim[:140],
                "status": "supported" if ov >= min_overlap else "weak_support",
                "overlap": ov,
            })

    supported = sum(1 for c in checks if c["status"] == "supported")
    weak = sum(1 for c in checks if c["status"] == "weak_support")
    total = len(checks)
    grounding_score = round((supported / total) * 100.0, 1) if total > 0 else 0.0
    return {
        "total_citations": total,
        "supported_count": supported,
        "weak_support_count": weak,
        "broken_ref_count": len(broken_refs),
        "broken_refs": broken_refs,
        "cited_source_ids": cited_ids,
        "unused_source_ids": [sid for sid in src_map if sid not in cited_ids],
        "grounding_score": grounding_score,
        "checks": checks,
    }


def match_quoted_claims(
    text: str,
    sources: list[dict[str, Any]],
    fuzzy_threshold: float = 0.72,
) -> dict[str, Any]:
    """Match inline quoted text against source chunks (exact or fuzzy overlap)."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if not (0.2 <= fuzzy_threshold <= 1.0):
        raise ValueError("fuzzy_threshold must be between 0.2 and 1.0")
    src_map = _normalize_sources(sources)

    matches: list[dict[str, Any]] = []
    for m in _QUOTE_RE.finditer(text):
        quote = (m.group(1) or m.group(2) or "").strip()
        q_norm = re.sub(r"\s+", " ", quote.lower())
        best_sid = None
        best_type = "unmatched"
        best_score = 0.0
        for sid, src in src_map.items():
            s_norm = re.sub(r"\s+", " ", src["content"].lower())
            if q_norm in s_norm:
                best_sid = sid
                best_type = "exact"
                best_score = 1.0
                break
            ov = _overlap_ratio(quote, src["content"])
            if ov >= fuzzy_threshold and ov > best_score:
                best_sid = sid
                best_type = "fuzzy"
                best_score = ov
        matches.append({
            "quote": quote,
            "match_type": best_type,
            "matched_source_id": best_sid,
            "overlap_score": round(best_score, 3),
        })

    exact_n = sum(1 for x in matches if x["match_type"] == "exact")
    fuzzy_n = sum(1 for x in matches if x["match_type"] == "fuzzy")
    unmatched_n = sum(1 for x in matches if x["match_type"] == "unmatched")
    return {
        "quote_count": len(matches),
        "exact_count": exact_n,
        "fuzzy_count": fuzzy_n,
        "unmatched_count": unmatched_n,
        "matches": matches,
    }


def find_unsupported_claims(text: str) -> dict[str, Any]:
    """Flag sentences containing quantitative/assertive claims without citation markers."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    flagged: list[dict[str, Any]] = []
    total_sentences = 0
    for idx, sent in enumerate(_SENT_SPLIT_RE.split(text.strip()), start=1):
        s = sent.strip()
        if not s:
            continue
        total_sentences += 1
        if _extract_refs(s):
            continue
        if _NUM_CLAIM_RE.search(s) or re.search(r"\b(?:proves?|guarantees?|always|never|increased|decreased|dropped|reduced)\b|提升|下降|降低|增长|证明|始终", s, re.IGNORECASE):
            flagged.append({"sentence_index": idx, "text": s[:160], "reason": "uncited_factual_claim"})
    return {
        "total_sentences": total_sentences,
        "unsupported_count": len(flagged),
        "claims": flagged,
    }


def renumber_citations(text: str, sources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Renumber [N] citations sequentially by order of first appearance."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    old_to_new: dict[str, str] = {}
    counter = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal counter
        old_id = m.group(1)
        if old_id not in old_to_new:
            counter += 1
            old_to_new[old_id] = str(counter)
        return f"[{old_to_new[old_id]}]"

    rewritten = _CITE_BRACKET_RE.sub(_repl, text)
    reordered_sources: list[dict[str, Any]] = []
    if sources is not None:
        src_map = _normalize_sources(sources)
        for old_id, new_id in old_to_new.items():
            if old_id in src_map:
                entry = dict(src_map[old_id])
                entry["id"] = new_id
                entry["previous_id"] = old_id
                reordered_sources.append(entry)

    return {
        "mapping": old_to_new,
        "unique_citations": len(old_to_new),
        "text": rewritten,
        "sources": reordered_sources,
    }


def build_bibliography(
    text: str,
    sources: list[dict[str, Any]],
    fmt: str = "markdown",
    title: str = "References",
) -> dict[str, Any]:
    """Emit a Markdown or JSON bibliography containing only cited sources in order."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    src_map = _normalize_sources(sources)
    seen: list[str] = []
    for ref in _extract_refs(text):
        if ref in src_map and ref not in seen:
            seen.append(ref)

    entries = [src_map[sid] for sid in seen]
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, "entries": entries}, ensure_ascii=False, indent=2)}

    lines = [f"## {title}"]
    if not entries:
        lines.append("- _No cited sources found._")
    else:
        for e in entries:
            url_part = f" — {e['url']}" if e.get("url") else ""
            lines.append(f"- **[{e['id']}]** {e['title']}{url_part}")
    return {"format": "markdown", "rendered": "\n".join(lines), "entry_count": len(entries)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "verify_citations":
            result = verify_citations(payload["text"], payload["sources"], float(payload.get("min_overlap", 0.45)))
        elif name == "match_quoted_claims":
            result = match_quoted_claims(payload["text"], payload["sources"], float(payload.get("fuzzy_threshold", 0.72)))
        elif name == "find_unsupported_claims":
            result = find_unsupported_claims(payload["text"])
        elif name == "renumber_citations":
            result = renumber_citations(payload["text"], payload.get("sources"))
        elif name == "build_bibliography":
            result = build_bibliography(
                payload["text"],
                payload["sources"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "References")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Citation and inline-quote grounding verifier")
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
