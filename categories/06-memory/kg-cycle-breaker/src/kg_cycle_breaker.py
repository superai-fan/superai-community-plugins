"""Knowledge-graph hierarchy cycle detector and DAG restorer."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-kg-cycle-breaker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_cycles",
        "description": "Detect self-loops, Tarjan SCCs, and bounded elementary directed cycles in a KG hierarchy.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array", "description": "List of {src, dst, rel, confidence, pinned} objects."},
                "relation_types": {"type": "array", "description": "Optional filter list of relation names."},
                "max_cycles": {"type": "integer", "default": 50},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "compute_feedback_arc_set",
        "description": "Compute a low-cost weighted feedback-arc break set that turns the graph into a DAG.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "relation_types": {"type": "array"},
                "protect_pinned": {"type": "boolean", "default": True},
                "max_cycles_for_scoring": {"type": "integer", "default": 200},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "restore_dag",
        "description": "Remove feedback arcs (computed or provided), verify DAG acyclicity, and return topological layers.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "relation_types": {"type": "array"},
                "remove_edge_ids": {"type": "array"},
                "protect_pinned": {"type": "boolean", "default": True},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "explain_fixes",
        "description": "Generate ontology repair explanations for each feedback-arc break edge.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "relation_types": {"type": "array"},
                "protect_pinned": {"type": "boolean", "default": True},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "audit_hierarchy_health",
        "description": "Compute hierarchy health metrics, SCC breakdown, relation cycle counts, and DAG readiness score.",
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {"type": "array"},
                "relation_types": {"type": "array"},
            },
            "required": ["edges"],
        },
    },
]


def _normalize_edges(edges: Any, relation_types: list[str] | None = None) -> list[dict[str, Any]]:
    if not isinstance(edges, list):
        raise ValueError("edges must be a list of edge objects")
    rel_filter = {str(r) for r in relation_types} if isinstance(relation_types, list) and relation_types else None
    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(edges):
        if not isinstance(raw, dict):
            raise ValueError(f"edges[{idx}] must be an object")
        src = str(raw.get("src", raw.get("subject", ""))).strip()
        dst = str(raw.get("dst", raw.get("object", ""))).strip()
        if not src or not dst:
            raise ValueError(f"edges[{idx}] requires non-empty src and dst")
        rel = str(raw.get("rel", raw.get("predicate", "is_a"))).strip() or "is_a"
        if rel_filter is not None and rel not in rel_filter:
            continue
        edge_id = str(raw.get("id", f"e_{idx}")).strip()
        if edge_id in seen_ids:
            edge_id = f"{edge_id}_{idx}"
        seen_ids.add(edge_id)
        confidence = float(raw.get("confidence", raw.get("weight", 1.0)))
        if confidence < 0.0:
            raise ValueError(f"edges[{idx}].confidence must be >= 0")
        normalized.append({
            "id": edge_id,
            "src": src,
            "dst": dst,
            "rel": rel,
            "confidence": round(confidence, 6),
            "pinned": bool(raw.get("pinned", False)),
            "source": str(raw.get("source", "")),
        })
    return normalized


def _collect_nodes(edges: list[dict[str, Any]]) -> list[str]:
    nodes: set[str] = set()
    for e in edges:
        nodes.add(e["src"])
        nodes.add(e["dst"])
    return sorted(nodes)


def _tarjan_sccs(nodes: list[str], edges: list[dict[str, Any]]) -> list[list[str]]:
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        adj[e["src"]].append(e["dst"])
    for k in adj:
        adj[k] = sorted(set(adj[k]))

    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []

    def strongconnect(node: str) -> None:
        nonlocal index_counter
        indices[node] = index_counter
        lowlink[node] = index_counter
        index_counter += 1
        stack.append(node)
        on_stack.add(node)

        for nxt in adj.get(node, []):
            if nxt not in indices:
                strongconnect(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif nxt in on_stack:
                lowlink[node] = min(lowlink[node], indices[nxt])

        if lowlink[node] == indices[node]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == node:
                    break
            sccs.append(sorted(comp))

    for node in sorted(nodes):
        if node not in indices:
            strongconnect(node)
    sccs.sort(key=lambda c: (-len(c), c[0]))
    return sccs


def _enumerate_cycles(edges: list[dict[str, Any]], max_cycles: int = 50) -> list[dict[str, Any]]:
    """Enumerate bounded elementary directed cycles (including self-loops)."""
    cycles: list[dict[str, Any]] = []
    adj_edges: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in edges:
        if e["src"] == e["dst"]:
            if len(cycles) < max_cycles:
                cycles.append({
                    "nodes": [e["src"], e["src"]],
                    "edge_ids": [e["id"]],
                    "relations": [e["rel"]],
                    "length": 1,
                })
        else:
            adj_edges[e["src"]].append(e)
    for k in adj_edges:
        adj_edges[k].sort(key=lambda x: (x["dst"], x["id"]))

    nodes = _collect_nodes(edges)
    sccs = _tarjan_sccs(nodes, [e for e in edges if e["src"] != e["dst"]])
    node_set_per_scc = [set(c) for c in sccs if len(c) > 1]

    for scc_nodes in node_set_per_scc:
        ordered = sorted(scc_nodes)
        for start_idx, start in enumerate(ordered):
            if len(cycles) >= max_cycles:
                break
            allowed = set(ordered[start_idx:])
            path_nodes = [start]
            path_edges: list[dict[str, Any]] = []
            in_path = {start}

            def dfs(cur: str) -> None:
                if len(cycles) >= max_cycles:
                    return
                for edge in adj_edges.get(cur, []):
                    nxt = edge["dst"]
                    if nxt not in allowed:
                        continue
                    if nxt == start:
                        cycles.append({
                            "nodes": list(path_nodes) + [start],
                            "edge_ids": [pe["id"] for pe in path_edges] + [edge["id"]],
                            "relations": [pe["rel"] for pe in path_edges] + [edge["rel"]],
                            "length": len(path_edges) + 1,
                        })
                        if len(cycles) >= max_cycles:
                            return
                    elif nxt not in in_path:
                        in_path.add(nxt)
                        path_nodes.append(nxt)
                        path_edges.append(edge)
                        dfs(nxt)
                        path_edges.pop()
                        path_nodes.pop()
                        in_path.remove(nxt)

            dfs(start)
    return cycles


def _kahn_topo(nodes: list[str], edges: list[dict[str, Any]]) -> tuple[bool, list[str], dict[str, int]]:
    adj: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = {n: 0 for n in nodes}
    for e in edges:
        adj[e["src"]].append(e["dst"])
        indeg[e["dst"]] = indeg.get(e["dst"], 0) + 1

    queue: deque[str] = deque(sorted(n for n in nodes if indeg.get(n, 0) == 0))
    order: list[str] = []
    depth: dict[str, int] = {n: 0 for n in queue}
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(adj.get(cur, [])):
            if depth.get(nxt, 0) < depth[cur] + 1:
                depth[nxt] = depth[cur] + 1
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    is_dag = len(order) == len(nodes)
    return is_dag, order, depth


def _compute_fas(
    edges: list[dict[str, Any]],
    protect_pinned: bool = True,
    max_cycles_for_scoring: int = 200,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute a weighted feedback arc set guaranteed to yield a DAG."""
    removed: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    for e in edges:
        if e["src"] == e["dst"]:
            removed.append(e)
        else:
            remaining.append(e)

    while True:
        nodes = _collect_nodes(remaining)
        sccs = _tarjan_sccs(nodes, remaining)
        cyclic_sccs = [set(c) for c in sccs if len(c) > 1]
        if not cyclic_sccs:
            break
        # Focus on the first cyclic SCC.
        target_scc = cyclic_sccs[0]
        scc_edges = [e for e in remaining if e["src"] in target_scc and e["dst"] in target_scc]
        cycles = _enumerate_cycles(scc_edges, max_cycles=max_cycles_for_scoring)
        edge_freq: Counter[str] = Counter()
        for cyc in cycles:
            for eid in cyc["edge_ids"]:
                edge_freq[eid] += 1

        def break_cost(edge: dict[str, Any]) -> tuple[int, float, int, str]:
            pin_penalty = 1 if (protect_pinned and edge["pinned"]) else 0
            freq = max(1, edge_freq.get(edge["id"], 0))
            # Lower effective score per cycle hit is preferred for removal.
            eff_cost = edge["confidence"] / float(freq)
            return (pin_penalty, round(eff_cost, 6), -freq, edge["id"])

        victim = min(scc_edges, key=break_cost)
        removed.append(victim)
        remaining = [e for e in remaining if e["id"] != victim["id"]]

    return removed, remaining


