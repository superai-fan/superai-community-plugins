"""Pure-stdlib 1D/2D CPU-RAM bin-packing scheduler using FFD, BFD, and WFD heuristics."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-binpack-load-plan"

_VALID_HEURISTICS = ("ffd", "bfd", "wfd")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_1d_bins",
        "description": "Pack 1D sized items into fixed-capacity bins using FFD, BFD, or WFD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "capacity": {"type": "number", "minimum": 0.01},
                "heuristic": {"type": "string", "enum": list(_VALID_HEURISTICS)},
            },
            "required": ["items", "capacity"],
        },
    },
    {
        "name": "pack_2d_nodes",
        "description": "Pack CPU/RAM jobs into homogeneous worker nodes using FFD, BFD, or WFD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "node_cpu": {"type": "number", "minimum": 0.1},
                "node_ram_gb": {"type": "number", "minimum": 0.1},
                "heuristic": {"type": "string", "enum": list(_VALID_HEURISTICS)},
            },
            "required": ["jobs", "node_cpu", "node_ram_gb"],
        },
    },
    {
        "name": "compare_heuristics",
        "description": "Compare FFD, BFD, and WFD on a 2D CPU/RAM workload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "node_cpu": {"type": "number", "minimum": 0.1},
                "node_ram_gb": {"type": "number", "minimum": 0.1},
            },
            "required": ["jobs", "node_cpu", "node_ram_gb"],
        },
    },
    {
        "name": "compute_lower_bound",
        "description": "Compute theoretical minimum nodes for CPU and RAM demands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "node_cpu": {"type": "number", "minimum": 0.1},
                "node_ram_gb": {"type": "number", "minimum": 0.1},
            },
            "required": ["jobs", "node_cpu", "node_ram_gb"],
        },
    },
    {
        "name": "recommend_node_size",
        "description": "Rank candidate node shapes by total hourly cluster cost.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "shapes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["jobs", "shapes"],
        },
    },
]


def _round(val: float, digits: int = 4) -> float:
    return round(float(val), digits)


def pack_1d_bins(items: list[dict[str, Any]], capacity: float, heuristic: str = "ffd") -> dict[str, Any]:
    """Pack 1D items into fixed-capacity bins using FFD, BFD, or WFD."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    if capacity <= 0 or heuristic not in _VALID_HEURISTICS:
        raise ValueError("invalid capacity or heuristic")

    norm = []
    oversized: list[str] = []
    for idx, raw in enumerate(items):
        iid = str(raw.get("id") or f"item_{idx + 1}")
        sz = float(raw.get("size", 0.0))
        if sz < 0:
            raise ValueError(f"item '{iid}': size must be >= 0")
        if sz > capacity + 1e-9:
            oversized.append(iid)
        else:
            norm.append({"id": iid, "size": sz})

    norm.sort(key=lambda x: (-x["size"], x["id"]))
    bins: list[dict[str, Any]] = []

    for it in norm:
        sz = it["size"]
        candidates = [i for i, b in enumerate(bins) if b["used"] + sz <= capacity + 1e-9]
        chosen: int | None = None
        if candidates:
            if heuristic == "ffd":
                chosen = candidates[0]
            elif heuristic == "bfd":
                chosen = min(candidates, key=lambda i: (capacity - (bins[i]["used"] + sz), i))
            else:
                chosen = max(candidates, key=lambda i: (capacity - (bins[i]["used"] + sz), -i))
        if chosen is None:
            bins.append({"used": sz, "items": [it["id"]]})
        else:
            bins[chosen]["used"] += sz
            bins[chosen]["items"].append(it["id"])

    total_used = sum(b["used"] for b in bins)
    lower_bound = math.ceil(total_used / capacity) if total_used > 0 else 0
    avg_util = (total_used / (len(bins) * capacity)) if bins else 0.0
    out_bins = [
        {"bin_index": i, "used": _round(b["used"], 3), "slack": _round(capacity - b["used"], 3), "utilization": _round(b["used"] / capacity), "items": b["items"]}
        for i, b in enumerate(bins)
    ]
    return {
        "heuristic": heuristic,
        "capacity": capacity,
        "bin_count": len(bins),
        "lower_bound_bins": lower_bound,
        "avg_utilization": _round(avg_util),
        "oversized_items": oversized,
        "bins": out_bins,
    }


