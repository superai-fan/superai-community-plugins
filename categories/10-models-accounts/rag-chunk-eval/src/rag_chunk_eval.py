"""Offline RAG chunking-strategy benchmark and optimizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-chunk-eval"
_SENT_RE = re.compile(r"(?<=[.!?。！？])\s+")
_PARA_RE = re.compile(r"\n\s*\n+")
_STRATEGIES = ("fixed", "sentence", "paragraph")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "chunk_document",
        "description": "Split a document into overlapping chunks using fixed, sentence, or paragraph strategies.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "chunk_size"],
            "properties": {
                "text": {"type": "string"},
                "strategy": {"type": "string", "default": "sentence"},
                "chunk_size": {"type": "integer"},
                "overlap": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "evaluate_span_integrity",
        "description": "Evaluate answer-span integrity, boundary-split rate, and context bloat for a chunk config.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "answer_spans", "chunk_size"],
            "properties": {
                "text": {"type": "string"},
                "answer_spans": {"type": "array", "items": {"type": "string"}},
                "strategy": {"type": "string", "default": "sentence"},
                "chunk_size": {"type": "integer"},
                "overlap": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "sweep_chunk_configs",
        "description": "Benchmark a grid of (strategy, chunk_size, overlap) configurations against answer spans.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "answer_spans", "configs"],
            "properties": {
                "text": {"type": "string"},
                "answer_spans": {"type": "array", "items": {"type": "string"}},
                "configs": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "recommend_chunk_size",
        "description": "Recommend the minimal-bloat chunk config meeting a target answer-span integrity rate.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "answer_spans"],
            "properties": {
                "text": {"type": "string"},
                "answer_spans": {"type": "array", "items": {"type": "string"}},
                "min_integrity": {"type": "number", "default": 0.9},
                "chunk_sizes": {"type": "array", "items": {"type": "integer"}},
                "overlaps": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
]


def _chunk_text(text: str, strategy: str, chunk_size: int, overlap: int) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text:
        raise ValueError("'text' must be a non-empty string.")
    strat = strategy.strip().lower()
    if strat not in _STRATEGIES:
        raise ValueError(f"'strategy' must be one of: {', '.join(_STRATEGIES)}.")
    if chunk_size < 10:
        raise ValueError("'chunk_size' must be >= 10 characters.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("'overlap' must satisfy 0 <= overlap < chunk_size.")

    chunks: list[dict[str, Any]] = []
    if strat == "fixed":
        step = chunk_size - overlap
        pos = 0
        idx = 0
        n = len(text)
        while pos < n:
            end = min(n, pos + chunk_size)
            chunks.append({"index": idx, "start": pos, "end": end, "text": text[pos:end], "chars": end - pos})
            if end == n:
                break
            pos += step
            idx += 1
        return chunks

    splitter = _SENT_RE if strat == "sentence" else _PARA_RE
    units: list[tuple[int, int, str]] = []
    cursor = 0
    for match in splitter.finditer(text):
        seg = text[cursor : match.start()].strip()
        if seg:
            s_idx = text.find(seg, cursor)
            units.append((s_idx, s_idx + len(seg), seg))
        cursor = match.end()
    tail = text[cursor:].strip()
    if tail:
        s_idx = text.find(tail, cursor)
        units.append((s_idx, s_idx + len(tail), tail))
    if not units:
        return [{"index": 0, "start": 0, "end": len(text), "text": text, "chars": len(text)}]

    i = 0
    idx = 0
    while i < len(units):
        start = units[i][0]
        j = i
        end = units[j][1]
        while j + 1 < len(units) and (units[j + 1][1] - start) <= chunk_size:
            j += 1
            end = units[j][1]
        chunk_str = text[start:end]
        chunks.append({"index": idx, "start": start, "end": end, "text": chunk_str, "chars": len(chunk_str)})
        idx += 1
        if j >= len(units) - 1:
            break
        if overlap <= 0:
            i = j + 1
        else:
            back = j
            carried = 0
            while back > i and carried < overlap:
                carried += len(units[back][2])
                back -= 1
            next_i = back + 1 if carried >= overlap else j
            i = max(i + 1, next_i)
    return chunks


def _eval_integrity_core(
    text: str,
    answer_spans: list[str],
    strategy: str,
    chunk_size: int,
    overlap: int,
) -> dict[str, Any]:
    if not isinstance(answer_spans, list) or not answer_spans:
        raise ValueError("'answer_spans' must be a non-empty array of strings.")
    chunks = _chunk_text(text, strategy, chunk_size, overlap)
    total_chunk_chars = sum(c["chars"] for c in chunks)
    doc_chars = len(text)
    bloat_ratio = (total_chunk_chars / doc_chars) if doc_chars > 0 else 1.0
    avg_chars = (total_chunk_chars / len(chunks)) if chunks else 0.0

    intact = 0
    split_count = 0
    missing_count = 0
    span_reports: list[dict[str, Any]] = []

    for raw_span in answer_spans:
        span = str(raw_span).strip()
        if not span:
            continue
        found_in_doc = span in text
        if not found_in_doc:
            missing_count += 1
            span_reports.append({"span": span[:60], "status": "not_in_document", "chunk_index": None})
            continue
        holder = next((c["index"] for c in chunks if span in c["text"]), None)
        if holder is not None:
            intact += 1
            span_reports.append({"span": span[:60], "status": "intact", "chunk_index": holder})
        else:
            split_count += 1
            span_reports.append({"span": span[:60], "status": "boundary_split", "chunk_index": None})

    present_total = intact + split_count
    integrity_rate = (intact / present_total) if present_total > 0 else 0.0
    split_rate = (split_count / present_total) if present_total > 0 else 0.0
    return {
        "strategy": strategy.strip().lower(),
        "chunk_size": chunk_size,
        "overlap": overlap,
        "chunk_count": len(chunks),
        "avg_chunk_chars": round(avg_chars, 1),
        "total_chunk_chars": total_chunk_chars,
        "doc_chars": doc_chars,
        "bloat_ratio": round(bloat_ratio, 4),
        "bloat_overhead_pct": round(max(0.0, bloat_ratio - 1.0) * 100.0, 2),
        "intact_spans": intact,
        "split_spans": split_count,
        "missing_from_doc_spans": missing_count,
        "integrity_rate": round(integrity_rate, 4),
        "boundary_split_rate": round(split_rate, 4),
        "spans": span_reports,
    }


def _tool_chunk_document(args: dict[str, Any]) -> dict[str, Any]:
    chunks = _chunk_text(
        str(args.get("text", "")),
        str(args.get("strategy", "sentence")),
        int(args["chunk_size"]),
        int(args.get("overlap", 0)),
    )
    return {
        "chunk_count": len(chunks),
        "doc_chars": len(str(args.get("text", ""))),
        "chunks": chunks,
    }


def _tool_evaluate_span_integrity(args: dict[str, Any]) -> dict[str, Any]:
    return _eval_integrity_core(
        str(args.get("text", "")),
        args.get("answer_spans"),
        str(args.get("strategy", "sentence")),
        int(args["chunk_size"]),
        int(args.get("overlap", 0)),
    )


def _tool_sweep_chunk_configs(args: dict[str, Any]) -> dict[str, Any]:
    configs = args.get("configs")
    if not isinstance(configs, list) or not configs:
        raise ValueError("'configs' must be a non-empty array.")
    text = str(args.get("text", ""))
    spans = args.get("answer_spans")
    rows: list[dict[str, Any]] = []
    for cfg in configs:
        if not isinstance(cfg, dict):
            raise ValueError("Each config entry must be an object.")
        res = _eval_integrity_core(
            text,
            spans,
            str(cfg.get("strategy", "sentence")),
            int(cfg["chunk_size"]),
            int(cfg.get("overlap", 0)),
        )
        res.pop("spans", None)
        rows.append(res)
    ranked = sorted(rows, key=lambda r: (-r["integrity_rate"], r["bloat_ratio"], r["avg_chunk_chars"]))
    return {"config_count": len(ranked), "best": ranked[0], "results": ranked}


def _tool_recommend_chunk_size(args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text", ""))
    spans = args.get("answer_spans")
    min_integrity = float(args.get("min_integrity", 0.9))
    if not 0.0 <= min_integrity <= 1.0:
        raise ValueError("'min_integrity' must be within [0, 1].")
    sizes = [int(s) for s in (args.get("chunk_sizes") or [80, 140, 220, 320])]
    overlaps = [int(o) for o in (args.get("overlaps") or [0, 30, 60])]

    candidates: list[dict[str, Any]] = []
    for strat in _STRATEGIES:
        for size in sizes:
            for ov in overlaps:
                if ov >= size or size < 10 or ov < 0:
                    continue
                res = _eval_integrity_core(text, spans, strat, size, ov)
                res.pop("spans", None)
                candidates.append(res)

    if not candidates:
        raise ValueError("No valid (strategy, chunk_size, overlap) combinations supplied.")
    meeting = [c for c in candidates if c["integrity_rate"] >= min_integrity]
    if meeting:
        best = min(meeting, key=lambda c: (c["bloat_ratio"], c["avg_chunk_chars"], -c["integrity_rate"]))
        met_target = True
    else:
        best = max(candidates, key=lambda c: (c["integrity_rate"], -c["bloat_ratio"]))
        met_target = False
    return {
        "min_integrity_target": min_integrity,
        "target_met": met_target,
        "candidates_tested": len(candidates),
        "recommended": best,
    }


_DISPATCH = {
    "chunk_document": _tool_chunk_document,
    "evaluate_span_integrity": _tool_evaluate_span_integrity,
    "sweep_chunk_configs": _tool_sweep_chunk_configs,
    "recommend_chunk_size": _tool_recommend_chunk_size,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="RAG Chunking Evaluator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
