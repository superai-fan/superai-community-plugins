"""Pure-stdlib conversation and memory ledger compactor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-memory-compactor"

_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compact_ledger",
        "description": "Compact memory entries by resolving supersessions, collapsing near-dupes, protecting pins, and enforcing a token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "token_budget": {"type": "integer"},
                "dedupe_threshold": {"type": "number"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "verify_retention",
        "description": "Verify which required key facts or keywords are preserved in compacted entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "compacted": {"type": "array", "items": {"type": "object"}},
                "key_facts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["compacted", "key_facts"],
        },
    },
    {
        "name": "find_redundancy",
        "description": "Identify superseded chains and near-duplicate entry pairs prior to compaction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "dedupe_threshold": {"type": "number"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "preview_budget",
        "description": "Compare retained counts and token usage across multiple candidate token budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "budgets": {"type": "array", "items": {"type": "integer"}},
                "dedupe_threshold": {"type": "number"},
            },
            "required": ["entries", "budgets"],
        },
    },
    {
        "name": "render_compacted",
        "description": "Format compacted entries into a compact bulleted digest string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "token_budget": {"type": "integer"},
                "include_ids": {"type": "boolean"},
            },
            "required": ["entries"],
        },
    },
]


def _tokenize(text: str) -> set[str]:
    toks: set[str] = set()
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                toks.add(seg)
            else:
                for i in range(len(seg) - 1):
                    toks.add(seg[i : i + 2])
        else:
            if len(seg) >= 2:
                toks.add(seg.lower())
    return toks


def _est_tokens(text: str) -> int:
    total = 0
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            total += len(seg)
        else:
            total += max(1, math.ceil(len(seg) / 4))
    return max(1, total)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a.intersection(b))
    return (inter / len(a.union(b))) if inter else 0.0


def _normalize_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            raise ValueError(f"Entry {idx} must be an object")
        eid = str(raw.get("id", f"m-{idx + 1}")).strip()
        if not eid or eid in seen:
            raise ValueError(f"Invalid or duplicate entry id: {eid!r}")
        seen.add(eid)
        text = str(raw.get("text", raw.get("content", "")) or "").strip()
        if not text:
            raise ValueError(f"Entry {eid} requires non-empty text")
        out.append({
            "id": eid,
            "text": text,
            "slot": str(raw.get("slot", "") or "").strip().lower() or None,
            "supersedes": str(raw.get("supersedes", "") or "").strip() or None,
            "pinned": bool(raw.get("pinned", False)),
            "importance": max(0.0, min(1.0, float(raw.get("importance", 0.5)))),
            "timestamp": str(raw.get("timestamp", "") or ""),
            "order": idx,
            "tokens": int(raw.get("tokens", _est_tokens(text))),
            "_toks": _tokenize(text),
        })
    return out


def _detect_redundancy_internal(norm: list[dict[str, Any]], threshold: float) -> tuple[set[str], list[dict[str, Any]]]:
    superseded_ids: set[str] = set()
    for e in norm:
        if e["supersedes"]:
            superseded_ids.add(e["supersedes"])
    by_slot: dict[str, list[dict[str, Any]]] = {}
    for e in norm:
        if e["slot"]:
            by_slot.setdefault(e["slot"], []).append(e)
    for slot, grp in by_slot.items():
        if len(grp) > 1:
            grp_sorted = sorted(grp, key=lambda x: (x["pinned"], x["timestamp"], x["order"]), reverse=True)
            for old in grp_sorted[1:]:
                if not old["pinned"]:
                    superseded_ids.add(old["id"])

    active = [e for e in norm if e["id"] not in superseded_ids]
    dup_pairs = []
    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            sim = _jaccard(active[i]["_toks"], active[j]["_toks"])
            if sim >= threshold:
                dup_pairs.append({"pair": [active[i]["id"], active[j]["id"]], "similarity": round(sim, 4)})
    return superseded_ids, dup_pairs


def find_redundancy(entries: list[dict[str, Any]], dedupe_threshold: float = 0.72) -> dict[str, Any]:
    """Identify superseded entries and near-duplicate active pairs."""
    if not (0.1 <= dedupe_threshold <= 1.0):
        raise ValueError("dedupe_threshold must be within [0.1, 1.0]")
    norm = _normalize_entries(entries)
    superseded_ids, dup_pairs = _detect_redundancy_internal(norm, dedupe_threshold)
    return {
        "input_count": len(norm),
        "superseded_ids": sorted(superseded_ids),
        "duplicate_pairs": dup_pairs,
    }


def compact_ledger(
    entries: list[dict[str, Any]],
    token_budget: int | None = None,
    dedupe_threshold: float = 0.72,
) -> dict[str, Any]:
    """Merge superseded updates, collapse near-dupes, honor pins, and enforce token_budget."""
    if not (0.1 <= dedupe_threshold <= 1.0):
        raise ValueError("dedupe_threshold must be within [0.1, 1.0]")
    if token_budget is not None and token_budget < 1:
        raise ValueError("token_budget must be positive")
    norm = _normalize_entries(entries)
    superseded_ids, _ = _detect_redundancy_internal(norm, dedupe_threshold)

    survivors = [e for e in norm if e["pinned"] or e["id"] not in superseded_ids]
    survivors.sort(key=lambda x: (not x["pinned"], -x["importance"], -x["order"], x["id"]))

    merged: list[dict[str, Any]] = []
    collapsed_ids: list[str] = []
    for item in survivors:
        matched_target = None
        if not item["pinned"]:
            for existing in merged:
                if _jaccard(item["_toks"], existing["_toks"]) >= dedupe_threshold:
                    matched_target = existing
                    break
        if matched_target is not None:
            matched_target["merged_from"].append(item["id"])
            collapsed_ids.append(item["id"])
            if len(item["text"]) > len(matched_target["text"]) and not matched_target["pinned"]:
                matched_target["text"] = item["text"]
                matched_target["tokens"] = item["tokens"]
                matched_target["_toks"] = item["_toks"]
        else:
            merged.append({
                "id": item["id"],
                "text": item["text"],
                "slot": item["slot"],
                "pinned": item["pinned"],
                "importance": item["importance"],
                "timestamp": item["timestamp"],
                "tokens": item["tokens"],
                "merged_from": [item["id"]],
                "_toks": item["_toks"],
            })

    # Apply token budget while always keeping pinned anchors.
    final_items: list[dict[str, Any]] = []
    dropped_budget: list[str] = []
    used_tokens = 0
    for item in merged:
        if item["pinned"]:
            final_items.append(item)
            used_tokens += item["tokens"]
    for item in merged:
        if item["pinned"]:
            continue
        if token_budget is not None and used_tokens + item["tokens"] > token_budget:
            dropped_budget.append(item["id"])
            continue
        final_items.append(item)
        used_tokens += item["tokens"]

    orig_tokens = sum(e["tokens"] for e in norm)
    public = [
        {k: v for k, v in it.items() if not k.startswith("_")}
        for it in final_items
    ]
    return {
        "input_count": len(norm),
        "input_tokens": orig_tokens,
        "compacted_count": len(public),
        "compacted_tokens": used_tokens,
        "token_budget": token_budget,
        "compression_ratio": round(used_tokens / max(1, orig_tokens), 4),
        "superseded_ids": sorted(superseded_ids),
        "collapsed_duplicate_ids": sorted(collapsed_ids),
        "budget_dropped_ids": sorted(dropped_budget),
        "compacted": public,
    }


def verify_retention(compacted: list[dict[str, Any]], key_facts: list[str]) -> dict[str, Any]:
    """Verify what fraction of required key facts remain present in compacted entries."""
    if not isinstance(compacted, list) or not isinstance(key_facts, list) or not key_facts:
        raise ValueError("compacted must be a list and key_facts must be a non-empty list")
    combined = " ".join(str(e.get("text", "")) for e in compacted if isinstance(e, dict)).lower()
    comb_toks = _tokenize(combined)
    retained = []
    missing = []
    for fact in key_facts:
        raw = str(fact).strip()
        if not raw:
            continue
        low = raw.lower()
        ftoks = _tokenize(low)
        sub_hit = low in combined
        tok_hit = bool(ftoks) and (len(ftoks.intersection(comb_toks)) / len(ftoks)) >= 0.8
        if sub_hit or tok_hit:
            retained.append(raw)
        else:
            missing.append(raw)
    total = len(retained) + len(missing)
    return {
        "total_facts": total,
        "retained_count": len(retained),
        "missing_count": len(missing),
        "retention_ratio": round(len(retained) / total, 4) if total else 1.0,
        "lossless": len(missing) == 0,
        "missing_facts": missing,
    }


def preview_budget(
    entries: list[dict[str, Any]],
    budgets: list[int],
    dedupe_threshold: float = 0.72,
) -> dict[str, Any]:
    """Compare compacted metrics across multiple token budgets."""
    if not isinstance(budgets, list) or not budgets:
        raise ValueError("budgets must be a non-empty list")
    rows = []
    for b in sorted({int(x) for x in budgets if int(x) > 0}):
        res = compact_ledger(entries, token_budget=b, dedupe_threshold=dedupe_threshold)
        rows.append({
            "token_budget": b,
            "compacted_count": res["compacted_count"],
            "compacted_tokens": res["compacted_tokens"],
            "budget_dropped": len(res["budget_dropped_ids"]),
            "compression_ratio": res["compression_ratio"],
        })
    return {"options": rows}


def render_compacted(
    entries: list[dict[str, Any]],
    token_budget: int | None = None,
    include_ids: bool = True,
) -> dict[str, Any]:
    """Compact entries and render a bulleted digest block."""
    res = compact_ledger(entries, token_budget=token_budget)
    lines = []
    for item in res["compacted"]:
        marker = "[PIN] " if item["pinned"] else ""
        id_part = f"({item['id']}) " if include_ids else ""
        lines.append(f"- {marker}{id_part}{item['text']}")
    return {
        "compacted_count": res["compacted_count"],
        "compacted_tokens": res["compacted_tokens"],
        "text": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compact_ledger":
            result = compact_ledger(
                args["entries"],
                token_budget=int(args["token_budget"]) if args.get("token_budget") is not None else None,
                dedupe_threshold=float(args.get("dedupe_threshold", 0.72)),
            )
        elif tool_name == "verify_retention":
            result = verify_retention(args["compacted"], args["key_facts"])
        elif tool_name == "find_redundancy":
            result = find_redundancy(args["entries"], dedupe_threshold=float(args.get("dedupe_threshold", 0.72)))
        elif tool_name == "preview_budget":
            result = preview_budget(
                args["entries"],
                args["budgets"],
                dedupe_threshold=float(args.get("dedupe_threshold", 0.72)),
            )
        elif tool_name == "render_compacted":
            result = render_compacted(
                args["entries"],
                token_budget=int(args["token_budget"]) if args.get("token_budget") is not None else None,
                include_ids=bool(args.get("include_ids", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Memory ledger compactor")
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