def _tool_detect_cycles(args: dict[str, Any]) -> dict[str, Any]:
    edges = _normalize_edges(args.get("edges"), args.get("relation_types"))
    max_cycles = max(1, int(args.get("max_cycles", 50)))
    nodes = _collect_nodes(edges)
    self_loops = [e for e in edges if e["src"] == e["dst"]]
    non_loop = [e for e in edges if e["src"] != e["dst"]]
    sccs = _tarjan_sccs(nodes, non_loop)
    cyclic_sccs = [c for c in sccs if len(c) > 1]
    cycles = _enumerate_cycles(edges, max_cycles=max_cycles)
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "is_dag": len(self_loops) == 0 and len(cyclic_sccs) == 0,
        "self_loop_count": len(self_loops),
        "self_loops": self_loops,
        "cyclic_scc_count": len(cyclic_sccs),
        "cyclic_sccs": cyclic_sccs,
        "cycle_count": len(cycles),
        "cycles": cycles,
    }


def _tool_compute_feedback_arc_set(args: dict[str, Any]) -> dict[str, Any]:
    edges = _normalize_edges(args.get("edges"), args.get("relation_types"))
    protect_pinned = bool(args.get("protect_pinned", True))
    max_cyc = max(10, int(args.get("max_cycles_for_scoring", 200)))
    removed, remaining = _compute_fas(edges, protect_pinned=protect_pinned, max_cycles_for_scoring=max_cyc)
    total_conf = round(sum(e["confidence"] for e in removed), 6)
    pinned_broken = sum(1 for e in removed if e["pinned"])
    is_dag, _, _ = _kahn_topo(_collect_nodes(remaining), remaining)
    return {
        "original_edge_count": len(edges),
        "break_count": len(removed),
        "total_confidence_removed": total_conf,
        "pinned_broken": pinned_broken,
        "verified_dag": is_dag,
        "remove_edge_ids": [e["id"] for e in removed],
        "break_edges": removed,
    }


