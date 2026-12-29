"""Overlay Mesh Config Topology Auditor - stdlib only.

Audits declarative WireGuard-style overlay mesh topologies for connectivity,
single-point-of-failure relays, CIDR overlaps, MTU/keepalive/allowed-route
issues, and exports Mermaid topology diagrams without any network I/O.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-wireguard-mesh-lint"

MIN_MTU = 1280
MAX_MTU = 1500
RECOMMENDED_MTU_LOW = 1380
RECOMMENDED_MTU_HIGH = 1420
MIN_KEEPALIVE = 10
MAX_KEEPALIVE = 120
_PEER_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$"
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mesh_topology",
        "description": "Audit overlay mesh peer graph connectivity, isolated nodes, hub SPOFs, asymmetric edges, and duplicate key fingerprints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peers": {"type": "array", "description": "List of declarative peer objects."},
                "require_symmetric": {"type": "boolean", "description": "Flag one-way peer links (default true)."},
            },
            "required": ["peers"],
        },
    },
    {
        "name": "detect_cidr_overlaps",
        "description": "Detect duplicate interface IPs and overlapping or nested allowed_ips CIDR prefixes across mesh peers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peers": {"type": "array", "description": "List of declarative peer objects."},
                "ignore_default_routes": {"type": "boolean", "description": "Treat 0.0.0.0/0 and ::/0 separately instead of overlap noise (default false)."},
            },
            "required": ["peers"],
        },
    },
    {
        "name": "lint_peer_configs",
        "description": "Lint peer MTU bounds, persistent keepalive values, endpoints, PSK usage, and overly broad allowed_ips routes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peers": {"type": "array", "description": "List of declarative peer objects."},
                "require_psk": {"type": "boolean", "description": "Warn when preshared_key_set is false (default true)."},
                "allow_full_tunnel": {"type": "boolean", "description": "Suppress warnings for 0.0.0.0/0 or ::/0 routes (default false)."},
            },
            "required": ["peers"],
        },
    },
    {
        "name": "render_mermaid_topology",
        "description": "Render a Mermaid flowchart diagram representing the overlay mesh topology and optional CIDR overlap alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peers": {"type": "array", "description": "List of declarative peer objects."},
                "direction": {"type": "string", "enum": ["LR", "TD"], "description": "Mermaid flowchart direction (default LR)."},
                "include_routes": {"type": "boolean", "description": "Include allowed_ips summary inside node labels (default true)."},
            },
            "required": ["peers"],
        },
    },
]


def _normalize_peers(raw_peers: Any) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(raw_peers, list) or not raw_peers:
        return [], ["peers must be a non-empty list"]

    errors: list[str] = []
    seen_ids: set[str] = set()
    normalized: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_peers):
        if not isinstance(item, dict):
            errors.append(f"peers[{idx}] must be an object")
            continue
        pid = str(item.get("id") or "").strip()
        if not re.match(_PEER_ID_PATTERN, pid):
            errors.append(f"peers[{idx}]: invalid peer id '{pid}'")
            continue
        if pid in seen_ids:
            errors.append(f"duplicate peer id '{pid}'")
            continue
        seen_ids.add(pid)

        role = str(item.get("role") or "leaf").strip().lower()
        if role not in ("hub", "relay", "leaf", "client"):
            role = "leaf"

        allowed_raw = item.get("allowed_ips", [])
        if not isinstance(allowed_raw, list):
            errors.append(f"peer '{pid}': allowed_ips must be a list")
            allowed_raw = []

        links_raw = item.get("links", [])
        if not isinstance(links_raw, list):
            errors.append(f"peer '{pid}': links must be a list")
            links_raw = []

        normalized.append(
            {
                "id": pid,
                "role": role,
                "address": str(item.get("address") or "").strip(),
                "endpoint": str(item.get("endpoint") or "").strip(),
                "listen_port": item.get("listen_port"),
                "mtu": item.get("mtu"),
                "keepalive": item.get("persistent_keepalive", item.get("keepalive")),
                "allowed_ips": [str(x).strip() for x in allowed_raw if str(x).strip()],
                "links": [str(x).strip() for x in links_raw if str(x).strip()],
                "pubkey_fingerprint": str(item.get("pubkey_fingerprint") or "").strip(),
                "preshared_key_set": bool(item.get("preshared_key_set", False)),
                "behind_nat": bool(item.get("behind_nat", False)),
            }
        )

    return normalized, errors


def _parse_network(cidr_text: str) -> IPNetwork | None:
    try:
        return ipaddress.ip_network(cidr_text, strict=False)
    except ValueError:
        return None


def _parse_interface_ip(addr_text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_interface(addr_text).ip
    except ValueError:
        return None


def _bfs_components(nodes: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    visited: set[str] = set()
    components: list[list[str]] = []
    for start in sorted(nodes):
        if start in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([start])
        visited.add(start)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for nxt in sorted(adj.get(cur, set())):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        components.append(sorted(comp))
    return components


def _find_articulation_points(nodes: list[str], adj: dict[str, set[str]]) -> list[str]:
    if len(nodes) < 3:
        return []
    base_count = len(_bfs_components(nodes, adj))
    spofs: list[str] = []
    for candidate in sorted(nodes):
        remaining = [n for n in nodes if n != candidate]
        reduced_adj = {n: adj[n] - {candidate} for n in remaining}
        if len(_bfs_components(remaining, reduced_adj)) > base_count:
            spofs.append(candidate)
    return spofs


def audit_mesh_topology(
    peers: list[dict[str, Any]],
    require_symmetric: bool = True,
) -> dict[str, Any]:
    """Audit peer graph connectivity, SPOF relays, symmetry, and key uniqueness."""
    norm, errors = _normalize_peers(peers)
    if errors:
        return {"valid": False, "errors": errors, "findings": []}

    node_ids = [p["id"] for p in norm]
    id_set = set(node_ids)
    directed: dict[str, set[str]] = {pid: set() for pid in node_ids}
    undirected: dict[str, set[str]] = {pid: set() for pid in node_ids}
    findings: list[dict[str, Any]] = []

    for peer in norm:
        pid = peer["id"]
        for target in peer["links"]:
            if target == pid:
                findings.append(
                    {
                        "rule_id": "WML-TOP-001",
                        "severity": "MEDIUM",
                        "peer": pid,
                        "message": f"Peer '{pid}' lists a self-link.",
                    }
                )
                continue
            if target not in id_set:
                findings.append(
                    {
                        "rule_id": "WML-TOP-002",
                        "severity": "HIGH",
                        "peer": pid,
                        "message": f"Peer '{pid}' links to unknown peer '{target}'.",
                    }
                )
                continue
            directed[pid].add(target)
            undirected[pid].add(target)
            undirected[target].add(pid)

    asymmetric_edges: list[dict[str, str]] = []
    if require_symmetric:
        for src in sorted(directed):
            for dst in sorted(directed[src]):
                if src not in directed[dst]:
                    asymmetric_edges.append({"from": src, "to": dst})
                    findings.append(
                        {
                            "rule_id": "WML-TOP-003",
                            "severity": "MEDIUM",
                            "peer": src,
                            "message": f"Asymmetric link: '{src}' references '{dst}' without reverse entry.",
                        }
                    )

    components = _bfs_components(node_ids, undirected)
    isolated = [c[0] for c in components if len(c) == 1 and not undirected[c[0]]]
    if len(components) > 1:
        findings.append(
            {
                "rule_id": "WML-TOP-004",
                "severity": "HIGH",
                "peer": "",
                "message": f"Mesh graph is partitioned into {len(components)} connected components.",
            }
        )

    spofs = _find_articulation_points(node_ids, undirected)
    for spof in spofs:
        findings.append(
            {
                "rule_id": "WML-TOP-005",
                "severity": "MEDIUM",
                "peer": spof,
                "message": f"Peer '{spof}' is a single-point-of-failure articulation node.",
            }
        )

    fp_owners: dict[str, list[str]] = {}
    for peer in norm:
        fp = peer["pubkey_fingerprint"]
        if fp:
            fp_owners.setdefault(fp, []).append(peer["id"])
    dup_fps = {fp: owners for fp, owners in fp_owners.items() if len(owners) > 1}
    for fp, owners in sorted(dup_fps.items()):
        findings.append(
            {
                "rule_id": "WML-TOP-006",
                "severity": "HIGH",
                "peer": owners[0],
                "message": f"Duplicate public key fingerprint '{fp[:16]}' shared by {', '.join(owners)}.",
            }
        )

    edge_count = sum(len(nbrs) for nbrs in undirected.values()) // 2
    max_edges = len(node_ids) * (len(node_ids) - 1) // 2
    density = round(edge_count / max_edges, 3) if max_edges > 0 else 0.0
    hubs = sorted(p["id"] for p in norm if p["role"] in ("hub", "relay"))
    high_count = sum(1 for f in findings if f["severity"] == "HIGH")

    return {
        "valid": high_count == 0,
        "errors": [],
        "summary": {
            "peer_count": len(node_ids),
            "edge_count": edge_count,
            "density": density,
            "component_count": len(components),
            "isolated_peers": isolated,
            "hub_peers": hubs,
            "spof_peers": spofs,
            "asymmetric_edges": asymmetric_edges,
            "duplicate_key_fingerprints": dup_fps,
        },
        "components": components,
        "findings": findings,
    }


def detect_cidr_overlaps(
    peers: list[dict[str, Any]],
    ignore_default_routes: bool = False,
) -> dict[str, Any]:
    """Detect duplicate interface IPs and overlapping allowed_ips CIDRs."""
    norm, errors = _normalize_peers(peers)
    if errors:
        return {"valid": False, "errors": errors, "overlaps": [], "duplicate_ips": [], "invalid_cidrs": []}

    ip_owners: dict[str, list[str]] = {}
    invalid_cidrs: list[dict[str, str]] = []
    routes: list[tuple[str, str, IPNetwork]] = []
    default_route_peers: list[str] = []

    for peer in norm:
        pid = peer["id"]
        if peer["address"]:
            iface_ip = _parse_interface_ip(peer["address"])
            if iface_ip is None:
                invalid_cidrs.append({"peer": pid, "field": "address", "value": peer["address"]})
            else:
                ip_owners.setdefault(str(iface_ip), []).append(pid)

        for cidr in peer["allowed_ips"]:
            net = _parse_network(cidr)
            if net is None:
                invalid_cidrs.append({"peer": pid, "field": "allowed_ips", "value": cidr})
                continue
            if net.prefixlen == 0:
                default_route_peers.append(pid)
                if ignore_default_routes:
                    continue
            routes.append((pid, cidr, net))

    duplicate_ips = [
        {"ip": ip, "peers": sorted(owners)}
        for ip, owners in sorted(ip_owners.items())
        if len(owners) > 1
    ]

    overlaps: list[dict[str, Any]] = []
    for i in range(len(routes)):
        p1, raw1, net1 = routes[i]
        for j in range(i + 1, len(routes)):
            p2, raw2, net2 = routes[j]
            if p1 == p2 or net1.version != net2.version:
                continue
            if net1.overlaps(net2):
                if net1 == net2:
                    kind = "exact_duplicate"
                    severity = "HIGH"
                elif net1.subnet_of(net2) or net2.subnet_of(net1):
                    kind = "containment"
                    severity = "MEDIUM"
                else:
                    kind = "partial_overlap"
                    severity = "HIGH"
                overlaps.append(
                    {
                        "peer_a": p1,
                        "cidr_a": raw1,
                        "peer_b": p2,
                        "cidr_b": raw2,
                        "overlap_type": kind,
                        "severity": severity,
                    }
                )

    is_clean = not duplicate_ips and not invalid_cidrs and not any(o["severity"] == "HIGH" for o in overlaps)
    return {
        "valid": is_clean,
        "errors": [],
        "duplicate_ips": duplicate_ips,
        "invalid_cidrs": invalid_cidrs,
        "default_route_peers": sorted(set(default_route_peers)),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
    }


def _is_valid_endpoint(endpoint: str) -> bool:
    if not endpoint:
        return True
    if endpoint.startswith("["):
        return bool(re.match(r"^\[[0-9A-Fa-f:]+\]:\d{1,5}$", endpoint))
    if endpoint.count(":") != 1:
        return False
    host, port_s = endpoint.rsplit(":", 1)
    if not host or not port_s.isdigit():
        return False
    port = int(port_s)
    return 1 <= port <= 65535


def lint_peer_configs(
    peers: list[dict[str, Any]],
    require_psk: bool = True,
    allow_full_tunnel: bool = False,
) -> dict[str, Any]:
    """Lint MTU, keepalive, endpoint syntax, PSK flags, and allowed route hygiene."""
    norm, errors = _normalize_peers(peers)
    if errors:
        return {"passed": False, "errors": errors, "counts": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "findings": []}

    findings: list[dict[str, Any]] = []

    def _add(rule_id: str, severity: str, peer_id: str, message: str, remediation: str) -> None:
        findings.append(
            {
                "rule_id": rule_id,
                "severity": severity,
                "peer": peer_id,
                "message": message,
                "remediation": remediation,
            }
        )

    for peer in norm:
        pid = peer["id"]
        mtu = peer["mtu"]
        if mtu is not None:
            if isinstance(mtu, bool) or not isinstance(mtu, int):
                _add("WML-CFG-001", "HIGH", pid, "MTU must be an integer.", "Set MTU between 1280 and 1500.")
            elif mtu < MIN_MTU or mtu > MAX_MTU:
                _add(
                    "WML-CFG-001",
                    "HIGH",
                    pid,
                    f"MTU {mtu} is outside valid tunnel range ({MIN_MTU}-{MAX_MTU}).",
                    "Use 1420 for standard IPv4 overlays or 1280-1380 for constrained paths.",
                )
            elif mtu < RECOMMENDED_MTU_LOW or mtu > RECOMMENDED_MTU_HIGH:
                _add(
                    "WML-CFG-002",
                    "LOW",
                    pid,
                    f"MTU {mtu} sits outside recommended tunnel band ({RECOMMENDED_MTU_LOW}-{RECOMMENDED_MTU_HIGH}).",
                    "Benchmark path MTU to avoid silent packet fragmentation.",
                )

        ka = peer["keepalive"]
        if peer["behind_nat"] and (ka is None or ka == 0):
            _add(
                "WML-CFG-003",
                "MEDIUM",
                pid,
                "Peer marked behind_nat has no persistent_keepalive configured.",
                "Set persistent_keepalive to 25 seconds to keep NAT mappings open.",
            )
        elif ka is not None:
            if isinstance(ka, bool) or not isinstance(ka, int) or ka < 0:
                _add("WML-CFG-004", "HIGH", pid, "persistent_keepalive must be a non-negative integer.", "Use 25 for NAT traversal.")
            elif ka > 0 and ka < MIN_KEEPALIVE:
                _add("WML-CFG-005", "LOW", pid, f"Keepalive {ka}s is aggressive and increases battery/link overhead.", "Prefer 20-30 seconds.")
            elif ka > MAX_KEEPALIVE:
                _add("WML-CFG-006", "MEDIUM", pid, f"Keepalive {ka}s exceeds typical NAT timeout ({MAX_KEEPALIVE}s).", "Lower keepalive to 25-60 seconds.")

        if peer["endpoint"] and not _is_valid_endpoint(peer["endpoint"]):
            _add("WML-CFG-007", "HIGH", pid, f"Malformed endpoint '{peer['endpoint']}'.", "Use host:port or [ipv6]:port syntax.")

        if peer["listen_port"] is not None:
            lp = peer["listen_port"]
            if isinstance(lp, bool) or not isinstance(lp, int) or not (1 <= lp <= 65535):
                _add("WML-CFG-008", "HIGH", pid, f"Invalid listen_port '{lp}'.", "Use a UDP port in 1..65535.")

        if require_psk and not peer["preshared_key_set"]:
            _add(
                "WML-CFG-009",
                "LOW",
                pid,
                "Pre-shared key (preshared_key_set) is not enabled for post-quantum defense-in-depth.",
                "Enable a unique per-pair PSK generated out-of-band.",
            )

        if not peer["allowed_ips"]:
            _add(
                "WML-CFG-010",
                "MEDIUM",
                pid,
                "Peer has empty allowed_ips; no traffic will route to this peer.",
                "Add a /32 or /128 host route or explicit subnet prefix.",
            )
        else:
            for cidr in peer["allowed_ips"]:
                net = _parse_network(cidr)
                if net is None:
                    _add("WML-CFG-011", "HIGH", pid, f"Invalid allowed_ips CIDR '{cidr}'.", "Fix CIDR prefix notation.")
                elif net.prefixlen == 0 and not allow_full_tunnel:
                    _add(
                        "WML-CFG-012",
                        "MEDIUM",
                        pid,
                        f"Full-tunnel default route '{cidr}' detected in allowed_ips.",
                        "Restrict allowed_ips to split-tunnel prefixes unless egress routing is intentional.",
                    )

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for item in findings:
        counts[item["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[item["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "peer_count": len(norm),
        "counts": counts,
        "findings": findings,
    }


def _mermaid_id(peer_id: str) -> str:
    return "p_" + re.sub(r"[^A-Za-z0-9_]", "_", peer_id)


def render_mermaid_topology(
    peers: list[dict[str, Any]],
    direction: str = "LR",
    include_routes: bool = True,
) -> dict[str, Any]:
    """Render a Mermaid flowchart diagram for the declared mesh topology."""
    norm, errors = _normalize_peers(peers)
    if errors:
        raise ValueError("Invalid peer list: " + "; ".join(errors))

    dir_tok = "TD" if str(direction).upper() == "TD" else "LR"
    overlap_report = detect_cidr_overlaps(peers)
    overlap_pairs = {
        tuple(sorted((o["peer_a"], o["peer_b"])))
        for o in overlap_report["overlaps"]
    }

    lines: list[str] = [f"flowchart {dir_tok}"]
    known_ids = {p["id"] for p in norm}

    for peer in norm:
        mid = _mermaid_id(peer["id"])
        parts = [f"{peer['id']} ({peer['role']})"]
        if peer["address"]:
            parts.append(peer["address"])
        if include_routes and peer["allowed_ips"]:
            parts.append("routes: " + ",".join(peer["allowed_ips"][:2]))
        label = " | ".join(parts).replace('"', "'")
        if peer["role"] in ("hub", "relay"):
            lines.append(f'    {mid}(["{label}"])')
        else:
            lines.append(f'    {mid}["{label}"]')

    emitted_edges: set[tuple[str, str]] = set()
    for peer in norm:
        src = peer["id"]
        for dst in sorted(peer["links"]):
            if dst not in known_ids or dst == src:
                continue
            pair = tuple(sorted((src, dst)))
            if pair in emitted_edges:
                continue
            emitted_edges.add(pair)
            if pair in overlap_pairs:
                lines.append(f"    {_mermaid_id(pair[0])} -. overlap .-> {_mermaid_id(pair[1])}")
            else:
                lines.append(f"    {_mermaid_id(pair[0])} --- {_mermaid_id(pair[1])}")

    return {
        "direction": dir_tok,
        "peer_count": len(norm),
        "edge_count": len(emitted_edges),
        "overlap_pair_count": len(overlap_pairs),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_mesh_topology":
        return audit_mesh_topology(
            peers=args["peers"],
            require_symmetric=args.get("require_symmetric", True),
        )
    if name == "detect_cidr_overlaps":
        return detect_cidr_overlaps(
            peers=args["peers"],
            ignore_default_routes=args.get("ignore_default_routes", False),
        )
    if name == "lint_peer_configs":
        return lint_peer_configs(
            peers=args["peers"],
            require_psk=args.get("require_psk", True),
            allow_full_tunnel=args.get("allow_full_tunnel", False),
        )
    if name == "render_mermaid_topology":
        return render_mermaid_topology(
            peers=args["peers"],
            direction=args.get("direction", "LR"),
            include_routes=args.get("include_routes", True),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Overlay Mesh Config Topology Auditor CLI")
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
