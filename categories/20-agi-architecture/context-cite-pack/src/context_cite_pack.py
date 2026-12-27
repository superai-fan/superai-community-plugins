"""Retrieved chunk provenance ID assignor, boilerplate stripper, span deduplicator, and citation packer."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-context-cite-pack"

BOILERPLATE_PATTERNS = (
    r"^\s*copyright\s*(?:\(c\)|©|\d{4})",
    r"^\s*all rights reserved",
    r"^\s*(?:accept|manage)\s+cookies?",
    r"^\s*(?:terms of service|privacy policy|cookie policy)\s*$",
    r"^\s*(?:skip to content|back to top|table of contents)\s*$",
    r"^\s*(?:subscribe|sign up)\s+for\s+(?:our\s+)?newsletter",
    r"^\s*home\s*[>|/]\s*",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_cited_context",
        "description": "Clean boilerplate, deduplicate overlapping passages, assign short provenance IDs, and pack under max_tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "passages": {"type": "array", "items": {"type": "object"}},
                "max_tokens": {"type": "integer", "default": 1200},
                "id_style": {"type": "string", "enum": ["sequential", "hash"], "default": "sequential"},
                "fmt": {"type": "string", "enum": ["xml", "markdown"], "default": "xml"},
                "overlap_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["passages"],
        },
    },
    {
        "name": "strip_boilerplate",
        "description": "Strip common web/doc boilerplate and repeated header/footer lines from retrieved passages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "passages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["passages"],
        },
    },
    {
        "name": "dedup_overlapping_spans",
        "description": "Drop redundant overlapping passages above a Jaccard token threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "passages": {"type": "array", "items": {"type": "object"}},
                "overlap_threshold": {"type": "number", "default": 0.72},
            },
            "required": ["passages"],
        },
    },
    {
        "name": "resolve_citation_map",
        "description": "Resolve cited short IDs back to full provenance metadata using a pack citation_map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citation_ids": {"type": "array", "items": {"type": "string"}},
                "citation_map": {"type": "object"},
            },
            "required": ["citation_ids", "citation_map"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(0, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _tokenize(text: str) -> set[str]:
    ascii_t = set(re.findall(r"[a-z0-9_]+", text.lower()))
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def _is_boilerplate_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return any(re.search(pat, stripped, re.IGNORECASE) is not None for pat in BOILERPLATE_PATTERNS)


def strip_boilerplate(passages: list[dict[str, Any]]) -> dict[str, Any]:
    """Strip common boilerplate patterns and lines repeated across >= 3 passages."""
    if not isinstance(passages, list):
        raise ValueError("passages must be a list")

    line_doc_freq: Counter[str] = Counter()
    for p in passages:
        unique_lines = {ln.strip().lower() for ln in str(p.get("text", "")).splitlines() if ln.strip()}
        for ln in unique_lines:
            line_doc_freq[ln] += 1

    repeat_threshold = max(3, int(math.ceil(len(passages) * 0.75))) if len(passages) >= 3 else 999
    cleaned_passages = []
    removed_lines = 0
    for idx, p in enumerate(passages):
        kept = []
        for ln in str(p.get("text", "")).splitlines():
            low = ln.strip().lower()
            if _is_boilerplate_line(ln) or (low and line_doc_freq[low] >= repeat_threshold and len(low) <= 80):
                removed_lines += 1
                continue
            kept.append(ln.strip())
        clean_text = "\n".join(x for x in kept if x).strip()
        row = dict(p)
        row["text"] = clean_text
        row.setdefault("id", f"p_{idx + 1}")
        cleaned_passages.append(row)

    return {"plugin_id": PLUGIN_ID, "passage_count": len(cleaned_passages), "removed_lines": removed_lines, "passages": cleaned_passages}


def dedup_overlapping_spans(passages: list[dict[str, Any]], overlap_threshold: float = 0.72) -> dict[str, Any]:
    """Deduplicate overlapping passages keeping highest-score or longer representatives."""
    if not isinstance(passages, list):
        raise ValueError("passages must be a list")
    if not (0.0 < overlap_threshold <= 1.0):
        raise ValueError("overlap_threshold must be in (0, 1]")

    order = sorted(range(len(passages)), key=lambda i: (-float(passages[i].get("score", 0.0)), -len(str(passages[i].get("text", ""))), i))
    kept_idx: list[int] = []
    kept_toks: list[tuple[str, set[str]]] = []
    dropped = []

    for i in order:
        text = str(passages[i].get("text", "")).strip()
        pid = str(passages[i].get("id", f"p_{i + 1}"))
        if not text:
            dropped.append({"id": pid, "reason": "empty_after_clean"})
            continue
        toks = _tokenize(text)
        matched = None
        best_sim = 0.0
        for kid, ktoks in kept_toks:
            sim = _jaccard(toks, ktoks)
            if sim >= overlap_threshold:
                matched = kid
                best_sim = sim
                break
        if matched is not None:
            dropped.append({"id": pid, "reason": "overlap_duplicate", "duplicate_of": matched, "jaccard": round(best_sim, 4)})
            continue
        kept_idx.append(i)
        kept_toks.append((pid, toks))

    kept_idx.sort()
    return {
        "plugin_id": PLUGIN_ID,
        "input_count": len(passages),
        "kept_count": len(kept_idx),
        "dropped_count": len(dropped),
        "passages": [passages[i] for i in kept_idx],
        "dropped": dropped,
    }


def pack_cited_context(
    passages: list[dict[str, Any]],
    max_tokens: int = 1200,
    id_style: str = "sequential",
    fmt: str = "xml",
    overlap_threshold: float = 0.72,
) -> dict[str, Any]:
    """Clean, deduplicate, assign short provenance IDs, and pack cited context blocks."""
    if not isinstance(passages, list) or not passages:
        raise ValueError("passages must be a non-empty list")
    if id_style not in {"sequential", "hash"}:
        raise ValueError("id_style must be 'sequential' or 'hash'")
    if fmt not in {"xml", "markdown"}:
        raise ValueError("fmt must be 'xml' or 'markdown'")

    cleaned = strip_boilerplate(passages)
    deduped = dedup_overlapping_spans(cleaned["passages"], overlap_threshold=overlap_threshold)

    packed_lines: list[str] = []
    citation_map: dict[str, dict[str, Any]] = {}
    used_tokens = 0
    omitted_budget = []

    for idx, p in enumerate(deduped["passages"], start=1):
        text = str(p.get("text", "")).strip()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        cid = f"c{idx}" if id_style == "sequential" else f"h_{digest}"
        title = str(p.get("title", p.get("source", f"Document {idx}")))
        if fmt == "xml":
            block = f'<source id="{cid}" title="{title.replace(chr(34), chr(39))}">\n{text}\n</source>'
        else:
            block = f"### [{cid}] {title}\n{text}"
        toks = _estimate_tokens(block)
        if used_tokens + toks > max_tokens:
            omitted_budget.append({"id": str(p.get("id", f"p_{idx}")), "tokens": toks, "reason": "max_tokens_exceeded"})
            continue
        packed_lines.append(block)
        used_tokens += toks
        citation_map[cid] = {
            "citation_id": cid,
            "original_id": str(p.get("id", f"p_{idx}")),
            "title": title,
            "source_uri": str(p.get("uri", p.get("source", ""))),
            "sha256_short": digest,
            "tokens": toks,
        }

    return {
        "plugin_id": PLUGIN_ID,
        "format": fmt,
        "id_style": id_style,
        "max_tokens": max_tokens,
        "tokens_used": used_tokens,
        "packed_count": len(citation_map),
        "boilerplate_lines_removed": cleaned["removed_lines"],
        "overlap_dropped_count": deduped["dropped_count"],
        "budget_omitted_count": len(omitted_budget),
        "citation_map": citation_map,
        "omitted": omitted_budget,
        "context_text": "\n\n".join(packed_lines),
    }


def resolve_citation_map(citation_ids: list[str], citation_map: dict[str, Any]) -> dict[str, Any]:
    """Resolve cited short IDs back to full provenance metadata."""
    if not isinstance(citation_ids, list) or not isinstance(citation_map, dict):
        raise ValueError("citation_ids must be a list and citation_map an object")
    resolved = []
    missing = []
    for cid in citation_ids:
        key = str(cid)
        if key in citation_map:
            resolved.append(citation_map[key])
        else:
            missing.append(key)
    return {"plugin_id": PLUGIN_ID, "resolved_count": len(resolved), "missing_ids": missing, "resolved": resolved}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "pack_cited_context":
        return pack_cited_context(
            passages=args["passages"],
            max_tokens=int(args.get("max_tokens", 1200)),
            id_style=str(args.get("id_style", "sequential")),
            fmt=str(args.get("fmt", "xml")),
            overlap_threshold=float(args.get("overlap_threshold", 0.72)),
        )
    if name == "strip_boilerplate":
        return strip_boilerplate(passages=args["passages"])
    if name == "dedup_overlapping_spans":
        return dedup_overlapping_spans(passages=args["passages"], overlap_threshold=float(args.get("overlap_threshold", 0.72)))
    if name == "resolve_citation_map":
        return resolve_citation_map(citation_ids=args["citation_ids"], citation_map=args["citation_map"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Chunk Provenance ID & Citation Packer CLI")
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
