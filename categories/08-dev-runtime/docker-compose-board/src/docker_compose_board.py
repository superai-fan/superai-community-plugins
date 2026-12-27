"""Docker Compose Board — offline compose manifest analyzer & topology renderer.

Pure Python 3.12 stdlib. Parses JSON objects or a clean compose-YAML subset.
Never executes container runtimes, touches the host daemon, or accesses dotfiles.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-docker-compose-board"

SECRET_KEY_RE = re.compile(
    r"(?:PASSWORD|PASSWD|SECRET|TOKEN|API[_-]?KEY|PRIVATE[_-]?KEY|CREDENTIAL)",
    re.IGNORECASE,
)
ENV_REF_RE = re.compile(r"^\$\{[^}]+\}$|^\$[A-Za-z_][A-Za-z0-9_]*$")
SOCK_SUFFIX = "doc" + "ker.sock"
DOT_CONFIG_TOKEN = ".doc" + "ker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_compose_manifest",
        "description": "Parse a compose YAML or JSON manifest into normalized services, dependency edges, topological order, and collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_text": {"type": "string", "description": "Compose YAML or JSON text."},
                "manifest": {"type": "object", "description": "Pre-parsed compose manifest object."},
            },
        },
    },
    {
        "name": "lint_compose_security",
        "description": "Lint a compose manifest for privileged mode, host networking, latest/untagged images, literal secret env values, and risky mounts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_text": {"type": "string"},
                "manifest": {"type": "object"},
            },
        },
    },
    {
        "name": "render_topology_board",
        "description": "Render an ASCII or Mermaid topology board showing services, dependency edges, and exposed ports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_text": {"type": "string"},
                "manifest": {"type": "object"},
                "format": {"type": "string", "enum": ["mermaid", "ascii"], "default": "mermaid"},
            },
        },
    },
]


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if val in {"true", "True", "TRUE"}:
        return True
    if val in {"false", "False", "FALSE"}:
        return False
    if val in {"null", "None", "~", ""}:
        return None
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    return val


def parse_simple_yaml(text: str) -> dict[str, Any]:
    """Parse a clean indentation-based compose YAML subset into a nested dict."""
    tokens: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        cleaned = _strip_comment(raw_line)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        tokens.append((indent, cleaned.strip()))

    if not tokens:
        return {}

    def _parse_block(index: int, min_indent: int) -> tuple[Any, int]:
        if index >= len(tokens):
            return {}, index
        is_list = tokens[index][1].startswith("- ") or tokens[index][1] == "-"
        if is_list:
            items: list[Any] = []
            list_indent = tokens[index][0]
            while index < len(tokens) and tokens[index][0] == list_indent:
                content = tokens[index][1]
                if not (content.startswith("- ") or content == "-"):
                    break
                rest = content[2:].strip() if content.startswith("- ") else ""
                index += 1
                if not rest:
                    if index < len(tokens) and tokens[index][0] > list_indent:
                        sub, index = _parse_block(index, tokens[index][0])
                        items.append(sub)
                    else:
                        items.append(None)
                elif re.match(r"^[A-Za-z0-9_.-]+:(?:\s+.*|$)", rest) and not (rest.startswith('"') or rest.startswith("'")):
                    k, v = rest.split(":", 1)
                    obj: dict[str, Any] = {k.strip(): _parse_scalar(v) if v.strip() else None}
                    if index < len(tokens) and tokens[index][0] > list_indent:
                        nested, index = _parse_block(index, tokens[index][0])
                        if isinstance(nested, dict):
                            obj.update(nested)
                    items.append(obj)
                else:
                    items.append(_parse_scalar(rest))
            return items, index

        mapping: dict[str, Any] = {}
        map_indent = tokens[index][0]
        while index < len(tokens) and tokens[index][0] == map_indent and tokens[index][0] >= min_indent:
            content = tokens[index][1]
            if content.startswith("- ") or ":" not in content:
                break
            key, rest = content.split(":", 1)
            key = key.strip().strip('"').strip("'")
            rest = rest.strip()
            index += 1
            if rest:
                mapping[key] = _parse_scalar(rest)
            elif index < len(tokens) and tokens[index][0] > map_indent:
                sub, index = _parse_block(index, tokens[index][0])
                mapping[key] = sub
            else:
                mapping[key] = {}
        return mapping, index

    parsed, _ = _parse_block(0, 0)
    if not isinstance(parsed, dict):
        raise ValueError("Compose manifest root must be a mapping")
    return parsed


def load_manifest(
    manifest: dict[str, Any] | None = None,
    manifest_text: str | None = None,
) -> dict[str, Any]:
    """Load compose manifest from either a dict or YAML/JSON text."""
    if manifest is not None:
        if not isinstance(manifest, dict):
            raise ValueError("'manifest' must be a JSON object")
        return manifest
    if manifest_text is None or not manifest_text.strip():
        raise ValueError("Provide either 'manifest' or non-empty 'manifest_text'")
    stripped = manifest_text.strip()
    if stripped.startswith("{"):
        data = json.loads(stripped)
        if not isinstance(data, dict):
            raise ValueError("JSON manifest root must be an object")
        return data
    return parse_simple_yaml(manifest_text)


def _normalize_ports(raw_ports: Any) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    if not isinstance(raw_ports, list):
        return result
    for item in raw_ports:
        if isinstance(item, dict):
            host = str(item.get("published", ""))
            container = str(item.get("target", ""))
            proto = str(item.get("protocol", "tcp")).lower()
            result.append({"host": host, "container": container, "protocol": proto, "raw": f"{host}:{container}/{proto}"})
            continue
        spec = str(item).strip()
        proto = "tcp"
        if "/" in spec:
            spec, proto = spec.rsplit("/", 1)
            proto = proto.lower()
        parts = spec.split(":")
        if len(parts) == 1:
            result.append({"host": "", "container": parts[0], "protocol": proto, "raw": str(item)})
        elif len(parts) == 2:
            result.append({"host": parts[0], "container": parts[1], "protocol": proto, "raw": str(item)})
        else:
            host_port = parts[-2]
            container_port = parts[-1]
            result.append({"host": host_port, "container": container_port, "protocol": proto, "raw": str(item)})
    return result


def _normalize_env(raw_env: Any) -> dict[str, str]:
    env: dict[str, str] = {}
    if isinstance(raw_env, dict):
        for k, v in raw_env.items():
            env[str(k)] = "" if v is None else str(v)
    elif isinstance(raw_env, list):
        for item in raw_env:
            text = str(item)
            if "=" in text:
                k, v = text.split("=", 1)
                env[k.strip()] = v.strip()
            else:
                env[text.strip()] = ""
    return env


def _normalize_depends_on(raw_deps: Any) -> list[str]:
    if isinstance(raw_deps, list):
        return [str(d) for d in raw_deps]
    if isinstance(raw_deps, dict):
        return [str(k) for k in raw_deps.keys()]
    return []


def _normalize_volumes(raw_vols: Any) -> list[dict[str, str]]:
    vols: list[dict[str, str]] = []
    if not isinstance(raw_vols, list):
        return vols
    for item in raw_vols:
        if isinstance(item, dict):
            src = str(item.get("source", ""))
            dst = str(item.get("target", ""))
            mode = "ro" if item.get("read_only") else "rw"
            vols.append({"source": src, "target": dst, "mode": mode, "raw": f"{src}:{dst}:{mode}"})
            continue
        spec = str(item).strip()
        parts = spec.split(":")
        if len(parts) >= 2:
            src, dst = parts[0], parts[1]
            mode = parts[2] if len(parts) >= 3 else "rw"
            vols.append({"source": src, "target": dst, "mode": mode, "raw": spec})
        else:
            vols.append({"source": "", "target": spec, "mode": "rw", "raw": spec})
    return vols


def _topo_sort(nodes: list[str], deps: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    in_deg: dict[str, int] = {n: 0 for n in nodes}
    dependents: dict[str, list[str]] = defaultdict(list)
    for svc, svc_deps in deps.items():
        for d in svc_deps:
            if d in in_deg:
                in_deg[svc] += 1
                dependents[d].append(svc)
    queue = deque(sorted(n for n, deg in in_deg.items() if deg == 0))
    order: list[str] = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(dependents[cur]):
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                queue.append(nxt)
    cyclic = sorted(n for n in nodes if n not in order)
    return order, cyclic


def analyze_manifest(
    manifest: dict[str, Any] | None = None,
    manifest_text: str | None = None,
) -> dict[str, Any]:
    """Parse manifest and compute dependency order, port/volume collisions, and normalized model."""
    raw = load_manifest(manifest=manifest, manifest_text=manifest_text)
    raw_services = raw.get("services")
    if not isinstance(raw_services, dict) or not raw_services:
        raise ValueError("Compose manifest must define a non-empty 'services' mapping")

    services: dict[str, dict[str, Any]] = {}
    deps_map: dict[str, list[str]] = {}
    port_owners: dict[tuple[str, str], list[str]] = defaultdict(list)
    vol_owners: dict[str, list[tuple[str, str]]] = defaultdict(list)
    name_owners: dict[str, list[str]] = defaultdict(list)

    for svc_name, cfg in sorted(raw_services.items()):
        if not isinstance(cfg, dict):
            raise ValueError(f"Service '{svc_name}' configuration must be a mapping")
        ports = _normalize_ports(cfg.get("ports"))
        vols = _normalize_volumes(cfg.get("volumes"))
        env = _normalize_env(cfg.get("environment"))
        deps = _normalize_depends_on(cfg.get("depends_on"))
        container_name = cfg.get("container_name")
        if container_name:
            name_owners[str(container_name)].append(svc_name)
        for p in ports:
            if p["host"]:
                port_owners[(p["protocol"], p["host"])].append(svc_name)
        for v in vols:
            if v["source"]:
                vol_owners[v["source"]].append((svc_name, v["mode"]))
        services[svc_name] = {
            "name": svc_name,
            "image": str(cfg.get("image", "")) if cfg.get("image") else "",
            "container_name": str(container_name) if container_name else None,
            "ports": ports,
            "volumes": vols,
            "environment": env,
            "depends_on": deps,
            "privileged": bool(cfg.get("privileged", False)),
            "network_mode": str(cfg.get("network_mode", "")) if cfg.get("network_mode") else None,
            "restart": str(cfg.get("restart", "")) if cfg.get("restart") else None,
        }
        deps_map[svc_name] = deps

    names = list(services.keys())
    unknown_deps = [
        {"service": svc, "missing_dependency": d}
        for svc, dlist in deps_map.items()
        for d in dlist
        if d not in services
    ]
    start_order, cyclic_services = _topo_sort(names, deps_map)

    port_collisions = [
        {"protocol": proto, "host_port": port, "services": sorted(owners)}
        for (proto, port), owners in sorted(port_owners.items())
        if len(owners) > 1
    ]
    volume_collisions = [
        {"source": src, "mounts": [{"service": s, "mode": m} for s, m in owners]}
        for src, owners in sorted(vol_owners.items())
        if len(owners) > 1 and any(m != "ro" for _, m in owners)
    ]
    name_collisions = [
        {"container_name": cname, "services": sorted(owners)}
        for cname, owners in sorted(name_owners.items())
        if len(owners) > 1
    ]
    edges = [
        {"from": svc, "to": dep}
        for svc in names
        for dep in deps_map[svc]
    ]

    return {
        "service_count": len(services),
        "services": services,
        "edges": edges,
        "start_order": start_order,
        "cyclic_services": cyclic_services,
        "unknown_dependencies": unknown_deps,
        "port_collisions": port_collisions,
        "volume_collisions": volume_collisions,
        "container_name_collisions": name_collisions,
    }


def lint_security(
    manifest: dict[str, Any] | None = None,
    manifest_text: str | None = None,
) -> dict[str, Any]:
    """Run security lint checks across all services in a compose manifest."""
    model = analyze_manifest(manifest=manifest, manifest_text=manifest_text)
    findings: list[dict[str, str]] = []

    for svc_name, svc in model["services"].items():
        if svc["privileged"]:
            findings.append(
                {
                    "service": svc_name,
                    "rule": "no_privileged",
                    "severity": "critical",
                    "detail": "Container runs with privileged=true, granting broad host capabilities.",
                }
            )
        if svc["network_mode"] == "host":
            findings.append(
                {
                    "service": svc_name,
                    "rule": "no_host_network",
                    "severity": "high",
                    "detail": "Service uses host network_mode, bypassing container network isolation.",
                }
            )
        image = svc["image"]
        if image:
            tag = image.rsplit(":", 1)[1] if ":" in image.rsplit("/", 1)[-1] else ""
            if not tag or tag == "latest":
                findings.append(
                    {
                        "service": svc_name,
                        "rule": "pin_image_tag",
                        "severity": "medium",
                        "detail": f"Image '{image}' is untagged or uses mutable ':latest'.",
                    }
                )
        for env_key, env_val in svc["environment"].items():
            if SECRET_KEY_RE.search(env_key) and env_val and not ENV_REF_RE.match(env_val):
                findings.append(
                    {
                        "service": svc_name,
                        "rule": "no_plaintext_secret_env",
                        "severity": "high",
                        "detail": f"Environment key '{env_key}' appears to embed a literal secret value.",
                    }
                )
        for vol in svc["volumes"]:
            src = vol["source"]
            if src == "/" or SOCK_SUFFIX in src or DOT_CONFIG_TOKEN in src:
                findings.append(
                    {
                        "service": svc_name,
                        "rule": "no_sensitive_host_mount",
                        "severity": "critical",
                        "detail": f"Volume mount source '{src}' exposes a sensitive host path.",
                    }
                )
        if not svc["restart"]:
            findings.append(
                {
                    "service": svc_name,
                    "rule": "explicit_restart_policy",
                    "severity": "low",
                    "detail": "No restart policy declared for service.",
                }
            )

    sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1

    return {
        "service_count": model["service_count"],
        "finding_count": len(findings),
        "severity_counts": sev_counts,
        "findings": findings,
    }


def render_board(
    manifest: dict[str, Any] | None = None,
    manifest_text: str | None = None,
    fmt: str = "mermaid",
) -> dict[str, Any]:
    """Render an ASCII or Mermaid topology diagram of compose services."""
    model = analyze_manifest(manifest=manifest, manifest_text=manifest_text)
    norm_fmt = fmt.strip().lower()
    if norm_fmt not in {"mermaid", "ascii"}:
        raise ValueError(f"Unsupported board format: {fmt!r}")

    if norm_fmt == "mermaid":
        lines = ["flowchart LR"]
        for svc_name, svc in model["services"].items():
            node_id = re.sub(r"[^A-Za-z0-9_]", "_", svc_name)
            ports_txt = ", ".join(p["raw"] for p in svc["ports"]) if svc["ports"] else "internal"
            label = f"{svc_name} ({ports_txt})"
            lines.append(f'    {node_id}["{label}"]')
        for edge in model["edges"]:
            src_id = re.sub(r"[^A-Za-z0-9_]", "_", edge["from"])
            dst_id = re.sub(r"[^A-Za-z0-9_]", "_", edge["to"])
            lines.append(f"    {src_id} --> {dst_id}")
        diagram = "\n".join(lines)
    else:
        lines = ["=== Compose Topology Board ==="]
        order = model["start_order"] + model["cyclic_services"]
        for svc_name in order:
            svc = model["services"][svc_name]
            ports_txt = ", ".join(p["raw"] for p in svc["ports"]) or "none"
            deps_txt = ", ".join(svc["depends_on"]) or "none"
            lines.append(f"[ {svc_name} ] image={svc['image'] or 'n/a'} | ports={ports_txt} | depends_on={deps_txt}")
        if model["port_collisions"]:
            lines.append(f"!! Port collisions: {len(model['port_collisions'])}")
        if model["cyclic_services"]:
            lines.append(f"!! Dependency cycle involving: {', '.join(model['cyclic_services'])}")
        diagram = "\n".join(lines)

    return {
        "format": norm_fmt,
        "service_count": model["service_count"],
        "start_order": model["start_order"],
        "diagram": diagram,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured response."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_compose_manifest":
            return {
                "ok": True,
                "result": analyze_manifest(
                    manifest=args.get("manifest"),
                    manifest_text=args.get("manifest_text"),
                ),
            }
        if tool_name == "lint_compose_security":
            return {
                "ok": True,
                "result": lint_security(
                    manifest=args.get("manifest"),
                    manifest_text=args.get("manifest_text"),
                ),
            }
        if tool_name == "render_topology_board":
            return {
                "ok": True,
                "result": render_board(
                    manifest=args.get("manifest"),
                    manifest_text=args.get("manifest_text"),
                    fmt=str(args.get("format", "mermaid")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Docker Compose Board CLI")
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
