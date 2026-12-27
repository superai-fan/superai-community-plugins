"""Offline multi-agent delegation contract validator."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-handoff-spec"

_TYPE_CHECKERS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_handoff_graph",
        "description": "Validate multi-agent handoff topology for reachability, dead ends, cycles, and terminal paths.",
        "inputSchema": {
            "type": "object",
            "required": ["spec"],
            "properties": {"spec": {"type": "object"}},
        },
    },
    {
        "name": "check_handoff_step",
        "description": "Enforce allowed handoff edges, payload schema, forbidden keys, and loop-depth caps.",
        "inputSchema": {
            "type": "object",
            "required": ["spec", "from_agent", "to_agent", "payload"],
            "properties": {
                "spec": {"type": "object"},
                "from_agent": {"type": "string"},
                "to_agent": {"type": "string"},
                "payload": {"type": "object"},
                "depth": {"type": "integer", "default": 1},
                "edge_visits": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "simulate_delegation_path",
        "description": "Replay a multi-hop delegation trace against contract rules and detect loops or violations.",
        "inputSchema": {
            "type": "object",
            "required": ["spec", "trace"],
            "properties": {
                "spec": {"type": "object"},
                "trace": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "audit_escalation_coverage",
        "description": "Verify that every non-terminal agent can reach an escalation target within hop limits.",
        "inputSchema": {
            "type": "object",
            "required": ["spec"],
            "properties": {
                "spec": {"type": "object"},
                "max_escalation_hops": {"type": "integer", "default": 3},
            },
        },
    },
]


def _parse_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("'spec' must be a JSON object.")
    raw_edges = spec.get("edges")
    if not isinstance(raw_edges, list) or not raw_edges:
        raise ValueError("'spec.edges' must be a non-empty array.")

    agents: set[str] = set()
    for item in spec.get("agents", []):
        aid = item.get("id") if isinstance(item, dict) else item
        if str(aid).strip():
            agents.add(str(aid).strip())

    edges: list[dict[str, Any]] = []
    edge_map: dict[tuple[str, str], dict[str, Any]] = {}
    for idx, raw in enumerate(raw_edges):
        if not isinstance(raw, dict):
            raise ValueError(f"Edge at index {idx} must be an object.")
        src = str(raw.get("from", "")).strip()
        dst = str(raw.get("to", "")).strip()
        if not src or not dst:
            raise ValueError(f"Edge at index {idx} must define non-empty 'from' and 'to'.")
        edge_map[(src, dst)] = raw
        edges.append(raw)

    if not agents:
        for edge in edges:
            agents.add(str(edge["from"]).strip())
            agents.add(str(edge["to"]).strip())

    entry = str(spec.get("entry_agent", "")).strip() or None
    terminals = {str(v).strip() for v in spec.get("terminal_agents", []) if str(v).strip()}
    escalations = {str(v).strip() for v in spec.get("escalation_agents", []) if str(v).strip()}
    max_depth = int(spec.get("max_depth", 6))
    if max_depth < 1:
        raise ValueError("'spec.max_depth' must be >= 1.")

    return {
        "agents": sorted(agents),
        "edges": edges,
        "edge_map": edge_map,
        "entry_agent": entry,
        "terminal_agents": sorted(terminals),
        "escalation_agents": sorted(escalations),
        "max_depth": max_depth,
    }


def _adjacency(edges: list[dict[str, Any]]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    fwd: dict[str, set[str]] = {}
    rev: dict[str, set[str]] = {}
    for e in edges:
        s = str(e["from"]).strip()
        d = str(e["to"]).strip()
        fwd.setdefault(s, set()).add(d)
        rev.setdefault(d, set()).add(s)
    return fwd, rev


def _bfs_reachable(starts: set[str], adj: dict[str, set[str]]) -> dict[str, int]:
    dist: dict[str, int] = {s: 0 for s in starts}
    queue = deque(sorted(starts))
    while queue:
        cur = queue.popleft()
        for nxt in sorted(adj.get(cur, set())):
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist


def _validate_payload_schema(payload: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors
    required = schema.get("required", [])
    for key in required:
        if key not in payload or payload[key] is None or payload[key] == "":
            errors.append(f"Missing required payload field '{key}'.")
    props = schema.get("properties", {})
    if isinstance(props, dict):
        for key, expected_type in props.items():
            if key not in payload:
                continue
            type_name = expected_type.get("type") if isinstance(expected_type, dict) else expected_type
            checker = _TYPE_CHECKERS.get(str(type_name))
            if checker is not None and not checker(payload[key]):
                errors.append(f"Payload field '{key}' must be of type '{type_name}'.")
    forbidden = schema.get("forbidden", [])
    for key in forbidden:
        if key in payload:
            errors.append(f"Forbidden payload field '{key}' is not permitted on this handoff.")
    if schema.get("additionalProperties") is False and isinstance(props, dict):
        extra = sorted(set(payload.keys()) - set(props.keys()))
        if extra:
            errors.append(f"Unexpected payload fields: {', '.join(extra)}.")
    return errors


def _find_cycles(agents: list[str], fwd: dict[str, set[str]]) -> list[list[str]]:
    state: dict[str, int] = {a: 0 for a in agents}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(fwd.get(node, set())):
            if state.get(nxt, 0) == 1:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                if cyc not in cycles:
                    cycles.append(cyc)
            elif state.get(nxt, 0) == 0:
                dfs(nxt)
        stack.pop()
        state[node] = 2

    for agent in agents:
        if state[agent] == 0:
            dfs(agent)
    return cycles


def _tool_validate_handoff_graph(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_spec(args.get("spec"))
    agents = set(parsed["agents"])
    fwd, rev = _adjacency(parsed["edges"])
    terminals = set(parsed["terminal_agents"])
    escalations = set(parsed["escalation_agents"])
    issues: list[str] = []
    warnings: list[str] = []

    for e in parsed["edges"]:
        s, d = str(e["from"]).strip(), str(e["to"]).strip()
        if s not in agents:
            issues.append(f"Edge source '{s}' is not declared in agents.")
        if d not in agents:
            issues.append(f"Edge target '{d}' is not declared in agents.")

    dead_ends = sorted(a for a in agents if not fwd.get(a) and a not in terminals and a not in escalations)
    if dead_ends:
        issues.append(f"Dead-end agents with no outgoing edge or terminal flag: {', '.join(dead_ends)}.")

    unreachable: list[str] = []
    entry = parsed["entry_agent"]
    if entry:
        if entry not in agents:
            issues.append(f"entry_agent '{entry}' is not declared in agents.")
        else:
            dist = _bfs_reachable({entry}, fwd)
            unreachable = sorted(agents - set(dist.keys()))
            if unreachable:
                warnings.append(f"Agents unreachable from '{entry}': {', '.join(unreachable)}.")

    cycles = _find_cycles(parsed["agents"], fwd)
    unbounded_cycles: list[list[str]] = []
    for cyc in cycles:
        has_cap = any(
            parsed["edge_map"].get((cyc[i], cyc[i + 1]), {}).get("max_revisits") is not None
            for i in range(len(cyc) - 1)
        )
        if not has_cap:
            unbounded_cycles.append(cyc)
            warnings.append(f"Cycle without explicit max_revisits: {' -> '.join(cyc)}.")

    if terminals:
        can_finish = set(_bfs_reachable(terminals | escalations, rev).keys())
        no_exit = sorted(agents - can_finish)
        if no_exit:
            issues.append(f"Agents with no path to terminal/escalation node: {', '.join(no_exit)}.")
    else:
        warnings.append("No terminal_agents declared; termination cannot be proven.")

    return {
        "valid": len(issues) == 0,
        "agent_count": len(agents),
        "edge_count": len(parsed["edges"]),
        "dead_ends": dead_ends,
        "unreachable": unreachable,
        "cycles": cycles,
        "unbounded_cycles": unbounded_cycles,
        "issues": issues,
        "warnings": warnings,
    }


def _tool_check_handoff_step(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_spec(args.get("spec"))
    src = str(args.get("from_agent", "")).strip()
    dst = str(args.get("to_agent", "")).strip()
    payload = args.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("'payload' must be a JSON object.")
    depth = int(args.get("depth", 1))
    edge_visits = int(args.get("edge_visits", 0))

    violations: list[str] = []
    edge = parsed["edge_map"].get((src, dst))
    if edge is None:
        violations.append(f"Handoff edge '{src} -> {dst}' is not allowed by spec.")
        return {
            "allowed": False,
            "from_agent": src,
            "to_agent": dst,
            "depth": depth,
            "max_depth": parsed["max_depth"],
            "violations": violations,
        }

    if depth > parsed["max_depth"]:
        violations.append(f"Depth {depth} exceeds max_depth {parsed['max_depth']}.")

    max_revisits = edge.get("max_revisits")
    if max_revisits is not None and edge_visits > int(max_revisits):
        violations.append(f"Edge '{src} -> {dst}' visited {edge_visits} times (limit {max_revisits}).")

    schema = edge.get("payload_schema")
    if isinstance(schema, dict):
        violations.extend(_validate_payload_schema(payload, schema))

    return {
        "allowed": len(violations) == 0,
        "from_agent": src,
        "to_agent": dst,
        "depth": depth,
        "max_depth": parsed["max_depth"],
        "requires_approval": bool(edge.get("requires_approval", False)),
        "violations": violations,
    }


def _tool_simulate_delegation_path(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_spec(args.get("spec"))
    trace = args.get("trace")
    if not isinstance(trace, list) or not trace:
        raise ValueError("'trace' must be a non-empty array of handoff events.")

    visit_counts: dict[tuple[str, str], int] = {}
    step_results: list[dict[str, Any]] = []
    total_violations = 0
    max_depth_seen = 0

    for idx, event in enumerate(trace, start=1):
        if not isinstance(event, dict):
            raise ValueError(f"Trace event at index {idx - 1} must be an object.")
        src = str(event.get("from", "")).strip()
        dst = str(event.get("to", "")).strip()
        payload = event.get("payload", {})
        if not isinstance(payload, dict):
            raise ValueError(f"Trace event at index {idx - 1} payload must be an object.")
        key = (src, dst)
        visit_counts[key] = visit_counts.get(key, 0) + 1
        max_depth_seen = max(max_depth_seen, idx)
        check = _tool_check_handoff_step(
            {
                "spec": args["spec"],
                "from_agent": src,
                "to_agent": dst,
                "payload": payload,
                "depth": idx,
                "edge_visits": visit_counts[key] - 1,
            }
        )
        if not check["allowed"]:
            total_violations += len(check["violations"])
        step_results.append({"step": idx, **check})

    end_agent = str(trace[-1].get("to", "")).strip()
    terminated_cleanly = end_agent in set(parsed["terminal_agents"]) | set(parsed["escalation_agents"])
    return {
        "valid": total_violations == 0,
        "steps_executed": len(trace),
        "max_depth_seen": max_depth_seen,
        "max_depth_limit": parsed["max_depth"],
        "violation_count": total_violations,
        "end_agent": end_agent,
        "terminated_cleanly": terminated_cleanly,
        "repeated_edges": {f"{a}->{b}": c for (a, b), c in visit_counts.items() if c > 1},
        "steps": step_results,
    }


def _tool_audit_escalation_coverage(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_spec(args.get("spec"))
    max_hops = max(1, int(args.get("max_escalation_hops", 3)))
    agents = set(parsed["agents"])
    sinks = set(parsed["escalation_agents"]) | set(parsed["terminal_agents"])
    _, rev = _adjacency(parsed["edges"])

    if not sinks:
        return {
            "covered": False,
            "coverage_ratio": 0.0,
            "max_escalation_hops": max_hops,
            "sink_agents": [],
            "covered_agents": [],
            "uncovered_agents": sorted(agents),
            "distances": {},
        }

    dist = _bfs_reachable(sinks, rev)
    covered = sorted(a for a in agents if a in dist and dist[a] <= max_hops)
    uncovered = sorted(agents - set(covered))
    ratio = round(len(covered) / len(agents), 4) if agents else 0.0
    return {
        "covered": len(uncovered) == 0,
        "coverage_ratio": ratio,
        "max_escalation_hops": max_hops,
        "sink_agents": sorted(sinks),
        "covered_agents": covered,
        "uncovered_agents": uncovered,
        "distances": {a: dist[a] for a in sorted(agents) if a in dist},
    }


_DISPATCH = {
    "validate_handoff_graph": _tool_validate_handoff_graph,
    "check_handoff_step": _tool_check_handoff_step,
    "simulate_delegation_path": _tool_simulate_delegation_path,
    "audit_escalation_coverage": _tool_audit_escalation_coverage,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Agent Handoff Spec Validator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
