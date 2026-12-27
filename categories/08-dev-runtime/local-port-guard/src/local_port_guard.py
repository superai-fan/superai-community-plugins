"""Local Port Guard — pure-stdlib port snapshot analyzer & remediation planner.

Zero network sockets, zero process spawning, zero destructive actions.
Accepts structured port inventory records or harmless `/proc/net` text fixtures.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-local-port-guard"

SERVICE_REGISTRY: dict[int, dict[str, Any]] = {
    22: {"service": "ssh", "category": "remote-admin", "exposure_risk": "high"},
    53: {"service": "dns", "category": "network", "exposure_risk": "medium"},
    80: {"service": "http", "category": "web", "exposure_risk": "low"},
    443: {"service": "https", "category": "web", "exposure_risk": "low"},
    2375: {"service": "container-api-plain", "category": "runtime", "exposure_risk": "critical"},
    2376: {"service": "container-api-tls", "category": "runtime", "exposure_risk": "high"},
    3000: {"service": "node-web-dev", "category": "dev", "exposure_risk": "medium"},
    3306: {"service": "mysql", "category": "database", "exposure_risk": "high"},
    4200: {"service": "frontend-dev", "category": "dev", "exposure_risk": "low"},
    5000: {"service": "api-dev", "category": "dev", "exposure_risk": "medium"},
    5173: {"service": "vite-dev", "category": "dev", "exposure_risk": "low"},
    5432: {"service": "postgresql", "category": "database", "exposure_risk": "high"},
    5672: {"service": "amqp", "category": "messaging", "exposure_risk": "high"},
    6379: {"service": "redis", "category": "cache", "exposure_risk": "critical"},
    8000: {"service": "python-api", "category": "dev", "exposure_risk": "medium"},
    8080: {"service": "http-alt", "category": "web", "exposure_risk": "medium"},
    8081: {"service": "http-alt-secondary", "category": "web", "exposure_risk": "medium"},
    8443: {"service": "https-alt", "category": "web", "exposure_risk": "low"},
    8888: {"service": "notebook-server", "category": "dev", "exposure_risk": "high"},
    9000: {"service": "app-server", "category": "runtime", "exposure_risk": "medium"},
    9090: {"service": "metrics-http", "category": "observability", "exposure_risk": "high"},
    9200: {"service": "search-http", "category": "database", "exposure_risk": "critical"},
    11434: {"service": "local-model-api", "category": "ai-runtime", "exposure_risk": "high"},
    27017: {"service": "mongodb", "category": "database", "exposure_risk": "critical"},
}

PROC_STATE_MAP: dict[str, str] = {
    "01": "ESTABLISHED",
    "02": "SYN_SENT",
    "03": "SYN_RECV",
    "04": "FIN_WAIT1",
    "05": "FIN_WAIT2",
    "06": "TIME_WAIT",
    "07": "CLOSE",
    "08": "CLOSE_WAIT",
    "09": "LAST_ACK",
    "0A": "LISTEN",
    "0B": "CLOSING",
}

WILDCARD_BINDS = frozenset({"0.0.0.0", "*", "::", "[::]"})
LOOPBACK_ALIASES = frozenset({"localhost", "loopback", "::1", "[::1]"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_port_snapshot",
        "description": "Analyze structured port entries or /proc/net text fixtures for conflicts, port ranges, and wildcard exposures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "description": "List of port binding records ({port, protocol, address, process, state, pid}).",
                    "items": {"type": "object"},
                },
                "proc_net_text": {
                    "type": "string",
                    "description": "Optional /proc/net/tcp or /proc/net/udp fixture text.",
                },
                "proc_protocol": {
                    "type": "string",
                    "enum": ["tcp", "udp"],
                    "default": "tcp",
                },
                "desired_ports": {
                    "type": "array",
                    "description": "Optional desired bindings ({service, port, protocol, address}) to verify against active listeners.",
                    "items": {"type": "object"},
                },
            },
        },
    },
    {
        "name": "plan_port_remediation",
        "description": "Generate a safe, non-destructive port remediation plan recommending free alternative ports and loopback-only bindings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "desired_ports": {"type": "array", "items": {"type": "object"}},
                "preferred_range": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Two-element [start, end] port range for free port allocation.",
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "lookup_service_ports",
        "description": "Map port numbers or binding entries against the built-in common service port registry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ports": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["ports"],
        },
    },
]


def _classify_port_range(port: int) -> str:
    if port <= 1023:
        return "system"
    if port <= 49151:
        return "registered"
    return "ephemeral"


def _is_loopback_addr(addr: str) -> bool:
    norm = addr.strip().lower()
    if norm in LOOPBACK_ALIASES:
        return True
    parts = norm.split(".")
    return len(parts) == 4 and parts[0] == "127" and all(p.isdigit() for p in parts)


def _decode_proc_hex_addr(token: str) -> tuple[str, int]:
    if ":" not in token:
        raise ValueError(f"Invalid /proc/net address token: {token!r}")
    host_hex, port_hex = token.rsplit(":", 1)
    port = int(port_hex, 16)
    if len(host_hex) == 8:
        octets = [str(int(host_hex[i : i + 2], 16)) for i in (6, 4, 2, 0)]
        addr = "loopback" if octets[0] == "127" else ".".join(octets)
        return addr, port
    if len(host_hex) == 32:
        if host_hex == "0" * 32:
            return "::", port
        if host_hex.endswith("01000000") and host_hex[:-8] == "0" * 24:
            return "::1", port
        return f"ipv6:{host_hex}", port
    return host_hex, port


def parse_proc_net_text(text: str, protocol: str = "tcp") -> list[dict[str, Any]]:
    """Parse `/proc/net/tcp` or `/proc/net/udp` table text into normalized port records."""
    proto = protocol.strip().lower()
    if proto not in {"tcp", "udp"}:
        raise ValueError(f"Unsupported protocol: {protocol!r}")
    rows: list[dict[str, Any]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("sl"):
            continue
        parts = line.split()
        if len(parts) < 10:
            continue
        local_addr, local_port = _decode_proc_hex_addr(parts[1])
        _, remote_port = _decode_proc_hex_addr(parts[2])
        state_code = parts[3].upper()
        state = PROC_STATE_MAP.get(state_code, f"STATE_{state_code}")
        uid = int(parts[7]) if parts[7].isdigit() else None
        inode = parts[9]
        rows.append(
            {
                "protocol": proto,
                "address": local_addr,
                "port": local_port,
                "remote_port": remote_port,
                "state": state,
                "uid": uid,
                "inode": inode,
                "process": f"inode:{inode}",
                "pid": None,
            }
        )
    return rows


def _normalize_entry(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each port entry must be an object")
    port = raw.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        raise ValueError(f"Invalid port number: {port!r}")
    protocol = str(raw.get("protocol", "tcp")).strip().lower()
    if protocol not in {"tcp", "udp"}:
        raise ValueError(f"Unsupported protocol: {protocol!r}")
    address = str(raw.get("address", "loopback")).strip() or "loopback"
    state = str(raw.get("state", "LISTEN")).strip().upper()
    process = str(raw.get("process", "unknown")).strip() or "unknown"
    pid = raw.get("pid")
    if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int)):
        raise ValueError(f"Invalid pid: {pid!r}")
    svc = SERVICE_REGISTRY.get(port)
    return {
        "protocol": protocol,
        "address": address,
        "port": port,
        "port_range": _classify_port_range(port),
        "state": state,
        "process": process,
        "pid": pid,
        "is_wildcard": address in WILDCARD_BINDS,
        "is_loopback": _is_loopback_addr(address),
        "service": svc["service"] if svc else "custom",
        "service_category": svc["category"] if svc else "custom",
        "base_risk": svc["exposure_risk"] if svc else "low",
    }


def analyze_ports(
    entries: list[dict[str, Any]] | None = None,
    proc_net_text: str | None = None,
    proc_protocol: str = "tcp",
    desired_ports: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Analyze port listeners for conflicts, wildcard exposures, and desired-port collisions."""
    combined: list[dict[str, Any]] = []
    if entries is not None:
        if not isinstance(entries, list):
            raise ValueError("'entries' must be a list")
        combined.extend(_normalize_entry(item) for item in entries)
    if proc_net_text:
        parsed = parse_proc_net_text(proc_net_text, protocol=proc_protocol)
        combined.extend(_normalize_entry(item) for item in parsed)

    listeners = [item for item in combined if item["state"] == "LISTEN"]
    by_proto_port: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for item in listeners:
        by_proto_port[(item["protocol"], item["port"])].append(item)

    conflicts: list[dict[str, Any]] = []
    for (proto, port), group in sorted(by_proto_port.items()):
        if len(group) > 1:
            addrs = sorted({g["address"] for g in group})
            procs = sorted({g["process"] for g in group})
            conflict_type = "wildcard_overlap" if any(g["is_wildcard"] for g in group) else "duplicate_bind"
            conflicts.append(
                {
                    "protocol": proto,
                    "port": port,
                    "type": conflict_type,
                    "count": len(group),
                    "addresses": addrs,
                    "processes": procs,
                    "severity": "high" if len(procs) > 1 else "medium",
                }
            )

    desired_conflicts: list[dict[str, Any]] = []
    for req in desired_ports or []:
        if not isinstance(req, dict):
            raise ValueError("Each desired_ports item must be an object")
        r_port = req.get("port")
        if isinstance(r_port, bool) or not isinstance(r_port, int) or not (1 <= r_port <= 65535):
            raise ValueError(f"Invalid desired port: {r_port!r}")
        r_proto = str(req.get("protocol", "tcp")).strip().lower()
        r_svc = str(req.get("service", f"service-{r_port}"))
        occupants = by_proto_port.get((r_proto, r_port), [])
        if occupants:
            desired_conflicts.append(
                {
                    "service": r_svc,
                    "protocol": r_proto,
                    "port": r_port,
                    "occupied_by": sorted({o["process"] for o in occupants}),
                    "addresses": sorted({o["address"] for o in occupants}),
                }
            )

    exposures: list[dict[str, Any]] = []
    for item in listeners:
        if item["is_wildcard"] and item["base_risk"] in {"high", "critical"}:
            exposures.append(
                {
                    "protocol": item["protocol"],
                    "port": item["port"],
                    "address": item["address"],
                    "process": item["process"],
                    "service": item["service"],
                    "severity": item["base_risk"],
                    "reason": f"Sensitive service '{item['service']}' is bound to wildcard address '{item['address']}'.",
                }
            )

    range_counts = {"system": 0, "registered": 0, "ephemeral": 0}
    for item in listeners:
        range_counts[item["port_range"]] += 1

    risk_level = "low"
    if any(e["severity"] == "critical" for e in exposures):
        risk_level = "critical"
    elif conflicts or desired_conflicts or any(e["severity"] == "high" for e in exposures):
        risk_level = "high"
    elif exposures:
        risk_level = "medium"

    return {
        "total_records": len(combined),
        "listening_count": len(listeners),
        "range_counts": range_counts,
        "risk_level": risk_level,
        "conflicts": conflicts,
        "desired_conflicts": desired_conflicts,
        "wildcard_exposures": exposures,
        "inventory": combined,
    }


