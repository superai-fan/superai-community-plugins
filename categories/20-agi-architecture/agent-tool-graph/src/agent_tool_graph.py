"""MCP tool output-to-input JSON-schema compatibility matcher, chain finder, and Mermaid renderer."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_compatible_edges",
        "description": "Find compatible output->input dataflow edges across a catalog of MCP tool specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "allow_partial": {"type": "boolean", "default": False},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "find_tool_chain",
        "description": "Search for the shortest valid tool chain connecting source_tool to target_tool via BFS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "source_tool": {"type": "string"},
                "target_tool": {"type": "string"},
            },
            "required": ["tools", "source_tool", "target_tool"],
        },
    },
    {
        "name": "find_adapter_gaps",
        "description": "Identify missing required fields or type mismatches between two tools' schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_tool": {"type": "object"},
                "target_tool": {"type": "object"},
            },
            "required": ["source_tool", "target_tool"],
        },
    },
    {
        "name": "render_dataflow_mermaid",
        "description": "Render compatible tool dataflow edges as a Mermaid flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["TD", "LR"], "default": "LR"},
            },
            "required": ["tools"],
        },
    },
]


def _types_compatible(out_type: Any, in_type: Any) -> bool:
    if in_type is None or out_type is None:
        return True
    if out_type == in_type:
        return True
    if out_type == "integer" and in_type == "number":
        return True
    return False


def find_adapter_gaps(source_tool: dict[str, Any], target_tool: dict[str, Any]) -> dict[str, Any]:
    """Compare source outputSchema against target inputSchema for compatibility gaps."""
    if not isinstance(source_tool, dict) or not isinstance(target_tool, dict):
        raise ValueError("source_tool and target_tool must be objects")
    out_schema = source_tool.get("outputSchema", {})
    in_schema = target_tool.get("inputSchema", {})
    out_props = out_schema.get("properties", {}) if isinstance(out_schema, dict) else {}
    in_props = in_schema.get("properties", {}) if isinstance(in_schema, dict) else {}
    required = list(in_schema.get("required", [])) if isinstance(in_schema, dict) else []

    matched_fields = []
    missing_required = []
    type_mismatches = []

    for in_key, in_spec in sorted(in_props.items()):
        in_type = in_spec.get("type") if isinstance(in_spec, dict) else None
        if in_key in out_props:
            out_type = out_props[in_key].get("type") if isinstance(out_props[in_key], dict) else None
            if _types_compatible(out_type, in_type):
                matched_fields.append({"field": in_key, "out_type": out_type, "in_type": in_type})
            else:
                type_mismatches.append({"field": in_key, "out_type": out_type, "in_type": in_type})
                if in_key in required:
                    missing_required.append(in_key)
        elif in_key in required:
            missing_required.append(in_key)

    direct_compatible = len(missing_required) == 0 and len(type_mismatches) == 0 and len(matched_fields) > 0
    return {
        "plugin_id": PLUGIN_ID,
        "source": str(source_tool.get("name", "source")),
        "target": str(target_tool.get("name", "target")),
        "direct_compatible": direct_compatible,
        "matched_fields": matched_fields,
        "missing_required_fields": sorted(set(missing_required)),
        "type_mismatches": type_mismatches,
        "needs_adapter": not direct_compatible,
    }


def match_compatible_edges(tools: list[dict[str, Any]], allow_partial: bool = False) -> dict[str, Any]:
    """Build compatible directed dataflow edges across a tool catalog."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    edges = []
    for i, src in enumerate(tools):
        for j, dst in enumerate(tools):
            if i == j:
                continue
            gap = find_adapter_gaps(src, dst)
            if gap["direct_compatible"] or (allow_partial and gap["matched_fields"]):
                edges.append(
                    {
                        "source": gap["source"],
                        "target": gap["target"],
                        "direct": gap["direct_compatible"],
                        "matched_count": len(gap["matched_fields"]),
                        "matched_fields": [m["field"] for m in gap["matched_fields"]],
                        "missing_required": gap["missing_required_fields"],
                    }
                )
    edges.sort(key=lambda e: (not e["direct"], -e["matched_count"], e["source"], e["target"]))
    return {"plugin_id": PLUGIN_ID, "tool_count": len(tools), "edge_count": len(edges), "edges": edges}


def find_tool_chain(tools: list[dict[str, Any]], source_tool: str, target_tool: str) -> dict[str, Any]:
    """Find the shortest compatible multi-tool chain via BFS."""
    names = {str(t["name"]) for t in tools}
    if source_tool not in names or target_tool not in names:
        raise ValueError("source_tool and target_tool must exist in tools")
    if source_tool == target_tool:
        return {"plugin_id": PLUGIN_ID, "found": True, "chain": [source_tool], "hop_count": 0}

    matched = match_compatible_edges(tools, allow_partial=False)
    adj: dict[str, list[str]] = {n: [] for n in names}
    for edge in matched["edges"]:
        adj[edge["source"]].append(edge["target"])

    queue: deque[list[str]] = deque([[source_tool]])
    visited = {source_tool}
    while queue:
        path = queue.popleft()
        cur = path[-1]
        for nxt in sorted(adj.get(cur, [])):
            if nxt == target_tool:
                final = path + [nxt]
                return {"plugin_id": PLUGIN_ID, "found": True, "chain": final, "hop_count": len(final) - 1}
            if nxt not in visited:
                visited.add(nxt)
                queue.append(path + [nxt])

    return {"plugin_id": PLUGIN_ID, "found": False, "chain": [], "hop_count": None}


