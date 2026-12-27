"""Priority-weighted context window packer with token budgeting, deduplication, and truncation receipts."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-context-window-pack"

ROLE_BASE_WEIGHT = {
    "system": 1.0,
    "pinned": 0.95,
    "tool": 0.75,
    "chunk": 0.70,
    "memory": 0.65,
    "chat": 0.60,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_context",
        "description": "Pack context blocks under a strict token budget with pinned priority, deduplication, and truncation receipts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blocks": {"type": "array", "items": {"type": "object"}, "description": "Blocks with id, role, text, priority, pinned, truncatable, recency."},
                "budget_tokens": {"type": "integer"},
                "reserve_output_tokens": {"type": "integer", "default": 0},
                "deduplicate": {"type": "boolean", "default": True},
                "allow_truncation": {"type": "boolean", "default": True},
                "section_caps": {"type": "object", "description": "Optional {role: max_tokens} caps."},
            },
            "required": ["blocks", "budget_tokens"],
        },
    },
    {
        "name": "estimate_tokens",
        "description": "Estimate bilingual EN/ZH token counts across text blocks with breakdown stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blocks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["blocks"],
        },
    },
    {
        "name": "plan_section_caps",
        "description": "Compute recommended per-role token caps given total window budget and output reserve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_window_tokens": {"type": "integer"},
                "reserve_output_tokens": {"type": "integer", "default": 1024},
                "role_ratios": {"type": "object"},
            },
            "required": ["total_window_tokens"],
        },
    },
    {
        "name": "audit_truncation",
        "description": "Analyze a pack_context receipt to report token savings, omissions by role, and pinned warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack_result": {"type": "object"},
            },
            "required": ["pack_result"],
        },
    },
]


def _token_parts(text: str) -> dict[str, int]:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    est = int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4))
    return {"cjk_chars": cjk, "ascii_words": words, "punct": punct, "tokens": max(1, est) if text.strip() else 0}


def _truncate_text_to_tokens(text: str, max_tokens: int) -> str:
    if max_tokens <= 2:
        return ""
    units = re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w\u4e00-\u9fff]+", text)
    kept: list[str] = []
    suffix = " ..."
    target = max_tokens - _token_parts(suffix)["tokens"]
    for unit in units:
        candidate = "".join(kept + [unit]) if kept else unit
        if _token_parts(candidate)["tokens"] > target:
            break
        if kept and not (re.search(r"[\u4e00-\u9fff]$", kept[-1]) and re.match(r"^[\u4e00-\u9fff]", unit)) and not re.match(r"^[.,!?;:)\]]", unit):
            kept.append(" " + unit)
        else:
            kept.append(unit)
    out = "".join(kept).strip()
    return (out + suffix) if out else ""


def _normalize_block(item: dict[str, Any], idx: int) -> dict[str, Any]:
    text = str(item.get("text", ""))
    role = str(item.get("role", "chunk")).lower()
    priority = max(0.0, min(1.0, float(item.get("priority", ROLE_BASE_WEIGHT.get(role, 0.5)))))
    recency = max(0.0, min(1.0, float(item.get("recency", 0.5))))
    pinned = bool(item.get("pinned", role == "system"))
    truncatable = bool(item.get("truncatable", not pinned))
    toks = int(item["tokens"]) if "tokens" in item else _token_parts(text)["tokens"]
    norm_hash = hashlib.sha256(re.sub(r"\s+", " ", text.strip().lower()).encode("utf-8")).hexdigest()[:12]
    value = priority * (0.7 + 0.3 * ROLE_BASE_WEIGHT.get(role, 0.5)) * (0.8 + 0.2 * recency)
    return {
        "id": str(item.get("id", f"blk_{idx}")),
        "role": role,
        "text": text,
        "tokens": max(0, toks),
        "priority": round(priority, 4),
        "recency": round(recency, 4),
        "pinned": pinned,
        "truncatable": truncatable,
        "value": round(value, 4),
        "density": round(value / max(1, toks), 6),
        "hash": norm_hash,
        "order": idx,
    }


def estimate_tokens(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate token counts and composition across blocks."""
    if not isinstance(blocks, list):
        raise ValueError("blocks must be a list")
    items = []
    total = 0
    for idx, blk in enumerate(blocks):
        text = str(blk.get("text", ""))
        parts = _token_parts(text)
        total += parts["tokens"]
        items.append({"id": str(blk.get("id", f"blk_{idx}")), **parts})
    return {"plugin_id": PLUGIN_ID, "total_tokens": total, "block_count": len(items), "blocks": items}


