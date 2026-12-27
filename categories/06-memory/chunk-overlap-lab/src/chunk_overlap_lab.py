"""Pure-stdlib RAG document chunking and overlap optimizer."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-chunk-overlap-lab"

_VALID_STRATEGIES = ("fixed_token", "sentence", "markdown_header", "recursive")
_DEFAULT_SEPARATORS = ("\n\n", "\n", "。", "！", "？", ". ", "! ", "? ", "; ", ", ", " ")

_TOKEN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n{2,}")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "chunk_document",
        "description": "Split a document using fixed_token, sentence, markdown_header, or recursive chunking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "chunk_size": {"type": "integer"},
                "overlap": {"type": "integer"},
                "separators": {"type": "array", "items": {"type": "string"}},
                "prepend_heading": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_strategies",
        "description": "Compare multiple chunking strategies on size distribution, heading preservation, boundary quality, and overlap redundancy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "chunk_size": {"type": "integer"},
                "overlap": {"type": "integer"},
                "strategies": {"type": "array", "items": {"type": "string"}},
                "separators": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "optimize_overlap",
        "description": "Sweep candidate chunk_size and overlap values and recommend the strongest configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "chunk_sizes": {"type": "array", "items": {"type": "integer"}},
                "overlap_ratios": {"type": "array", "items": {"type": "number"}},
                "max_redundancy": {"type": "number"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "inspect_boundaries",
        "description": "Inspect boundary split quality and overlapping text between consecutive chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "chunk_size": {"type": "integer"},
                "overlap": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_chunk_set",
        "description": "Audit pre-chunked passages for outliers, tiny fragments, duplicates, and redundancy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array"},
                "target_size": {"type": "integer"},
                "min_size": {"type": "integer"},
                "max_size": {"type": "integer"},
            },
            "required": ["chunks"],
        },
    },
]


def _tokenize_spans(text: str) -> list[tuple[str, int, int]]:
    """Return lightweight token strings with character start/end spans (EN words + CJK chars)."""
    return [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


def _estimate_tokens(text: str) -> int:
    """Estimate token count consistently across EN and CJK content."""
    return len(_TOKEN_RE.findall(text))


def _percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile of a sorted non-empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    low = math.floor(idx)
    high = math.ceil(idx)
    if low == high:
        return float(ordered[low])
    frac = idx - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def _common_overlap(prev_text: str, next_text: str, max_check: int = 400) -> str:
    """Find the longest suffix of prev_text matching a prefix of next_text."""
    a = prev_text[-max_check:]
    b = next_text[:max_check]
    limit = min(len(a), len(b))
    for size in range(limit, 0, -1):
        if a.endswith(b[:size]):
            return b[:size]
    return ""


def _classify_boundary(prev_text: str, next_text: str) -> str:
    """Classify the break quality between two consecutive chunk texts."""
    tail = prev_text.rstrip()
    head = next_text.lstrip()
    if not tail or not head:
        return "empty"
    if _HEADING_RE.match(head.splitlines()[0]):
        return "heading"
    if tail.endswith("\n\n") or prev_text.endswith("\n\n"):
        return "paragraph"
    if tail[-1] in ".!?。！？":
        return "sentence"
    if tail[-1] in ";:,；：，":
        return "clause"
    if prev_text[-1].isspace() or next_text[0].isspace():
        return "word"
    return "mid_word"


_BOUNDARY_SCORES: dict[str, float] = {
    "heading": 1.0,
    "paragraph": 0.95,
    "sentence": 0.9,
    "clause": 0.65,
    "word": 0.4,
    "mid_word": 0.1,
    "empty": 0.0,
}


def _chunk_fixed_token(text: str, chunk_size: int, overlap: int) -> list[dict[str, Any]]:
    """Chunk text strictly by token count with fixed token overlap."""
    spans = _tokenize_spans(text)
    if not spans:
        return []
    step = max(1, chunk_size - overlap)
    chunks: list[dict[str, Any]] = []
    pos = 0
    while pos < len(spans):
        end_pos = min(len(spans), pos + chunk_size)
        start_char = spans[pos][1]
        end_char = spans[end_pos - 1][2]
        snippet = text[start_char:end_char]
        chunks.append({
            "index": len(chunks),
            "text": snippet,
            "start_char": start_char,
            "end_char": end_char,
            "token_count": end_pos - pos,
            "heading_path": [],
        })
        if end_pos == len(spans):
            break
        pos += step
    return chunks


def _pack_units_with_overlap(
    units: list[tuple[str, int, int, list[str]]],
    chunk_size: int,
    overlap: int,
) -> list[dict[str, Any]]:
    """Pack atomic text units (sentences/segments) into chunks respecting overlap budget."""
    chunks: list[dict[str, Any]] = []
    cur: list[tuple[str, int, int, int, list[str]]] = []
    cur_tokens = 0

    def flush() -> None:
        if not cur:
            return
        text_joined = "".join(item[0] for item in cur).strip()
        if not text_joined:
            return
        chunks.append({
            "index": len(chunks),
            "text": text_joined,
            "start_char": cur[0][1],
            "end_char": cur[-1][2],
            "token_count": _estimate_tokens(text_joined),
            "heading_path": list(cur[0][4]),
        })

    for seg, start_c, end_c, hpath in units:
        if not seg.strip():
            continue
        t_cnt = max(1, _estimate_tokens(seg))
        if t_cnt > chunk_size:
            if cur:
                flush()
                cur = []
                cur_tokens = 0
            sub = _chunk_fixed_token(seg, chunk_size, overlap)
            for item in sub:
                chunks.append({
                    "index": len(chunks),
                    "text": item["text"],
                    "start_char": start_c + item["start_char"],
                    "end_char": start_c + item["end_char"],
                    "token_count": item["token_count"],
                    "heading_path": list(hpath),
                })
            continue

        if cur and (cur_tokens + t_cnt > chunk_size):
            flush()
            tail: list[tuple[str, int, int, int, list[str]]] = []
            tail_tokens = 0
            if overlap > 0:
                for item in reversed(cur):
                    if tail_tokens + item[3] > overlap:
                        break
                    if tail_tokens + item[3] + t_cnt > chunk_size:
                        break
                    tail.insert(0, item)
                    tail_tokens += item[3]
                    if tail_tokens >= overlap:
                        break
            cur = tail
            cur_tokens = tail_tokens

        cur.append((seg, start_c, end_c, t_cnt, hpath))
        cur_tokens += t_cnt

    flush()
    return chunks


def _chunk_sentences(text: str, chunk_size: int, overlap: int) -> list[dict[str, Any]]:
    """Split text along sentence/paragraph boundaries and pack with overlap."""
    units: list[tuple[str, int, int, list[str]]] = []
    last = 0
    for match in _SENTENCE_SPLIT_RE.finditer(text):
        seg = text[last : match.end()]
        if seg.strip():
            units.append((seg, last, match.end(), []))
        last = match.end()
    if last < len(text):
        seg = text[last:]
        if seg.strip():
            units.append((seg, last, len(text), []))
    return _pack_units_with_overlap(units, chunk_size, overlap)


def _chunk_markdown_headers(
    text: str,
    chunk_size: int,
    overlap: int,
    prepend_heading: bool = True,
) -> list[dict[str, Any]]:
    """Split Markdown document into heading-scoped sections, preserving breadcrumb paths."""
    lines = text.splitlines(keepends=True)
    sections: list[tuple[list[str], str, int, int]] = []
    stack: list[tuple[int, str]] = []
    buf: list[str] = []
    buf_start = 0
    offset = 0

    def emit_section(end_off: int) -> None:
        raw = "".join(buf)
        if raw.strip():
            sections.append(([h for _, h in stack], raw, buf_start, end_off))

    for line in lines:
        stripped = line.rstrip("\r\n")
        m = _HEADING_RE.match(stripped)
        if m:
            emit_section(offset)
            buf = [line]
            buf_start = offset
            level = len(m.group(1))
            title = m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
        else:
            if not buf:
                buf_start = offset
            buf.append(line)
        offset += len(line)
    emit_section(offset)

    out: list[dict[str, Any]] = []
    for hpath, body, sec_start, _ in sections:
        sec_chunks = _chunk_sentences(body, chunk_size, overlap)
        if not sec_chunks:
            continue
        breadcrumb = " > ".join(hpath)
        for item in sec_chunks:
            final_text = item["text"]
            if prepend_heading and breadcrumb and not final_text.lstrip().startswith("#"):
                final_text = f"[{breadcrumb}]\n{final_text}"
            out.append({
                "index": len(out),
                "text": final_text,
                "start_char": sec_start + item["start_char"],
                "end_char": sec_start + item["end_char"],
                "token_count": _estimate_tokens(final_text),
                "heading_path": list(hpath),
            })
    return out


def _recursive_split_pieces(text: str, separators: tuple[str, ...], chunk_size: int) -> list[str]:
    """Recursively split text using progressively finer separators."""
    if _estimate_tokens(text) <= chunk_size or not separators:
        return [text] if text.strip() else []
    sep = separators[0]
    rest = separators[1:]
    if sep not in text:
        return _recursive_split_pieces(text, rest, chunk_size)
    parts = text.split(sep)
    pieces: list[str] = []
    for idx, part in enumerate(parts):
        piece = part + (sep if idx < len(parts) - 1 else "")
        if not piece:
            continue
        if _estimate_tokens(piece) <= chunk_size:
            pieces.append(piece)
        else:
            pieces.extend(_recursive_split_pieces(piece, rest, chunk_size))
    return pieces


def _chunk_recursive(
    text: str,
    chunk_size: int,
    overlap: int,
    separators: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Chunk text using recursive separator splitting and overlap packing."""
    seps = tuple(s for s in (separators or list(_DEFAULT_SEPARATORS)) if s)
    pieces = _recursive_split_pieces(text, seps, chunk_size)
    units: list[tuple[str, int, int, list[str]]] = []
    cursor = 0
    for piece in pieces:
        pos = text.find(piece, cursor)
        if pos == -1:
            pos = cursor
        end = pos + len(piece)
        units.append((piece, pos, end, []))
        cursor = end
    return _pack_units_with_overlap(units, chunk_size, overlap)