def _safe_id(name: str) -> str:
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in name)


def suggest_adapter_mapping(source_tool: dict[str, Any], target_tool: dict[str, Any]) -> dict[str, Any]:
    """Propose field rename or type-cast adapter steps between two tools."""
    gap = find_adapter_gaps(source_tool, target_tool)
    out_props = source_tool.get("outputSchema", {}).get("properties", {}) if isinstance(source_tool.get("outputSchema"), dict) else {}
    in_props = target_tool.get("inputSchema", {}).get("properties", {}) if isinstance(target_tool.get("inputSchema"), dict) else {}

    cast_hints: list[dict[str, str]] = []
    for mm in gap["type_mismatches"]:
        cast_hints.append(
            {
                "field": mm["field"],
                "from_type": str(mm["out_type"]),
                "to_type": str(mm["in_type"]),
                "adapter_op": f"cast_{mm['out_type']}_to_{mm['in_type']}",
            }
        )

    rename_hints: list[dict[str, str]] = []
    unmatched_outs = [k for k in sorted(out_props.keys()) if k not in in_props]
    for missing in gap["missing_required_fields"]:
        m_low = missing.lower().replace("_", "")
        candidates = []
        for ok in unmatched_outs:
            o_low = ok.lower().replace("_", "")
            if m_low in o_low or o_low in m_low:
                candidates.append(ok)
        if candidates:
            rename_hints.append({"source_field": candidates[0], "target_field": missing, "adapter_op": "rename_field"})

    return {
        "plugin_id": PLUGIN_ID,
        "source": gap["source"],
        "target": gap["target"],
        "direct_compatible": gap["direct_compatible"],
        "cast_adapters": cast_hints,
        "rename_adapters": rename_hints,
        "unresolved_required": [
            f for f in gap["missing_required_fields"]
            if f not in {r["target_field"] for r in rename_hints} and f not in {c["field"] for c in cast_hints}
        ],
    }


def summarize_catalog_connectivity(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute entry sources, terminal sinks, isolated tools, and edge density."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    matched = match_compatible_edges(tools, allow_partial=False)
    names = sorted(str(t["name"]) for t in tools)
    in_deg = {n: 0 for n in names}
    out_deg = {n: 0 for n in names}
    for e in matched["edges"]:
        out_deg[e["source"]] += 1
        in_deg[e["target"]] += 1
    sources = [n for n in names if in_deg[n] == 0 and out_deg[n] > 0]
    sinks = [n for n in names if out_deg[n] == 0 and in_deg[n] > 0]
    isolated = [n for n in names if in_deg[n] == 0 and out_deg[n] == 0]
    max_edges = len(names) * max(1, len(names) - 1)
    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(names),
        "edge_count": matched["edge_count"],
        "density": round(matched["edge_count"] / max_edges, 4),
        "source_tools": sources,
        "sink_tools": sinks,
        "isolated_tools": isolated,
        "in_degree": in_deg,
        "out_degree": out_deg,
    }


def render_dataflow_mermaid(tools: list[dict[str, Any]], direction: str = "LR") -> dict[str, Any]:
    """Render compatible tool edges as a Mermaid flowchart."""
    if direction not in {"TD", "LR"}:
        raise ValueError("direction must be 'TD' or 'LR'")
    matched = match_compatible_edges(tools, allow_partial=False)
    lines = [f"flowchart {direction}"]
    for t in tools:
        nid = _safe_id(str(t["name"]))
        lines.append(f'    {nid}["{t["name"]}"]')
    for e in matched["edges"]:
        label = ", ".join(e["matched_fields"][:3])
        lines.append(f'    {_safe_id(e["source"])} -->|"{label}"| {_safe_id(e["target"])}')
    return {"plugin_id": PLUGIN_ID, "edge_count": matched["edge_count"], "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "match_compatible_edges":
        return match_compatible_edges(tools=args["tools"], allow_partial=bool(args.get("allow_partial", False)))
    if name == "find_tool_chain":
        return find_tool_chain(tools=args["tools"], source_tool=args["source_tool"], target_tool=args["target_tool"])
    if name == "find_adapter_gaps":
        return find_adapter_gaps(source_tool=args["source_tool"], target_tool=args["target_tool"])
    if name == "render_dataflow_mermaid":
        return render_dataflow_mermaid(tools=args["tools"], direction=str(args.get("direction", "LR")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Tool Input/Output Dataflow Type Matcher CLI")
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
