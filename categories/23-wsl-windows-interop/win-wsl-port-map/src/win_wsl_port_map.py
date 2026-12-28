"""Multi-Project Port Allocation & Env Spec plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-port-map"

SAFE_KEY_RE = re.compile(r"[^A-Za-z0-9]+")
ALLOWED_SCHEMES = frozenset({"http", "https", "ws", "wss", "grpc", "postgres", "redis", "tcp"})
MIN_PORT = 1
MAX_PORT = 65535
PRIVILEGED_LIMIT = 1024
DEFAULT_BASE_PORT = 31000
DEFAULT_BLOCK_SIZE = 20
DEFAULT_DISTRO_BLOCK = 500
RESERVED_HOSTNAMES = frozenset({"localhost"})
SEVERITY_PENALTY = {"error": 25, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_project_ports",
        "description": "Deterministically allocate non-overlapping port ranges and localhost URLs across multiple projects and services.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "projects": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of project specs with name, optional distro, and services list.",
                },
                "base_port": {
                    "type": "integer",
                    "description": "Starting port number (default 31000).",
                },
                "block_size": {
                    "type": "integer",
                    "description": "Number of ports reserved per project (default 20).",
                },
                "reserved_ports": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional list of already occupied ports to skip.",
                },
            },
            "required": ["projects"],
        },
    },
    {
        "name": "audit_port_allocations",
        "description": "Audit port allocation entries for duplicate ports, out-of-range values, privileged ports, and non-localhost hosts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "allocations": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of allocation records with project, service, port, and optional host/distro.",
                },
                "ranges": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Optional project range records with project, start_port, and end_port to check overlap.",
                },
            },
            "required": ["allocations"],
        },
    },
    {
        "name": "export_service_config",
        "description": "Export clean KEY=VALUE config lines and localhost service-discovery URLs for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Project identifier used as variable prefix.",
                },
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of service objects with name, port, and optional scheme/path.",
                },
                "include_urls": {
                    "type": "boolean",
                    "description": "Include full localhost service URL variables (default true).",
                },
            },
            "required": ["project", "services"],
        },
    },
    {
        "name": "plan_distro_port_blocks",
        "description": "Partition a contiguous non-overlapping port pool across WSL distros with optional guard buffers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "distros": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered list of WSL distro names.",
                },
                "base_port": {
                    "type": "integer",
                    "description": "Starting port for the pool (default 32000).",
                },
                "block_size": {
                    "type": "integer",
                    "description": "Ports per distro block (default 500).",
                },
                "gap": {
                    "type": "integer",
                    "description": "Unassigned guard gap between blocks (default 0).",
                },
            },
            "required": ["distros"],
        },
    },
]


def _env_key(text: str) -> str:
    cleaned = SAFE_KEY_RE.sub("_", text.strip()).strip("_").upper()
    return cleaned or "SERVICE"


def _validate_port(port: Any, label: str = "port") -> int:
    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError(f"{label} must be an integer")
    if port < MIN_PORT or port > MAX_PORT:
        raise ValueError(f"{label} {port} out of range ({MIN_PORT}..{MAX_PORT})")
    return port


def allocate_project_ports(
    projects: list[dict[str, Any]],
    base_port: int = DEFAULT_BASE_PORT,
    block_size: int = DEFAULT_BLOCK_SIZE,
    reserved_ports: list[int] | None = None,
) -> dict[str, Any]:
    """Deterministically allocate contiguous non-overlapping port blocks per project."""
    if not isinstance(projects, list) or not projects:
        raise ValueError("projects must be a non-empty list of objects")
    cursor = _validate_port(base_port, "base_port")
    if isinstance(block_size, bool) or not isinstance(block_size, int) or block_size < 1:
        raise ValueError("block_size must be a positive integer")
    reserved = {_validate_port(p, "reserved_port") for p in (reserved_ports or [])}

    allocated_projects: list[dict[str, Any]] = []
    flat_allocations: list[dict[str, Any]] = []
    used_ports: set[int] = set(reserved)

    for idx, proj in enumerate(projects):
        if not isinstance(proj, dict):
            raise ValueError(f"project at index {idx} must be an object")
        name = str(proj.get("name", "")).strip()
        if not name:
            raise ValueError(f"project at index {idx} must include a non-empty name")
        distro = str(proj.get("distro", "default")).strip() or "default"
        raw_services = proj.get("services", ["app"])
        if not isinstance(raw_services, list) or not raw_services:
            raise ValueError(f"project '{name}' services must be a non-empty list")

        needed = len(raw_services)
        span = max(block_size, needed)
        while cursor + span - 1 <= MAX_PORT:
            block_ports = range(cursor, cursor + span)
            if not any(p in used_ports for p in block_ports):
                break
            cursor += span
        else:
            raise ValueError(f"exhausted available port range while allocating '{name}'")

        start_port = cursor
        end_port = cursor + span - 1
        service_map: dict[str, dict[str, Any]] = {}
        for offset, svc_raw in enumerate(raw_services):
            if isinstance(svc_raw, str):
                svc_name, scheme = svc_raw.strip(), "http"
            elif isinstance(svc_raw, dict):
                svc_name = str(svc_raw.get("name", "")).strip()
                scheme = str(svc_raw.get("scheme", "http")).strip().lower()
            else:
                raise ValueError(f"invalid service definition in project '{name}'")
            if not svc_name:
                raise ValueError(f"project '{name}' contains empty service name")
            if scheme not in ALLOWED_SCHEMES:
                scheme = "tcp"
            port = start_port + offset
            used_ports.add(port)
            url = f"{scheme}://localhost:{port}"
            service_map[svc_name] = {"port": port, "scheme": scheme, "host": "localhost", "url": url}
            flat_allocations.append(
                {
                    "project": name,
                    "distro": distro,
                    "service": svc_name,
                    "port": port,
                    "host": "localhost",
                    "scheme": scheme,
                    "url": url,
                }
            )

        allocated_projects.append(
            {
                "name": name,
                "distro": distro,
                "start_port": start_port,
                "end_port": end_port,
                "capacity": span,
                "services": service_map,
            }
        )
        cursor = end_port + 1

    return {
        "project_count": len(allocated_projects),
        "service_count": len(flat_allocations),
        "base_port": base_port,
        "next_free_port": cursor,
        "projects": allocated_projects,
        "allocations": flat_allocations,
    }


def audit_port_allocations(
    allocations: list[dict[str, Any]],
    ranges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audit port allocations and optional project port ranges for conflicts."""
    if not isinstance(allocations, list):
        raise ValueError("allocations must be a list of objects")

    findings: list[dict[str, Any]] = []
    seen_ports: dict[int, dict[str, Any]] = {}

    for idx, item in enumerate(allocations):
        if not isinstance(item, dict):
            raise ValueError(f"allocation at index {idx} must be an object")
        project = str(item.get("project", f"proj_{idx}")).strip()
        service = str(item.get("service", f"svc_{idx}")).strip()
        host = str(item.get("host", "localhost")).strip().lower()
        target = f"{project}/{service}"

        raw_port = item.get("port")
        if isinstance(raw_port, bool) or not isinstance(raw_port, int):
            findings.append(
                {
                    "code": "INVALID_PORT_TYPE",
                    "severity": "error",
                    "target": target,
                    "message": "Port must be an integer.",
                }
            )
            continue
        if raw_port < MIN_PORT or raw_port > MAX_PORT:
            findings.append(
                {
                    "code": "PORT_OUT_OF_RANGE",
                    "severity": "error",
                    "target": target,
                    "message": f"Port {raw_port} is outside {MIN_PORT}..{MAX_PORT}.",
                }
            )
            continue
        if raw_port < PRIVILEGED_LIMIT:
            findings.append(
                {
                    "code": "PRIVILEGED_PORT",
                    "severity": "warning",
                    "target": target,
                    "message": f"Port {raw_port} requires elevated privileges on Linux/WSL.",
                }
            )
        if host not in RESERVED_HOSTNAMES:
            findings.append(
                {
                    "code": "NON_LOCALHOST_HOST",
                    "severity": "warning",
                    "target": target,
                    "message": f"Host '{host}' deviates from localhost-only service discovery convention.",
                }
            )
        if raw_port in seen_ports:
            prev = seen_ports[raw_port]
            findings.append(
                {
                    "code": "DUPLICATE_PORT_COLLISION",
                    "severity": "error",
                    "target": target,
                    "message": f"Port {raw_port} collides with {prev['project']}/{prev['service']}.",
                }
            )
        else:
            seen_ports[raw_port] = {"project": project, "service": service}

    if ranges is not None:
        if not isinstance(ranges, list):
            raise ValueError("ranges must be a list of objects")
        parsed_ranges: list[tuple[int, int, str]] = []
        for idx, rng in enumerate(ranges):
            if not isinstance(rng, dict):
                raise ValueError(f"range at index {idx} must be an object")
            proj = str(rng.get("project", f"range_{idx}")).strip()
            start = _validate_port(rng["start_port"], f"range[{proj}].start_port")
            end = _validate_port(rng["end_port"], f"range[{proj}].end_port")
            if end < start:
                findings.append(
                    {
                        "code": "INVERTED_PORT_RANGE",
                        "severity": "error",
                        "target": proj,
                        "message": f"Range {start}..{end} has end_port < start_port.",
                    }
                )
                continue
            parsed_ranges.append((start, end, proj))
        parsed_ranges.sort(key=lambda r: (r[0], r[1]))
        for i in range(1, len(parsed_ranges)):
            prev_s, prev_e, prev_p = parsed_ranges[i - 1]
            cur_s, cur_e, cur_p = parsed_ranges[i]
            if cur_s <= prev_e:
                findings.append(
                    {
                        "code": "OVERLAPPING_PORT_RANGE",
                        "severity": "error",
                        "target": f"{prev_p} <-> {cur_p}",
                        "message": f"Ranges {prev_s}..{prev_e} and {cur_s}..{cur_e} overlap.",
                    }
                )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "checked_count": len(allocations),
        "unique_ports": len(seen_ports),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def export_service_config(
    project: str,
    services: list[dict[str, Any]],
    include_urls: bool = True,
) -> dict[str, Any]:
    """Export clean KEY=VALUE config lines and localhost URLs for a project."""
    if not isinstance(project, str) or not project.strip():
        raise ValueError("project must be a non-empty string")
    if not isinstance(services, list) or not services:
        raise ValueError("services must be a non-empty list of objects")

    prefix = _env_key(project)
    config_map: dict[str, str] = {}
    lines: list[str] = [f"# Service discovery config for {project.strip()} (localhost only)"]
    endpoints: list[dict[str, Any]] = []

    for idx, svc in enumerate(services):
        if not isinstance(svc, dict):
            raise ValueError(f"service at index {idx} must be an object")
        name = str(svc.get("name", "")).strip()
        if not name:
            raise ValueError(f"service at index {idx} must have a non-empty name")
        port = _validate_port(svc.get("port"), f"service[{name}].port")
        scheme = str(svc.get("scheme", "http")).strip().lower()
        if scheme not in ALLOWED_SCHEMES:
            raise ValueError(f"unsupported scheme '{scheme}' for service '{name}'")
        path = str(svc.get("path", "")).strip()
        if path and not path.startswith("/"):
            path = f"/{path}"

        svc_key = _env_key(name)
        port_var = f"{prefix}_{svc_key}_PORT"
        host_var = f"{prefix}_{svc_key}_HOST"
        config_map[host_var] = "localhost"
        config_map[port_var] = str(port)
        lines.append(f"{host_var}=localhost")
        lines.append(f"{port_var}={port}")

        url = f"{scheme}://localhost:{port}{path}"
        if include_urls:
            url_var = f"{prefix}_{svc_key}_URL"
            config_map[url_var] = url
            lines.append(f"{url_var}={url}")
        endpoints.append({"name": name, "host": "localhost", "port": port, "scheme": scheme, "url": url})

    return {
        "project": project.strip(),
        "prefix": prefix,
        "service_count": len(endpoints),
        "config_map": config_map,
        "config_text": "\n".join(lines) + "\n",
        "endpoints": endpoints,
    }


