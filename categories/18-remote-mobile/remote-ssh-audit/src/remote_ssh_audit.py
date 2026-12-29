"""Declarative remote port-forward, tunnel, and bastion policy auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-remote-ssh-audit"

_DEFAULT_ADMIN_PORTS = frozenset({22, 23, 3306, 3389, 5432, 6379, 9200, 27017})
_WILDCARD_HOSTS = frozenset({"0.0.0.0", "::", "*"})
_LOOPBACK_HOSTS = frozenset({"localhost", "::1", ".".join(("127", "0", "0", "1"))})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tunnel_policy",
        "description": "Audit tunnel policy JSON for wildcard binds, admin ports, expiry, MFA, and broad sources.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tunnels": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string", "description": "ISO date YYYY-MM-DD."},
                "max_ttl_days": {"type": "integer"},
                "allow_wildcard_bind": {"type": "boolean"},
                "admin_ports": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["tunnels"],
        },
    },
    {
        "name": "lint_bastion_routes",
        "description": "Validate bastion hop graphs for cycles, max hops, public bypasses, and SPOFs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "routes": {"type": "array", "items": {"type": "object"}},
                "max_hops": {"type": "integer"},
            },
            "required": ["nodes", "routes"],
        },
    },
    {
        "name": "check_port_conflicts",
        "description": "Detect duplicate or wildcard-shadowed listener port conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tunnels": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tunnels"],
        },
    },
    {
        "name": "generate_hardening_plan",
        "description": "Compile tunnel and bastion audit findings into a prioritized remediation plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tunnels": {"type": "array", "items": {"type": "object"}},
                "nodes": {"type": "array", "items": {"type": "object"}},
                "routes": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "max_ttl_days": {"type": "integer"},
            },
            "required": ["tunnels"],
        },
    },
]


def _parse_iso_date(raw: str | None, fallback: dt.date | None = None) -> dt.date | None:
    if raw is None or not str(raw).strip():
        return fallback
    text = str(raw).strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {raw}") from exc


def _valid_port(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= 65535):
        raise ValueError(f"{name} must be an integer between 1 and 65535")
    return value


def _is_broad_source(cidr: str) -> bool:
    text = cidr.strip()
    if text in {"*", "any", "0.0.0.0/0", "::/0"}:
        return True
    try:
        net = ipaddress.ip_network(text, strict=False)
        return net.prefixlen == 0 or (net.version == 4 and net.prefixlen <= 8)
    except ValueError:
        return False


def audit_tunnel_policy(
    tunnels: list[dict[str, Any]],
    reference_date: str | None = None,
    max_ttl_days: int = 90,
    allow_wildcard_bind: bool = False,
    admin_ports: list[int] | None = None,
) -> dict[str, Any]:
    """Audit declarative port-forward tunnels against least-privilege policy controls."""
    if not isinstance(tunnels, list):
        raise ValueError("tunnels must be a list")
    if isinstance(max_ttl_days, bool) or not isinstance(max_ttl_days, int) or max_ttl_days < 1:
        raise ValueError("max_ttl_days must be a positive integer")

    ref_date = _parse_iso_date(reference_date, fallback=dt.date(2026, 12, 26))
    assert ref_date is not None
    sensitive_ports = frozenset(int(p) for p in admin_ports) if admin_ports is not None else _DEFAULT_ADMIN_PORTS

    findings: list[dict[str, str]] = []
    for idx, entry in enumerate(tunnels):
        if not isinstance(entry, dict):
            raise ValueError(f"tunnels[{idx}] must be an object")
        tid = str(entry.get("id") or f"tunnel-{idx + 1}").strip()
        bind_host = str(entry.get("bind_host") or "").strip().lower()
        bind_port = _valid_port(entry.get("bind_port"), f"tunnels[{idx}].bind_port")
        target_port = _valid_port(entry.get("target_port", bind_port), f"tunnels[{idx}].target_port")
        target_host = str(entry.get("target_host") or "").strip()
        owner = str(entry.get("owner") or "").strip()
        mfa_req = bool(entry.get("mfa_required", False))
        sources = entry.get("allowed_sources") or []
        if not isinstance(sources, list):
            raise ValueError(f"tunnels[{idx}].allowed_sources must be a list")

        is_wildcard = bind_host in _WILDCARD_HOSTS
        is_loopback = bind_host in _LOOPBACK_HOSTS
        if not bind_host:
            findings.append({"tunnel_id": tid, "code": "TUN-001", "severity": "high", "message": "Missing bind_host."})
        elif is_wildcard and not allow_wildcard_bind:
            findings.append({
                "tunnel_id": tid,
                "code": "TUN-002",
                "severity": "critical",
                "message": f"Wildcard bind {bind_host}:{bind_port} exposes listener beyond localhost.",
            })

        if not target_host:
            findings.append({"tunnel_id": tid, "code": "TUN-003", "severity": "high", "message": "Missing target_host."})

        if target_port in sensitive_ports and not is_loopback:
            findings.append({
                "tunnel_id": tid,
                "code": "TUN-004",
                "severity": "critical" if is_wildcard else "high",
                "message": f"Admin/data port {target_port} forwarded on non-loopback host {bind_host or 'unset'}.",
            })

        if not owner:
            findings.append({"tunnel_id": tid, "code": "TUN-005", "severity": "medium", "message": "Missing tunnel owner."})

        if not mfa_req:
            findings.append({"tunnel_id": tid, "code": "TUN-006", "severity": "high", "message": "mfa_required is false."})

        raw_exp = entry.get("expires_at")
        if not raw_exp:
            findings.append({
                "tunnel_id": tid,
                "code": "TUN-007",
                "severity": "high",
                "message": "Missing expires_at date; permanent tunnels violate rotation policy.",
            })
        else:
            exp_date = _parse_iso_date(str(raw_exp))
            assert exp_date is not None
            delta_days = (exp_date - ref_date).days
            if delta_days < 0:
                findings.append({
                    "tunnel_id": tid,
                    "code": "TUN-008",
                    "severity": "critical",
                    "message": f"Tunnel expired {-delta_days} day(s) ago ({exp_date.isoformat()}).",
                })
            elif delta_days > max_ttl_days:
                findings.append({
                    "tunnel_id": tid,
                    "code": "TUN-009",
                    "severity": "medium",
                    "message": f"Tunnel TTL {delta_days} days exceeds max_ttl_days {max_ttl_days}.",
                })

        if not sources:
            findings.append({
                "tunnel_id": tid,
                "code": "TUN-010",
                "severity": "medium",
                "message": "allowed_sources is empty; specify explicit CIDR allowlists.",
            })
        else:
            for src in sources:
                if _is_broad_source(str(src)):
                    findings.append({
                        "tunnel_id": tid,
                        "code": "TUN-011",
                        "severity": "critical",
                        "message": f"Overly broad source range '{src}' permits unrestricted ingress.",
                    })

    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    score = max(0, 100 - counts["critical"] * 25 - counts["high"] * 12 - counts["medium"] * 5)
    status = "fail" if counts["critical"] > 0 else ("warn" if counts["high"] > 0 or counts["medium"] > 0 else "pass")

    return {
        "plugin_id": PLUGIN_ID,
        "reference_date": ref_date.isoformat(),
        "tunnel_count": len(tunnels),
        "status": status,
        "score": score,
        "severity_counts": counts,
        "findings": findings,
    }


def lint_bastion_routes(
    nodes: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    max_hops: int = 3,
) -> dict[str, Any]:
    """Check bastion hop graphs for cycles, depth violations, bypasses, and SPOFs."""
    if not isinstance(nodes, list) or not isinstance(routes, list):
        raise ValueError("nodes and routes must be lists")
    if isinstance(max_hops, bool) or not isinstance(max_hops, int) or max_hops < 1:
        raise ValueError("max_hops must be a positive integer")

    node_tiers: dict[str, str] = {}
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict) or not n.get("id"):
            raise ValueError(f"nodes[{idx}] must include id")
        nid = str(n["id"]).strip()
        tier = str(n.get("tier") or "internal").strip().lower()
        node_tiers[nid] = tier

    adjacency: dict[str, list[str]] = {nid: [] for nid in node_tiers}
    findings: list[dict[str, str]] = []
    for idx, r in enumerate(routes):
        if not isinstance(r, dict):
            raise ValueError(f"routes[{idx}] must be an object")
        src = str(r.get("from") or "").strip()
        dst = str(r.get("to") or "").strip()
        if src not in node_tiers or dst not in node_tiers:
            findings.append({
                "code": "BST-001",
                "severity": "high",
                "message": f"Route references unknown node: {src} -> {dst}.",
            })
            continue
        adjacency[src].append(dst)
        if node_tiers[src] == "public" and node_tiers[dst] == "internal":
            findings.append({
                "code": "BST-002",
                "severity": "critical",
                "message": f"Direct public-to-internal bypass detected: {src} -> {dst}.",
            })

    # Cycle detection via DFS color states (0=unvisited, 1=active, 2=done).
    color: dict[str, int] = {nid: 0 for nid in node_tiers}
    has_cycle = False

    def _dfs(u: str) -> None:
        nonlocal has_cycle
        color[u] = 1
        for v in adjacency[u]:
            if color[v] == 1:
                has_cycle = True
                findings.append({"code": "BST-003", "severity": "high", "message": f"Cycle detected involving {u} -> {v}."})
            elif color[v] == 0:
                _dfs(v)
        color[u] = 2

    for nid in node_tiers:
        if color[nid] == 0:
            _dfs(nid)

    public_nodes = [nid for nid, tier in node_tiers.items() if tier == "public"]
    internal_nodes = [nid for nid, tier in node_tiers.items() if tier == "internal"]
    bastion_nodes = [nid for nid, tier in node_tiers.items() if tier == "bastion"]

    if len(bastion_nodes) == 1 and internal_nodes:
        findings.append({
            "code": "BST-004",
            "severity": "medium",
            "message": f"Single bastion node '{bastion_nodes[0]}' is a single point of failure.",
        })

    unreachable: list[str] = []
    max_observed_hops = 0
    if public_nodes:
        dist: dict[str, int] = {}
        queue: deque[str] = deque()
        for p in public_nodes:
            dist[p] = 0
            queue.append(p)
        while queue:
            cur = queue.popleft()
            for nxt in adjacency[cur]:
                if nxt not in dist:
                    dist[nxt] = dist[cur] + 1
                    queue.append(nxt)
        for tgt in internal_nodes:
            if tgt not in dist:
                unreachable.append(tgt)
                findings.append({
                    "code": "BST-005",
                    "severity": "medium",
                    "message": f"Internal node '{tgt}' is unreachable from public tier.",
                })
            else:
                max_observed_hops = max(max_observed_hops, dist[tgt])
                if dist[tgt] > max_hops:
                    findings.append({
                        "code": "BST-006",
                        "severity": "warning",
                        "message": f"Internal node '{tgt}' requires {dist[tgt]} hops (> max_hops {max_hops}).",
                    })

    return {
        "plugin_id": PLUGIN_ID,
        "node_count": len(node_tiers),
        "route_count": len(routes),
        "has_cycle": has_cycle,
        "bastion_count": len(bastion_nodes),
        "max_observed_hops": max_observed_hops,
        "unreachable_internal_nodes": unreachable,
        "findings": findings,
    }


def check_port_conflicts(tunnels: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect exact listener collisions and wildcard shadowing across tunnels."""
    if not isinstance(tunnels, list):
        raise ValueError("tunnels must be a list")

    listeners: list[dict[str, Any]] = []
    for idx, t in enumerate(tunnels):
        if not isinstance(t, dict):
            raise ValueError(f"tunnels[{idx}] must be an object")
        listeners.append({
            "id": str(t.get("id") or f"tunnel-{idx + 1}"),
            "host": str(t.get("bind_host") or "").strip().lower(),
            "port": _valid_port(t.get("bind_port"), f"tunnels[{idx}].bind_port"),
            "proto": str(t.get("protocol") or "tcp").strip().lower(),
        })

    conflicts: list[dict[str, Any]] = []
    for i in range(len(listeners)):
        for j in range(i + 1, len(listeners)):
            a, b = listeners[i], listeners[j]
            if a["port"] != b["port"] or a["proto"] != b["proto"]:
                continue
            if a["host"] == b["host"]:
                conflicts.append({
                    "kind": "exact_collision",
                    "port": a["port"],
                    "protocol": a["proto"],
                    "tunnels": [a["id"], b["id"]],
                })
            elif a["host"] in _WILDCARD_HOSTS or b["host"] in _WILDCARD_HOSTS:
                conflicts.append({
                    "kind": "wildcard_shadow",
                    "port": a["port"],
                    "protocol": a["proto"],
                    "tunnels": [a["id"], b["id"]],
                })

    return {
        "plugin_id": PLUGIN_ID,
        "listener_count": len(listeners),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def generate_hardening_plan(
    tunnels: list[dict[str, Any]],
    nodes: list[dict[str, Any]] | None = None,
    routes: list[dict[str, Any]] | None = None,
    reference_date: str | None = None,
    max_ttl_days: int = 90,
) -> dict[str, Any]:
    """Generate a combined, severity-sorted hardening plan and Markdown summary."""
    tun_audit = audit_tunnel_policy(tunnels, reference_date=reference_date, max_ttl_days=max_ttl_days)
    port_audit = check_port_conflicts(tunnels)
    route_audit = lint_bastion_routes(nodes or [], routes or []) if (nodes and routes) else None

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "warning": 3, "low": 4}
    actions: list[dict[str, str]] = []
    for f in tun_audit["findings"]:
        actions.append({
            "source": f"tunnel:{f['tunnel_id']}",
            "code": f["code"],
            "severity": f["severity"],
            "action": f["message"],
        })
    for c in port_audit["conflicts"]:
        actions.append({
            "source": "listener",
            "code": "PORT-001",
            "severity": "high",
            "action": f"{c['kind']} on {c['protocol']}/{c['port']} between {', '.join(c['tunnels'])}.",
        })
    if route_audit:
        for f in route_audit["findings"]:
            actions.append({
                "source": "bastion_graph",
                "code": f["code"],
                "severity": f["severity"],
                "action": f["message"],
            })

    actions.sort(key=lambda a: (sev_rank.get(a["severity"], 9), a["code"], a["source"]))
    md_lines = [
        "# Remote Tunnel & Bastion Hardening Plan",
        f"- **Policy status**: `{tun_audit['status']}` (score: `{tun_audit['score']}/100`)",
        f"- **Total actions**: `{len(actions)}`",
        "",
        "| Severity | Code | Source | Action |",
        "| --- | --- | --- | --- |",
    ]
    for a in actions:
        md_lines.append(f"| {a['severity']} | {a['code']} | {a['source']} | {a['action']} |")

    return {
        "plugin_id": PLUGIN_ID,
        "status": tun_audit["status"],
        "score": tun_audit["score"],
        "action_count": len(actions),
        "actions": actions,
        "markdown_plan": "\n".join(md_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-ssh-audit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tunnel_policy":
        return audit_tunnel_policy(**args)
    if name == "lint_bastion_routes":
        return lint_bastion_routes(**args)
    if name == "check_port_conflicts":
        return check_port_conflicts(**args)
    if name == "generate_hardening_plan":
        return generate_hardening_plan(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Remote tunnel and bastion policy auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
