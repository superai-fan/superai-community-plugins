"""Stateful multi-agent graph compiler, validator, simulator, and Mermaid renderer."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import copy
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-graph-router"

SUPPORTED_OPERATORS = frozenset(
    {"eq", "ne", "gt", "gte", "lt", "lte", "in", "contains", "exists", "truthy", "default"}
)
VALID_NODE_TYPES = frozenset({"agent", "router", "tool", "human", "terminal"})
DEFAULT_MAX_HOPS = 25

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_graph",
        "description": "Validate a stateful multi-agent graph for structural errors, orphans, dead ends, cycles, and routing edge issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object", "description": "Graph definition with entry, nodes, edges, and optional max_hops."},
                "strict": {"type": "boolean", "description": "Treat warnings as validation failures when true.", "default": False},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "simulate_graph",
        "description": "Deterministically simulate graph execution with declarative conditions, state updates, and checkpoint resume.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object", "description": "Graph definition."},
                "initial_state": {"type": "object", "description": "Starting state dictionary."},
                "max_hops": {"type": "integer", "description": "Override maximum transition hops."},
                "checkpoint_interval": {"type": "integer", "description": "Save a checkpoint every N steps.", "default": 1},
                "checkpoint": {"type": "object", "description": "Optional checkpoint object to resume execution from."},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "render_mermaid",
        "description": "Render a graph definition and optional simulation trace as a Mermaid flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object", "description": "Graph definition."},
                "direction": {"type": "string", "enum": ["TD", "LR", "BT", "RL"], "default": "TD"},
                "trace": {"type": "array", "items": {"type": "object"}, "description": "Optional simulation trace steps to highlight."},
                "group_by": {"type": "string", "description": "Optional node field name used for subgraphs.", "default": "group"},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "compute_graph_metrics",
        "description": "Compute reachability, shortest paths, sink SCC traps, hotspots, and dominators for a graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object", "description": "Graph definition."},
            },
            "required": ["graph"],
        },
    },
]


def _fingerprint_state(state: dict[str, Any]) -> str:
    payload = json.dumps(state, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _normalize_graph(graph: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(graph, dict):
        raise ValueError("graph must be an object")
    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges", [])
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("graph.nodes must be a non-empty list")
    if not isinstance(raw_edges, list):
        raise ValueError("graph.edges must be a list")

    nodes: list[dict[str, Any]] = []
    for item in raw_nodes:
        if isinstance(item, str):
            nodes.append({"id": item, "label": item, "type": "agent"})
        elif isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
            node_copy = copy.deepcopy(item)
            node_copy.setdefault("label", node_copy["id"])
            node_copy.setdefault("type", "agent")
            nodes.append(node_copy)
        else:
            raise ValueError(f"invalid node definition: {item!r}")

    edges: list[dict[str, Any]] = []
    for edge in raw_edges:
        if not isinstance(edge, dict):
            raise ValueError(f"invalid edge definition: {edge!r}")
        source = edge.get("source")
        target = edge.get("target")
        if not isinstance(source, str) or not isinstance(target, str):
            raise ValueError(f"edge must have string source and target: {edge!r}")
        edges.append(copy.deepcopy(edge))

    entry = graph.get("entry")
    if entry is None:
        entry = nodes[0]["id"]
    if not isinstance(entry, str) or not entry.strip():
        raise ValueError("graph.entry must be a non-empty string")

    max_hops = graph.get("max_hops", DEFAULT_MAX_HOPS)
    if not isinstance(max_hops, int) or isinstance(max_hops, bool) or max_hops < 1:
        raise ValueError("graph.max_hops must be a positive integer")

    return {
        "entry": entry,
        "nodes": nodes,
        "edges": edges,
        "max_hops": max_hops,
        "name": str(graph.get("name", "agent_workflow")),
    }


def _build_adjacency(
    nodes: list[dict[str, Any]], edges: list[dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, list[str]]]:
    node_map: dict[str, dict[str, Any]] = {}
    for node in nodes:
        node_map.setdefault(node["id"], node)
    outgoing: dict[str, list[dict[str, Any]]] = {nid: [] for nid in node_map}
    reverse_adj: dict[str, list[str]] = {nid: [] for nid in node_map}
    for edge in edges:
        src = edge["source"]
        dst = edge["target"]
        if src in node_map and dst in node_map:
            outgoing[src].append(edge)
            reverse_adj[dst].append(src)
    return node_map, outgoing, reverse_adj


def _tarjan_sccs(node_ids: list[str], outgoing: dict[str, list[dict[str, Any]]]) -> list[list[str]]:
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strongconnect(nid: str) -> None:
        nonlocal index_counter
        indices[nid] = index_counter
        lowlink[nid] = index_counter
        index_counter += 1
        stack.append(nid)
        on_stack.add(nid)

        for edge in outgoing.get(nid, []):
            target = edge["target"]
            if target not in indices:
                strongconnect(target)
                lowlink[nid] = min(lowlink[nid], lowlink[target])
            elif target in on_stack:
                lowlink[nid] = min(lowlink[nid], indices[target])

        if lowlink[nid] == indices[nid]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == nid:
                    break
            sccs.append(sorted(component))

    for nid in sorted(node_ids):
        if nid not in indices:
            strongconnect(nid)
    return sccs


def _bfs_reachable(start: str, adjacency: dict[str, list[str]]) -> dict[str, int]:
    if start not in adjacency:
        return {}
    distances = {start: 0}
    queue: deque[str] = deque([start])
    while queue:
        current = queue.popleft()
        for nxt in adjacency[current]:
            if nxt not in distances:
                distances[nxt] = distances[current] + 1
                queue.append(nxt)
    return distances


def _validate_condition_spec(condition: Any) -> list[str]:
    issues: list[str] = []
    if condition is None or isinstance(condition, bool):
        return issues
    if isinstance(condition, str):
        stripped = condition.strip().lower()
        if stripped in {"default", "else", "always"}:
            return issues
        issues.append(f"string condition '{condition}' must be 'default', 'else', or 'always'")
        return issues
    if not isinstance(condition, dict):
        issues.append(f"unsupported condition type: {type(condition).__name__}")
        return issues

    if "and" in condition:
        sub = condition["and"]
        if not isinstance(sub, list) or not sub:
            issues.append("'and' condition must be a non-empty list")
        else:
            for item in sub:
                issues.extend(_validate_condition_spec(item))
        return issues
    if "or" in condition:
        sub = condition["or"]
        if not isinstance(sub, list) or not sub:
            issues.append("'or' condition must be a non-empty list")
        else:
            for item in sub:
                issues.extend(_validate_condition_spec(item))
        return issues
    if "not" in condition:
        issues.extend(_validate_condition_spec(condition["not"]))
        return issues

    op = condition.get("op")
    if op not in SUPPORTED_OPERATORS:
        issues.append(f"unsupported condition operator: {op!r}")
        return issues
    if op != "default" and not isinstance(condition.get("field"), str):
        issues.append(f"condition operator '{op}' requires a string 'field'")
    if op in {"eq", "ne", "gt", "gte", "lt", "lte", "in", "contains"} and "value" not in condition:
        issues.append(f"condition operator '{op}' requires a 'value'")
    return issues


def _get_field(state: dict[str, Any], field_path: str) -> tuple[bool, Any]:
    parts = [part for part in field_path.split(".") if part]
    current: Any = state
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


def _is_default_edge(edge: dict[str, Any]) -> bool:
    cond = edge.get("condition")
    if cond is None:
        return True
    if isinstance(cond, str) and cond.strip().lower() in {"default", "else", "always"}:
        return True
    if isinstance(cond, dict) and cond.get("op") == "default":
        return True
    return False


def _matches_condition(condition: Any, state: dict[str, Any]) -> bool:
    if condition is None:
        return True
    if isinstance(condition, bool):
        return condition
    if isinstance(condition, str):
        return condition.strip().lower() in {"default", "else", "always"}
    if not isinstance(condition, dict):
        return False
    if "and" in condition:
        return all(_matches_condition(item, state) for item in condition["and"])
    if "or" in condition:
        return any(_matches_condition(item, state) for item in condition["or"])
    if "not" in condition:
        return not _matches_condition(condition["not"], state)

    op = condition.get("op")
    if op == "default":
        return True
    field = condition.get("field", "")
    exists, actual = _get_field(state, field)
    expected = condition.get("value")

    if op == "exists":
        return exists
    if op == "truthy":
        return bool(actual) if exists else False
    if not exists:
        return False
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "gt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual > expected
    if op == "gte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual >= expected
    if op == "lt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual < expected
    if op == "lte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual <= expected
    if op == "in":
        return isinstance(expected, (list, tuple, set, str)) and actual in expected
    if op == "contains":
        if isinstance(actual, (list, tuple, set)):
            return expected in actual
        if isinstance(actual, str):
            return str(expected) in actual
        if isinstance(actual, dict):
            return expected in actual
    return False


def _apply_state_updates(state: dict[str, Any], updates: Any) -> dict[str, Any]:
    new_state = copy.deepcopy(state)
    if not isinstance(updates, dict):
        return new_state
    for key, value in updates.items():
        if isinstance(value, dict) and "$op" in value:
            op = value["$op"]
            if op == "inc":
                delta = value.get("value", 1)
                current = new_state.get(key, 0)
                if isinstance(current, (int, float)) and isinstance(delta, (int, float)):
                    new_state[key] = current + delta
            elif op == "append":
                current = new_state.get(key)
                if not isinstance(current, list):
                    current = []
                current.append(copy.deepcopy(value.get("value")))
                new_state[key] = current
            elif op == "delete":
                new_state.pop(key, None)
            elif op == "set":
                new_state[key] = copy.deepcopy(value.get("value"))
        else:
            new_state[key] = copy.deepcopy(value)
    return new_state


def _topological_sort(
    node_ids: list[str], outgoing: dict[str, list[dict[str, Any]]]
) -> list[str] | None:
    indegree = {nid: 0 for nid in node_ids}
    for src, edges in outgoing.items():
        if src not in indegree:
            continue
        for edge in edges:
            dst = edge["target"]
            if dst in indegree:
                indegree[dst] += 1
    queue: deque[str] = deque(sorted(nid for nid, deg in indegree.items() if deg == 0))
    order: list[str] = []
    while queue:
        current = queue.popleft()
        order.append(current)
        for edge in outgoing.get(current, []):
            dst = edge["target"]
            indegree[dst] -= 1
            if indegree[dst] == 0:
                queue.append(dst)
    return order if len(order) == len(node_ids) else None


def _longest_dag_path(
    order: list[str], outgoing: dict[str, list[dict[str, Any]]], entry: str
) -> int:
    dist = {nid: -1 for nid in order}
    if entry not in dist:
        return 0
    dist[entry] = 0
    for nid in order:
        if dist[nid] < 0:
            continue
        for edge in outgoing.get(nid, []):
            dst = edge["target"]
            if dist[nid] + 1 > dist[dst]:
                dist[dst] = dist[nid] + 1
    return max(dist.values())


def _is_terminal(node: dict[str, Any]) -> bool:
    return node.get("type") == "terminal" or bool(node.get("terminal"))


def validate_graph(graph: dict[str, Any], strict: bool = False) -> dict[str, Any]:
    """Validate structural integrity, reachability, cycles, and routing conditions."""
    norm = _normalize_graph(graph)
    nodes = norm["nodes"]
    edges = norm["edges"]
    entry = norm["entry"]
    max_hops = norm["max_hops"]

    diagnostics: list[dict[str, Any]] = []

    def add_diag(severity: str, code: str, message: str, node: str | None = None) -> None:
        item: dict[str, Any] = {"severity": severity, "code": code, "message": message}
        if node is not None:
            item["node"] = node
        diagnostics.append(item)

    seen_ids: set[str] = set()
    for node in nodes:
        nid = node["id"]
        if nid in seen_ids:
            add_diag("error", "DUPLICATE_NODE", f"Duplicate node id '{nid}'", nid)
        seen_ids.add(nid)
        ntype = node.get("type", "agent")
        if ntype not in VALID_NODE_TYPES:
            add_diag("warning", "UNKNOWN_NODE_TYPE", f"Node '{nid}' uses non-standard type '{ntype}'", nid)

    node_map, outgoing, _ = _build_adjacency(nodes, edges)
    node_ids = sorted(node_map.keys())

    if entry not in node_map:
        add_diag("error", "MISSING_ENTRY", f"Entry node '{entry}' does not exist", entry)

    terminals = [nid for nid, node in node_map.items() if _is_terminal(node)]
    if not terminals:
        add_diag("warning", "NO_TERMINAL_NODE", "Graph has no node marked as terminal")

    for edge in edges:
        src, dst = edge["source"], edge["target"]
        if src not in node_map:
            add_diag("error", "MISSING_EDGE_SOURCE", f"Edge references missing source '{src}'", src)
        if dst not in node_map:
            add_diag("error", "MISSING_EDGE_TARGET", f"Edge references missing target '{dst}'", dst)
        if src == dst and src in node_map:
            add_diag("warning", "SELF_LOOP", f"Node '{src}' has a self-loop edge", src)
        for issue in _validate_condition_spec(edge.get("condition")):
            add_diag("error", "INVALID_CONDITION", f"Edge '{src}'->'{dst}': {issue}", src)

    forward_adj = {nid: [e["target"] for e in outgoing[nid]] for nid in node_ids}
    reachable = _bfs_reachable(entry, forward_adj) if entry in node_map else {}
    orphans = [nid for nid in node_ids if nid not in reachable]
    for nid in orphans:
        add_diag("warning", "ORPHAN_NODE", f"Node '{nid}' is unreachable from entry '{entry}'", nid)

    dead_ends: list[str] = []
    for nid in node_ids:
        if not outgoing[nid] and not _is_terminal(node_map[nid]):
            dead_ends.append(nid)
            add_diag("error", "DEAD_END_NODE", f"Non-terminal node '{nid}' has no outgoing edges", nid)
        if outgoing[nid] and _is_terminal(node_map[nid]):
            add_diag("warning", "TERMINAL_WITH_OUTGOING", f"Terminal node '{nid}' has outgoing edges", nid)

    for nid in node_ids:
        edges_out = outgoing[nid]
        if len(edges_out) <= 1:
            continue
        defaults = [e for e in edges_out if _is_default_edge(e)]
        conditional = [e for e in edges_out if not _is_default_edge(e)]
        if conditional and not defaults:
            add_diag(
                "warning",
                "MISSING_DEFAULT_BRANCH",
                f"Node '{nid}' has conditional edges without a default fallback",
                nid,
            )
        if len(defaults) > 1:
            add_diag(
                "warning",
                "MULTIPLE_DEFAULT_BRANCHES",
                f"Node '{nid}' defines {len(defaults)} unconditional/default edges",
                nid,
            )

    sccs = _tarjan_sccs(node_ids, outgoing)
    cycles: list[dict[str, Any]] = []
    for comp in sccs:
        has_self_loop = len(comp) == 1 and any(e["target"] == comp[0] for e in outgoing[comp[0]])
        if len(comp) > 1 or has_self_loop:
            comp_set = set(comp)
            has_exit = any(e["target"] not in comp_set for nid in comp for e in outgoing[nid])
            has_bound = any(
                isinstance(node_map[nid].get("max_visits"), int) and node_map[nid]["max_visits"] > 0
                for nid in comp
            )
            cycles.append({"nodes": comp, "bounded": has_bound, "has_exit": has_exit})
            if not has_exit:
                add_diag("error", "TRAP_CYCLE", f"Cycle {comp} has no exit edge", comp[0])
            elif not has_bound:
                add_diag("warning", "UNBOUNDED_CYCLE", f"Cycle {comp} lacks per-node max_visits bound", comp[0])

    topo_order = _topological_sort(node_ids, outgoing)
    longest_path = _longest_dag_path(topo_order, outgoing, entry) if topo_order is not None else None
    if longest_path is not None and longest_path > max_hops:
        add_diag(
            "warning",
            "MAX_HOPS_TOO_LOW",
            f"Longest acyclic path ({longest_path}) exceeds max_hops ({max_hops})",
        )

    errors = sum(1 for d in diagnostics if d["severity"] == "error")
    warnings = sum(1 for d in diagnostics if d["severity"] == "warning")
    valid = errors == 0 and (not strict or warnings == 0)
    cyclomatic = len(edges) - len(node_map) + 2

    return {
        "plugin_id": PLUGIN_ID,
        "graph_name": norm["name"],
        "valid": valid,
        "summary": {
            "node_count": len(node_map),
            "edge_count": len(edges),
            "terminal_nodes": sorted(terminals),
            "orphan_nodes": orphans,
            "dead_end_nodes": dead_ends,
            "cycle_count": len(cycles),
            "is_dag": topo_order is not None,
            "longest_acyclic_path": longest_path,
            "max_hops": max_hops,
            "cyclomatic_complexity": max(1, cyclomatic),
            "errors": errors,
            "warnings": warnings,
        },
        "topological_order": topo_order,
        "cycles": cycles,
        "diagnostics": diagnostics,
    }


def _select_next_edge(edges: list[dict[str, Any]], state: dict[str, Any]) -> dict[str, Any] | None:
    conditional = [e for e in edges if not _is_default_edge(e)]
    defaults = [e for e in edges if _is_default_edge(e)]
    conditional_sorted = sorted(conditional, key=lambda e: (-int(e.get("priority", 0)), str(e["target"])))
    for edge in conditional_sorted:
        if _matches_condition(edge.get("condition"), state):
            return edge
    if defaults:
        return sorted(defaults, key=lambda e: (-int(e.get("priority", 0)), str(e["target"])))[0]
    return None


def simulate_graph(
    graph: dict[str, Any],
    initial_state: dict[str, Any] | None = None,
    max_hops: int | None = None,
    checkpoint_interval: int = 1,
    checkpoint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically execute a stateful graph with checkpointing support."""
    norm = _normalize_graph(graph)
    node_map, outgoing, _ = _build_adjacency(norm["nodes"], norm["edges"])
    hop_limit = norm["max_hops"] if max_hops is None else max_hops
    if not isinstance(hop_limit, int) or isinstance(hop_limit, bool) or hop_limit < 1:
        raise ValueError("max_hops must be a positive integer")
    if not isinstance(checkpoint_interval, int) or isinstance(checkpoint_interval, bool) or checkpoint_interval < 1:
        raise ValueError("checkpoint_interval must be a positive integer")

    if checkpoint is not None:
        if not isinstance(checkpoint, dict) or checkpoint.get("node") not in node_map:
            raise ValueError("checkpoint must contain a valid 'node' id")
        current = str(checkpoint["node"])
        state = copy.deepcopy(checkpoint.get("state", {}))
        hop = int(checkpoint.get("hop", 0))
        visit_counts: dict[str, int] = {str(k): int(v) for k, v in checkpoint.get("visit_counts", {}).items()}
        resumed_from = current
    else:
        current = norm["entry"]
        if current not in node_map:
            raise ValueError(f"entry node '{current}' not found in graph")
        state = copy.deepcopy(initial_state or {})
        hop = 0
        visit_counts = {}
        resumed_from = None

    trace: list[dict[str, Any]] = []
    checkpoints: list[dict[str, Any]] = []
    stop_reason = "running"

    def make_checkpoint(node_id: str, step_hop: int) -> dict[str, Any]:
        return {
            "node": node_id,
            "hop": step_hop,
            "state": copy.deepcopy(state),
            "visit_counts": dict(visit_counts),
            "state_hash": _fingerprint_state(state),
        }

    while True:
        node = node_map[current]
        visit_counts[current] = visit_counts.get(current, 0) + 1
        max_visits = node.get("max_visits")
        if isinstance(max_visits, int) and max_visits > 0 and visit_counts[current] > max_visits:
            stop_reason = "max_visits_exceeded"
            checkpoints.append(make_checkpoint(current, hop))
            break

        state = _apply_state_updates(state, node.get("state_updates"))
        step_record: dict[str, Any] = {
            "hop": hop,
            "node": current,
            "visit": visit_counts[current],
            "state_hash": _fingerprint_state(state),
            "edge_taken": None,
        }

        if _is_terminal(node):
            trace.append(step_record)
            checkpoints.append(make_checkpoint(current, hop))
            stop_reason = "terminal"
            break

        edges_out = outgoing[current]
        if not edges_out:
            trace.append(step_record)
            checkpoints.append(make_checkpoint(current, hop))
            stop_reason = "dead_end"
            break

        if hop >= hop_limit:
            trace.append(step_record)
            checkpoints.append(make_checkpoint(current, hop))
            stop_reason = "max_hops_exceeded"
            break

        chosen = _select_next_edge(edges_out, state)
        if chosen is None:
            trace.append(step_record)
            checkpoints.append(make_checkpoint(current, hop))
            stop_reason = "no_matching_edge"
            break

        state = _apply_state_updates(state, chosen.get("state_updates"))
        step_record["edge_taken"] = {"source": current, "target": chosen["target"], "label": chosen.get("label")}
        trace.append(step_record)

        if hop % checkpoint_interval == 0:
            checkpoints.append(make_checkpoint(chosen["target"], hop + 1))

        current = chosen["target"]
        hop += 1

    return {
        "plugin_id": PLUGIN_ID,
        "status": "completed" if stop_reason == "terminal" else "halted",
        "stop_reason": stop_reason,
        "resumed_from": resumed_from,
        "final_node": current,
        "total_hops": hop,
        "final_state": state,
        "final_state_hash": _fingerprint_state(state),
        "visit_counts": visit_counts,
        "trace": trace,
        "checkpoints": checkpoints,
    }


