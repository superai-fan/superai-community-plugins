"""Parallel tool-call wave scheduler with explicit dependency and read/write resource-lock enforcement."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dag-parallel-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_parallel_waves",
        "description": "Partition tool calls into parallel execution waves honoring deps, read/write resource locks, and max_concurrency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}, "description": "List of {id, tool, deps, reads, writes, duration_ms}."},
                "max_concurrency": {"type": "integer"},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "detect_resource_conflicts",
        "description": "Identify pairwise read-write and write-write conflicts across planned tool calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "estimate_speedup",
        "description": "Compute serial vs parallel wave makespan, effective parallelism, and speedup ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer"},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "render_waves_mermaid",
        "description": "Render execution waves as a Mermaid flowchart with wave subgraphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "wave_plan": {"type": "object"},
                "direction": {"type": "string", "enum": ["TD", "LR"], "default": "LR"},
            },
            "required": ["wave_plan"],
        },
    },
]


def _normalize_calls(calls: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(calls, list) or not calls:
        raise ValueError("calls must be a non-empty list")
    cmap: dict[str, dict[str, Any]] = {}
    for item in calls:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ValueError(f"invalid call entry: {item!r}")
        cid = item["id"].strip()
        if cid in cmap:
            raise ValueError(f"duplicate call id: '{cid}'")
        dur = max(0, int(item.get("duration_ms", 100)))
        cmap[cid] = {
            "id": cid,
            "tool": str(item.get("tool", cid)),
            "deps": [str(d) for d in item.get("deps", [])],
            "reads": {str(r) for r in item.get("reads", [])},
            "writes": {str(w) for w in item.get("writes", [])},
            "duration_ms": dur,
        }
    for cid, c in cmap.items():
        for dep in c["deps"]:
            if dep not in cmap:
                raise ValueError(f"call '{cid}' depends on unknown call '{dep}'")
            if dep == cid:
                raise ValueError(f"call '{cid}' cannot depend on itself")
    return cmap


def _has_lock_conflict(a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, str]]:
    conflicts: list[dict[str, str]] = []
    for res in sorted(a["writes"] & b["writes"]):
        conflicts.append({"resource": res, "kind": "write_write"})
    for res in sorted(a["writes"] & b["reads"]):
        conflicts.append({"resource": res, "kind": "write_read"})
    for res in sorted(a["reads"] & b["writes"]):
        conflicts.append({"resource": res, "kind": "read_write"})
    return conflicts


def _check_acyclic(cmap: dict[str, dict[str, Any]]) -> list[str]:
    children = {cid: [] for cid in cmap}
    indeg = {cid: len(c["deps"]) for cid, c in cmap.items()}
    for cid, c in cmap.items():
        for dep in c["deps"]:
            children[dep].append(cid)
    queue: deque[str] = deque(sorted(cid for cid, d in indeg.items() if d == 0))
    order = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(children[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(cmap):
        raise ValueError("call dependency graph contains a cycle")
    return order


def detect_resource_conflicts(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect pairwise read/write and write/write resource conflicts."""
    cmap = _normalize_calls(calls)
    ids = sorted(cmap.keys())
    pairs = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            ca, cb = cmap[ids[i]], cmap[ids[j]]
            found = _has_lock_conflict(ca, cb)
            if found:
                pairs.append({"call_a": ca["id"], "call_b": cb["id"], "conflicts": found})
    return {"plugin_id": PLUGIN_ID, "conflict_pair_count": len(pairs), "pairs": pairs}


