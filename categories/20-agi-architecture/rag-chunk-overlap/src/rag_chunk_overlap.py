"""RAG chunk boundary integrity auditor: mid-sentence, broken-fence, table split, orphan, and overlap QA."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-chunk-overlap"

SENTENCE_END_CHARS = set(".!?;。！？；:")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_chunk_boundaries",
        "description": "Detect mid-sentence cuts, unclosed code fences, and split Markdown tables in chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "measure_overlap_waste",
        "description": "Measure adjacent suffix-prefix overlap between consecutive chunks from the same document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "min_overlap_chars": {"type": "integer", "default": 12},
                "max_healthy_ratio": {"type": "number", "default": 0.25},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "find_orphan_chunks",
        "description": "Identify undersized orphan chunks and suggest merge targets inside the same document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "min_tokens": {"type": "integer", "default": 40},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "score_corpus_chunking",
        "description": "Compute a composite 0-100 chunking integrity score combining boundary, overlap, and orphan checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "min_tokens": {"type": "integer", "default": 40},
                "max_healthy_overlap": {"type": "number", "default": 0.25},
            },
            "required": ["chunks"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _normalize_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(chunks):
        if isinstance(raw, str):
            text = raw
            cid = f"chunk-{idx + 1}"
            doc_id = "default"
        elif isinstance(raw, dict):
            text = str(raw.get("text", ""))
            cid = str(raw.get("id", f"chunk-{idx + 1}"))
            doc_id = str(raw.get("doc_id", "default"))
        else:
            raise ValueError(f"chunk at index {idx} must be a dict or string")
        out.append({
            "id": cid,
            "doc_id": doc_id,
            "text": text,
            "tokens": _estimate_tokens(text),
            "chars": len(text),
        })
    return out


def _is_table_line(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def _has_mid_sentence_end(text: str) -> bool:
    stripped = text.rstrip()
    if not stripped:
        return False
    last_line = stripped.splitlines()[-1].strip()
    if last_line.startswith("#") or last_line.startswith("```") or _is_table_line(last_line):
        return False
    return stripped[-1] not in SENTENCE_END_CHARS and stripped[-1] not in ('"', "'", ")", "]", "”", "）", "』")


def _has_mid_sentence_start(text: str) -> bool:
    stripped = text.lstrip()
    if not stripped:
        return False
    first_char = stripped[0]
    if first_char in (",", ";", ")", "]", "。", "，", "；", "）"):
        return True
    first_line = stripped.splitlines()[0].strip()
    if first_line.startswith("#") or first_line.startswith("-") or first_line.startswith("*") or first_line.startswith("```") or _is_table_line(first_line):
        return False
    return first_char.islower()


def audit_chunk_boundaries(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect broken code fences, split Markdown tables, and mid-sentence boundaries."""
    norm = _normalize_chunks(chunks)
    findings: list[dict[str, Any]] = []
    counts = {
        "unclosed_code_fence": 0,
        "split_table": 0,
        "mid_sentence_end": 0,
        "mid_sentence_start": 0,
    }

    for idx, ch in enumerate(norm):
        txt = ch["text"]
        fence_count = len(re.findall(r"(?m)^```", txt))
        if fence_count % 2 == 1:
            counts["unclosed_code_fence"] += 1
            findings.append({"id": ch["id"], "issue": "unclosed_code_fence", "severity": "high"})

        lines = [ln for ln in txt.splitlines() if ln.strip()]
        if lines and _is_table_line(lines[-1]) and idx + 1 < len(norm) and norm[idx + 1]["doc_id"] == ch["doc_id"]:
            next_lines = [ln for ln in norm[idx + 1]["text"].splitlines() if ln.strip()]
            if next_lines and _is_table_line(next_lines[0]):
                counts["split_table"] += 1
                findings.append({"id": ch["id"], "issue": "split_table", "severity": "high"})

        if _has_mid_sentence_end(txt):
            counts["mid_sentence_end"] += 1
            findings.append({"id": ch["id"], "issue": "mid_sentence_end", "severity": "medium"})
        if idx > 0 and norm[idx - 1]["doc_id"] == ch["doc_id"] and _has_mid_sentence_start(txt):
            counts["mid_sentence_start"] += 1
            findings.append({"id": ch["id"], "issue": "mid_sentence_start", "severity": "medium"})

    clean_chunks = len(norm) - len({f["id"] for f in findings})
    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(norm),
        "clean_chunk_count": clean_chunks,
        "issue_counts": counts,
        "findings": findings,
    }