def _mermaid_safe_id(node_id: str) -> str:
    chars = [ch if (ch.isalnum() or ch == "_") else "_" for ch in node_id]
    safe = "".join(chars)
    if not safe or safe[0].isdigit():
        safe = f"n_{safe}"
    return safe


def _mermaid_label(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ").strip()


def _format_node_shape(safe_id: str, label: str, node: dict[str, Any], is_entry: bool) -> str:
    escaped = _mermaid_label(label)
    if _is_terminal(node):
        return f'{safe_id}(("{escaped}"))'
    if is_entry:
        return f'{safe_id}(["{escaped}"])'
    if node.get("type") == "router":
        return f'{safe_id}{{"{escaped}"}}'
    return f'{safe_id}["{escaped}"]'


def render_mermaid(
    graph: dict[str, Any],
    direction: str = "TD",
    trace: list[dict[str, Any]] | None = None,
    group_by: str = "group",
) -> dict[str, Any]:
    """Render the graph and optional trace overlay as a Mermaid flowchart."""
    norm = _normalize_graph(graph)
    if direction not in {"TD", "LR", "BT", "RL"}:
        raise ValueError("direction must be one of TD, LR, BT, RL")

    node_map, _, _ = _build_adjacency(norm["nodes"], norm["edges"])
    id_map = {nid: _mermaid_safe_id(nid) for nid in node_map}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    ungrouped: list[dict[str, Any]] = []
    for node in node_map.values():
        grp = node.get(group_by)
        if isinstance(grp, str) and grp.strip():
            groups[grp.strip()].append(node)
        else:
            ungrouped.append(node)

    lines = [f"flowchart {direction}"]
    for node in ungrouped:
        nid = node["id"]
        shape = _format_node_shape(id_map[nid], str(node.get("label", nid)), node, nid == norm["entry"])
        lines.append(f"    {shape}")

    for grp_name in sorted(groups.keys()):
        lines.append(f'    subgraph {_mermaid_safe_id(grp_name)}["{_mermaid_label(grp_name)}"]')
        for node in groups[grp_name]:
            nid = node["id"]
            shape = _format_node_shape(id_map[nid], str(node.get("label", nid)), node, nid == norm["entry"])
            lines.append(f"        {shape}")
        lines.append("    end")

    traced_edges: set[tuple[str, str]] = set()
    visited_nodes: set[str] = set()
    if trace:
        for step in trace:
            if isinstance(step.get("node"), str):
                visited_nodes.add(step["node"])
            taken = step.get("edge_taken")
            if isinstance(taken, dict) and isinstance(taken.get("source"), str) and isinstance(taken.get("target"), str):
                traced_edges.add((taken["source"], taken["target"]))

    highlighted_indices: list[int] = []
    edge_index = 0
    for edge in norm["edges"]:
        src, dst = edge["source"], edge["target"]
        if src not in id_map or dst not in id_map:
            continue
        label = edge.get("label")
        if not label and _is_default_edge(edge) and edge.get("condition") is not None:
            label = "default"
        if label:
            lines.append(f'    {id_map[src]} -->|"{_mermaid_label(str(label))}"| {id_map[dst]}')
        else:
            lines.append(f"    {id_map[src]} --> {id_map[dst]}")
        if (src, dst) in traced_edges:
            highlighted_indices.append(edge_index)
        edge_index += 1

    if visited_nodes:
        lines.append("    classDef visited fill:#e0f2fe,stroke:#0284c7,stroke-width:2px;")
        visited_ids = [id_map[nid] for nid in sorted(visited_nodes) if nid in id_map]
        if visited_ids:
            lines.append(f"    class {','.join(visited_ids)} visited;")
    for idx in highlighted_indices:
        lines.append(f"    linkStyle {idx} stroke:#0284c7,stroke-width:2px;")

    mermaid_text = "\n".join(lines)
    return {
        "plugin_id": PLUGIN_ID,
        "direction": direction,
        "node_count": len(node_map),
        "edge_count": edge_index,
        "highlighted_edges": len(highlighted_indices),
        "mermaid": mermaid_text,
    }


def _compute_dominators(
    entry: str, reachable_nodes: set[str], reverse_adj: dict[str, list[str]]
) -> dict[str, list[str]]:
    if entry not in reachable_nodes:
        return {}
    doms: dict[str, set[str]] = {nid: set(reachable_nodes) for nid in reachable_nodes}
    doms[entry] = {entry}
    changed = True
    while changed:
        changed = False
        for nid in sorted(reachable_nodes):
            if nid == entry:
                continue
            preds = [p for p in reverse_adj.get(nid, []) if p in reachable_nodes]
            if not preds:
                continue
            new_dom = set.intersection(*(doms[p] for p in preds)) | {nid}
            if new_dom != doms[nid]:
                doms[nid] = new_dom
                changed = True
    return {nid: sorted(vals) for nid, vals in sorted(doms.items())}


def compute_graph_metrics(graph: dict[str, Any]) -> dict[str, Any]:
    """Compute structural metrics, shortest paths, sink SCC traps, and dominators."""
    norm = _normalize_graph(graph)
    node_map, outgoing, reverse_adj = _build_adjacency(norm["nodes"], norm["edges"])
    node_ids = sorted(node_map.keys())
    entry = norm["entry"]

    forward_adj = {nid: [e["target"] for e in outgoing[nid]] for nid in node_ids}
    distances = _bfs_reachable(entry, forward_adj) if entry in node_map else {}
    terminals = sorted(nid for nid, node in node_map.items() if _is_terminal(node))

    can_reach_terminal: set[str] = set()
    for term in terminals:
        can_reach_terminal.update(_bfs_reachable(term, reverse_adj).keys())

    sccs = _tarjan_sccs(node_ids, outgoing)
    sink_traps = []
    for comp in sccs:
        comp_set = set(comp)
        if any(_is_terminal(node_map[nid]) for nid in comp):
            continue
        exits = [e["target"] for nid in comp for e in outgoing[nid] if e["target"] not in comp_set]
        if not exits and (len(comp) > 1 or any(e["target"] == comp[0] for e in outgoing[comp[0]])):
            sink_traps.append(comp)

    in_deg = {nid: len(reverse_adj[nid]) for nid in node_ids}
    out_deg = {nid: len(outgoing[nid]) for nid in node_ids}
    avg_out = round(sum(out_deg.values()) / len(node_ids), 3) if node_ids else 0.0
    max_fan_in = max(in_deg.values(), default=0)
    max_fan_out = max(out_deg.values(), default=0)

    dominators = _compute_dominators(entry, set(distances.keys()), reverse_adj)
    unreachable_from_entry = sorted(set(node_ids) - set(distances.keys()))
    cannot_exit = sorted(set(distances.keys()) - can_reach_terminal)

    risk_score = min(
        100,
        len(sink_traps) * 30
        + len(cannot_exit) * 10
        + len(unreachable_from_entry) * 8
        + (10 if max_fan_out >= 5 else 0),
    )

    recommendations: list[str] = []
    if sink_traps:
        recommendations.append("Add explicit exit/escalation edges to break sink SCC trap cycles.")
    if cannot_exit:
        recommendations.append("Ensure every reachable node has a path to at least one terminal node.")
    if unreachable_from_entry:
        recommendations.append("Remove or connect orphan nodes unreachable from the entry node.")
    if max_fan_out >= 5:
        recommendations.append("Split high fan-out router nodes into hierarchical sub-routers.")

    return {
        "plugin_id": PLUGIN_ID,
        "entry": entry,
        "shortest_hops_from_entry": distances,
        "terminal_distances": {t: distances[t] for t in terminals if t in distances},
        "unreachable_nodes": unreachable_from_entry,
        "nodes_without_terminal_path": cannot_exit,
        "sink_scc_traps": sink_traps,
        "degree_stats": {
            "in_degree": in_deg,
            "out_degree": out_deg,
            "avg_branching_factor": avg_out,
            "max_fan_in": max_fan_in,
            "max_fan_out": max_fan_out,
        },
        "dominators": dominators,
        "structural_risk_score": risk_score,
        "recommendations": recommendations,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_graph":
        return validate_graph(graph=args["graph"], strict=bool(args.get("strict", False)))
    if name == "simulate_graph":
        return simulate_graph(
            graph=args["graph"],
            initial_state=args.get("initial_state"),
            max_hops=args.get("max_hops"),
            checkpoint_interval=int(args.get("checkpoint_interval", 1)),
            checkpoint=args.get("checkpoint"),
        )
    if name == "render_mermaid":
        return render_mermaid(
            graph=args["graph"],
            direction=str(args.get("direction", "TD")),
            trace=args.get("trace"),
            group_by=str(args.get("group_by", "group")),
        )
    if name == "compute_graph_metrics":
        return compute_graph_metrics(graph=args["graph"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Stateful Multi-Agent Graph Compiler CLI")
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