def _find_free_ports(used: set[int], start: int, end: int, count: int) -> list[int]:
    free: list[int] = []
    for candidate in range(start, end + 1):
        if candidate not in used:
            free.append(candidate)
            if len(free) >= count:
                break
    return free


def suggest_remediation(
    entries: list[dict[str, Any]],
    desired_ports: list[dict[str, Any]] | None = None,
    preferred_range: list[int] | None = None,
) -> dict[str, Any]:
    """Generate a non-destructive remediation plan for port conflicts and exposures."""
    analysis = analyze_ports(entries=entries, desired_ports=desired_ports)
    if preferred_range is None:
        start, end = 18000, 18999
    else:
        if (
            not isinstance(preferred_range, list)
            or len(preferred_range) != 2
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in preferred_range)
        ):
            raise ValueError("preferred_range must be a two-integer [start, end] list")
        start, end = preferred_range[0], preferred_range[1]
        if not (1024 <= start <= end <= 65535):
            raise ValueError("preferred_range must satisfy 1024 <= start <= end <= 65535")

    used_ports = {item["port"] for item in analysis["inventory"] if item["state"] == "LISTEN"}
    needed = len(analysis["conflicts"]) + len(analysis["desired_conflicts"])
    pool = _find_free_ports(used_ports, start, end, max(needed, 1))
    pool_idx = 0

    def next_port() -> int | None:
        nonlocal pool_idx
        if pool_idx >= len(pool):
            return None
        value = pool[pool_idx]
        pool_idx += 1
        used_ports.add(value)
        return value

    actions: list[dict[str, Any]] = []
    for conflict in analysis["conflicts"]:
        alt = next_port()
        actions.append(
            {
                "kind": "reassign_port",
                "severity": conflict["severity"],
                "target_port": conflict["port"],
                "protocol": conflict["protocol"],
                "suggested_port": alt,
                "recommendation": (
                    f"Reconfigure one of {conflict['processes']} from port {conflict['port']} "
                    f"to free port {alt} (or isolate behind a local reverse proxy)."
                    if alt is not None
                    else f"No free port available in [{start}, {end}] for conflict on port {conflict['port']}."
                ),
            }
        )

    for d_conf in analysis["desired_conflicts"]:
        alt = next_port()
        actions.append(
            {
                "kind": "relocate_desired_service",
                "severity": "high",
                "service": d_conf["service"],
                "target_port": d_conf["port"],
                "protocol": d_conf["protocol"],
                "suggested_port": alt,
                "recommendation": (
                    f"Desired service '{d_conf['service']}' collides with {d_conf['occupied_by']} on port "
                    f"{d_conf['port']}; update service configuration to use port {alt}."
                    if alt is not None
                    else f"Expand preferred_range to allocate an alternative port for '{d_conf['service']}'."
                ),
            }
        )

    for exp in analysis["wildcard_exposures"]:
        actions.append(
            {
                "kind": "restrict_bind_scope",
                "severity": exp["severity"],
                "target_port": exp["port"],
                "protocol": exp["protocol"],
                "service": exp["service"],
                "recommendation": (
                    f"Bind '{exp['service']}' (port {exp['port']}) to a loopback interface instead of "
                    f"'{exp['address']}', and enforce firewall/auth controls if remote access is required."
                ),
            }
        )

    return {
        "risk_level": analysis["risk_level"],
        "action_count": len(actions),
        "preferred_range": [start, end],
        "actions": actions,
        "safety_note": "Plan-only output: no processes are terminated and no sockets are modified.",
    }


