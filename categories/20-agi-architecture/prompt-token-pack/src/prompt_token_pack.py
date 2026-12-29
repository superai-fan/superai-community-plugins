"""Multi-document RAG prompt token-budget allocator using water-filling and proportional slicing."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-token-pack"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_waterfill_budget",
        "description": "Allocate a token budget across named slots using fair water-filling with spillover reuse.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "demands": {"type": "object"},
                "total_budget": {"type": "integer"},
                "mins": {"type": "object"},
            },
            "required": ["demands", "total_budget"],
        },
    },
    {
        "name": "allocate_proportional_budget",
        "description": "Allocate a token budget proportionally by slot weights capped at each slot's actual demand.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "demands": {"type": "object"},
                "weights": {"type": "object"},
                "total_budget": {"type": "integer"},
            },
            "required": ["demands", "total_budget"],
        },
    },
    {
        "name": "pack_rag_prompt",
        "description": "Pack system prompt, query, history, and retrieved documents into a fixed total token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system_prompt": {"type": "string", "default": ""},
                "query": {"type": "string"},
                "history": {"type": "string", "default": ""},
                "documents": {"type": "array", "items": {"type": "object"}},
                "total_budget": {"type": "integer", "default": 1200},
                "reserved_output_tokens": {"type": "integer", "default": 200},
            },
            "required": ["query", "documents"],
        },
    },
    {
        "name": "audit_budget_utilization",
        "description": "Measure allocation efficiency, total truncation loss, and unused slack tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "demands": {"type": "object"},
                "allocations": {"type": "object"},
                "total_budget": {"type": "integer"},
            },
            "required": ["demands", "allocations", "total_budget"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.35)))


def _trim_text_to_tokens(text: str, max_tokens: int) -> str:
    if max_tokens <= 0 or not text.strip():
        return ""
    if _estimate_tokens(text) <= max_tokens:
        return text
    suffix = " ..."
    suf_tok = _estimate_tokens(suffix)
    target = max(1, max_tokens - suf_tok)
    ratio = target / max(1, _estimate_tokens(text))
    cut = max(1, int(len(text) * ratio))
    piece = text[:cut].rstrip()
    while piece and _estimate_tokens(piece + suffix) > max_tokens:
        cut = max(0, int(cut * 0.85))
        piece = text[:cut].rstrip()
    return (piece + suffix) if piece else ""


def allocate_waterfill_budget(
    demands: dict[str, int],
    total_budget: int,
    mins: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Distribute total_budget fairly via water-filling so small slots finish first."""
    if not isinstance(demands, dict) or not demands:
        raise ValueError("demands must be a non-empty object")
    budget = max(0, int(total_budget))
    clean_d = {str(k): max(0, int(v)) for k, v in demands.items()}
    min_map = {str(k): min(clean_d[str(k)], max(0, int((mins or {}).get(k, 0)))) for k in clean_d}

    alloc = {k: min_map[k] for k in clean_d}
    remaining = max(0, budget - sum(alloc.values()))

    active = [k for k in clean_d if alloc[k] < clean_d[k]]
    while remaining > 0 and active:
        share = max(1, remaining // len(active))
        progressed = False
        next_active: list[str] = []
        for k in active:
            if remaining <= 0:
                next_active.append(k)
                continue
            need = clean_d[k] - alloc[k]
            give = min(need, share, remaining)
            if give > 0:
                alloc[k] += give
                remaining -= give
                progressed = True
            if alloc[k] < clean_d[k]:
                next_active.append(k)
        active = next_active
        if not progressed:
            break

    truncated = {k: clean_d[k] - alloc[k] for k in clean_d if alloc[k] < clean_d[k]}
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": "waterfill",
        "total_budget": budget,
        "allocated_total": sum(alloc.values()),
        "unused_tokens": max(0, budget - sum(alloc.values())),
        "allocations": alloc,
        "truncated_tokens": truncated,
    }


