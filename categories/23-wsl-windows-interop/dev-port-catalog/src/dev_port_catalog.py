#!/usr/bin/env python3
"""Local Dev Service Registry & Port Map (pure Python 3.12 stdlib).

Offline service-port catalog for multi-project host and WSL dev stacks using
localhost endpoints only.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dev-port-catalog"

VALID_PROTOCOLS = frozenset({"tcp", "udp"})
MIN_PORT = 1
MAX_PORT = 65535
PRIVILEGED_MAX = 1023
EPHEMERAL_MIN = 49152
DEFAULT_RANGE_START = 3000
DEFAULT_RANGE_END = 9999

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_catalog",
        "description": (
            "Audit a multi-project localhost dev service catalog for port clashes, "
            "duplicate names, invalid ports, and privileged/ephemeral warnings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["services"],
        },
    },
    {
        "name": "reserve_service_ports",
        "description": (
            "Reserve non-colliding localhost ports for new dev services within "
            "a configurable range block."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                    "default": [],
                },
                "additions": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "range_start": {"type": "integer", "default": DEFAULT_RANGE_START},
                "range_end": {"type": "integer", "default": DEFAULT_RANGE_END},
            },
            "required": ["additions"],
        },
    },
    {
        "name": "lookup_service",
        "description": (
            "Search the dev port catalog by service name, project, distro, tag, "
            "or exact port number."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "query": {"type": "string", "default": ""},
                "port": {"type": "integer"},
                "distro": {"type": "string"},
            },
            "required": ["services"],
        },
    },
    {
        "name": "export_catalog",
        "description": (
            "Export a sorted dev service port catalog as a Markdown table, "
            "JSON registry manifest, or key-value summary."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json", "kv"],
                    "default": "markdown",
                },
            },
            "required": ["services"],
        },
    },
]


def _is_valid_port(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and MIN_PORT <= value <= MAX_PORT


def _normalize_service(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Service entry at index {index} must be an object")
    name = str(raw.get("name", f"svc-{index}")).strip() or f"svc-{index}"
    project = str(raw.get("project", "default")).strip() or "default"
    distro = str(raw.get("distro", "wsl")).strip().lower() or "wsl"
    protocol = str(raw.get("protocol", "tcp")).strip().lower()
    scheme = str(raw.get("scheme", "http")).strip().lower() or "http"
    port = raw.get("port")
    tags_raw = raw.get("tags", [])
    tags = [str(t).strip().lower() for t in tags_raw if str(t).strip()] if isinstance(tags_raw, list) else []
    description = str(raw.get("description", "")).strip()
    endpoint = f"{scheme}://localhost:{port}" if _is_valid_port(port) else f"{scheme}://localhost"

    return {
        "index": index,
        "name": name,
        "project": project,
        "distro": distro,
        "protocol": protocol,
        "scheme": scheme,
        "host": "localhost",
        "port": port,
        "endpoint": endpoint,
        "tags": tags,
        "description": description,
    }


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 20, "warning": 8, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_catalog(services: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate a localhost dev service catalog for clashes and naming hygiene."""
    if not isinstance(services, list):
        raise ValueError("services must be a list of objects")

    normalized = [_normalize_service(item, i) for i, item in enumerate(services)]
    findings: list[dict[str, Any]] = []
    seen_ports: dict[tuple[str, int], dict[str, Any]] = {}
    seen_names: dict[tuple[str, str, str], int] = {}

    for svc in normalized:
        if svc["protocol"] not in VALID_PROTOCOLS:
            findings.append({
                "code": "INVALID_PROTOCOL",
                "severity": "error",
                "service": svc["name"],
                "message": f"Unsupported protocol {svc['protocol']!r}.",
            })
        if not _is_valid_port(svc["port"]):
            findings.append({
                "code": "INVALID_PORT",
                "severity": "error",
                "service": svc["name"],
                "message": f"Invalid port {svc['port']!r}; expected integer 1..65535.",
            })
            continue

        if svc["port"] <= PRIVILEGED_MAX:
            findings.append({
                "code": "PRIVILEGED_DEV_PORT",
                "severity": "warning",
                "service": svc["name"],
                "message": f"Port {svc['port']} is privileged (<1024); prefer >=1024 for dev stacks.",
            })
        elif svc["port"] >= EPHEMERAL_MIN:
            findings.append({
                "code": "EPHEMERAL_DEV_PORT",
                "severity": "warning",
                "service": svc["name"],
                "message": f"Port {svc['port']} is in the ephemeral range ({EPHEMERAL_MIN}+).",
            })

        port_key = (svc["protocol"], svc["port"])
        if port_key in seen_ports:
            other = seen_ports[port_key]
            findings.append({
                "code": "PORT_COLLISION",
                "severity": "error",
                "service": svc["name"],
                "message": (
                    f"{svc['protocol']}/{svc['port']} collides between "
                    f"{other['project']}:{other['name']} ({other['distro']}) and "
                    f"{svc['project']}:{svc['name']} ({svc['distro']})."
                ),
            })
        else:
            seen_ports[port_key] = svc

        name_key = (svc["project"].lower(), svc["name"].lower(), svc["distro"])
        if name_key in seen_names:
            findings.append({
                "code": "DUPLICATE_SERVICE_NAME",
                "severity": "error",
                "service": svc["name"],
                "message": f"Duplicate service {svc['project']}:{svc['name']} in {svc['distro']}.",
            })
        else:
            seen_names[name_key] = svc["index"]

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_services": len(normalized),
        "unique_ports": len(seen_ports),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "health_score": _score(findings),
    }