def pack_2d_nodes(
    jobs: list[dict[str, Any]],
    node_cpu: float,
    node_ram_gb: float,
    heuristic: str = "ffd",
) -> dict[str, Any]:
    """Pack 2D (cpu, ram_gb) jobs into homogeneous worker nodes."""
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list")
    if node_cpu <= 0 or node_ram_gb <= 0 or heuristic not in _VALID_HEURISTICS:
        raise ValueError("invalid node dimensions or heuristic")

    norm = []
    unplaceable: list[str] = []
    for idx, raw in enumerate(jobs):
        jid = str(raw.get("id") or f"job_{idx + 1}")
        cpu = float(raw.get("cpu", 0.0))
        ram = float(raw.get("ram_gb", 0.0))
        if cpu < 0 or ram < 0:
            raise ValueError(f"job '{jid}': cpu and ram_gb must be >= 0")
        if cpu > node_cpu + 1e-9 or ram > node_ram_gb + 1e-9:
            unplaceable.append(jid)
        else:
            norm.append({"id": jid, "cpu": cpu, "ram_gb": ram, "weight": max(cpu / node_cpu, ram / node_ram_gb)})

    norm.sort(key=lambda j: (-j["weight"], -(j["cpu"] / node_cpu + j["ram_gb"] / node_ram_gb), j["id"]))
    nodes: list[dict[str, Any]] = []

    for job in norm:
        c, r = job["cpu"], job["ram_gb"]
        cands = [
            i for i, nd in enumerate(nodes)
            if nd["cpu_used"] + c <= node_cpu + 1e-9 and nd["ram_used"] + r <= node_ram_gb + 1e-9
        ]
        chosen: int | None = None
        if cands:
            if heuristic == "ffd":
                chosen = cands[0]
            elif heuristic == "bfd":
                chosen = min(
                    cands,
                    key=lambda i: ((node_cpu - nodes[i]["cpu_used"] - c) / node_cpu + (node_ram_gb - nodes[i]["ram_used"] - r) / node_ram_gb, i),
                )
            else:
                chosen = max(
                    cands,
                    key=lambda i: ((node_cpu - nodes[i]["cpu_used"] - c) / node_cpu + (node_ram_gb - nodes[i]["ram_used"] - r) / node_ram_gb, -i),
                )
        if chosen is None:
            nodes.append({"cpu_used": c, "ram_used": r, "jobs": [job["id"]]})
        else:
            nodes[chosen]["cpu_used"] += c
            nodes[chosen]["ram_used"] += r
            nodes[chosen]["jobs"].append(job["id"])

    n_count = len(nodes)
    cpu_sum = sum(nd["cpu_used"] for nd in nodes)
    ram_sum = sum(nd["ram_used"] for nd in nodes)
    avg_cpu_util = (cpu_sum / (n_count * node_cpu)) if n_count else 0.0
    avg_ram_util = (ram_sum / (n_count * node_ram_gb)) if n_count else 0.0
    frag = 1.0 - min(avg_cpu_util, avg_ram_util) if n_count else 0.0
    lower_bound = max(
        math.ceil(cpu_sum / node_cpu) if cpu_sum > 0 else 0,
        math.ceil(ram_sum / node_ram_gb) if ram_sum > 0 else 0,
    )

    out_nodes = [
        {
            "node_index": i,
            "cpu_used": _round(nd["cpu_used"], 3),
            "cpu_slack": _round(node_cpu - nd["cpu_used"], 3),
            "ram_used_gb": _round(nd["ram_used"], 3),
            "ram_slack_gb": _round(node_ram_gb - nd["ram_used"], 3),
            "jobs": nd["jobs"],
        }
        for i, nd in enumerate(nodes)
    ]
    return {
        "heuristic": heuristic,
        "node_cpu": node_cpu,
        "node_ram_gb": node_ram_gb,
        "node_count": n_count,
        "lower_bound_nodes": lower_bound,
        "avg_cpu_utilization": _round(avg_cpu_util),
        "avg_ram_utilization": _round(avg_ram_util),
        "fragmentation_ratio": _round(frag),
        "unplaceable_jobs": unplaceable,
        "nodes": out_nodes,
    }


