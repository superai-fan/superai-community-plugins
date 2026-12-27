"""Nested agent tool-call span tree profiler: p50/p95 latency, error rate, retry amplification, and hotspots."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-trace"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_tool_spans",
        "description": "Compute per-tool call counts, error rates, p50/p95 latency, and total time from span logs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "build_call_tree",
        "description": "Reconstruct a parent-child span hierarchy computing exclusive self time and tree depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "analyze_retry_amplification",
        "description": "Measure retry counts, amplification factor, and extra latency caused by retries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "find_hotspot_chains",
        "description": "Extract highest-latency and failing root-to-leaf call chains from span trees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["spans"],
        },
    },
]


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 2)


def _normalize_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(spans, list) or not spans:
        raise ValueError("spans must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(spans):
        if not isinstance(raw, dict):
            raise ValueError(f"span at index {idx} must be an object")
        sid = str(raw.get("id", f"sp-{idx + 1}"))
        if sid in seen:
            raise ValueError(f"duplicate span id: {sid}")
        seen.add(sid)
        parent = raw.get("parent_id")
        out.append({
            "id": sid,
            "parent_id": str(parent) if parent is not None and str(parent) != "" else None,
            "tool": str(raw.get("tool", "unknown")),
            "latency_ms": max(0.0, float(raw.get("latency_ms", 0.0))),
            "status": str(raw.get("status", "ok")).lower(),
            "attempt": max(1, int(raw.get("attempt", 1))),
            "error": str(raw.get("error", "")),
        })
    return out


def profile_tool_spans(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-tool call count, error rate, and p50/p95 latency statistics."""
    norm = _normalize_spans(spans)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sp in norm:
        grouped[sp["tool"]].append(sp)

    rows: list[dict[str, Any]] = []
    total_errors = 0
    total_ms = 0.0
    for tool in sorted(grouped):
        items = grouped[tool]
        lats = sorted(i["latency_ms"] for i in items)
        errs = sum(1 for i in items if i["status"] not in ("ok", "success", "cached"))
        retries = sum(1 for i in items if i["attempt"] > 1)
        t_sum = sum(lats)
        total_errors += errs
        total_ms += t_sum
        rows.append({
            "tool": tool,
            "calls": len(items),
            "errors": errs,
            "error_rate": round(errs / len(items), 4),
            "retries": retries,
            "total_ms": round(t_sum, 2),
            "p50_ms": _percentile(lats, 0.50),
            "p95_ms": _percentile(lats, 0.95),
            "max_ms": round(lats[-1], 2),
        })
    rows.sort(key=lambda r: (-r["total_ms"], r["tool"]))
    return {
        "plugin_id": PLUGIN_ID,
        "span_count": len(norm),
        "tool_count": len(rows),
        "overall_error_rate": round(total_errors / len(norm), 4),
        "total_latency_ms": round(total_ms, 2),
        "slowest_tool": rows[0]["tool"],
        "by_tool": rows,
    }