def _compute_metrics(text: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute distribution, heading preservation, boundary quality, and redundancy metrics."""
    if not chunks:
        return {
            "chunk_count": 0,
            "size_distribution": {"min": 0, "median": 0.0, "p90": 0.0, "max": 0, "mean": 0.0, "std": 0.0},
            "heading_preservation_ratio": 1.0,
            "boundary_quality_score": 1.0,
            "overlap_redundancy_ratio": 0.0,
            "total_chunk_tokens": 0,
            "source_tokens": _estimate_tokens(text),
        }
    sizes = [float(c["token_count"]) for c in chunks]
    mean = sum(sizes) / len(sizes)
    var = sum((s - mean) ** 2 for s in sizes) / len(sizes)
    src_tokens = max(1, _estimate_tokens(text))
    total_chunk_tokens = sum(c["token_count"] for c in chunks)
    redundancy = max(0.0, (total_chunk_tokens - src_tokens) / max(1, total_chunk_tokens))

    headings_in_doc = [m.group(2).strip() for line in text.splitlines() if (m := _HEADING_RE.match(line))]
    if headings_in_doc:
        kept = 0
        for h in headings_in_doc:
            if any(h in c["text"] or h in c.get("heading_path", []) for c in chunks):
                kept += 1
        heading_ratio = kept / len(headings_in_doc)
    else:
        heading_ratio = 1.0

    b_scores: list[float] = []
    for i in range(len(chunks) - 1):
        b_type = _classify_boundary(chunks[i]["text"], chunks[i + 1]["text"])
        b_scores.append(_BOUNDARY_SCORES[b_type])
    b_quality = (sum(b_scores) / len(b_scores)) if b_scores else 1.0

    return {
        "chunk_count": len(chunks),
        "size_distribution": {
            "min": int(min(sizes)),
            "median": round(_percentile(sizes, 0.5), 2),
            "p90": round(_percentile(sizes, 0.9), 2),
            "max": int(max(sizes)),
            "mean": round(mean, 2),
            "std": round(math.sqrt(var), 2),
        },
        "heading_preservation_ratio": round(heading_ratio, 4),
        "boundary_quality_score": round(b_quality, 4),
        "overlap_redundancy_ratio": round(redundancy, 4),
        "total_chunk_tokens": total_chunk_tokens,
        "source_tokens": src_tokens,
    }


def chunk_document(
    text: str,
    strategy: str = "recursive",
    chunk_size: int = 120,
    overlap: int = 20,
    separators: list[str] | None = None,
    prepend_heading: bool = True,
) -> dict[str, Any]:
    """Chunk a document using the selected strategy and attach summary metrics."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {list(_VALID_STRATEGIES)}")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and strictly less than chunk_size")

    if strategy == "fixed_token":
        chunks = _chunk_fixed_token(text, chunk_size, overlap)
    elif strategy == "sentence":
        chunks = _chunk_sentences(text, chunk_size, overlap)
    elif strategy == "markdown_header":
        chunks = _chunk_markdown_headers(text, chunk_size, overlap, prepend_heading=prepend_heading)
    else:
        chunks = _chunk_recursive(text, chunk_size, overlap, separators=separators)

    for idx in range(len(chunks)):
        if idx > 0:
            ov = _common_overlap(chunks[idx - 1]["text"], chunks[idx]["text"])
            chunks[idx]["overlap_prefix_chars"] = len(ov)
        else:
            chunks[idx]["overlap_prefix_chars"] = 0

    return {
        "strategy": strategy,
        "chunk_size": chunk_size,
        "overlap": overlap,
        "metrics": _compute_metrics(text, chunks),
        "chunks": chunks,
    }