def compare_heuristics(jobs: list[dict[str, Any]], node_cpu: float, node_ram_gb: float) -> dict[str, Any]:
    """Compare FFD, BFD, and WFD on a 2D CPU/RAM workload."""
    rows: list[dict[str, Any]] = []
    for h in _VALID_HEURISTICS:
        res = pack_2d_nodes(jobs, node_cpu, node_ram_gb, heuristic=h)
        rows.append({
            "heuristic": h,
            "node_count": res["node_count"],
            "avg_cpu_utilization": res["avg_cpu_utilization"],
            "avg_ram_utilization": res["avg_ram_utilization"],
            "fragmentation_ratio": res["fragmentation_ratio"],
        })
    winner = min(rows, key=lambda r: (r["node_count"], r["fragmentation_ratio"]))
    return {"recommended_heuristic": winner["heuristic"], "results": rows}


def compute_lower_bound(jobs: list[dict[str, Any]], node_cpu: float, node_ram_gb: float) -> dict[str, Any]:
    """Compute theoretical minimum node count across CPU and RAM."""
    if not isinstance(jobs, list) or not jobs or node_cpu <= 0 or node_ram_gb <= 0:
        raise ValueError("invalid jobs or node dimensions")
    tot_cpu = sum(float(j.get("cpu", 0.0)) for j in jobs)
    tot_ram = sum(float(j.get("ram_gb", 0.0)) for j in jobs)
    lb_cpu = math.ceil(tot_cpu / node_cpu) if tot_cpu > 0 else 0
    lb_ram = math.ceil(tot_ram / node_ram_gb) if tot_ram > 0 else 0
    return {
        "total_cpu": _round(tot_cpu, 3),
        "total_ram_gb": _round(tot_ram, 3),
        "cpu_lower_bound": lb_cpu,
        "ram_lower_bound": lb_ram,
        "min_nodes_lower_bound": max(lb_cpu, lb_ram),
        "limiting_dimension": "cpu" if lb_cpu >= lb_ram else "ram_gb",
    }


def recommend_node_size(jobs: list[dict[str, Any]], shapes: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank candidate node shapes by total hourly cluster cost."""
    if not isinstance(shapes, list) or not shapes:
        raise ValueError("shapes must be a non-empty list")
    evaluated: list[dict[str, Any]] = []
    for sh in shapes:
        name = str(sh.get("name", "shape"))
        n_cpu = float(sh["cpu"])
        n_ram = float(sh["ram_gb"])
        cost_hr = float(sh.get("hourly_cost", 0.1))
        packed = pack_2d_nodes(jobs, n_cpu, n_ram, heuristic="bfd")
        fits_all = len(packed["unplaceable_jobs"]) == 0
        total_hr = packed["node_count"] * cost_hr
        evaluated.append({
            "shape": name,
            "node_cpu": n_cpu,
            "node_ram_gb": n_ram,
            "fits_all_jobs": fits_all,
            "node_count": packed["node_count"],
            "total_hourly_cost": _round(total_hr, 4),
            "fragmentation_ratio": packed["fragmentation_ratio"],
            "unplaceable_jobs": packed["unplaceable_jobs"],
        })
    valid = [e for e in evaluated if e["fits_all_jobs"]]
    valid.sort(key=lambda e: (e["total_hourly_cost"], e["fragmentation_ratio"]))
    best = valid[0]["shape"] if valid else None
    return {"recommended_shape": best, "candidates": evaluated}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "pack_1d_bins":
            result = pack_1d_bins(args["items"], float(args["capacity"]), str(args.get("heuristic", "ffd")))
        elif tool_name == "pack_2d_nodes":
            result = pack_2d_nodes(args["jobs"], float(args["node_cpu"]), float(args["node_ram_gb"]), str(args.get("heuristic", "ffd")))
        elif tool_name == "compare_heuristics":
            result = compare_heuristics(args["jobs"], float(args["node_cpu"]), float(args["node_ram_gb"]))
        elif tool_name == "compute_lower_bound":
            result = compute_lower_bound(args["jobs"], float(args["node_cpu"]), float(args["node_ram_gb"]))
        elif tool_name == "recommend_node_size":
            result = recommend_node_size(args["jobs"], args["shapes"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-dimensional bin-packing scheduler")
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
