"""Hierarchical multi-agent span tree latency, token, and cost profiler with critical-path finder."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-cost-trace"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_spans",
        "description": "Compute inclusive and exclusive latency, token, and USD cost rollups for nested agent spans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "find_critical_path",
        "description": "Trace the highest-latency root-to-leaf path and return top hotspot spans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer", "default": 3},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "breakdown_by_agent",
        "description": "Aggregate exclusive latency, tokens, and USD cost grouped by agent or model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "string", "enum": ["agent", "model", "kind"], "default": "agent"},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "render_flame_summary",
        "description": "Render an indented ASCII call-tree summary showing latency and cost shares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
]


def _normalize_spans(spans: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str | None, list[str]]]:
    if not isinstance(spans, list) or not spans:
        raise ValueError("spans must be a non-empty list")
    smap: dict[str, dict[str, Any]] = {}
    children: dict[str | None, list[str]] = defaultdict(list)

    for item in spans:
        sid = str(item.get("id", "")).strip()
        if not sid:
            raise ValueError("each span requires a non-empty 'id'")
        if sid in smap:
            raise ValueError(f"duplicate span id: '{sid}'")
        parent = str(item["parent"]) if item.get("parent") not in (None, "") else None
        tok_in = max(0, int(item.get("tokens_in", 0)))
        tok_out = max(0, int(item.get("tokens_out", 0)))
        total_tok = max(tok_in + tok_out, int(item.get("tokens", tok_in + tok_out)))
        smap[sid] = {
            "id": sid,
            "parent": parent,
            "agent": str(item.get("agent", "unknown")),
            "model": str(item.get("model", "none")),
            "kind": str(item.get("kind", "agent")),
            "duration_ms": max(0.0, float(item.get("duration_ms", 0.0))),
            "tokens_in": tok_in,
            "tokens_out": tok_out,
            "self_tokens": total_tok,
            "self_cost_usd": max(0.0, float(item.get("cost_usd", 0.0))),
        }

    for sid, sp in smap.items():
        par = sp["parent"]
        if par is not None and par not in smap:
            raise ValueError(f"span '{sid}' references missing parent '{par}'")
        if par == sid:
            raise ValueError(f"span '{sid}' cannot be its own parent")
        children[par].append(sid)

    return smap, children


def profile_spans(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute inclusive and exclusive metrics across a nested span tree."""
    smap, children = _normalize_spans(spans)
    roots = sorted(children.get(None, []))
    if not roots:
        raise ValueError("span tree must contain at least one root span")

    metrics: dict[str, dict[str, Any]] = {}
    visiting: set[str] = set()

    def dfs(sid: str) -> dict[str, float]:
        if sid in visiting:
            raise ValueError(f"cycle detected involving span '{sid}'")
        visiting.add(sid)
        sp = smap[sid]
        child_ids = sorted(children.get(sid, []))
        child_dur_sum = 0.0
        child_tok_sum = 0
        child_cost_sum = 0.0
        for cid in child_ids:
            sub = dfs(cid)
            child_dur_sum += sub["inc_dur"]
            child_tok_sum += int(sub["inc_tok"])
            child_cost_sum += sub["inc_cost"]
        visiting.discard(sid)

        inc_dur = max(sp["duration_ms"], 0.0)
        exc_dur = max(0.0, inc_dur - child_dur_sum)
        inc_tok = sp["self_tokens"] + child_tok_sum
        inc_cost = sp["self_cost_usd"] + child_cost_sum

        metrics[sid] = {
            "id": sid,
            "parent": sp["parent"],
            "agent": sp["agent"],
            "model": sp["model"],
            "kind": sp["kind"],
            "inclusive_duration_ms": round(inc_dur, 3),
            "exclusive_duration_ms": round(exc_dur, 3),
            "inclusive_tokens": inc_tok,
            "exclusive_tokens": sp["self_tokens"],
            "inclusive_cost_usd": round(inc_cost, 6),
            "exclusive_cost_usd": round(sp["self_cost_usd"], 6),
            "child_count": len(child_ids),
        }
        return {"inc_dur": inc_dur, "inc_tok": float(inc_tok), "inc_cost": inc_cost}

    total_cost = 0.0
    total_tokens = 0
    total_root_dur = 0.0
    for rid in roots:
        res = dfs(rid)
        total_cost += res["inc_cost"]
        total_tokens += int(res["inc_tok"])
        total_root_dur += res["inc_dur"]

    ordered = [metrics[sid] for sid in sorted(metrics.keys())]
    return {
        "plugin_id": PLUGIN_ID,
        "span_count": len(ordered),
        "roots": roots,
        "total_duration_ms": round(total_root_dur, 3),
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 6),
        "spans": ordered,
    }