def reserve_service_ports(
    additions: list[dict[str, Any]],
    services: list[dict[str, Any]] | None = None,
    range_start: int = DEFAULT_RANGE_START,
    range_end: int = DEFAULT_RANGE_END,
) -> dict[str, Any]:
    """Reserve non-colliding localhost ports for new services."""
    if not isinstance(additions, list):
        raise ValueError("additions must be a list of objects")
    existing = services or []
    if range_start < PRIVILEGED_MAX + 1:
        range_start = PRIVILEGED_MAX + 1
    if range_end > EPHEMERAL_MIN - 1:
        range_end = EPHEMERAL_MIN - 1
    if range_start > range_end:
        raise ValueError("Invalid port reservation range")

    used: set[tuple[str, int]] = set()
    updated_catalog: list[dict[str, Any]] = []
    for i, raw in enumerate(existing):
        svc = _normalize_service(raw, i)
        if _is_valid_port(svc["port"]) and svc["protocol"] in VALID_PROTOCOLS:
            used.add((svc["protocol"], svc["port"]))
        updated_catalog.append(svc)

    reserved: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for i, raw in enumerate(additions):
        svc = _normalize_service(raw, len(updated_catalog) + i)
        if svc["protocol"] not in VALID_PROTOCOLS:
            failures.append({"service": svc["name"], "reason": "invalid_protocol"})
            continue

        preferred = raw.get("preferred_port")
        chosen: int | None = None
        relocated = False

        if (
            _is_valid_port(preferred)
            and preferred > PRIVILEGED_MAX
            and (svc["protocol"], preferred) not in used
        ):
            chosen = preferred
        else:
            for candidate in range(range_start, range_end + 1):
                if (svc["protocol"], candidate) not in used:
                    chosen = candidate
                    relocated = preferred is not None and candidate != preferred
                    break

        if chosen is None:
            failures.append({"service": svc["name"], "reason": "range_exhausted"})
            continue

        used.add((svc["protocol"], chosen))
        svc["port"] = chosen
        svc["endpoint"] = f"{svc['scheme']}://localhost:{chosen}"
        updated_catalog.append(svc)
        reserved.append({
            "name": svc["name"],
            "project": svc["project"],
            "distro": svc["distro"],
            "protocol": svc["protocol"],
            "preferred_port": preferred,
            "allocated_port": chosen,
            "endpoint": svc["endpoint"],
            "relocated": relocated,
        })

    return {
        "reserved_count": len(reserved),
        "failed_count": len(failures),
        "reserved": reserved,
        "failures": failures,
        "catalog_size": len(updated_catalog),
    }