def build_call_tree(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Construct nested span trees computing child sum and exclusive self time."""
    norm = _normalize_spans(spans)
    by_id = {s["id"]: s for s in norm}
    children_map: dict[str, list[str]] = defaultdict(list)
    roots: list[str] = []

    for sp in norm:
        pid = sp["parent_id"]
        if pid is not None and pid in by_id:
            children_map[pid].append(sp["id"])
        else:
            roots.append(sp["id"])

    max_depth = 0

    def _build(sid: str, depth: int) -> dict[str, Any]:
        nonlocal max_depth
        max_depth = max(max_depth, depth)
        sp = by_id[sid]
        kids = [_build(cid, depth + 1) for cid in children_map.get(sid, [])]
        kid_sum = sum(k["latency_ms"] for k in kids)
        self_ms = max(0.0, sp["latency_ms"] - kid_sum)
        return {
            "id": sp["id"],
            "tool": sp["tool"],
            "status": sp["status"],
            "attempt": sp["attempt"],
            "latency_ms": round(sp["latency_ms"], 2),
            "self_ms": round(self_ms, 2),
            "children": kids,
        }

    trees = [_build(rid, 1) for rid in roots]
    return {
        "plugin_id": PLUGIN_ID,
        "span_count": len(norm),
        "root_count": len(trees),
        "max_depth": max_depth,
        "roots": trees,
    }


def analyze_retry_amplification(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure retry amplification factor and wasted retry latency per tool."""
    norm = _normalize_spans(spans)
    per_tool: dict[str, dict[str, Any]] = defaultdict(lambda: {"logical": 0, "total": 0, "retry_ms": 0.0, "total_ms": 0.0})
    for sp in norm:
        bucket = per_tool[sp["tool"]]
        bucket["total"] += 1
        bucket["total_ms"] += sp["latency_ms"]
        if sp["attempt"] == 1:
            bucket["logical"] += 1
        else:
            bucket["retry_ms"] += sp["latency_ms"]

    total_calls = len(norm)
    logical_calls = sum(b["logical"] for b in per_tool.values()) or total_calls
    retry_ms_total = sum(b["retry_ms"] for b in per_tool.values())
    all_ms = sum(b["total_ms"] for b in per_tool.values())
    breakdown = [
        {
            "tool": tool,
            "logical_calls": b["logical"],
            "total_calls": b["total"],
            "amplification_factor": round(b["total"] / max(1, b["logical"]), 3),
            "retry_latency_ms": round(b["retry_ms"], 2),
        }
        for tool, b in sorted(per_tool.items())
    ]
    breakdown.sort(key=lambda r: (-r["amplification_factor"], -r["retry_latency_ms"], r["tool"]))
    return {
        "plugin_id": PLUGIN_ID,
        "total_calls": total_calls,
        "logical_calls": logical_calls,
        "overall_amplification": round(total_calls / max(1, logical_calls), 3),
        "retry_latency_ms": round(retry_ms_total, 2),
        "retry_time_share_pct": round((retry_ms_total / max(1e-9, all_ms)) * 100.0, 2) if all_ms > 0 else 0.0,
        "by_tool": breakdown,
    }


def find_hotspot_chains(spans: list[dict[str, Any]], top_k: int = 3) -> dict[str, Any]:
    """Extract highest-latency and failing root-to-leaf call paths."""
    tree = build_call_tree(spans)
    chains: list[dict[str, Any]] = []

    def _walk(node: dict[str, Any], path: list[str], err_flag: bool) -> None:
        cur_path = path + [f"{node['tool']}({node['id']})"]
        cur_err = err_flag or (node["status"] not in ("ok", "success", "cached"))
        if not node["children"]:
            chains.append({
                "path": " -> ".join(cur_path),
                "depth": len(cur_path),
                "leaf_latency_ms": node["latency_ms"],
                "has_error": cur_err,
            })
        else:
            for child in node["children"]:
                _walk(child, cur_path, cur_err)

    for root in tree["roots"]:
        _walk(root, [], False)
    chains.sort(key=lambda c: (-c["leaf_latency_ms"], 0 if c["has_error"] else 1, c["path"]))
    failing = [c for c in chains if c["has_error"]]
    cap = max(1, int(top_k))
    return {
        "plugin_id": PLUGIN_ID,
        "chain_count": len(chains),
        "failing_chain_count": len(failing),
        "top_hotspots": chains[:cap],
        "failing_chains": failing[:cap],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "profile_tool_spans":
        return profile_tool_spans(spans=args["spans"])
    if name == "build_call_tree":
        return build_call_tree(spans=args["spans"])
    if name == "analyze_retry_amplification":
        return analyze_retry_amplification(spans=args["spans"])
    if name == "find_hotspot_chains":
        return find_hotspot_chains(spans=args["spans"], top_k=int(args.get("top_k", 3)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Tool-Call Latency, Retry & Error Tree CLI")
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