def map_service_registry(ports: list[int]) -> dict[str, Any]:
    """Look up service metadata for a list of port numbers."""
    if not isinstance(ports, list):
        raise ValueError("'ports' must be a list of integers")
    mappings: list[dict[str, Any]] = []
    for port in ports:
        if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
            raise ValueError(f"Invalid port number: {port!r}")
        entry = SERVICE_REGISTRY.get(port)
        mappings.append(
            {
                "port": port,
                "port_range": _classify_port_range(port),
                "known": entry is not None,
                "service": entry["service"] if entry else "custom",
                "category": entry["category"] if entry else "custom",
                "exposure_risk": entry["exposure_risk"] if entry else "low",
            }
        )
    return {"count": len(mappings), "mappings": mappings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_port_snapshot":
            result = analyze_ports(
                entries=args.get("entries"),
                proc_net_text=args.get("proc_net_text"),
                proc_protocol=str(args.get("proc_protocol", "tcp")),
                desired_ports=args.get("desired_ports"),
            )
            return {"ok": True, "result": result}
        if tool_name == "plan_port_remediation":
            if "entries" not in args:
                return {"ok": False, "error": "Missing required argument: entries"}
            result = suggest_remediation(
                entries=args["entries"],
                desired_ports=args.get("desired_ports"),
                preferred_range=args.get("preferred_range"),
            )
            return {"ok": True, "result": result}
        if tool_name == "lookup_service_ports":
            if "ports" not in args:
                return {"ok": False, "error": "Missing required argument: ports"}
            return {"ok": True, "result": map_service_registry(args["ports"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local Port Guard CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
