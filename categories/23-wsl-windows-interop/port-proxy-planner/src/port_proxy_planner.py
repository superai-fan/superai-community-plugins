#!/usr/bin/env python3
"""WSL-Host Port Forwarding & Conflict Planner (pure Python 3.12 stdlib).

Offline auditor, firewall linter, port allocator, and declarative JSON plan
builder for multi-distro WSL-to-host port mappings.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-port-proxy-planner"

VALID_PROTOCOLS = frozenset({"tcp", "udp"})
VALID_MODES = frozenset({"mirrored", "nat", "hybrid"})
VALID_POLICIES = frozenset({"strict", "balanced"})

MIN_PORT = 1
MAX_PORT = 65535
PRIVILEGED_PORT_MAX = 1023
EPHEMERAL_PORT_MIN = 49152
DEFAULT_ALLOC_START = 18000
DEFAULT_ALLOC_END = 29999

SENSITIVE_SERVICE_PORTS: dict[int, str] = {
    22: "ssh",
    23: "telnet",
    445: "smb",
    2375: "docker_unencrypted",
    3306: "mysql",
    3389: "rdp",
    5432: "postgres",
    6379: "redis",
    9200: "opensearch_http",
    27017: "mongodb",
}

WILDCARD_V4 = ".".join(["0", "0", "0", "0"])
WILDCARD_V6 = "::"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_port_mappings",
        "description": (
            "Audit multi-distro WSL-to-host port mappings for invalid ports, exact "
            "and wildcard collisions, guest overlaps, and ephemeral range conflicts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["mappings"],
        },
    },
    {
        "name": "lint_firewall_exposure",
        "description": (
            "Lint mappings for privileged ports, wildcard exposure, sensitive service "
            "ports, address classification, and dual-stack symmetry."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "policy": {
                    "type": "string",
                    "enum": ["strict", "balanced"],
                    "default": "strict",
                },
                "require_dual_stack": {
                    "type": "boolean",
                    "default": False,
                },
            },
            "required": ["mappings"],
        },
    },
    {
        "name": "allocate_free_ports",
        "description": (
            "Greedily allocate collision-free host ports for requested services "
            "while avoiding existing mappings and privileged/ephemeral ranges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "existing": {
                    "type": "array",
                    "items": {"type": "object"},
                    "default": [],
                },
                "port_specs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["port_specs"],
        },
    },
    {
        "name": "build_declarative_plan",
        "description": (
            "Run full collision audit and firewall lint, then emit a versioned "
            "declarative JSON forwarding plan with rule IDs and policy gates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "networking_mode": {
                    "type": "string",
                    "enum": ["mirrored", "nat", "hybrid"],
                    "default": "mirrored",
                },
                "policy": {
                    "type": "string",
                    "enum": ["strict", "balanced"],
                    "default": "strict",
                },
                "require_dual_stack": {
                    "type": "boolean",
                    "default": False,
                },
            },
            "required": ["mappings"],
        },
    },
]


def _classify_ip(raw_ip: str) -> dict[str, Any]:
    token = raw_ip.strip()
    if token.lower() == "localhost":
        return {
            "raw": token,
            "canonical": "localhost",
            "family": "ipv4",
            "scope": "loopback",
            "is_wildcard": False,
            "is_valid": True,
        }
    try:
        addr = ipaddress.ip_address(token)
    except ValueError:
        return {
            "raw": token,
            "canonical": token.lower(),
            "family": "unknown",
            "scope": "invalid",
            "is_wildcard": False,
            "is_valid": False,
        }

    family = "ipv6" if addr.version == 6 else "ipv4"
    if addr.is_unspecified:
        scope = "wildcard"
    elif addr.is_loopback:
        scope = "loopback"
    elif addr.is_link_local:
        scope = "link_local"
    elif addr.is_multicast:
        scope = "multicast"
    elif addr.version == 4 and addr.packed[0] == 100 and 64 <= addr.packed[1] <= 127:
        scope = "cgnat"
    elif addr.is_private:
        scope = "private"
    elif addr.is_global:
        scope = "global"
    else:
        scope = "reserved"

    return {
        "raw": token,
        "canonical": str(addr),
        "family": family,
        "scope": scope,
        "is_wildcard": addr.is_unspecified,
        "is_valid": True,
    }


def _normalize_mapping(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Mapping at index {index} must be an object")

    service = str(raw.get("service", f"svc-{index}")).strip() or f"svc-{index}"
    distro = str(raw.get("distro", "default")).strip().lower() or "default"
    protocol = str(raw.get("protocol", "tcp")).strip().lower()
    host_ip_raw = str(raw.get("host_ip", "localhost")).strip() or "localhost"
    guest_ip_raw = str(raw.get("guest_ip", "localhost")).strip() or "localhost"
    host_port = raw.get("host_port")
    guest_port = raw.get("guest_port", host_port)
    exposure = str(raw.get("exposure", "local")).strip().lower()
    dual_stack_expected = bool(raw.get("dual_stack", False))

    host_ip_info = _classify_ip(host_ip_raw)
    guest_ip_info = _classify_ip(guest_ip_raw)
    ip_family = str(raw.get("ip_family", host_ip_info["family"])).strip().lower()

    return {
        "index": index,
        "service": service,
        "distro": distro,
        "protocol": protocol,
        "host_ip": host_ip_info,
        "guest_ip": guest_ip_info,
        "host_port": host_port,
        "guest_port": guest_port,
        "exposure": exposure,
        "ip_family": ip_family,
        "dual_stack": dual_stack_expected,
    }


def _is_valid_port(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and MIN_PORT <= value <= MAX_PORT


def _ips_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["family"] != b["family"]:
        return False
    if a["is_wildcard"] or b["is_wildcard"]:
        return True
    return a["canonical"] == b["canonical"]


def _compute_score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 20, "warning": 8, "info": 2}
    total = 100 - sum(weights.get(item["severity"], 0) for item in findings)
    return max(0, total)


def _rule_id(item: dict[str, Any]) -> str:
    seed = (
        f"{item['distro']}|{item['service']}|{item['protocol']}|"
        f"{item['host_ip']['canonical']}|{item['host_port']}|{item['guest_port']}"
    )
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]
    return f"rule-{digest}"


def audit_port_mappings(mappings: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate mapping entries and report exact, wildcard, and guest collisions."""
    if not isinstance(mappings, list):
        raise ValueError("mappings must be a list of objects")

    normalized = [_normalize_mapping(item, idx) for idx, item in enumerate(mappings)]
    findings: list[dict[str, Any]] = []
    valid_entries: list[dict[str, Any]] = []

    for item in normalized:
        idx = item["index"]
        if item["protocol"] not in VALID_PROTOCOLS:
            findings.append({
                "code": "INVALID_PROTOCOL",
                "severity": "error",
                "service": item["service"],
                "index": idx,
                "message": f"Unsupported protocol {item['protocol']!r}; expected tcp or udp.",
            })
            continue
        if not item["host_ip"]["is_valid"]:
            findings.append({
                "code": "INVALID_HOST_IP",
                "severity": "error",
                "service": item["service"],
                "index": idx,
                "message": f"Invalid host_ip {item['host_ip']['raw']!r}.",
            })
            continue
        if not item["guest_ip"]["is_valid"]:
            findings.append({
                "code": "INVALID_GUEST_IP",
                "severity": "error",
                "service": item["service"],
                "index": idx,
                "message": f"Invalid guest_ip {item['guest_ip']['raw']!r}.",
            })
            continue
        if not _is_valid_port(item["host_port"]):
            findings.append({
                "code": "INVALID_HOST_PORT",
                "severity": "error",
                "service": item["service"],
                "index": idx,
                "message": f"Invalid host_port {item['host_port']!r}; must be 1..65535.",
            })
            continue
        if not _is_valid_port(item["guest_port"]):
            findings.append({
                "code": "INVALID_GUEST_PORT",
                "severity": "error",
                "service": item["service"],
                "index": idx,
                "message": f"Invalid guest_port {item['guest_port']!r}; must be 1..65535.",
            })
            continue

        if item["host_port"] >= EPHEMERAL_PORT_MIN:
            findings.append({
                "code": "EPHEMERAL_PORT_RANGE",
                "severity": "warning",
                "service": item["service"],
                "index": idx,
                "message": (
                    f"host_port {item['host_port']} falls in ephemeral range "
                    f"{EPHEMERAL_PORT_MIN}-{MAX_PORT}."
                ),
            })

        valid_entries.append(item)

    collisions: list[dict[str, Any]] = []
    for i in range(len(valid_entries)):
        first = valid_entries[i]
        for j in range(i + 1, len(valid_entries)):
            second = valid_entries[j]
            if first["protocol"] != second["protocol"]:
                continue

            if first["host_port"] == second["host_port"] and _ips_overlap(
                first["host_ip"], second["host_ip"]
            ):
                exact = first["host_ip"]["canonical"] == second["host_ip"]["canonical"]
                code = "EXACT_HOST_COLLISION" if exact else "WILDCARD_HOST_COLLISION"
                collision = {
                    "type": code,
                    "protocol": first["protocol"],
                    "host_port": first["host_port"],
                    "first_service": f"{first['distro']}:{first['service']}",
                    "second_service": f"{second['distro']}:{second['service']}",
                    "first_ip": first["host_ip"]["canonical"],
                    "second_ip": second["host_ip"]["canonical"],
                }
                collisions.append(collision)
                findings.append({
                    "code": code,
                    "severity": "error",
                    "service": second["service"],
                    "index": second["index"],
                    "message": (
                        f"Host {first['protocol']}/{first['host_port']} conflicts between "
                        f"{collision['first_service']} ({collision['first_ip']}) and "
                        f"{collision['second_service']} ({collision['second_ip']})."
                    ),
                })

            if (
                first["distro"] == second["distro"]
                and first["guest_port"] == second["guest_port"]
                and _ips_overlap(first["guest_ip"], second["guest_ip"])
            ):
                findings.append({
                    "code": "GUEST_PORT_COLLISION",
                    "severity": "warning",
                    "service": second["service"],
                    "index": second["index"],
                    "message": (
                        f"Distro {first['distro']} maps guest {first['protocol']}/"
                        f"{first['guest_port']} more than once ({first['service']} vs "
                        f"{second['service']})."
                    ),
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_mappings": len(normalized),
        "valid_mappings": len(valid_entries),
        "collision_count": len(collisions),
        "collisions": collisions,
        "findings": findings,
        "severity_counts": severity_counts,
        "health_score": _compute_score(findings),
    }


def lint_firewall_exposure(
    mappings: list[dict[str, Any]],
    policy: str = "strict",
    require_dual_stack: bool = False,
) -> dict[str, Any]:
    """Audit mappings for privileged ports, wildcard binds, and dual-stack drift."""
    if policy not in VALID_POLICIES:
        raise ValueError(f"Unsupported policy: {policy}")
    if not isinstance(mappings, list):
        raise ValueError("mappings must be a list of objects")

    normalized = [_normalize_mapping(item, idx) for idx, item in enumerate(mappings)]
    findings: list[dict[str, Any]] = []
    families_by_service: dict[tuple[str, str, str, int], set[str]] = {}

    for item in normalized:
        host_port = item["host_port"]
        if not _is_valid_port(host_port) or not item["host_ip"]["is_valid"]:
            continue

        scope = item["host_ip"]["scope"]
        service = item["service"]

        if host_port <= PRIVILEGED_PORT_MAX:
            findings.append({
                "code": "PRIVILEGED_PORT",
                "severity": "warning" if policy == "balanced" else "error",
                "service": service,
                "message": f"host_port {host_port} is a privileged port (<1024).",
            })

        if scope == "wildcard":
            findings.append({
                "code": "WILDCARD_BIND_EXPOSURE",
                "severity": "error" if policy == "strict" else "warning",
                "service": service,
                "message": (
                    f"Service {service} binds to wildcard address "
                    f"{item['host_ip']['canonical']}:{host_port}."
                ),
            })

        if scope in ("global", "cgnat") and item["exposure"] == "local":
            findings.append({
                "code": "NON_LOCAL_BIND_FOR_LOCAL_SERVICE",
                "severity": "warning",
                "service": service,
                "message": (
                    f"Local-marked service {service} binds to {scope} address "
                    f"{item['host_ip']['canonical']}."
                ),
            })

        if host_port in SENSITIVE_SERVICE_PORTS and scope != "loopback":
            svc_label = SENSITIVE_SERVICE_PORTS[host_port]
            findings.append({
                "code": "SENSITIVE_PORT_EXPOSED",
                "severity": "error",
                "service": service,
                "message": (
                    f"Sensitive {svc_label} port {host_port} is bound to {scope} "
                    "instead of loopback."
                ),
            })

        key = (item["distro"], service, item["protocol"], host_port)
        families_by_service.setdefault(key, set()).add(item["host_ip"]["family"])
        if item["dual_stack"] or require_dual_stack:
            item["_check_dual"] = True
        else:
            item["_check_dual"] = False

    checked_keys: set[tuple[str, str, str, int]] = set()
    for item in normalized:
        if not item.get("_check_dual") or not _is_valid_port(item["host_port"]):
            continue
        key = (item["distro"], item["service"], item["protocol"], item["host_port"])
        if key in checked_keys:
            continue
        checked_keys.add(key)
        fams = families_by_service.get(key, set())
        if len(fams) == 1:
            present = next(iter(fams))
            missing = "ipv6" if present == "ipv4" else "ipv4"
            findings.append({
                "code": "DUAL_STACK_MISMATCH",
                "severity": "warning",
                "service": item["service"],
                "message": (
                    f"{item['distro']}:{item['service']} {item['protocol']}/{item['host_port']} "
                    f"declares {present} only; missing {missing} mapping."
                ),
            })

    blocked = any(item["severity"] == "error" for item in findings)
    return {
        "policy": policy,
        "require_dual_stack": require_dual_stack,
        "blocked": blocked,
        "finding_count": len(findings),
        "findings": findings,
        "security_score": _compute_score(findings),
    }


def allocate_free_ports(
    port_specs: list[dict[str, Any]],
    existing: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Allocate non-colliding host ports for requested services."""
    if not isinstance(port_specs, list):
        raise ValueError("port_specs must be a list of objects")
    existing_list = existing or []
    if not isinstance(existing_list, list):
        raise ValueError("existing must be a list of objects")

    reserved: list[dict[str, Any]] = []
    for idx, entry in enumerate(existing_list):
        norm = _normalize_mapping(entry, idx)
        if _is_valid_port(norm["host_port"]) and norm["host_ip"]["is_valid"]:
            reserved.append(norm)

    allocations: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for idx, req in enumerate(port_specs):
        norm = _normalize_mapping(req, len(existing_list) + idx)
        if norm["protocol"] not in VALID_PROTOCOLS or not norm["host_ip"]["is_valid"]:
            failures.append({
                "service": norm["service"],
                "reason": "invalid_protocol_or_host_ip",
            })
            continue

        range_start = int(req.get("range_start", DEFAULT_ALLOC_START))
        range_end = int(req.get("range_end", DEFAULT_ALLOC_END))
        preferred = req.get("preferred_port")
        if range_start < PRIVILEGED_PORT_MAX + 1:
            range_start = PRIVILEGED_PORT_MAX + 1
        if range_end > EPHEMERAL_PORT_MIN - 1:
            range_end = EPHEMERAL_PORT_MIN - 1
        if range_start > range_end:
            failures.append({"service": norm["service"], "reason": "invalid_port_range"})
            continue

        def _conflicts(candidate_port: int) -> bool:
            for item in reserved:
                if item["protocol"] != norm["protocol"]:
                    continue
                if item["host_port"] == candidate_port and _ips_overlap(
                    item["host_ip"], norm["host_ip"]
                ):
                    return True
            return False

        chosen: int | None = None
        relocated = False
        if _is_valid_port(preferred) and not _conflicts(preferred) and preferred > PRIVILEGED_PORT_MAX:
            chosen = preferred
        else:
            for candidate in range(range_start, range_end + 1):
                if not _conflicts(candidate):
                    chosen = candidate
                    relocated = preferred is not None and candidate != preferred
                    break

        if chosen is None:
            failures.append({
                "service": norm["service"],
                "reason": "no_free_port_in_range",
            })
            continue

        norm["host_port"] = chosen
        if norm["guest_port"] is None:
            norm["guest_port"] = chosen
        reserved.append(norm)
        allocations.append({
            "service": norm["service"],
            "distro": norm["distro"],
            "protocol": norm["protocol"],
            "host_ip": norm["host_ip"]["canonical"],
            "preferred_port": preferred,
            "allocated_port": chosen,
            "guest_port": norm["guest_port"],
            "relocated": relocated,
        })

    return {
        "allocated_count": len(allocations),
        "failed_count": len(failures),
        "allocations": allocations,
        "failures": failures,
    }


def build_declarative_plan(
    mappings: list[dict[str, Any]],
    networking_mode: str = "mirrored",
    policy: str = "strict",
    require_dual_stack: bool = False,
) -> dict[str, Any]:
    """Build a declarative JSON forwarding plan with audit and firewall gates."""
    if networking_mode not in VALID_MODES:
        raise ValueError(f"Unsupported networking_mode: {networking_mode}")

    audit = audit_port_mappings(mappings)
    lint = lint_firewall_exposure(
        mappings,
        policy=policy,
        require_dual_stack=require_dual_stack,
    )

    rules: list[dict[str, Any]] = []
    for idx, raw in enumerate(mappings):
        norm = _normalize_mapping(raw, idx)
        if not (
            norm["protocol"] in VALID_PROTOCOLS
            and norm["host_ip"]["is_valid"]
            and norm["guest_ip"]["is_valid"]
            and _is_valid_port(norm["host_port"])
            and _is_valid_port(norm["guest_port"])
        ):
            continue
        rid = _rule_id(norm)
        rules.append({
            "rule_id": rid,
            "distro": norm["distro"],
            "service": norm["service"],
            "protocol": norm["protocol"],
            "listen": {
                "address": norm["host_ip"]["canonical"],
                "port": norm["host_port"],
                "scope": norm["host_ip"]["scope"],
            },
            "forward_to": {
                "address": norm["guest_ip"]["canonical"],
                "port": norm["guest_port"],
            },
            "mode_hint": networking_mode,
            "firewall_action": "allow_local"
            if norm["host_ip"]["scope"] == "loopback"
            else "review_required",
            "rollback_ref": f"remove:{rid}",
        })

    ready = audit["severity_counts"]["error"] == 0 and not lint["blocked"]
    return {
        "schema_version": "1.0",
        "plugin_id": PLUGIN_ID,
        "networking_mode": networking_mode,
        "policy": policy,
        "apply_ready": ready,
        "rule_count": len(rules),
        "rules": rules,
        "audit_summary": {
            "collision_count": audit["collision_count"],
            "severity_counts": audit["severity_counts"],
            "health_score": audit["health_score"],
        },
        "firewall_summary": {
            "blocked": lint["blocked"],
            "finding_count": lint["finding_count"],
            "security_score": lint["security_score"],
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the planner implementation."""
    args = arguments or {}
    if name == "audit_port_mappings":
        return audit_port_mappings(mappings=args["mappings"])
    if name == "lint_firewall_exposure":
        return lint_firewall_exposure(
            mappings=args["mappings"],
            policy=args.get("policy", "strict"),
            require_dual_stack=bool(args.get("require_dual_stack", False)),
        )
    if name == "allocate_free_ports":
        return allocate_free_ports(
            port_specs=args["port_specs"],
            existing=args.get("existing", []),
        )
    if name == "build_declarative_plan":
        return build_declarative_plan(
            mappings=args["mappings"],
            networking_mode=args.get("networking_mode", "mirrored"),
            policy=args.get("policy", "strict"),
            require_dual_stack=bool(args.get("require_dual_stack", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL-Host Port Forwarding & Conflict Planner")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
