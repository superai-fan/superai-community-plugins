"""Lost-in-the-middle RAG context reorderer with U-shaped attention layouts and provenance tracking."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rag-context-order"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "reorder_u_shaped",
        "description": "Reorder ranked RAG chunks into a U-shaped layout placing strongest chunks at start and end.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "bias_end": {"type": "boolean", "default": False},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "reorder_grouped_by_doc",
        "description": "Group chunks by doc_id while keeping the highest-scoring document groups at context edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "score_position_exposure",
        "description": "Estimate weighted attention exposure score for a given chunk sequence under U-shaped decay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "middle_penalty": {"type": "number", "default": 0.45},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "compare_context_layouts",
        "description": "Compare linear, reverse, and U-shaped orderings on estimated attention exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "middle_penalty": {"type": "number", "default": 0.45},
            },
            "required": ["chunks"],
        },
    },
]


def _normalize_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(chunks):
        if not isinstance(raw, dict):
            raise ValueError(f"chunk at index {idx} must be an object")
        score = float(raw.get("score", max(0.0, 1.0 - idx * 0.1)))
        out.append({
            "id": str(raw.get("id", f"c{idx + 1}")),
            "doc_id": str(raw.get("doc_id", raw.get("id", f"d{idx + 1}"))),
            "score": score,
            "original_rank": idx + 1,
            "text": str(raw.get("text", "")),
        })
    return out


def _attention_weight(pos: int, total: int, middle_penalty: float = 0.45) -> float:
    if total <= 1:
        return 1.0
    norm = pos / (total - 1)  # 0.0 at start, 0.5 at middle, 1.0 at end
    edge_dist = abs(norm - 0.5) * 2.0  # 1.0 at edges, 0.0 at exact middle
    pen = max(0.0, min(0.9, float(middle_penalty)))
    return (1.0 - pen) + pen * math.pow(edge_dist, 1.5)


def score_position_exposure(
    chunks: list[dict[str, Any]],
    middle_penalty: float = 0.45,
) -> dict[str, Any]:
    """Compute weighted attention exposure score across a chunk ordering."""
    norm = _normalize_chunks(chunks)
    total = len(norm)
    numer = 0.0
    denom = 0.0
    positions: list[dict[str, Any]] = []
    for pos, ch in enumerate(norm):
        w = _attention_weight(pos, total, middle_penalty=middle_penalty)
        rel = max(0.0, ch["score"])
        numer += rel * w
        denom += rel
        positions.append({
            "position": pos + 1,
            "id": ch["id"],
            "score": round(ch["score"], 4),
            "attention_weight": round(w, 4),
            "weighted_contribution": round(rel * w, 4),
        })
    exposure = (numer / denom) if denom > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": total,
        "middle_penalty": float(middle_penalty),
        "exposure_score": round(exposure, 4),
        "positions": positions,
    }


def _u_shape_indices(n: int, bias_end: bool = False) -> list[int]:
    # Sort input ranks 0..n-1 into start/end alternating positions.
    left: list[int] = []
    right: list[int] = []
    for i in range(n):
        if bias_end:
            if i % 2 == 0:
                right.append(i)
            else:
                left.append(i)
        else:
            if i % 2 == 0:
                left.append(i)
            else:
                right.append(i)
    return left + list(reversed(right))


def reorder_u_shaped(
    chunks: list[dict[str, Any]],
    bias_end: bool = False,
) -> dict[str, Any]:
    """Reorder chunks placing highest relevance scores alternately at start and end."""
    norm = _normalize_chunks(chunks)
    ranked = sorted(norm, key=lambda c: (-c["score"], c["original_rank"], c["id"]))
    perm = _u_shape_indices(len(ranked), bias_end=bool(bias_end))
    reordered = []
    for new_pos, src_idx in enumerate(perm, start=1):
        ch = ranked[src_idx]
        reordered.append({
            "id": ch["id"],
            "doc_id": ch["doc_id"],
            "score": ch["score"],
            "original_rank": ch["original_rank"],
            "new_position": new_pos,
            "text": ch["text"],
        })

    before = score_position_exposure(ranked)["exposure_score"]
    after = score_position_exposure(reordered)["exposure_score"]
    return {
        "plugin_id": PLUGIN_ID,
        "layout": "u_shaped_end_bias" if bias_end else "u_shaped_start_bias",
        "chunk_count": len(reordered),
        "exposure_before": before,
        "exposure_after": after,
        "exposure_gain": round(after - before, 4),
        "ordered_ids": [c["id"] for c in reordered],
        "reordered_chunks": reordered,
    }


def reorder_grouped_by_doc(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep chunks from the same doc_id together while placing best docs at the edges."""
    norm = _normalize_chunks(chunks)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ch in norm:
        groups[ch["doc_id"]].append(ch)
    for did in groups:
        groups[did].sort(key=lambda c: (-c["score"], c["original_rank"]))

    ranked_docs = sorted(groups.keys(), key=lambda d: (-max(c["score"] for c in groups[d]), d))
    perm = _u_shape_indices(len(ranked_docs), bias_end=False)
    flattened: list[dict[str, Any]] = []
    doc_order: list[str] = []
    for idx in perm:
        did = ranked_docs[idx]
        doc_order.append(did)
        flattened.extend(groups[did])

    for pos, ch in enumerate(flattened, start=1):
        ch["new_position"] = pos
    return {
        "plugin_id": PLUGIN_ID,
        "doc_count": len(ranked_docs),
        "doc_order": doc_order,
        "ordered_ids": [c["id"] for c in flattened],
        "exposure_score": score_position_exposure(flattened)["exposure_score"],
        "reordered_chunks": flattened,
    }


def compare_context_layouts(
    chunks: list[dict[str, Any]],
    middle_penalty: float = 0.45,
) -> dict[str, Any]:
    """Compare linear descending, linear ascending, and U-shaped orderings."""
    norm = _normalize_chunks(chunks)
    desc = sorted(norm, key=lambda c: (-c["score"], c["original_rank"]))
    asc = list(reversed(desc))
    u_start = reorder_u_shaped(desc, bias_end=False)["reordered_chunks"]
    u_end = reorder_u_shaped(desc, bias_end=True)["reordered_chunks"]

    candidates = [
        ("linear_desc", desc),
        ("linear_asc", asc),
        ("u_shaped_start", u_start),
        ("u_shaped_end", u_end),
    ]
    rows = []
    for name, seq in candidates:
        sc = score_position_exposure(seq, middle_penalty=middle_penalty)["exposure_score"]
        rows.append({"layout": name, "exposure_score": sc, "ordered_ids": [c["id"] for c in seq]})
    rows.sort(key=lambda r: (-r["exposure_score"], r["layout"]))
    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(norm),
        "recommended_layout": rows[0]["layout"],
        "comparison": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "reorder_u_shaped":
        return reorder_u_shaped(chunks=args["chunks"], bias_end=bool(args.get("bias_end", False)))
    if name == "reorder_grouped_by_doc":
        return reorder_grouped_by_doc(chunks=args["chunks"])
    if name == "score_position_exposure":
        return score_position_exposure(
            chunks=args["chunks"],
            middle_penalty=float(args.get("middle_penalty", 0.45)),
        )
    if name == "compare_context_layouts":
        return compare_context_layouts(
            chunks=args["chunks"],
            middle_penalty=float(args.get("middle_penalty", 0.45)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Lost-in-the-Middle Context Reorderer CLI")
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