def compare_strategies(
    text: str,
    chunk_size: int = 120,
    overlap: int = 20,
    strategies: list[str] | None = None,
    separators: list[str] | None = None,
) -> dict[str, Any]:
    """Compare chunking strategies and recommend the highest-scoring option."""
    chosen = list(strategies) if strategies else list(_VALID_STRATEGIES)
    if not chosen:
        raise ValueError("strategies must not be empty")
    reports: list[dict[str, Any]] = []
    for strat in chosen:
        out = chunk_document(text, strategy=strat, chunk_size=chunk_size, overlap=overlap, separators=separators)
        m = out["metrics"]
        composite = (
            0.40 * m["boundary_quality_score"]
            + 0.35 * m["heading_preservation_ratio"]
            + 0.25 * (1.0 - min(1.0, m["overlap_redundancy_ratio"] * 2.0))
        )
        reports.append({
            "strategy": strat,
            "composite_score": round(composite, 4),
            "metrics": m,
        })
    reports.sort(key=lambda r: (-r["composite_score"], r["strategy"]))
    return {
        "chunk_size": chunk_size,
        "overlap": overlap,
        "recommended_strategy": reports[0]["strategy"],
        "comparison": reports,
    }


def optimize_overlap(
    text: str,
    strategy: str = "recursive",
    chunk_sizes: list[int] | None = None,
    overlap_ratios: list[float] | None = None,
    max_redundancy: float = 0.35,
) -> dict[str, Any]:
    """Sweep candidate chunk_size and overlap_ratio combinations to rank top configs."""
    sizes = [int(s) for s in (chunk_sizes or [40, 80, 120, 180]) if int(s) >= 8]
    ratios = [float(r) for r in (overlap_ratios or [0.0, 0.1, 0.15, 0.25]) if 0.0 <= float(r) < 0.8]
    if not sizes or not ratios:
        raise ValueError("Provide valid chunk_sizes (>=8) and overlap_ratios in [0, 0.8)")

    candidates: list[dict[str, Any]] = []
    for size in sizes:
        for ratio in ratios:
            ov = min(size - 1, max(0, round(size * ratio)))
            out = chunk_document(text, strategy=strategy, chunk_size=size, overlap=ov)
            m = out["metrics"]
            size_util = min(1.0, m["size_distribution"]["mean"] / max(1.0, size))
            over_budget = m["overlap_redundancy_ratio"] > max_redundancy
            penalty = 0.25 if over_budget else 0.0
            score = (
                0.35 * m["boundary_quality_score"]
                + 0.25 * m["heading_preservation_ratio"]
                + 0.25 * size_util
                + 0.15 * (1.0 - min(1.0, m["overlap_redundancy_ratio"]))
                - penalty
            )
            candidates.append({
                "chunk_size": size,
                "overlap": ov,
                "overlap_ratio": round(ratio, 3),
                "score": round(score, 4),
                "within_redundancy_budget": not over_budget,
                "metrics": m,
            })

    candidates.sort(key=lambda c: (-c["score"], c["metrics"]["overlap_redundancy_ratio"]))
    return {
        "strategy": strategy,
        "evaluated": len(candidates),
        "max_redundancy": max_redundancy,
        "best": candidates[0],
        "top_candidates": candidates[:8],
    }


