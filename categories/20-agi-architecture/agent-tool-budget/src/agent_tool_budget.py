"""Per-tool call quota, spend ceiling, runaway-loop detector, and remaining budget projector."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-budget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tool_quotas",
        "description": "Audit an agent tool-call trace against per-tool call count, spend, and depth limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "quotas": {"type": "object"},
                "global_cost_ceiling_usd": {"type": "number", "default": 5.0},
                "global_max_calls": {"type": "integer", "default": 50},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "detect_runaway_calls",
        "description": "Detect repeated identical tool arguments, consecutive retry bursts, and cost spikes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "max_consecutive_same_tool": {"type": "integer", "default": 3},
                "max_duplicate_args": {"type": "integer", "default": 2},
                "spike_multiplier": {"type": "number", "default": 3.0},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "project_remaining_budget",
        "description": "Project remaining safe calls per tool given spend so far and remaining cost ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "quotas": {"type": "object"},
                "global_cost_ceiling_usd": {"type": "number", "default": 5.0},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "recommend_quota_caps",
        "description": "Recommend per-tool call and spend ceilings from historical trace arrays using headroom buffers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traces": {"type": "array", "items": {"type": "array"}},
                "headroom_factor": {"type": "number", "default": 1.35},
                "min_call_cap": {"type": "integer", "default": 2},
            },
            "required": ["traces"],
        },
    },
]


def _normalize_trace(trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(trace, list):
        raise ValueError("trace must be a list of call objects")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(trace):
        if not isinstance(raw, dict):
            raise ValueError(f"trace entry at index {idx} must be an object")
        tool = str(raw.get("tool", "")).strip()
        if not tool:
            raise ValueError(f"trace entry at index {idx} missing non-empty 'tool'")
        args_obj = raw.get("args", {})
        args_sig = json.dumps(args_obj, sort_keys=True, ensure_ascii=False)
        out.append({
            "step": int(raw.get("step", idx + 1)),
            "tool": tool,
            "cost_usd": max(0.0, float(raw.get("cost_usd", 0.0))),
            "tokens": max(0, int(raw.get("tokens", 0))),
            "depth": max(0, int(raw.get("depth", 1))),
            "status": str(raw.get("status", "ok")).lower(),
            "args_sig": args_sig,
        })
    return out


def _aggregate_by_tool(norm: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    agg: dict[str, dict[str, Any]] = {}
    for entry in norm:
        tool = entry["tool"]
        bucket = agg.setdefault(
            tool,
            {
                "calls": 0,
                "errors": 0,
                "cost_usd": 0.0,
                "tokens": 0,
                "max_depth": 0,
                "arg_sigs": Counter(),
            },
        )
        bucket["calls"] += 1
        if entry["status"] not in ("ok", "success", "cached"):
            bucket["errors"] += 1
        bucket["cost_usd"] += entry["cost_usd"]
        bucket["tokens"] += entry["tokens"]
        bucket["max_depth"] = max(bucket["max_depth"], entry["depth"])
        bucket["arg_sigs"][entry["args_sig"]] += 1
    return agg


def audit_tool_quotas(
    trace: list[dict[str, Any]],
    quotas: dict[str, dict[str, Any]] | None = None,
    global_cost_ceiling_usd: float = 5.0,
    global_max_calls: int = 50,
) -> dict[str, Any]:
    """Audit tool calls against per-tool and global quotas."""
    norm = _normalize_trace(trace)
    quota_map = quotas or {}
    agg = _aggregate_by_tool(norm)
    violations: list[dict[str, Any]] = []
    tool_reports: dict[str, dict[str, Any]] = {}

    total_cost = round(sum(e["cost_usd"] for e in norm), 6)
    total_calls = len(norm)
    total_tokens = sum(e["tokens"] for e in norm)

    if total_cost > float(global_cost_ceiling_usd):
        violations.append({
            "scope": "global",
            "tool": "*",
            "code": "global_cost_exceeded",
            "actual": total_cost,
            "limit": float(global_cost_ceiling_usd),
        })
    if total_calls > int(global_max_calls):
        violations.append({
            "scope": "global",
            "tool": "*",
            "code": "global_calls_exceeded",
            "actual": total_calls,
            "limit": int(global_max_calls),
        })

    for tool, stats in sorted(agg.items()):
        cfg = quota_map.get(tool, quota_map.get("*", {}))
        max_calls = cfg.get("max_calls")
        max_cost = cfg.get("max_cost_usd")
        max_depth = cfg.get("max_depth")
        tool_cost = round(stats["cost_usd"], 6)
        tool_violations: list[str] = []

        if max_calls is not None and stats["calls"] > int(max_calls):
            tool_violations.append("call_quota_exceeded")
            violations.append({"scope": "tool", "tool": tool, "code": "call_quota_exceeded", "actual": stats["calls"], "limit": int(max_calls)})
        if max_cost is not None and tool_cost > float(max_cost):
            tool_violations.append("cost_ceiling_exceeded")
            violations.append({"scope": "tool", "tool": tool, "code": "cost_ceiling_exceeded", "actual": tool_cost, "limit": float(max_cost)})
        if max_depth is not None and stats["max_depth"] > int(max_depth):
            tool_violations.append("depth_limit_exceeded")
            violations.append({"scope": "tool", "tool": tool, "code": "depth_limit_exceeded", "actual": stats["max_depth"], "limit": int(max_depth)})

        tool_reports[tool] = {
            "calls": stats["calls"],
            "errors": stats["errors"],
            "cost_usd": tool_cost,
            "tokens": stats["tokens"],
            "max_depth": stats["max_depth"],
            "status": "violated" if tool_violations else "ok",
            "violations": tool_violations,
        }

    verdict = "block" if violations else ("warn" if total_cost >= 0.85 * float(global_cost_ceiling_usd) else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "total_calls": total_calls,
        "total_cost_usd": total_cost,
        "total_tokens": total_tokens,
        "global_cost_ceiling_usd": float(global_cost_ceiling_usd),
        "global_max_calls": int(global_max_calls),
        "violation_count": len(violations),
        "violations": violations,
        "by_tool": tool_reports,
    }


def detect_runaway_calls(
    trace: list[dict[str, Any]],
    max_consecutive_same_tool: int = 3,
    max_duplicate_args: int = 2,
    spike_multiplier: float = 3.0,
) -> dict[str, Any]:
    """Identify burst retries, repeated identical arguments, and cost outliers."""
    norm = _normalize_trace(trace)
    findings: list[dict[str, Any]] = []

    run_tool = ""
    run_len = 0
    for entry in norm:
        if entry["tool"] == run_tool:
            run_len += 1
        else:
            run_tool = entry["tool"]
            run_len = 1
        if run_len == max(2, int(max_consecutive_same_tool)):
            findings.append({
                "code": "consecutive_tool_burst",
                "tool": run_tool,
                "step": entry["step"],
                "detail": f"called {run_len}+ times consecutively",
            })

    seen_args: Counter[tuple[str, str]] = Counter()
    for entry in norm:
        seen_args[(entry["tool"], entry["args_sig"])] += 1
    for (tool, sig), count in sorted(seen_args.items()):
        if count > max(1, int(max_duplicate_args)):
            findings.append({
                "code": "duplicate_args_loop",
                "tool": tool,
                "count": count,
                "detail": f"identical args repeated {count} times ({sig[:60]})",
            })

    costs = [e["cost_usd"] for e in norm if e["cost_usd"] > 0]
    if len(costs) >= 3:
        ordered = sorted(costs)
        median = ordered[len(ordered) // 2]
        threshold = median * max(1.5, float(spike_multiplier))
        for entry in norm:
            if median > 0 and entry["cost_usd"] > threshold:
                findings.append({
                    "code": "cost_spike",
                    "tool": entry["tool"],
                    "step": entry["step"],
                    "detail": f"cost {entry['cost_usd']} exceeds {round(threshold, 6)}",
                })

    return {
        "plugin_id": PLUGIN_ID,
        "runaway_detected": len(findings) > 0,
        "finding_count": len(findings),
        "findings": findings,
    }


def project_remaining_budget(
    trace: list[dict[str, Any]],
    quotas: dict[str, dict[str, Any]] | None = None,
    global_cost_ceiling_usd: float = 5.0,
) -> dict[str, Any]:
    """Project remaining affordable calls per tool based on observed average cost."""
    norm = _normalize_trace(trace)
    quota_map = quotas or {}
    agg = _aggregate_by_tool(norm)
    spent = sum(e["cost_usd"] for e in norm)
    remaining_global = max(0.0, float(global_cost_ceiling_usd) - spent)
    projections: dict[str, dict[str, Any]] = {}

    for tool, stats in sorted(agg.items()):
        avg_cost = stats["cost_usd"] / max(1, stats["calls"])
        cfg = quota_map.get(tool, {})
        rem_calls_global = int(remaining_global / avg_cost) if avg_cost > 0 else 999
        rem_calls_quota = (
            max(0, int(cfg["max_calls"]) - stats["calls"])
            if cfg.get("max_calls") is not None
            else None
        )
        rem_cost_quota = (
            max(0.0, float(cfg["max_cost_usd"]) - stats["cost_usd"])
            if cfg.get("max_cost_usd") is not None
            else None
        )
        if rem_cost_quota is not None and avg_cost > 0:
            rem_calls_cost = int(rem_cost_quota / avg_cost)
        else:
            rem_calls_cost = None
        candidates = [c for c in (rem_calls_global, rem_calls_quota, rem_calls_cost) if c is not None]
        projections[tool] = {
            "calls_used": stats["calls"],
            "avg_cost_usd": round(avg_cost, 6),
            "remaining_calls_estimate": min(candidates) if candidates else rem_calls_global,
            "limiting_factor": (
                "quota_calls"
                if rem_calls_quota is not None and rem_calls_quota == min(candidates)
                else ("quota_cost" if rem_calls_cost is not None and rem_calls_cost == min(candidates) else "global_cost")
            ),
        }

    return {
        "plugin_id": PLUGIN_ID,
        "spent_usd": round(spent, 6),
        "remaining_global_usd": round(remaining_global, 6),
        "burn_ratio": round(spent / max(1e-9, float(global_cost_ceiling_usd)), 4),
        "projections": projections,
    }


def _nearest_rank_p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(math.ceil(0.95 * len(ordered))) - 1)
    return ordered[max(0, idx)]


def recommend_quota_caps(
    traces: list[list[dict[str, Any]]],
    headroom_factor: float = 1.35,
    min_call_cap: int = 2,
) -> dict[str, Any]:
    """Recommend buffered per-tool call and spend ceilings from historical traces."""
    if not isinstance(traces, list) or not traces:
        raise ValueError("traces must be a non-empty list of trace lists")
    factor = max(1.0, float(headroom_factor))
    calls_hist: dict[str, list[float]] = defaultdict(list)
    costs_hist: dict[str, list[float]] = defaultdict(list)
    depths_hist: dict[str, list[float]] = defaultdict(list)

    all_tools: set[str] = set()
    per_trace_agg = [_aggregate_by_tool(_normalize_trace(tr)) for tr in traces]
    for agg in per_trace_agg:
        all_tools.update(agg.keys())
    for tool in sorted(all_tools):
        for agg in per_trace_agg:
            bucket = agg.get(tool)
            calls_hist[tool].append(float(bucket["calls"]) if bucket else 0.0)
            costs_hist[tool].append(float(bucket["cost_usd"]) if bucket else 0.0)
            depths_hist[tool].append(float(bucket["max_depth"]) if bucket else 0.0)

    recommended: dict[str, dict[str, Any]] = {}
    for tool in sorted(all_tools):
        p95_calls = _nearest_rank_p95(calls_hist[tool])
        p95_cost = _nearest_rank_p95(costs_hist[tool])
        max_depth = max(depths_hist[tool]) if depths_hist[tool] else 1.0
        recommended[tool] = {
            "max_calls": max(int(min_call_cap), int(math.ceil(p95_calls * factor))),
            "max_cost_usd": round(max(0.01, p95_cost * factor), 4),
            "max_depth": max(1, int(math.ceil(max_depth + 1.0))),
            "observed_p95_calls": int(p95_calls),
            "observed_p95_cost_usd": round(p95_cost, 4),
        }

    return {
        "plugin_id": PLUGIN_ID,
        "trace_count": len(traces),
        "headroom_factor": factor,
        "recommended_quotas": recommended,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tool_quotas":
        return audit_tool_quotas(
            trace=args["trace"],
            quotas=args.get("quotas"),
            global_cost_ceiling_usd=float(args.get("global_cost_ceiling_usd", 5.0)),
            global_max_calls=int(args.get("global_max_calls", 50)),
        )
    if name == "detect_runaway_calls":
        return detect_runaway_calls(
            trace=args["trace"],
            max_consecutive_same_tool=int(args.get("max_consecutive_same_tool", 3)),
            max_duplicate_args=int(args.get("max_duplicate_args", 2)),
            spike_multiplier=float(args.get("spike_multiplier", 3.0)),
        )
    if name == "project_remaining_budget":
        return project_remaining_budget(
            trace=args["trace"],
            quotas=args.get("quotas"),
            global_cost_ceiling_usd=float(args.get("global_cost_ceiling_usd", 5.0)),
        )
    if name == "recommend_quota_caps":
        return recommend_quota_caps(
            traces=args["traces"],
            headroom_factor=float(args.get("headroom_factor", 1.35)),
            min_call_cap=int(args.get("min_call_cap", 2)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Per-Tool Call Quota & Cost Ceiling Guard CLI")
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