def find_critical_path(spans: list[dict[str, Any]], top_n: int = 3) -> dict[str, Any]:
    """Find the heaviest root-to-leaf duration path and top cost/latency hotspots."""
    smap, children = _normalize_spans(spans)
    prof = profile_spans(spans)
    m_map = {s["id"]: s for s in prof["spans"]}

    def heaviest_path(sid: str) -> tuple[float, list[str]]:
        cids = children.get(sid, [])
        if not cids:
            return smap[sid]["duration_ms"], [sid]
        best_cost = -1.0
        best_tail: list[str] = []
        for cid in cids:
            sub_val, sub_path = heaviest_path(cid)
            if sub_val > best_cost:
                best_cost = sub_val
                best_tail = sub_path
        return smap[sid]["duration_ms"] + best_cost, [sid] + best_tail

    best_root_score = -1.0
    best_path: list[str] = []
    for rid in prof["roots"]:
        val, path = heaviest_path(rid)
        if val > best_root_score:
            best_root_score = val
            best_path = path

    hotspots = sorted(prof["spans"], key=lambda s: (-s["exclusive_cost_usd"], -s["exclusive_duration_ms"], s["id"]))[: max(1, top_n)]
    return {
        "plugin_id": PLUGIN_ID,
        "critical_path": best_path,
        "path_depth": len(best_path),
        "path_duration_sum_ms": round(sum(smap[sid]["duration_ms"] for sid in best_path), 3),
        "top_cost_hotspots": [{"id": h["id"], "agent": h["agent"], "exclusive_cost_usd": h["exclusive_cost_usd"], "exclusive_duration_ms": h["exclusive_duration_ms"]} for h in hotspots],
        "root_total_cost_usd": m_map[prof["roots"][0]]["inclusive_cost_usd"] if prof["roots"] else 0.0,
    }


def breakdown_by_agent(spans: list[dict[str, Any]], group_by: str = "agent") -> dict[str, Any]:
    """Aggregate exclusive latency, token, and USD cost grouped by agent, model, or kind."""
    if group_by not in {"agent", "model", "kind"}:
        raise ValueError("group_by must be 'agent', 'model', or 'kind'")
    prof = profile_spans(spans)
    total_cost = prof["total_cost_usd"] or 1.0
    total_tokens = prof["total_tokens"] or 1
    groups: dict[str, dict[str, Any]] = {}

    for sp in prof["spans"]:
        key = sp[group_by]
        bucket = groups.setdefault(key, {"group": key, "span_count": 0, "tokens": 0, "cost_usd": 0.0, "exclusive_duration_ms": 0.0})
        bucket["span_count"] += 1
        bucket["tokens"] += sp["exclusive_tokens"]
        bucket["cost_usd"] += sp["exclusive_cost_usd"]
        bucket["exclusive_duration_ms"] += sp["exclusive_duration_ms"]

    rows = []
    for bucket in groups.values():
        rows.append(
            {
                "group": bucket["group"],
                "span_count": bucket["span_count"],
                "tokens": bucket["tokens"],
                "token_share": round(bucket["tokens"] / total_tokens, 4),
                "cost_usd": round(bucket["cost_usd"], 6),
                "cost_share": round(bucket["cost_usd"] / total_cost, 4),
                "exclusive_duration_ms": round(bucket["exclusive_duration_ms"], 3),
            }
        )
    rows.sort(key=lambda r: (-r["cost_usd"], -r["tokens"], r["group"]))
    return {"plugin_id": PLUGIN_ID, "group_by": group_by, "groups": rows}


def render_flame_summary(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Render an indented ASCII call-tree summary with cost and latency shares."""
    _, children = _normalize_spans(spans)
    prof = profile_spans(spans)
    m_map = {s["id"]: s for s in prof["spans"]}
    total_cost = prof["total_cost_usd"] or 1.0
    total_dur = prof["total_duration_ms"] or 1.0
    lines: list[str] = []

    def walk(sid: str, depth: int) -> None:
        m = m_map[sid]
        indent = "  " * depth
        cost_pct = round((m["inclusive_cost_usd"] / total_cost) * 100.0, 1)
        dur_pct = round((m["inclusive_duration_ms"] / total_dur) * 100.0, 1)
        lines.append(f"{indent}- {sid} [{m['agent']}] {m['inclusive_duration_ms']}ms ({dur_pct}%) | {m['inclusive_tokens']} tok | ${m['inclusive_cost_usd']:.4f} ({cost_pct}%)")
        for cid in sorted(children.get(sid, [])):
            walk(cid, depth + 1)

    for rid in prof["roots"]:
        walk(rid, 0)

    return {"plugin_id": PLUGIN_ID, "line_count": len(lines), "tree_text": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "profile_spans":
        return profile_spans(spans=args["spans"])
    if name == "find_critical_path":
        return find_critical_path(spans=args["spans"], top_n=int(args.get("top_n", 3)))
    if name == "breakdown_by_agent":
        return breakdown_by_agent(spans=args["spans"], group_by=str(args.get("group_by", "agent")))
    if name == "render_flame_summary":
        return render_flame_summary(spans=args["spans"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Hierarchical Agent Span Cost & Token Profiler CLI")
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