def inspect_boundaries(
    text: str,
    strategy: str = "recursive",
    chunk_size: int = 120,
    overlap: int = 20,
    limit: int = 20,
) -> dict[str, Any]:
    """Inspect individual transitions between adjacent chunks."""
    out = chunk_document(text, strategy=strategy, chunk_size=chunk_size, overlap=overlap)
    chunks = out["chunks"]
    transitions: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for i in range(len(chunks) - 1):
        prev_t = chunks[i]["text"]
        next_t = chunks[i + 1]["text"]
        b_type = _classify_boundary(prev_t, next_t)
        counts[b_type] += 1
        ov = _common_overlap(prev_t, next_t)
        if len(transitions) < max(1, int(limit)):
            transitions.append({
                "pair": [i, i + 1],
                "boundary_type": b_type,
                "quality_score": _BOUNDARY_SCORES[b_type],
                "prev_tail": prev_t[-60:],
                "next_head": next_t[:60],
                "overlap_chars": len(ov),
                "overlap_preview": ov[:60],
            })
    return {
        "strategy": strategy,
        "chunk_count": len(chunks),
        "boundary_type_counts": dict(sorted(counts.items())),
        "boundary_quality_score": out["metrics"]["boundary_quality_score"],
        "transitions": transitions,
    }