def _tool_restore_dag(args: dict[str, Any]) -> dict[str, Any]:
    edges = _normalize_edges(args.get("edges"), args.get("relation_types"))
    remove_ids_raw = args.get("remove_edge_ids")
    if isinstance(remove_ids_raw, list):
        remove_set = {str(x) for x in remove_ids_raw}
        removed = [e for e in edges if e["id"] in remove_set]
        remaining = [e for e in edges if e["id"] not in remove_set]
    else:
        protect_pinned = bool(args.get("protect_pinned", True))
        removed, remaining = _compute_fas(edges, protect_pinned=protect_pinned)

    nodes = _collect_nodes(edges)
    is_dag, order, depth = _kahn_topo(nodes, remaining)
    indeg = Counter(e["dst"] for e in remaining)
    outdeg = Counter(e["src"] for e in remaining)
    roots = sorted(n for n in nodes if indeg[n] == 0)
    leaves = sorted(n for n in nodes if outdeg[n] == 0)
    return {
        "is_dag": is_dag,
        "node_count": len(nodes),
        "kept_edge_count": len(remaining),
        "removed_edge_count": len(removed),
        "roots": roots,
        "leaves": leaves,
        "max_depth": max(depth.values(), default=0) if is_dag else None,
        "topological_order": order if is_dag else [],
        "node_depths": depth if is_dag else {},
        "removed_edges": removed,
        "kept_edges": remaining,
    }


