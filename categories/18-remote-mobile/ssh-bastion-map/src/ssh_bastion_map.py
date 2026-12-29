"""Multi-Hop Jump Host & Bastion Graph Planner - stdlib only.

Validates declarative bastion and jump-host reachability DAGs for circular
hops, unreachable targets, single points of failure, exposed non-bastion nodes,
and emits ProxyJump config snippets plus Mermaid topology diagrams.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-ssh-bastion-map"

VALID_ROLES = ("bastion", "jump", "target")
DEFAULT_MAX_HOPS = 3
_NODE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$"
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bastion_graph",
        "description": "Audit a declarative bastion/jump-host reachability graph for cycles, unreachable nodes, SPOF relays, exposed targets, and MFA hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "description": "List of {id, host, role, port, user, mfa, cert_auth, public_exposed, can_reach} nodes."},
                "max_hops": {"type": "integer", "description": "Maximum allowed hop count from an entry bastion (default 3)."},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "compute_jump_path",
        "description": "Compute the shortest multi-hop jump path from an entry bastion to a target node.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "description": "List of declarative bastion/jump/target nodes."},
                "target": {"type": "string", "description": "Target node id."},
                "source": {"type": "string", "description": "Optional entry bastion node id (otherwise picks nearest bastion)."},
            },
            "required": ["nodes", "target"],
        },
    },
    {
        "name": "emit_proxyjump_config",
        "description": "Generate an OpenSSH-style ProxyJump client configuration snippet from a validated bastion graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "description": "List of declarative bastion/jump/target nodes."},
                "default_user": {"type": "string", "description": "Fallback login user (default ops)."},
                "identity_ref": {"type": "string", "description": "Optional logical hardware-key or agent label comment."},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "render_bastion_mermaid",
        "description": "Render a Mermaid flowchart LR diagram representing the bastion jump-host hierarchy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "description": "List of declarative bastion/jump/target nodes."},
                "direction": {"type": "string", "enum": ["LR", "TD"], "description": "Mermaid flowchart direction (default LR)."},
            },
            "required": ["nodes"],
        },
    },
]


def _normalize_nodes(raw_nodes: Any) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if not isinstance(raw_nodes, list) or not raw_nodes:
        return {}, ["nodes must be a non-empty list"]

    errors: list[str] = []
    nodes: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(raw_nodes):
        if not isinstance(item, dict):
            errors.append(f"nodes[{idx}] must be an object")
            continue
        nid = str(item.get("id") or "").strip()
        if not re.match(_NODE_ID_PATTERN, nid):
            errors.append(f"nodes[{idx}]: invalid node id '{nid}'")
            continue
        if nid in nodes:
            errors.append(f"duplicate node id '{nid}'")
            continue

        role = str(item.get("role") or "target").strip().lower()
        if role not in VALID_ROLES:
            errors.append(f"node '{nid}': unsupported role '{role}'")
            role = "target"

        port = int(item.get("port", 22))
        if not (1 <= port <= 65535):
            errors.append(f"node '{nid}': invalid port {port}")

        raw_reach = item.get("can_reach", [])
        if not isinstance(raw_reach, list):
            errors.append(f"node '{nid}': can_reach must be a list")
            raw_reach = []

        nodes[nid] = {
            "id": nid,
            "host": str(item.get("host") or f"{nid}.example.test").strip(),
            "role": role,
            "port": port,
            "user": str(item.get("user") or "").strip(),
            "mfa": bool(item.get("mfa", role == "bastion")),
            "cert_auth": bool(item.get("cert_auth", False)),
            "public_exposed": bool(item.get("public_exposed", role == "bastion")),
            "can_reach": [str(r).strip() for r in raw_reach if str(r).strip()],
        }

    return nodes, errors


def _detect_cycles(nodes: dict[str, dict[str, Any]]) -> list[list[str]]:
    state: dict[str, int] = {nid: 0 for nid in nodes}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []

    def _dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in nodes[u]["can_reach"]:
            if v not in nodes:
                continue
            if state[v] == 1:
                idx = stack.index(v)
                cyc = stack[idx:] + [v]
                if cyc not in cycles:
                    cycles.append(cyc)
            elif state[v] == 0:
                _dfs(v)
        stack.pop()
        state[u] = 2

    for nid in sorted(nodes):
        if state[nid] == 0:
            _dfs(nid)
    return cycles


def _bfs_distances(nodes: dict[str, dict[str, Any]], starts: list[str], blocked: str | None = None) -> dict[str, int]:
    dist: dict[str, int] = {}
    q: deque[str] = deque()
    for s in starts:
        if s in nodes and s != blocked and s not in dist:
            dist[s] = 0
            q.append(s)
    while q:
        cur = q.popleft()
        for nxt in nodes[cur]["can_reach"]:
            if nxt == blocked or nxt not in nodes or nxt in dist:
                continue
            dist[nxt] = dist[cur] + 1
            q.append(nxt)
    return dist


def _shortest_path(nodes: dict[str, dict[str, Any]], starts: list[str], target: str) -> list[str] | None:
    if target not in nodes:
        return None
    parent: dict[str, str | None] = {}
    q: deque[str] = deque()
    for s in starts:
        if s in nodes and s not in parent:
            parent[s] = None
            q.append(s)
    while q:
        cur = q.popleft()
        if cur == target:
            path: list[str] = []
            node: str | None = cur
            while node is not None:
                path.append(node)
                node = parent[node]
            return list(reversed(path))
        for nxt in nodes[cur]["can_reach"]:
            if nxt in nodes and nxt not in parent:
                parent[nxt] = cur
                q.append(nxt)
    return None


def audit_bastion_graph(
    nodes: list[dict[str, Any]],
    max_hops: int = DEFAULT_MAX_HOPS,
) -> dict[str, Any]:
    """Audit bastion reachability DAG for cycles, unreachable hosts, SPOFs, and hygiene."""
    node_map, errors = _normalize_nodes(nodes)
    if errors:
        return {"valid": False, "errors": errors, "findings": []}

    hop_cap = max(1, min(10, int(max_hops)))
    bastions = sorted(nid for nid, info in node_map.items() if info["role"] == "bastion")
    targets = sorted(nid for nid, info in node_map.items() if info["role"] == "target")
    findings: list[dict[str, Any]] = []

    def _add(rule_id: str, severity: str, node: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "node": node, "message": message})

    if not bastions:
        _add("SBM-001", "HIGH", "", "No entry bastion nodes (role='bastion') defined in topology.")

    # Unknown edge targets & self loops
    for nid, info in sorted(node_map.items()):
        for dst in info["can_reach"]:
            if dst == nid:
                _add("SBM-002", "HIGH", nid, f"Node '{nid}' contains a self-referencing hop.")
            elif dst not in node_map:
                _add("SBM-003", "HIGH", nid, f"Node '{nid}' references unknown hop target '{dst}'.")

    # Cycle detection
    cycles = _detect_cycles(node_map)
    for cyc in cycles:
        _add("SBM-004", "HIGH", cyc[0], f"Circular jump cycle detected: {' -> '.join(cyc)}.")

    # Reachability & hop depth
    distances = _bfs_distances(node_map, bastions)
    unreachable: list[str] = []
    too_deep: list[dict[str, Any]] = []
    for nid in sorted(node_map):
        if nid in bastions:
            continue
        if nid not in distances:
            unreachable.append(nid)
            _add("SBM-005", "HIGH", nid, f"Node '{nid}' is unreachable from any entry bastion.")
        elif distances[nid] > hop_cap:
            too_deep.append({"node": nid, "hops": distances[nid]})
            _add("SBM-006", "MEDIUM", nid, f"Node '{nid}' requires {distances[nid]} hops (max allowed {hop_cap}).")

    # Exposed non-bastion & MFA/cert policy checks
    for nid, info in sorted(node_map.items()):
        if info["role"] != "bastion" and info["public_exposed"]:
            _add("SBM-007", "HIGH", nid, f"Non-bastion node '{nid}' ({info['role']}) is marked public_exposed.")
        if info["role"] in ("bastion", "jump") and not info["mfa"]:
            _add("SBM-008", "HIGH", nid, f"Hop node '{nid}' lacks MFA enforcement.")
        if info["role"] == "bastion" and not info["cert_auth"]:
            _add("SBM-009", "LOW", nid, f"Bastion '{nid}' does not enable short-lived certificate auth (cert_auth=false).")
        if info["port"] == 22 and info["role"] == "bastion":
            _add("SBM-010", "LOW", nid, f"Bastion '{nid}' listens on default port 22; ensure strict IP allow-listing & rate limits.")

    # Single-point-of-failure bastion/jump analysis
    spofs: list[str] = []
    if bastions and targets:
        base_reach = {t for t in targets if t in distances}
        for cand in sorted(nid for nid, info in node_map.items() if info["role"] in ("bastion", "jump")):
            alt_bastions = [b for b in bastions if b != cand]
            alt_dist = _bfs_distances(node_map, alt_bastions, blocked=cand)
            lost = [t for t in base_reach if t not in alt_dist]
            if lost:
                spofs.append(cand)
                _add(
                    "SBM-011",
                    "MEDIUM",
                    cand,
                    f"Removing '{cand}' disconnects {len(lost)} target(s): {', '.join(lost[:4])}.",
                )

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for item in findings:
        counts[item["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[item["severity"]])

    return {
        "valid": max_sev < _SEVERITY_RANK["HIGH"],
        "errors": [],
        "summary": {
            "node_count": len(node_map),
            "bastion_count": len(bastions),
            "target_count": len(targets),
            "cycle_count": len(cycles),
            "unreachable_nodes": unreachable,
            "spof_nodes": spofs,
            "too_deep_nodes": too_deep,
            "counts": counts,
        },
        "cycles": cycles,
        "findings": findings,
    }


def compute_jump_path(
    nodes: list[dict[str, Any]],
    target: str,
    source: str | None = None,
) -> dict[str, Any]:
    """Find the shortest hop path from an entry bastion (or source) to target."""
    node_map, errors = _normalize_nodes(nodes)
    if errors:
        raise ValueError("Invalid bastion graph: " + "; ".join(errors))
    tgt = str(target or "").strip()
    if tgt not in node_map:
        raise ValueError(f"Target node '{tgt}' not found")

    if source:
        src = str(source).strip()
        if src not in node_map:
            raise ValueError(f"Source node '{src}' not found")
        starts = [src]
    else:
        starts = sorted(nid for nid, info in node_map.items() if info["role"] == "bastion")
        if not starts:
            raise ValueError("No bastion nodes available as entry point")

    path = _shortest_path(node_map, starts, tgt)
    if path is None:
        return {"reachable": False, "target": tgt, "path": [], "hop_count": -1, "proxy_jump": ""}

    jumps = path[:-1]
    proxy_jump = ",".join(jumps)
    return {
        "reachable": True,
        "target": tgt,
        "entry": path[0],
        "path": path,
        "hop_count": len(path) - 1,
        "proxy_jump": proxy_jump,
        "hosts": [node_map[n]["host"] for n in path],
    }


def emit_proxyjump_config(
    nodes: list[dict[str, Any]],
    default_user: str = "ops",
    identity_ref: str = "",
) -> dict[str, Any]:
    """Emit a clean OpenSSH-style ProxyJump client config snippet."""
    node_map, errors = _normalize_nodes(nodes)
    if errors:
        raise ValueError("Invalid bastion graph: " + "; ".join(errors))

    bastions = sorted(nid for nid, info in node_map.items() if info["role"] == "bastion")
    user_fallback = str(default_user or "ops").strip() or "ops"
    blocks: list[str] = [f"# Generated by {PLUGIN_ID} (no static secret paths embedded)"]
    if identity_ref.strip():
        blocks.append(f"# Logical identity reference: {identity_ref.strip()}")
    blocks.append("")

    emitted_hosts = 0
    for nid in sorted(node_map):
        info = node_map[nid]
        login = info["user"] or user_fallback
        lines = [
            f"Host {nid}",
            f"    HostName {info['host']}",
            f"    User {login}",
            f"    Port {info['port']}",
            "    ForwardAgent no",
            "    ServerAliveInterval 30",
            "    StrictHostKeyChecking yes",
        ]
        if info["role"] != "bastion" and bastions:
            path = _shortest_path(node_map, bastions, nid)
            if path and len(path) > 1:
                lines.append(f"    ProxyJump {','.join(path[:-1])}")
        blocks.append("\n".join(lines))
        emitted_hosts += 1

    return {
        "host_count": emitted_hosts,
        "bastion_count": len(bastions),
        "config": "\n\n".join(blocks) + "\n",
    }


def _mermaid_id(node_id: str) -> str:
    return "n_" + re.sub(r"[^A-Za-z0-9_]", "_", node_id)


def render_bastion_mermaid(
    nodes: list[dict[str, Any]],
    direction: str = "LR",
) -> dict[str, Any]:
    """Render a Mermaid flowchart representing the bastion hop graph."""
    node_map, errors = _normalize_nodes(nodes)
    if errors:
        raise ValueError("Invalid bastion graph: " + "; ".join(errors))

    dir_tok = "TD" if str(direction).upper() == "TD" else "LR"
    lines = [f"flowchart {dir_tok}"]
    edge_count = 0

    for nid in sorted(node_map):
        info = node_map[nid]
        mid = _mermaid_id(nid)
        lbl = f"{nid} ({info['role']}:{info['port']})".replace('"', "'")
        if info["role"] == "bastion":
            lines.append(f'    {mid}(["{lbl}"])')
        elif info["role"] == "jump":
            lines.append(f'    {mid}{{"{lbl}"}}')
        else:
            lines.append(f'    {mid}["{lbl}"]')

    for nid in sorted(node_map):
        for dst in sorted(node_map[nid]["can_reach"]):
            if dst in node_map:
                lines.append(f"    {_mermaid_id(nid)} --> {_mermaid_id(dst)}")
                edge_count += 1

    return {
        "direction": dir_tok,
        "node_count": len(node_map),
        "edge_count": edge_count,
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_bastion_graph":
        return audit_bastion_graph(
            nodes=args["nodes"],
            max_hops=args.get("max_hops", DEFAULT_MAX_HOPS),
        )
    if name == "compute_jump_path":
        return compute_jump_path(
            nodes=args["nodes"],
            target=args["target"],
            source=args.get("source"),
        )
    if name == "emit_proxyjump_config":
        return emit_proxyjump_config(
            nodes=args["nodes"],
            default_user=args.get("default_user", "ops"),
            identity_ref=args.get("identity_ref", ""),
        )
    if name == "render_bastion_mermaid":
        return render_bastion_mermaid(
            nodes=args["nodes"],
            direction=args.get("direction", "LR"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Hop Jump Host & Bastion Graph Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