def audit_chunk_set(
    chunks: list[Any],
    target_size: int = 120,
    min_size: int = 10,
    max_size: int = 250,
) -> dict[str, Any]:
    """Audit pre-chunked passages for outliers, tiny fragments, and duplicates."""
    if not isinstance(chunks, list):
        raise ValueError("chunks must be a list")
    texts: list[str] = []
    for idx, item in enumerate(chunks):
        if isinstance(item, str):
            texts.append(item)
        elif isinstance(item, dict) and "text" in item:
            texts.append(str(item["text"]))
        else:
            raise ValueError(f"Chunk at index {idx} must be a string or object with 'text'")

    seen_hashes: dict[str, int] = {}
    duplicates: list[dict[str, Any]] = []
    tiny: list[int] = []
    oversized: list[int] = []
    empty: list[int] = []
    sizes: list[float] = []
    overlap_pairs = 0

    for idx, body in enumerate(texts):
        if not body.strip():
            empty.append(idx)
        tok = _estimate_tokens(body)
        sizes.append(float(tok))
        if 0 < tok < min_size:
            tiny.append(idx)
        if tok > max_size:
            oversized.append(idx)
        norm_hash = hashlib.sha1(" ".join(body.lower().split()).encode("utf-8")).hexdigest()[:12]
        if norm_hash in seen_hashes:
            duplicates.append({"index": idx, "duplicate_of": seen_hashes[norm_hash]})
        else:
            seen_hashes[norm_hash] = idx
        if idx > 0 and _common_overlap(texts[idx - 1], body):
            overlap_pairs += 1

    mean = (sum(sizes) / len(sizes)) if sizes else 0.0
    issues = len(empty) + len(tiny) + len(oversized) + len(duplicates)
    return {
        "total_chunks": len(texts),
        "target_size": target_size,
        "mean_tokens": round(mean, 2),
        "p90_tokens": round(_percentile(sizes, 0.9), 2),
        "empty_indices": empty,
        "tiny_indices": tiny,
        "oversized_indices": oversized,
        "duplicates": duplicates,
        "adjacent_overlap_pairs": overlap_pairs,
        "health": "good" if issues == 0 else ("warn" if issues <= 2 else "poor"),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "chunk_document":
            result = chunk_document(
                args["text"],
                strategy=str(args.get("strategy", "recursive")),
                chunk_size=int(args.get("chunk_size", 120)),
                overlap=int(args.get("overlap", 20)),
                separators=args.get("separators"),
                prepend_heading=bool(args.get("prepend_heading", True)),
            )
        elif tool_name == "compare_strategies":
            result = compare_strategies(
                args["text"],
                chunk_size=int(args.get("chunk_size", 120)),
                overlap=int(args.get("overlap", 20)),
                strategies=args.get("strategies"),
                separators=args.get("separators"),
            )
        elif tool_name == "optimize_overlap":
            result = optimize_overlap(
                args["text"],
                strategy=str(args.get("strategy", "recursive")),
                chunk_sizes=args.get("chunk_sizes"),
                overlap_ratios=args.get("overlap_ratios"),
                max_redundancy=float(args.get("max_redundancy", 0.35)),
            )
        elif tool_name == "inspect_boundaries":
            result = inspect_boundaries(
                args["text"],
                strategy=str(args.get("strategy", "recursive")),
                chunk_size=int(args.get("chunk_size", 120)),
                overlap=int(args.get("overlap", 20)),
                limit=int(args.get("limit", 20)),
            )
        elif tool_name == "audit_chunk_set":
            result = audit_chunk_set(
                args["chunks"],
                target_size=int(args.get("target_size", 120)),
                min_size=int(args.get("min_size", 10)),
                max_size=int(args.get("max_size", 250)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RAG document chunking and overlap optimizer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