def _tool_explain_fixes(args: dict[str, Any]) -> dict[str, Any]:
    edges = _normalize_edges(args.get("edges"), args.get("relation_types"))
    protect_pinned = bool(args.get("protect_pinned", True))
    initial_cycles = _enumerate_cycles(edges, max_cycles=100)
    removed, _ = _compute_fas(edges, protect_pinned=protect_pinned)
    edge_by_id = {e["id"]: e for e in edges}

    explanations: list[dict[str, Any]] = []
    for rem in removed:
        containing = [c for c in initial_cycles if rem["id"] in c["edge_ids"]]
        if rem["src"] == rem["dst"]:
            suggestion = "remove_self_loop"
            rationale = f"Node '{rem['src']}' links to itself via '{rem['rel']}', violating DAG irreflexivity."
        else:
            peer_rels = {r for c in containing for r in c["relations"]}
            avg_peer_conf = 0.0
            peer_confs = [
                edge_by_id[eid]["confidence"]
                for c in containing
                for eid in c["edge_ids"]
                if eid != rem["id"] and eid in edge_by_id
            ]
            if peer_confs:
                avg_peer_conf = round(sum(peer_confs) / len(peer_confs), 4)
            if rem["pinned"]:
                suggestion = "human_review"
                rationale = f"Pinned edge '{rem['id']}' was required to break {len(containing)} cycle(s); review ontology rules."
            elif len(peer_rels) > 1:
                suggestion = "change_relation"
                rationale = f"Mixed relations {sorted(peer_rels)} participate in cycle; clarify '{rem['rel']}' semantics or split relation type."
            elif avg_peer_conf and rem["confidence"] < avg_peer_conf * 0.75:
                suggestion = "remove_low_confidence_edge"
                rationale = f"Edge confidence ({rem['confidence']}) is well below peer average ({avg_peer_conf}); likely extraction noise."
            else:
                suggestion = "reverse_direction"
                rationale = f"Comparable confidence to cycle peers ({avg_peer_conf}); verify whether '{rem['dst']} -> {rem['src']}' was intended."
        explanations.append({
            "edge_id": rem["id"],
            "src": rem["src"],
            "dst": rem["dst"],
            "rel": rem["rel"],
            "confidence": rem["confidence"],
            "cycles_broken": len(containing),
            "suggested_action": suggestion,
            "rationale": rationale,
        })
    return {
        "total_cycles_analyzed": len(initial_cycles),
        "fix_count": len(explanations),
        "explanations": explanations,
    }


def _tool_audit_hierarchy_health(args: dict[str, Any]) -> dict[str, Any]:
    edges = _normalize_edges(args.get("edges"), args.get("relation_types"))
    nodes = _collect_nodes(edges)
    self_loops = [e for e in edges if e["src"] == e["dst"]]
    non_loop = [e for e in edges if e["src"] != e["dst"]]
    sccs = _tarjan_sccs(nodes, non_loop)
    cyclic_sccs = [c for c in sccs if len(c) > 1]
    cycles = _enumerate_cycles(edges, max_cycles=100)
    removed, remaining = _compute_fas(edges)
    is_dag_after, _, depths = _kahn_topo(nodes, remaining)

    rel_cycle_hits: Counter[str] = Counter()
    for cyc in cycles:
        for rel in set(cyc["relations"]):
            rel_cycle_hits[rel] += 1
    nodes_in_cycles = {n for c in cyclic_sccs for n in c} | {e["src"] for e in self_loops}
    cycle_node_ratio = round(len(nodes_in_cycles) / len(nodes), 4) if nodes else 0.0
    break_ratio = round(len(removed) / len(edges), 4) if edges else 0.0
    readiness = round(max(0.0, 100.0 * (1.0 - 0.6 * cycle_node_ratio - 0.4 * break_ratio)), 2)

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "is_currently_dag": len(self_loops) == 0 and len(cyclic_sccs) == 0,
        "self_loop_count": len(self_loops),
        "scc_count": len(sccs),
        "cyclic_scc_count": len(cyclic_sccs),
        "nodes_in_cycles": len(nodes_in_cycles),
        "minimal_break_estimate": len(removed),
        "relation_cycle_counts": dict(sorted(rel_cycle_hits.items())),
        "restored_dag_verified": is_dag_after,
        "restored_max_depth": max(depths.values(), default=0) if is_dag_after else 0,
        "dag_readiness_score": readiness,
    }


_HANDLERS = {
    "detect_cycles": _tool_detect_cycles,
    "compute_feedback_arc_set": _tool_compute_feedback_arc_set,
    "restore_dag": _tool_restore_dag,
    "explain_fixes": _tool_explain_fixes,
    "audit_hierarchy_health": _tool_audit_hierarchy_health,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KG Cycle Breaker CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