def pack_context(
    blocks: list[dict[str, Any]],
    budget_tokens: int,
    reserve_output_tokens: int = 0,
    deduplicate: bool = True,
    allow_truncation: bool = True,
    section_caps: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Pack blocks into a strict token budget with full truncation receipts."""
    if not isinstance(blocks, list):
        raise ValueError("blocks must be a list")
    if budget_tokens < 0 or reserve_output_tokens < 0:
        raise ValueError("budget_tokens and reserve_output_tokens must be non-negative")
    available = max(0, budget_tokens - reserve_output_tokens)
    caps = {str(k).lower(): int(v) for k, v in (section_caps or {}).items()}

    normalized = [_normalize_block(b, i) for i, b in enumerate(blocks)]
    dedup_dropped: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    for blk in sorted(normalized, key=lambda b: (not b["pinned"], -b["priority"], b["order"])):
        if deduplicate and blk["text"].strip() and blk["hash"] in seen_hashes:
            dedup_dropped.append({"id": blk["id"], "role": blk["role"], "tokens": blk["tokens"], "pinned": blk["pinned"], "reason": "duplicate_content"})
            continue
        seen_hashes.add(blk["hash"])
        candidates.append(blk)

    used_total = 0
    used_by_role: Counter[str] = Counter()
    packed: list[dict[str, Any]] = []
    truncated: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = list(dedup_dropped)

    def role_room(role: str) -> int:
        global_room = available - used_total
        if role in caps:
            return min(global_room, max(0, caps[role] - used_by_role[role]))
        return global_room

    pinned_items = sorted((b for b in candidates if b["pinned"]), key=lambda b: (b["role"] != "system", -b["priority"], b["order"]))
    flex_items = sorted((b for b in candidates if not b["pinned"]), key=lambda b: (-b["density"], -b["priority"], b["order"]))

    for blk in pinned_items + flex_items:
        room = role_room(blk["role"])
        if blk["tokens"] <= room:
            used_total += blk["tokens"]
            used_by_role[blk["role"]] += blk["tokens"]
            packed.append(
                {
                    "id": blk["id"],
                    "role": blk["role"],
                    "tokens": blk["tokens"],
                    "pinned": blk["pinned"],
                    "truncated": False,
                    "text": blk["text"],
                    "order": blk["order"],
                }
            )
        elif allow_truncation and blk["truncatable"] and room >= 6:
            clipped = _truncate_text_to_tokens(blk["text"], room)
            clipped_toks = _token_parts(clipped)["tokens"]
            if clipped and clipped_toks <= room:
                used_total += clipped_toks
                used_by_role[blk["role"]] += clipped_toks
                packed.append(
                    {
                        "id": blk["id"],
                        "role": blk["role"],
                        "tokens": clipped_toks,
                        "original_tokens": blk["tokens"],
                        "pinned": blk["pinned"],
                        "truncated": True,
                        "text": clipped,
                        "order": blk["order"],
                    }
                )
                truncated.append(
                    {
                        "id": blk["id"],
                        "role": blk["role"],
                        "original_tokens": blk["tokens"],
                        "kept_tokens": clipped_toks,
                        "saved_tokens": blk["tokens"] - clipped_toks,
                    }
                )
            else:
                dropped.append({"id": blk["id"], "role": blk["role"], "tokens": blk["tokens"], "pinned": blk["pinned"], "reason": "insufficient_budget"})
        else:
            reason = "section_cap_reached" if (blk["role"] in caps and available - used_total >= blk["tokens"]) else "insufficient_budget"
            dropped.append({"id": blk["id"], "role": blk["role"], "tokens": blk["tokens"], "pinned": blk["pinned"], "reason": reason})

    packed.sort(key=lambda item: item["order"])
    return {
        "plugin_id": PLUGIN_ID,
        "budget_tokens": budget_tokens,
        "reserve_output_tokens": reserve_output_tokens,
        "available_input_tokens": available,
        "tokens_used": used_total,
        "utilization": round(used_total / available, 4) if available > 0 else 0.0,
        "tokens_by_role": dict(used_by_role),
        "packed_count": len(packed),
        "truncated_count": len(truncated),
        "dropped_count": len(dropped),
        "packed": packed,
        "receipt": {"truncated": truncated, "dropped": dropped},
    }


def plan_section_caps(
    total_window_tokens: int,
    reserve_output_tokens: int = 1024,
    role_ratios: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Allocate per-role token caps from a window size and output reserve."""
    if total_window_tokens < 1 or reserve_output_tokens < 0:
        raise ValueError("total_window_tokens must be positive and reserve_output_tokens non-negative")
    available = max(0, total_window_tokens - reserve_output_tokens)
    ratios = role_ratios or {"system": 0.12, "pinned": 0.13, "chunk": 0.40, "memory": 0.15, "chat": 0.20}
    total_ratio = sum(max(0.0, float(v)) for v in ratios.values()) or 1.0
    caps = {str(k): int(math.floor(available * (max(0.0, float(v)) / total_ratio))) for k, v in ratios.items()}
    return {
        "plugin_id": PLUGIN_ID,
        "total_window_tokens": total_window_tokens,
        "reserve_output_tokens": reserve_output_tokens,
        "available_input_tokens": available,
        "section_caps": caps,
        "allocated_sum": sum(caps.values()),
    }


def audit_truncation(pack_result: dict[str, Any]) -> dict[str, Any]:
    """Audit a pack_context output receipt for dropped/truncated risk."""
    if not isinstance(pack_result, dict) or "receipt" not in pack_result:
        raise ValueError("pack_result must be an object containing receipt")
    receipt = pack_result["receipt"]
    dropped = receipt.get("dropped", [])
    truncated = receipt.get("truncated", [])
    dropped_by_role: Counter[str] = Counter(str(d.get("role", "unknown")) for d in dropped)
    dropped_tokens = sum(int(d.get("tokens", 0)) for d in dropped)
    trunc_saved = sum(int(t.get("saved_tokens", 0)) for t in truncated)
    pinned_omissions = [str(d["id"]) for d in dropped if d.get("pinned")]

    severity = "critical" if pinned_omissions else ("warning" if (dropped or truncated) else "ok")
    return {
        "plugin_id": PLUGIN_ID,
        "severity": severity,
        "pinned_omissions": pinned_omissions,
        "dropped_count": len(dropped),
        "truncated_count": len(truncated),
        "dropped_tokens": dropped_tokens,
        "truncation_saved_tokens": trunc_saved,
        "total_tokens_shed": dropped_tokens + trunc_saved,
        "dropped_by_role": dict(dropped_by_role),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "pack_context":
        return pack_context(
            blocks=args["blocks"],
            budget_tokens=int(args["budget_tokens"]),
            reserve_output_tokens=int(args.get("reserve_output_tokens", 0)),
            deduplicate=bool(args.get("deduplicate", True)),
            allow_truncation=bool(args.get("allow_truncation", True)),
            section_caps=args.get("section_caps"),
        )
    if name == "estimate_tokens":
        return estimate_tokens(blocks=args["blocks"])
    if name == "plan_section_caps":
        return plan_section_caps(
            total_window_tokens=int(args["total_window_tokens"]),
            reserve_output_tokens=int(args.get("reserve_output_tokens", 1024)),
            role_ratios=args.get("role_ratios"),
        )
    if name == "audit_truncation":
        return audit_truncation(pack_result=args["pack_result"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Priority-Weighted Context Window Packer CLI")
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
