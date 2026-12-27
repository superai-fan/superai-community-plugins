"""Pure-stdlib chatbot/IVR dialog flow graph validator, loop detector, and simulator."""

from __future__ import annotations

import argparse
import collections
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dialogue-branch-qa"

_TERMINAL_TYPES = {"end", "handoff", "escalate", "hangup", "transfer"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dialogue_graph",
        "description": "Audit a dialog graph for unreachable states, dead ends, broken targets, trap loops, and missing fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "nodes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "nodes"],
        },
    },
    {
        "name": "detect_prompt_loops",
        "description": "Detect strongly connected cycles and flag trap loops lacking any exit to a terminal node.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "nodes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "nodes"],
        },
    },
    {
        "name": "compute_path_metrics",
        "description": "Compute BFS depths, max simple path length, branching factor, and terminal reachability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "nodes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "nodes"],
        },
    },
    {
        "name": "simulate_dialogue_path",
        "description": "Simulate a sequence of user intents through the dialog graph starting at `start`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "nodes": {"type": "array", "items": {"type": "object"}},
                "inputs": {"type": "array", "items": {"type": "string"}},
                "max_steps": {"type": "integer"},
            },
            "required": ["start", "nodes", "inputs"],
        },
    },
    {
        "name": "render_flow_qa_report",
        "description": "Render an audit_dialogue_graph result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audit": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["audit"],
        },
    },
]


def _build_graph(start: str, nodes: Any) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], list[dict[str, str]]]:
    if not isinstance(start, str) or not start.strip():
        raise ValueError("start must be a non-empty string")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty list of objects")

    node_map: dict[str, dict[str, Any]] = {}
    adj: dict[str, list[str]] = {}
    broken_edges: list[dict[str, str]] = []

    for raw in nodes:
        if not isinstance(raw, dict) or not str(raw.get("id", "")).strip():
            raise ValueError("each node must be an object with non-empty 'id'")
        nid = str(raw["id"]).strip()
        node_map[nid] = raw

    for nid, node in node_map.items():
        targets: list[str] = []
        for edge in node.get("edges", []):
            if isinstance(edge, dict) and edge.get("target"):
                tgt = str(edge["target"]).strip()
                if tgt not in node_map:
                    broken_edges.append({"from": nid, "target": tgt, "kind": "edge"})
                elif tgt not in targets:
                    targets.append(tgt)
        fb = str(node.get("fallback") or "").strip()
        if fb:
            if fb not in node_map:
                broken_edges.append({"from": nid, "target": fb, "kind": "fallback"})
            elif fb not in targets:
                targets.append(fb)
        adj[nid] = targets
    return node_map, adj, broken_edges


def _reachable(start: str, adj: dict[str, list[str]]) -> dict[str, int]:
    if start not in adj:
        return {}
    depths: dict[str, int] = {start: 0}
    queue: collections.deque[str] = collections.deque([start])
    while queue:
        cur = queue.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in depths:
                depths[nxt] = depths[cur] + 1
                queue.append(nxt)
    return depths


def _can_reach_terminal(node_map: dict[str, dict[str, Any]], adj: dict[str, list[str]]) -> set[str]:
    rev: dict[str, list[str]] = {nid: [] for nid in node_map}
    for src, targets in adj.items():
        for t in targets:
            rev[t].append(src)
    good: set[str] = {
        nid for nid, n in node_map.items()
        if str(n.get("type", "prompt")).lower() in _TERMINAL_TYPES
    }
    queue: collections.deque[str] = collections.deque(good)
    while queue:
        cur = queue.popleft()
        for prev in rev.get(cur, []):
            if prev not in good:
                good.add(prev)
                queue.append(prev)
    return good