def lookup_service(
    services: list[dict[str, Any]],
    query: str = "",
    port: int | None = None,
    distro: str | None = None,
) -> dict[str, Any]:
    """Query the service port catalog by text, port, or distro."""
    if not isinstance(services, list):
        raise ValueError("services must be a list of objects")
    q = query.strip().lower()
    d_filter = distro.strip().lower() if distro else None
    matches: list[dict[str, Any]] = []

    for i, raw in enumerate(services):
        svc = _normalize_service(raw, i)
        if port is not None and svc["port"] != port:
            continue
        if d_filter and svc["distro"] != d_filter:
            continue
        if q:
            haystack = " ".join([
                svc["name"],
                svc["project"],
                svc["distro"],
                svc["description"],
                " ".join(svc["tags"]),
            ]).lower()
            if q not in haystack:
                continue
        matches.append({
            "name": svc["name"],
            "project": svc["project"],
            "distro": svc["distro"],
            "protocol": svc["protocol"],
            "port": svc["port"],
            "endpoint": svc["endpoint"],
            "tags": svc["tags"],
        })

    matches.sort(key=lambda item: (item["port"] or 0, item["project"], item["name"]))
    return {
        "match_count": len(matches),
        "matches": matches,
    }


def export_catalog(
    services: list[dict[str, Any]],
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Render a sorted service port registry in markdown, json, or kv format."""
    if not isinstance(services, list):
        raise ValueError("services must be a list of objects")
    if output_format not in ("markdown", "json", "kv"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    rows = [_normalize_service(item, i) for i, item in enumerate(services)]
    rows.sort(key=lambda x: (x["port"] if _is_valid_port(x["port"]) else 0, x["project"], x["name"]))

    if output_format == "markdown":
        lines = [
            "| Port | Proto | Project | Service | Distro | Endpoint |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            lines.append(
                f"| {r['port']} | {r['protocol']} | {r['project']} | "
                f"{r['name']} | {r['distro']} | `{r['endpoint']}` |"
            )
        rendered = "\n".join(lines) + "\n"
    elif output_format == "kv":
        rendered = "\n".join(
            f"{r['project']}.{r['name']}={r['endpoint']} ({r['distro']}/{r['protocol']})"
            for r in rows
        ) + ("\n" if rows else "")
    else:
        rendered = json.dumps(
            {
                "schema_version": "1.0",
                "host": "localhost",
                "services": [
                    {
                        "name": r["name"],
                        "project": r["project"],
                        "distro": r["distro"],
                        "protocol": r["protocol"],
                        "port": r["port"],
                        "endpoint": r["endpoint"],
                        "tags": r["tags"],
                    }
                    for r in rows
                ],
            },
            indent=2,
            ensure_ascii=False,
        )

    return {
        "output_format": output_format,
        "service_count": len(rows),
        "rendered": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the dev port catalog."""
    args = arguments or {}
    if name == "audit_catalog":
        return audit_catalog(services=args["services"])
    if name == "reserve_service_ports":
        return reserve_service_ports(
            additions=args["additions"],
            services=args.get("services", []),
            range_start=int(args.get("range_start", DEFAULT_RANGE_START)),
            range_end=int(args.get("range_end", DEFAULT_RANGE_END)),
        )
    if name == "lookup_service":
        return lookup_service(
            services=args["services"],
            query=args.get("query", ""),
            port=args.get("port"),
            distro=args.get("distro"),
        )
    if name == "export_catalog":
        return export_catalog(
            services=args["services"],
            output_format=args.get("output_format", "markdown"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local Dev Service Registry & Port Map")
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
