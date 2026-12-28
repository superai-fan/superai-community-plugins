"""Pure-stdlib long-context lost-in-the-middle and context-rot risk analyzer."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-model-context-audit"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_WORD_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")
_ANCHOR_RE = re.compile(r"(?:^|\n)\s*(?:#{1,6}\s+|<[A-Za-z_][A-Za-z0-9_-]*>|</[A-Za-z_][A-Za-z0-9_-]*>|\d+\.\s+|---\s*$)", re.MULTILINE)
_DIRECTIVE_RE = re.compile(r"\b(?:must|never|always|required|important|do not|critical|strictly|output only)\b|必须|禁止|严禁|务必|重要|不要", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_context",
        "description": "Audit long-context prompt text for middle-zone depth, duplicates, anchors, and rot score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "needles": {"type": "array", "items": {"type": "string"}},
                "dup_threshold": {"type": "number"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "locate_needles",
        "description": "Compute relative depth (0-1) and U-curve attention weight for target phrases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "needles": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text", "needles"],
        },
    },
    {
        "name": "detect_duplicates",
        "description": "Detect exact and near-duplicate paragraphs and estimate wasted tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "threshold": {"type": "number"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_reorder",
        "description": "Reorder labeled context segments into an attention-optimal bookend layout.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["segments"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _u_curve_weight(depth: float) -> float:
    """Model serial-position U-curve attention (high at start/end, trough in middle)."""
    d = max(0.0, min(1.0, depth))
    return round(0.35 + 0.65 * (4.0 * ((d - 0.5) ** 2)), 4)


def _split_paragraphs(text: str) -> list[dict[str, Any]]:
    paras: list[dict[str, Any]] = []
    for chunk in re.split(r"\n\s*\n+", text.strip()):
        cleaned = chunk.strip()
        if not cleaned:
            continue
        words = {w.lower() for w in _WORD_RE.findall(cleaned)}
        paras.append({
            "index": len(paras),
            "text": cleaned,
            "tokens": _est_tokens(cleaned),
            "hash": hashlib.sha256(re.sub(r"\s+", " ", cleaned.lower()).encode("utf-8")).hexdigest()[:12],
            "words": words,
        })
    return paras


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def locate_needles(text: str, needles: list[str]) -> dict[str, Any]:
    """Locate target phrases and evaluate their lost-in-the-middle risk."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not isinstance(needles, list):
        raise ValueError("needles must be a list of strings")
    low_text = text.lower()
    total_len = max(1, len(text))
    found: list[dict[str, Any]] = []
    missing: list[str] = []
    middle_count = 0

    for needle in needles:
        n_str = str(needle)
        pos = low_text.find(n_str.lower())
        if pos == -1:
            missing.append(n_str)
            continue
        depth = pos / total_len
        in_middle = 0.25 <= depth <= 0.75
        if in_middle:
            middle_count += 1
        zone = "head" if depth < 0.25 else ("tail" if depth > 0.75 else "middle")
        found.append({
            "needle": n_str,
            "char_offset": pos,
            "relative_depth": round(depth, 4),
            "zone": zone,
            "attention_weight": _u_curve_weight(depth),
            "lost_in_middle_risk": in_middle,
        })

    return {
        "total_needles": len(needles),
        "found_count": len(found),
        "missing": missing,
        "middle_zone_count": middle_count,
        "locations": found,
    }