def plan_distro_port_blocks(
    distros: list[str],
    base_port: int = 32000,
    block_size: int = DEFAULT_DISTRO_BLOCK,
    gap: int = 0,
) -> dict[str, Any]:
    """Partition a contiguous port pool across named WSL distros."""
    if not isinstance(distros, list) or not distros or not all(isinstance(d, str) and d.strip() for d in distros):
        raise ValueError("distros must be a non-empty list of non-empty strings")
    start = _validate_port(base_port, "base_port")
    if isinstance(block_size, bool) or not isinstance(block_size, int) or block_size < 1:
        raise ValueError("block_size must be a positive integer")
    if isinstance(gap, bool) or not isinstance(gap, int) or gap < 0:
        raise ValueError("gap must be a non-negative integer")

    blocks: list[dict[str, Any]] = []
    seen_distros: set[str] = set()
    cursor = start

    for raw in distros:
        distro = raw.strip()
        if distro.lower() in seen_distros:
            raise ValueError(f"duplicate distro name: {distro}")
        seen_distros.add(distro.lower())
        end = cursor + block_size - 1
        if end > MAX_PORT:
            raise ValueError(f"port pool overflow while planning distro '{distro}' (end={end})")
        blocks.append(
            {
                "distro": distro,
                "start_port": cursor,
                "end_port": end,
                "block_size": block_size,
                "env_prefix": f"WSL_{_env_key(distro)}_PORT_BASE={cursor}",
            }
        )
        cursor = end + 1 + gap

    return {
        "distro_count": len(blocks),
        "base_port": start,
        "last_allocated_port": blocks[-1]["end_port"],
        "remaining_ports": max(0, MAX_PORT - blocks[-1]["end_port"]),
        "blocks": blocks,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "allocate_project_ports":
        return allocate_project_ports(
            projects=args["projects"],
            base_port=int(args.get("base_port", DEFAULT_BASE_PORT)),
            block_size=int(args.get("block_size", DEFAULT_BLOCK_SIZE)),
            reserved_ports=args.get("reserved_ports"),
        )
    if name == "audit_port_allocations":
        return audit_port_allocations(
            allocations=args["allocations"],
            ranges=args.get("ranges"),
        )
    if name == "export_service_config":
        return export_service_config(
            project=args["project"],
            services=args["services"],
            include_urls=bool(args.get("include_urls", True)),
        )
    if name == "plan_distro_port_blocks":
        return plan_distro_port_blocks(
            distros=args["distros"],
            base_port=int(args.get("base_port", 32000)),
            block_size=int(args.get("block_size", DEFAULT_DISTRO_BLOCK)),
            gap=int(args.get("gap", 0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Project Port Allocation & Env Spec CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