def _tarjan_sccs(adj: dict[str, list[str]]) -> list[list[str]]:
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strong(node: str) -> None:
        nonlocal index_counter
        indices[node] = index_counter
        lowlink[node] = index_counter
        index_counter += 1
        stack.append(node)
        on_stack.add(node)

        for nxt in adj.get(node, []):
            if nxt not in indices:
                strong(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif nxt in on_stack:
                lowlink[node] = min(lowlink[node], indices[nxt])

        if lowlink[node] == indices[node]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == node:
                    break
            sccs.append(comp)

    for nid in adj:
        if nid not in indices:
            strong(nid)
    return sccs


def detect_prompt_loops(start: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect cycles in the flow graph and identify trap loops with no exit to terminal states."""
    node_map, adj, _ = _build_graph(start, nodes)
    sccs = _tarjan_sccs(adj)
    exitable = _can_reach_terminal(node_map, adj)
    loops: list[dict[str, Any]] = []

    for comp in sccs:
        is_cycle = len(comp) > 1 or (len(comp) == 1 and comp[0] in adj.get(comp[0], []))
        if not is_cycle:
            continue
        comp_set = set(comp)
        has_terminal_exit = any(n in exitable for n in comp)
        loops.append({
            "nodes": sorted(comp),
            "size": len(comp),
            "is_trap": not has_terminal_exit,
            "has_escape": any(t not in comp_set for n in comp for t in adj.get(n, [])),
        })

    trap_count = sum(1 for lp in loops if lp["is_trap"])
    return {
        "loop_count": len(loops),
        "trap_loop_count": trap_count,
        "loops": loops,
    }


def compute_path_metrics(start: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute depth, branching factor, and terminal reachability metrics."""
    node_map, adj, _ = _build_graph(start, nodes)
    depths = _reachable(start, adj)
    terminals = [nid for nid, n in node_map.items() if str(n.get("type", "prompt")).lower() in _TERMINAL_TYPES]
    reachable_terminals = [t for t in terminals if t in depths]
    non_term = [nid for nid in node_map if nid not in terminals]
    avg_branch = round(sum(len(adj[n]) for n in non_term) / len(non_term), 2) if non_term else 0.0
    max_depth = max(depths.values()) if depths else 0
    return {
        "node_count": len(node_map),
        "reachable_count": len(depths),
        "terminal_count": len(terminals),
        "reachable_terminal_count": len(reachable_terminals),
        "max_shortest_depth": max_depth,
        "avg_branching_factor": avg_branch,
        "reachability_pct": round((len(depths) / len(node_map)) * 100.0, 1) if node_map else 0.0,
        "node_depths": depths,
    }


def audit_dialogue_graph(start: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Run full structural validation on a chatbot/IVR dialog flow graph."""
    node_map, adj, broken_edges = _build_graph(start, nodes)
    if start not in node_map:
        raise ValueError(f"start node '{start}' not found in nodes")

    depths = _reachable(start, adj)
    unreachable = sorted(nid for nid in node_map if nid not in depths)
    dead_ends: list[str] = []
    missing_fallbacks: list[str] = []

    for nid, node in node_map.items():
        ntype = str(node.get("type", "prompt")).lower()
        if ntype in _TERMINAL_TYPES:
            continue
        if not adj.get(nid):
            dead_ends.append(nid)
        if ntype in ("prompt", "menu") and not str(node.get("fallback") or "").strip():
            missing_fallbacks.append(nid)

    loops = detect_prompt_loops(start, nodes)
    metrics = compute_path_metrics(start, nodes)
    penalty = (
        len(broken_edges) * 20
        + len(unreachable) * 12
        + len(dead_ends) * 18
        + loops["trap_loop_count"] * 22
        + len(missing_fallbacks) * 6
    )
    health_score = max(0, 100 - penalty)
    passed = not broken_edges and not dead_ends and loops["trap_loop_count"] == 0 and not unreachable

    return {
        "passed": passed,
        "health_score": health_score,
        "start_node": start,
        "broken_edges": broken_edges,
        "unreachable_nodes": unreachable,
        "dead_end_nodes": sorted(dead_ends),
        "missing_fallback_nodes": sorted(missing_fallbacks),
        "loops": loops,
        "metrics": metrics,
    }


def simulate_dialogue_path(
    start: str,
    nodes: list[dict[str, Any]],
    inputs: list[str],
    max_steps: int = 20,
) -> dict[str, Any]:
    """Trace a sequence of user intents through the dialog graph."""
    node_map, _adj, _ = _build_graph(start, nodes)
    if start not in node_map:
        raise ValueError(f"start node '{start}' not found in nodes")
    if not isinstance(inputs, list):
        raise ValueError("inputs must be a list of strings")

    cur = start
    trace: list[dict[str, str]] = []
    status = "in_progress"
    for step, raw_inp in enumerate(inputs[:max_steps], start=1):
        node = node_map[cur]
        ntype = str(node.get("type", "prompt")).lower()
        if ntype in _TERMINAL_TYPES:
            status = f"ended_at_{ntype}"
            break
        inp = str(raw_inp).strip().lower()
        matched_target = None
        route_kind = "none"
        for edge in node.get("edges", []):
            if isinstance(edge, dict) and str(edge.get("intent", "")).strip().lower() == inp:
                matched_target = str(edge.get("target", "")).strip()
                route_kind = "intent"
                break
        if matched_target is None and node.get("fallback"):
            matched_target = str(node["fallback"]).strip()
            route_kind = "fallback"
        if matched_target is None or matched_target not in node_map:
            trace.append({"step": str(step), "node": cur, "input": raw_inp, "route": "unhandled", "next_node": ""})
            status = "stuck_no_route"
            break
        trace.append({"step": str(step), "node": cur, "input": raw_inp, "route": route_kind, "next_node": matched_target})
        cur = matched_target
        if str(node_map[cur].get("type", "prompt")).lower() in _TERMINAL_TYPES:
            status = f"ended_at_{str(node_map[cur].get('type')).lower()}"
            break

    return {
        "final_node": cur,
        "status": status,
        "steps_taken": len(trace),
        "trace": trace,
    }


def render_flow_qa_report(
    audit: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Dialogue Flow QA Report",
) -> dict[str, Any]:
    """Render an audit_dialogue_graph result as Markdown or JSON."""
    if not isinstance(audit, dict):
        raise ValueError("audit must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **audit}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Health Score**: {audit.get('health_score', 0)}/100 | **Passed**: {'Yes' if audit.get('passed') else 'No'}",
        f"- **Unreachable**: {', '.join(audit.get('unreachable_nodes', [])) or 'none'}",
        f"- **Dead Ends**: {', '.join(audit.get('dead_end_nodes', [])) or 'none'}",
        f"- **Trap Loops**: {audit.get('loops', {}).get('trap_loop_count', 0)}",
        f"- **Missing Fallbacks**: {', '.join(audit.get('missing_fallback_nodes', [])) or 'none'}",
    ]
    if audit.get("broken_edges"):
        lines.append("")
        lines.append("## Broken Edges")
        for be in audit["broken_edges"]:
            lines.append(f"- `{be['from']}` -> `{be['target']}` ({be['kind']})")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "audit_dialogue_graph":
            result = audit_dialogue_graph(payload["start"], payload["nodes"])
        elif name == "detect_prompt_loops":
            result = detect_prompt_loops(payload["start"], payload["nodes"])
        elif name == "compute_path_metrics":
            result = compute_path_metrics(payload["start"], payload["nodes"])
        elif name == "simulate_dialogue_path":
            result = simulate_dialogue_path(
                payload["start"],
                payload["nodes"],
                payload["inputs"],
                int(payload.get("max_steps", 20)),
            )
        elif name == "render_flow_qa_report":
            result = render_flow_qa_report(
                payload["audit"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Dialogue Flow QA Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Chatbot/IVR dialogue flow graph validator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