def _exact_suffix_prefix_overlap(left: str, right: str, min_overlap_chars: int) -> int:
    max_len = min(len(left), len(right), 1000)
    for size in range(max_len, max(1, min_overlap_chars) - 1, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def measure_overlap_waste(
    chunks: list[dict[str, Any]],
    min_overlap_chars: int = 12,
    max_healthy_ratio: float = 0.25,
) -> dict[str, Any]:
    """Measure exact character and token overlap across consecutive chunks from the same doc."""
    norm = _normalize_chunks(chunks)
    pairs: list[dict[str, Any]] = []
    total_overlap_tokens = 0
    total_tokens = sum(c["tokens"] for c in norm)
    excessive_count = 0

    for idx in range(len(norm) - 1):
        a = norm[idx]
        b = norm[idx + 1]
        if a["doc_id"] != b["doc_id"]:
            continue
        ov_chars = _exact_suffix_prefix_overlap(a["text"], b["text"], int(min_overlap_chars))
        if ov_chars <= 0:
            continue
        ov_tokens = _estimate_tokens(b["text"][:ov_chars])
        ratio = ov_tokens / max(1, min(a["tokens"], b["tokens"]))
        total_overlap_tokens += ov_tokens
        excessive = ratio > float(max_healthy_ratio)
        if excessive:
            excessive_count += 1
        pairs.append({
            "left_id": a["id"],
            "right_id": b["id"],
            "doc_id": a["doc_id"],
            "overlap_chars": ov_chars,
            "overlap_tokens": ov_tokens,
            "overlap_ratio": round(ratio, 4),
            "excessive": excessive,
        })

    waste_ratio = round(total_overlap_tokens / max(1, total_tokens), 4)
    return {
        "plugin_id": PLUGIN_ID,
        "overlapping_pairs": len(pairs),
        "excessive_overlap_pairs": excessive_count,
        "total_tokens": total_tokens,
        "total_overlap_tokens": total_overlap_tokens,
        "corpus_overlap_waste_ratio": waste_ratio,
        "pairs": pairs,
    }


def find_orphan_chunks(
    chunks: list[dict[str, Any]],
    min_tokens: int = 40,
) -> dict[str, Any]:
    """Identify undersized orphan chunks and suggest neighboring merge targets."""
    norm = _normalize_chunks(chunks)
    threshold = max(1, int(min_tokens))
    orphans: list[dict[str, Any]] = []

    for idx, ch in enumerate(norm):
        if ch["tokens"] >= threshold:
            continue
        prev_ok = idx > 0 and norm[idx - 1]["doc_id"] == ch["doc_id"]
        next_ok = idx + 1 < len(norm) and norm[idx + 1]["doc_id"] == ch["doc_id"]
        if prev_ok and next_ok:
            target = norm[idx - 1]["id"] if norm[idx - 1]["tokens"] <= norm[idx + 1]["tokens"] else norm[idx + 1]["id"]
        elif prev_ok:
            target = norm[idx - 1]["id"]
        elif next_ok:
            target = norm[idx + 1]["id"]
        else:
            target = None
        orphans.append({
            "id": ch["id"],
            "doc_id": ch["doc_id"],
            "tokens": ch["tokens"],
            "suggested_merge_with": target,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "min_tokens": threshold,
        "orphan_count": len(orphans),
        "orphan_ratio": round(len(orphans) / max(1, len(norm)), 4),
        "orphans": orphans,
    }


def score_corpus_chunking(
    chunks: list[dict[str, Any]],
    min_tokens: int = 40,
    max_healthy_overlap: float = 0.25,
) -> dict[str, Any]:
    """Aggregate boundary, overlap, and orphan checks into a 0-100 integrity score."""
    bounds = audit_chunk_boundaries(chunks)
    overlap = measure_overlap_waste(chunks, max_healthy_ratio=max_healthy_overlap)
    orphans = find_orphan_chunks(chunks, min_tokens=min_tokens)
    n = max(1, bounds["chunk_count"])

    penalty = 0.0
    penalty += (bounds["issue_counts"]["unclosed_code_fence"] / n) * 35.0
    penalty += (bounds["issue_counts"]["split_table"] / n) * 30.0
    penalty += (bounds["issue_counts"]["mid_sentence_end"] / n) * 20.0
    penalty += (bounds["issue_counts"]["mid_sentence_start"] / n) * 15.0
    penalty += orphans["orphan_ratio"] * 25.0
    penalty += min(20.0, overlap["excessive_overlap_pairs"] * 8.0)

    score = round(max(0.0, 100.0 - penalty), 1)
    band = "healthy" if score >= 85.0 else ("needs_tuning" if score >= 60.0 else "poor")
    recommendations: list[str] = []
    if bounds["issue_counts"]["unclosed_code_fence"] > 0:
        recommendations.append("Use Markdown-aware splitting that keeps fenced code blocks intact.")
    if bounds["issue_counts"]["split_table"] > 0:
        recommendations.append("Avoid splitting inside pipe-delimited Markdown tables or repeat the header row.")
    if bounds["issue_counts"]["mid_sentence_end"] > 0 or bounds["issue_counts"]["mid_sentence_start"] > 0:
        recommendations.append("Align chunk boundaries to sentence terminators before falling back to character cuts.")
    if orphans["orphan_count"] > 0:
        recommendations.append(f"Merge {orphans['orphan_count']} orphan chunk(s) below {min_tokens} tokens into neighbors.")
    if overlap["excessive_overlap_pairs"] > 0:
        recommendations.append("Reduce sliding-window overlap to 10-20% of target chunk size.")

    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": bounds["chunk_count"],
        "integrity_score": score,
        "quality_band": band,
        "boundary_issues": bounds["issue_counts"],
        "orphan_count": orphans["orphan_count"],
        "corpus_overlap_waste_ratio": overlap["corpus_overlap_waste_ratio"],
        "recommendations": recommendations,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_chunk_boundaries":
        return audit_chunk_boundaries(chunks=args["chunks"])
    if name == "measure_overlap_waste":
        return measure_overlap_waste(
            chunks=args["chunks"],
            min_overlap_chars=int(args.get("min_overlap_chars", 12)),
            max_healthy_ratio=float(args.get("max_healthy_ratio", 0.25)),
        )
    if name == "find_orphan_chunks":
        return find_orphan_chunks(chunks=args["chunks"], min_tokens=int(args.get("min_tokens", 40)))
    if name == "score_corpus_chunking":
        return score_corpus_chunking(
            chunks=args["chunks"],
            min_tokens=int(args.get("min_tokens", 40)),
            max_healthy_overlap=float(args.get("max_healthy_overlap", 0.25)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Chunk-Boundary Sentence-Split Integrity CLI")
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