def detect_duplicates(text: str, threshold: float = 0.85) -> dict[str, Any]:
    """Find exact and near-duplicate paragraphs and estimate wasted tokens."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not (0.5 <= threshold <= 1.0):
        raise ValueError("threshold must be in [0.5, 1.0]")
    paras = _split_paragraphs(text)
    seen_hash: dict[str, int] = {}
    exact_dups: list[dict[str, Any]] = []
    near_dups: list[dict[str, Any]] = []
    wasted_tokens = 0
    flagged_indices: set[int] = set()

    for p in paras:
        if p["hash"] in seen_hash:
            exact_dups.append({"first_index": seen_hash[p["hash"]], "dup_index": p["index"], "tokens": p["tokens"]})
            flagged_indices.add(p["index"])
            wasted_tokens += p["tokens"]
        else:
            seen_hash[p["hash"]] = p["index"]

    for i in range(len(paras)):
        if paras[i]["index"] in flagged_indices:
            continue
        for j in range(i + 1, len(paras)):
            if paras[j]["index"] in flagged_indices:
                continue
            if len(paras[i]["words"]) < 3 or len(paras[j]["words"]) < 3:
                continue
            sim = _jaccard(paras[i]["words"], paras[j]["words"])
            if sim >= threshold:
                near_dups.append({"index_a": i, "index_b": j, "similarity": round(sim, 4), "tokens": paras[j]["tokens"]})
                flagged_indices.add(j)
                wasted_tokens += paras[j]["tokens"]

    total_toks = sum(p["tokens"] for p in paras)
    dup_ratio = (len(flagged_indices) / len(paras)) if paras else 0.0
    return {
        "paragraph_count": len(paras),
        "exact_duplicate_count": len(exact_dups),
        "near_duplicate_count": len(near_dups),
        "duplicate_paragraph_ratio": round(dup_ratio, 4),
        "wasted_tokens": wasted_tokens,
        "wasted_token_ratio": round((wasted_tokens / total_toks) if total_toks else 0.0, 4),
        "exact_duplicates": exact_dups,
        "near_duplicates": near_dups,
    }


def audit_context(
    text: str,
    needles: list[str] | None = None,
    dup_threshold: float = 0.85,
) -> dict[str, Any]:
    """Perform a comprehensive long-context rot and lost-in-the-middle audit."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    total_tokens = _est_tokens(text)
    paras = _split_paragraphs(text)
    dups = detect_duplicates(text, threshold=dup_threshold)
    anchors = _ANCHOR_RE.findall(text)
    anchor_density = round((len(anchors) / max(1.0, total_tokens / 1000.0)), 2) if total_tokens else 0.0

    # Measure directives buried in middle zone vs edges.
    middle_directives = 0
    total_directives = 0
    total_len = max(1, len(text))
    for match in _DIRECTIVE_RE.finditer(text):
        total_directives += 1
        depth = match.start() / total_len
        if 0.25 <= depth <= 0.75:
            middle_directives += 1
    buried_directive_ratio = round((middle_directives / total_directives) if total_directives else 0.0, 4)

    needle_report = locate_needles(text, needles or []) if needles else None
    needle_middle_ratio = 0.0
    if needle_report and needle_report["found_count"]:
        needle_middle_ratio = needle_report["middle_zone_count"] / needle_report["found_count"]

    rot_score = 0.0
    rot_score += min(40.0, dups["wasted_token_ratio"] * 100.0)
    rot_score += min(30.0, buried_directive_ratio * 35.0)
    rot_score += min(20.0, needle_middle_ratio * 25.0)
    if total_tokens >= 300 and anchor_density < 2.0:
        rot_score += 10.0
    rot_score = round(min(100.0, rot_score), 1)
    risk_level = "high" if rot_score >= 50 else ("medium" if rot_score >= 25 else "low")

    recommendations: list[str] = []
    if dups["exact_duplicate_count"] or dups["near_duplicate_count"]:
        recommendations.append("Deduplicate repeated paragraphs to reduce noise and reclaim context budget.")
    if buried_directive_ratio > 0.35:
        recommendations.append("Move critical directive sentences out of the 25%-75% middle band to prompt head or tail.")
    if total_tokens >= 300 and anchor_density < 2.0:
        recommendations.append("Add structural anchors (Markdown headings or XML tags) to partition long context.")
    if needle_report and needle_report["middle_zone_count"] > 0:
        recommendations.append("Surface high-value needle facts near the beginning or end of the prompt.")

    return {
        "char_count": len(text),
        "estimated_tokens": total_tokens,
        "paragraph_count": len(paras),
        "anchor_count": len(anchors),
        "anchor_density_per_1k_tokens": anchor_density,
        "directive_count": total_directives,
        "buried_directive_ratio": buried_directive_ratio,
        "duplicates": dups,
        "needle_report": needle_report,
        "context_rot_score": rot_score,
        "risk_level": risk_level,
        "recommendations": recommendations,
    }


def suggest_reorder(segments: list[dict[str, Any]]) -> dict[str, Any]:
    """Reorder labeled segments into a U-curve optimal bookend layout."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a non-empty list of objects")
    system_head: list[dict[str, Any]] = []
    middle_ref: list[dict[str, Any]] = []
    task_tail: list[dict[str, Any]] = []

    for idx, seg in enumerate(segments):
        if not isinstance(seg, dict):
            raise ValueError(f"segment[{idx}] must be an object")
        role = str(seg.get("role", "reference")).lower()
        priority = float(seg.get("priority", 1.0))
        entry = {
            "id": str(seg.get("id", f"seg-{idx}")),
            "role": role,
            "priority": priority,
            "tokens": int(seg["tokens"]) if seg.get("tokens") is not None else _est_tokens(str(seg.get("text", ""))),
            "original_index": idx,
        }
        if role in ("system", "rules", "constraints"):
            system_head.append(entry)
        elif role in ("query", "task", "reminder", "user"):
            task_tail.append(entry)
        else:
            middle_ref.append(entry)

    system_head.sort(key=lambda x: (-x["priority"], x["original_index"]))
    # Put lower-priority references deepest in the middle; higher-priority near the edges.
    ref_sorted = sorted(middle_ref, key=lambda x: (-x["priority"], x["original_index"]))
    left_edge = ref_sorted[0::2]
    right_edge = list(reversed(ref_sorted[1::2]))
    task_tail.sort(key=lambda x: (x["priority"], x["original_index"]))

    ordered = system_head + left_edge + right_edge + task_tail
    moved = sum(1 for new_i, seg in enumerate(ordered) if new_i != seg["original_index"])
    return {
        "segment_count": len(ordered),
        "reordered_count": moved,
        "ordered_ids": [s["id"] for s in ordered],
        "layout": ordered,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_context":
            result = audit_context(
                text=args["text"],
                needles=args.get("needles"),
                dup_threshold=float(args.get("dup_threshold", 0.85)),
            )
        elif tool_name == "locate_needles":
            result = locate_needles(args["text"], args["needles"])
        elif tool_name == "detect_duplicates":
            result = detect_duplicates(args["text"], threshold=float(args.get("threshold", 0.85)))
        elif tool_name == "suggest_reorder":
            result = suggest_reorder(args["segments"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Long-context lost-in-the-middle risk auditor")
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