def plan_parallel_waves(calls: list[dict[str, Any]], max_concurrency: int | None = None) -> dict[str, Any]:
    """Partition tool calls into lock-safe parallel execution waves."""
    cmap = _normalize_calls(calls)
    _check_acyclic(cmap)
    if max_concurrency is not None and max_concurrency < 1:
        raise ValueError("max_concurrency must be at least 1")

    remaining = set(cmap.keys())
    completed: set[str] = set()
    waves: list[dict[str, Any]] = []
    wave_num = 1

    while remaining:
        ready = [cid for cid in remaining if all(d in completed for d in cmap[cid]["deps"])]
        ready.sort(key=lambda cid: (-cmap[cid]["duration_ms"], cid))

        wave_calls: list[str] = []
        wave_reads: set[str] = set()
        wave_writes: set[str] = set()
        for cid in ready:
            if max_concurrency is not None and len(wave_calls) >= max_concurrency:
                break
            c = cmap[cid]
            # Enforce exclusive write locks and prevent concurrent read+write on same resource.
            if (c["writes"] & (wave_writes | wave_reads)) or (c["reads"] & wave_writes):
                continue
            wave_calls.append(cid)
            wave_reads.update(c["reads"])
            wave_writes.update(c["writes"])

        if not wave_calls:
            raise ValueError("unable to schedule next wave")

        wave_dur = max(cmap[cid]["duration_ms"] for cid in wave_calls)
        waves.append(
            {
                "wave": wave_num,
                "calls": wave_calls,
                "tools": [cmap[cid]["tool"] for cid in wave_calls],
                "parallelism": len(wave_calls),
                "duration_ms": wave_dur,
                "reads": sorted(wave_reads),
                "writes": sorted(wave_writes),
            }
        )
        completed.update(wave_calls)
        remaining -= set(wave_calls)
        wave_num += 1

    serial_ms = sum(c["duration_ms"] for c in cmap.values())
    parallel_ms = sum(w["duration_ms"] for w in waves)
    speedup = round(serial_ms / parallel_ms, 3) if parallel_ms > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "call_count": len(cmap),
        "wave_count": len(waves),
        "max_wave_width": max(w["parallelism"] for w in waves),
        "serial_duration_ms": serial_ms,
        "parallel_duration_ms": parallel_ms,
        "speedup_ratio": speedup,
        "waves": waves,
    }


def estimate_speedup(calls: list[dict[str, Any]], max_concurrency: int | None = None) -> dict[str, Any]:
    """Compare serial vs parallel wave execution latency and efficiency."""
    plan = plan_parallel_waves(calls, max_concurrency=max_concurrency)
    cmap = _normalize_calls(calls)
    order = _check_acyclic(cmap)
    ef: dict[str, int] = {}
    for cid in order:
        start = max((ef[d] for d in cmap[cid]["deps"]), default=0)
        ef[cid] = start + cmap[cid]["duration_ms"]
    dag_lower_bound = max(ef.values(), default=0)
    time_saved = max(0, plan["serial_duration_ms"] - plan["parallel_duration_ms"])
    return {
        "plugin_id": PLUGIN_ID,
        "serial_duration_ms": plan["serial_duration_ms"],
        "parallel_duration_ms": plan["parallel_duration_ms"],
        "dag_lower_bound_ms": dag_lower_bound,
        "time_saved_ms": time_saved,
        "speedup_ratio": plan["speedup_ratio"],
        "wave_count": plan["wave_count"],
        "max_wave_width": plan["max_wave_width"],
    }


def _safe_id(text: str) -> str:
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in text)


def render_waves_mermaid(wave_plan: dict[str, Any], direction: str = "LR") -> dict[str, Any]:
    """Render a wave execution plan as a Mermaid flowchart."""
    if direction not in {"TD", "LR"}:
        raise ValueError("direction must be 'TD' or 'LR'")
    waves = wave_plan.get("waves", [])
    lines = [f"flowchart {direction}"]
    prev_wave_nodes: list[str] = []
    for w in waves:
        wnum = w.get("wave", 0)
        wdur = w.get("duration_ms", 0)
        lines.append(f'    subgraph wave_{wnum}["Wave {wnum} ({wdur}ms)"]')
        cur_nodes = []
        for cid in w.get("calls", []):
            nid = _safe_id(str(cid))
            lines.append(f'        {nid}["{cid}"]')
            cur_nodes.append(nid)
        lines.append("    end")
        if prev_wave_nodes and cur_nodes:
            lines.append(f"    {prev_wave_nodes[0]} --> {cur_nodes[0]}")
        prev_wave_nodes = cur_nodes
    return {"plugin_id": PLUGIN_ID, "wave_count": len(waves), "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "plan_parallel_waves":
        return plan_parallel_waves(calls=args["calls"], max_concurrency=args.get("max_concurrency"))
    if name == "detect_resource_conflicts":
        return detect_resource_conflicts(calls=args["calls"])
    if name == "estimate_speedup":
        return estimate_speedup(calls=args["calls"], max_concurrency=args.get("max_concurrency"))
    if name == "render_waves_mermaid":
        return render_waves_mermaid(wave_plan=args["wave_plan"], direction=str(args.get("direction", "LR")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Parallel Tool-Call Wave & Dependency Planner CLI")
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