def allocate_proportional_budget(
    demands: dict[str, int],
    total_budget: int,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Allocate tokens proportionally to weights while redistributing capped overflow."""
    if not isinstance(demands, dict) or not demands:
        raise ValueError("demands must be a non-empty object")
    budget = max(0, int(total_budget))
    clean_d = {str(k): max(0, int(v)) for k, v in demands.items()}
    w_map = {k: max(0.01, float((weights or {}).get(k, 1.0))) for k in clean_d}
    alloc = {k: 0 for k in clean_d}
    remaining = budget

    while remaining > 0:
        active = [k for k in clean_d if alloc[k] < clean_d[k]]
        if not active:
            break
        w_sum = sum(w_map[k] for k in active)
        given_round = 0
        for k in active:
            share = int((remaining * w_map[k]) / w_sum)
            give = min(clean_d[k] - alloc[k], max(1 if remaining >= len(active) else 0, share))
            if give > 0 and given_round + give <= remaining:
                alloc[k] += give
                given_round += give
        if given_round == 0:
            for k in active:
                if remaining <= 0:
                    break
                alloc[k] += 1
                remaining -= 1
            break
        remaining -= given_round

    truncated = {k: clean_d[k] - alloc[k] for k in clean_d if alloc[k] < clean_d[k]}
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": "proportional",
        "total_budget": budget,
        "allocated_total": sum(alloc.values()),
        "unused_tokens": max(0, budget - sum(alloc.values())),
        "allocations": alloc,
        "truncated_tokens": truncated,
    }


def pack_rag_prompt(
    query: str,
    documents: list[dict[str, Any]],
    system_prompt: str = "",
    history: str = "",
    total_budget: int = 1200,
    reserved_output_tokens: int = 200,
) -> dict[str, Any]:
    """Slice system, query, history, and ranked documents into a bounded prompt."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(documents, list):
        raise ValueError("documents must be a list")

    usable = max(32, int(total_budget) - max(0, int(reserved_output_tokens)))
    sys_tok = _estimate_tokens(system_prompt)
    q_tok = _estimate_tokens(query)
    hist_tok = _estimate_tokens(history)

    fixed_used = sys_tok + q_tok
    flex_budget = max(0, usable - fixed_used)

    flex_demands: dict[str, int] = {}
    flex_weights: dict[str, float] = {}
    if hist_tok > 0:
        flex_demands["history"] = hist_tok
        flex_weights["history"] = 0.8
    doc_texts: dict[str, str] = {}
    for idx, doc in enumerate(documents):
        did = str(doc.get("id", f"doc_{idx + 1}"))
        txt = str(doc.get("text", ""))
        score = max(0.1, float(doc.get("score", 1.0)))
        doc_texts[did] = txt
        flex_demands[did] = _estimate_tokens(txt)
        flex_weights[did] = score

    alloc_res = allocate_proportional_budget(flex_demands, flex_budget, weights=flex_weights) if flex_demands else {"allocations": {}}
    alloc_map = alloc_res["allocations"]

    packed_docs: list[dict[str, Any]] = []
    receipts: list[dict[str, Any]] = []
    for did, txt in doc_texts.items():
        cap = alloc_map.get(did, 0)
        trimmed = _trim_text_to_tokens(txt, cap)
        orig_tok = flex_demands[did]
        kept_tok = _estimate_tokens(trimmed)
        if trimmed:
            packed_docs.append({"id": did, "text": trimmed, "tokens": kept_tok})
        receipts.append({"slot": did, "original_tokens": orig_tok, "kept_tokens": kept_tok, "truncated": kept_tok < orig_tok})

    packed_hist = _trim_text_to_tokens(history, alloc_map.get("history", 0)) if hist_tok > 0 else ""
    total_used = sys_tok + q_tok + _estimate_tokens(packed_hist) + sum(d["tokens"] for d in packed_docs)
    return {
        "plugin_id": PLUGIN_ID,
        "usable_input_budget": usable,
        "total_input_tokens_used": total_used,
        "budget_respected": total_used <= usable,
        "system_prompt": system_prompt,
        "query": query,
        "history": packed_hist,
        "documents": packed_docs,
        "receipts": receipts,
    }


def audit_budget_utilization(
    demands: dict[str, int],
    allocations: dict[str, int],
    total_budget: int,
) -> dict[str, Any]:
    """Audit budget utilization ratio, slack, and per-slot truncation loss."""
    budget = max(1, int(total_budget))
    tot_demand = sum(max(0, int(v)) for v in demands.values())
    tot_alloc = sum(max(0, int(v)) for v in allocations.values())
    losses: dict[str, float] = {}
    for k, d_val in demands.items():
        dv = max(0, int(d_val))
        av = max(0, int(allocations.get(k, 0)))
        losses[str(k)] = round(max(0, dv - av) / max(1, dv), 4) if dv > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "total_budget": budget,
        "total_demand": tot_demand,
        "total_allocated": tot_alloc,
        "utilization_ratio": round(tot_alloc / budget, 4),
        "over_budget": tot_alloc > budget,
        "demand_satisfied_ratio": round(tot_alloc / max(1, tot_demand), 4) if tot_demand > 0 else 1.0,
        "slot_loss_ratios": losses,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "allocate_waterfill_budget":
        return allocate_waterfill_budget(
            demands=args["demands"],
            total_budget=int(args["total_budget"]),
            mins=args.get("mins"),
        )
    if name == "allocate_proportional_budget":
        return allocate_proportional_budget(
            demands=args["demands"],
            total_budget=int(args["total_budget"]),
            weights=args.get("weights"),
        )
    if name == "pack_rag_prompt":
        return pack_rag_prompt(
            query=args["query"],
            documents=args["documents"],
            system_prompt=str(args.get("system_prompt", "")),
            history=str(args.get("history", "")),
            total_budget=int(args.get("total_budget", 1200)),
            reserved_output_tokens=int(args.get("reserved_output_tokens", 200)),
        )
    if name == "audit_budget_utilization":
        return audit_budget_utilization(
            demands=args["demands"],
            allocations=args["allocations"],
            total_budget=int(args["total_budget"]),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Document RAG Prompt Budget Slicer CLI")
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
