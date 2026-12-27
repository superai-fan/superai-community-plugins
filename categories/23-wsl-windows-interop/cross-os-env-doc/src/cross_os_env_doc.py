#!/usr/bin/env python3
"""Cross-Platform Setup Checklist & Env Guide (pure Python 3.12 stdlib).

Offline compiler and readiness auditor turning declarative toolchain specs
into synchronized Windows, WSL, and Linux onboarding checklists.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-env-doc"

DEFAULT_PLATFORMS = ("windows", "wsl", "linux")
VER_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_onboarding_guide",
        "description": (
            "Compile a declarative repository toolchain spec into a synchronized "
            "Windows, WSL, and Linux Markdown onboarding checklist."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "platforms": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["windows", "wsl", "linux"],
                },
            },
            "required": ["spec"],
        },
    },
    {
        "name": "build_verification_matrix",
        "description": (
            "Emit a cross-OS verification matrix table covering required tools, "
            "config keys, and localhost service ports in markdown or json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
            },
            "required": ["spec"],
        },
    },
    {
        "name": "audit_setup_spec",
        "description": (
            "Audit a declarative onboarding spec for missing version pins, "
            "duplicate tools, invalid ports, and undocumented config keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "evaluate_machine_readiness",
        "description": (
            "Compare a developer environment snapshot against a setup spec and "
            "report missing tools, version mismatches, and missing config keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "snapshot": {"type": "object"},
            },
            "required": ["spec", "snapshot"],
        },
    },
]


def _parse_ver(raw: str | None) -> tuple[int, int, int] | None:
    if not raw:
        return None
    m = VER_RE.match(str(raw).strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_setup_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Audit a declarative setup spec for completeness and hygiene."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")

    findings: list[dict[str, Any]] = []
    if not str(spec.get("project", "")).strip():
        findings.append({
            "code": "MISSING_PROJECT_NAME",
            "severity": "info",
            "message": "Add a 'project' name to the setup spec.",
        })

    seen_tools: set[str] = set()
    for idx, tool in enumerate(spec.get("tools", []) or []):
        name = str(tool.get("name", "")).strip().lower()
        if not name:
            findings.append({
                "code": "EMPTY_TOOL_NAME",
                "severity": "error",
                "message": f"Tool entry at index {idx} has an empty name.",
            })
            continue
        if name in seen_tools:
            findings.append({
                "code": "DUPLICATE_TOOL",
                "severity": "error",
                "message": f"Duplicate tool entry: {name!r}.",
            })
        seen_tools.add(name)
        if not str(tool.get("version", "")).strip():
            findings.append({
                "code": "MISSING_TOOL_VERSION",
                "severity": "warning",
                "message": f"Tool {name!r} lacks a minimum version pin.",
            })

    seen_keys: set[str] = set()
    for item in spec.get("env_keys", []) or []:
        key = str(item.get("key", "")).strip()
        if not key:
            findings.append({
                "code": "EMPTY_ENV_KEY",
                "severity": "error",
                "message": "env_keys entry is missing 'key'.",
            })
            continue
        if key in seen_keys:
            findings.append({
                "code": "DUPLICATE_ENV_KEY",
                "severity": "error",
                "message": f"Duplicate env key {key!r}.",
            })
        seen_keys.add(key)
        if not str(item.get("description", "")).strip():
            findings.append({
                "code": "UNDOCUMENTED_ENV_KEY",
                "severity": "info",
                "message": f"Add a description for config key {key!r}.",
            })

    seen_ports: set[int] = set()
    for svc in spec.get("services", []) or []:
        port = svc.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
            findings.append({
                "code": "INVALID_SERVICE_PORT",
                "severity": "error",
                "message": f"Service {svc.get('name', '?')!r} has invalid port {port!r}.",
            })
            continue
        if port in seen_ports:
            findings.append({
                "code": "DUPLICATE_SERVICE_PORT",
                "severity": "error",
                "message": f"Port {port} is assigned to multiple services.",
            })
        seen_ports.add(port)

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "tool_count": len(seen_tools),
        "env_key_count": len(seen_keys),
        "service_port_count": len(seen_ports),
        "severity_counts": severity_counts,
        "findings": findings,
        "spec_score": _score(findings),
    }


def compile_onboarding_guide(
    spec: dict[str, Any],
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a Markdown onboarding checklist covering target platforms."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")

    project = str(spec.get("project", "workspace")).strip() or "workspace"
    target_platforms = [str(p).strip().lower() for p in (platforms or list(DEFAULT_PLATFORMS))]
    tools = spec.get("tools", []) or []
    env_keys = spec.get("env_keys", []) or []
    services = spec.get("services", []) or []

    lines = [
        f"# {project} — Cross-OS Dev Setup Checklist",
        "",
        f"Target platforms: {', '.join(target_platforms)}",
        "",
        "## 1. Required Toolchain / 必备工具链",
    ]
    for tool in tools:
        tname = str(tool.get("name", "")).strip()
        ver = str(tool.get("version", "any")).strip() or "any"
        hint = str(tool.get("verify_hint", f"{tname} --version")).strip()
        lines.append(f"- [ ] **{tname}** (`>= {ver}`) — verify: `{hint}`")

    if env_keys:
        lines.extend(["", "## 2. Configuration Keys / 配置项"])
        for entry in env_keys:
            key = str(entry.get("key", "")).strip()
            desc = str(entry.get("description", "Required config key")).strip()
            req = "required" if entry.get("required", True) else "optional"
            lines.append(f"- [ ] `{key}` ({req}): {desc}")

    if services:
        lines.extend(["", "## 3. Local Services / 本地服务端口"])
        for svc in services:
            sname = str(svc.get("name", "service")).strip()
            port = svc.get("port", "")
            lines.append(f"- [ ] **{sname}** on `localhost:{port}`")

    lines.extend(["", "## 4. Platform Verification / 跨平台核验"])
    for plat in target_platforms:
        lines.append(f"- [ ] Confirm repo path uses native filesystem hygiene on **{plat}** (LF endings, no case collisions).")

    guide = "\n".join(lines) + "\n"
    return {
        "project": project,
        "platforms": target_platforms,
        "tool_count": len(tools),
        "env_key_count": len(env_keys),
        "service_count": len(services),
        "markdown": guide,
    }


def build_verification_matrix(
    spec: dict[str, Any],
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Emit a structured tool/config/service verification matrix."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    if output_format not in ("markdown", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    rows: list[dict[str, str]] = []
    for tool in spec.get("tools", []) or []:
        tname = str(tool.get("name", "")).strip()
        ver = str(tool.get("version", "any")).strip()
        rows.append({
            "kind": "tool",
            "item": tname,
            "requirement": f">= {ver}",
            "windows": "verify",
            "wsl": "verify",
            "linux": "verify",
        })
    for entry in spec.get("env_keys", []) or []:
        rows.append({
            "kind": "config",
            "item": str(entry.get("key", "")).strip(),
            "requirement": "required" if entry.get("required", True) else "optional",
            "windows": "template",
            "wsl": "template",
            "linux": "template",
        })
    for svc in spec.get("services", []) or []:
        rows.append({
            "kind": "port",
            "item": str(svc.get("name", "")).strip(),
            "requirement": f"localhost:{svc.get('port', '')}",
            "windows": "open",
            "wsl": "open",
            "linux": "open",
        })

    if output_format == "markdown":
        lines = [
            "| Kind | Item | Requirement | Windows | WSL | Linux |",
            "| --- | --- | --- | --- | --- | --- |",
            *[
                f"| {r['kind']} | `{r['item']}` | {r['requirement']} | {r['windows']} | {r['wsl']} | {r['linux']} |"
                for r in rows
            ],
        ]
        rendered = "\n".join(lines) + "\n"
    else:
        rendered = json.dumps({"project": spec.get("project", "workspace"), "rows": rows}, indent=2, ensure_ascii=False)

    return {
        "output_format": output_format,
        "row_count": len(rows),
        "rendered": rendered,
    }


def evaluate_machine_readiness(
    spec: dict[str, Any],
    snapshot: dict[str, Any],
) -> dict[str, Any]:
    """Compare a machine snapshot against the setup spec."""
    if not isinstance(spec, dict) or not isinstance(snapshot, dict):
        raise ValueError("spec and snapshot must be objects")

    snap_tools = {str(k).lower(): str(v) for k, v in (snapshot.get("tools", {}) or {}).items()}
    snap_keys = {str(k) for k in (snapshot.get("env_keys", []) or [])}

    missing_tools: list[str] = []
    version_mismatches: list[dict[str, str]] = []
    missing_keys: list[str] = []
    passed = 0
    total = 0

    for tool in spec.get("tools", []) or []:
        tname = str(tool.get("name", "")).strip().lower()
        req_raw = str(tool.get("version", "")).strip()
        total += 1
        if tname not in snap_tools:
            missing_tools.append(tname)
            continue
        obs_raw = snap_tools[tname]
        req_v = _parse_ver(req_raw)
        obs_v = _parse_ver(obs_raw)
        if req_v and obs_v and obs_v < req_v:
            version_mismatches.append({"tool": tname, "required": req_raw, "observed": obs_raw})
            continue
        passed += 1

    for entry in spec.get("env_keys", []) or []:
        if not entry.get("required", True):
            continue
        key = str(entry.get("key", "")).strip()
        total += 1
        if key not in snap_keys:
            missing_keys.append(key)
        else:
            passed += 1

    ready = not (missing_tools or version_mismatches or missing_keys)
    pct = round((passed / total) * 100.0, 1) if total else 100.0
    return {
        "ready": ready,
        "readiness_pct": pct,
        "passed_checks": passed,
        "total_checks": total,
        "missing_tools": missing_tools,
        "version_mismatches": version_mismatches,
        "missing_env_keys": missing_keys,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cross-OS env doc compiler."""
    args = arguments or {}
    if name == "compile_onboarding_guide":
        return compile_onboarding_guide(
            spec=args["spec"],
            platforms=args.get("platforms"),
        )
    if name == "build_verification_matrix":
        return build_verification_matrix(
            spec=args["spec"],
            output_format=args.get("output_format", "markdown"),
        )
    if name == "audit_setup_spec":
        return audit_setup_spec(spec=args["spec"])
    if name == "evaluate_machine_readiness":
        return evaluate_machine_readiness(
            spec=args["spec"],
            snapshot=args["snapshot"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Platform Setup Checklist & Env Guide")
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
