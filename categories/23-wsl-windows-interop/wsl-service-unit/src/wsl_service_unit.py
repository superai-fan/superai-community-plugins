#!/usr/bin/env python3
"""WSL Systemd & Background Service Linter (pure Python 3.12 stdlib).

Offline parser, linter, ordering-cycle detector, hardening scorer, and
template generator for WSL systemd .service unit files.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-service-unit"

VALID_RESTART = frozenset({
    "no",
    "on-success",
    "on-failure",
    "on-abnormal",
    "on-watchdog",
    "on-abort",
    "always",
})
VALID_SERVICE_TYPES = frozenset({
    "simple",
    "exec",
    "forking",
    "oneshot",
    "dbus",
    "notify",
    "idle",
})
SECTION_RE = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]*)\]$")
MEM_SIZE_RE = re.compile(r"^\d+(?:\.\d+)?[KMGT]?$", re.IGNORECASE)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")

HARDENING_CHECKS: tuple[dict[str, Any], ...] = (
    {"key": "User", "points": 20, "bad_values": ("root", ""), "advice": "Run under a dedicated non-privileged User."},
    {"key": "NoNewPrivileges", "points": 20, "good_values": ("true", "yes", "1"), "advice": "Set NoNewPrivileges=true."},
    {"key": "PrivateTmp", "points": 15, "good_values": ("true", "yes", "1"), "advice": "Set PrivateTmp=true."},
    {"key": "ProtectSystem", "points": 20, "good_values": ("strict", "full", "true", "yes"), "advice": "Set ProtectSystem=strict or full."},
    {"key": "MemoryMax", "points": 15, "advice": "Bound RSS consumption with MemoryMax (e.g. 512M)."},
    {"key": "RestartSec", "points": 10, "advice": "Add RestartSec=5 to prevent rapid crash loops."},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_unit_file",
        "description": (
            "Parse and audit systemd .service unit text for CRLF endings, missing "
            "Description, relative or /mnt ExecStart, Restart policies, and MemoryMax."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "detect_ordering_cycles",
        "description": (
            "Analyze After=/Before= ordering edges across multiple unit files to "
            "detect startup dependency cycles."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "units": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["name", "content"],
                    },
                },
            },
            "required": ["units"],
        },
    },
    {
        "name": "score_hardening",
        "description": (
            "Score a systemd unit's sandboxing and resource-control directives "
            "and list actionable hardening improvements."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "render_unit_template",
        "description": (
            "Generate a clean LF-normalized, hardened systemd .service unit file "
            "from declarative settings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "description": {"type": "string"},
                "exec_start": {"type": "string"},
                "working_dir": {"type": "string", "default": ""},
                "user": {"type": "string", "default": "appuser"},
                "service_type": {"type": "string", "default": "simple"},
                "restart": {"type": "string", "default": "on-failure"},
                "restart_sec": {"type": "integer", "default": 5},
                "memory_max": {"type": "string", "default": "512M"},
                "after": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["network.target"],
                },
                "hardened": {"type": "boolean", "default": True},
            },
            "required": ["description", "exec_start"],
        },
    },
]


def _parse_unit(content: str) -> tuple[dict[str, dict[str, list[str]]], list[dict[str, Any]]]:
    clean = content.replace("\r\n", "\n").replace("\r", "\n")
    sections: dict[str, dict[str, list[str]]] = {}
    errors: list[dict[str, Any]] = []
    current_section: str | None = None

    for line_no, raw in enumerate(clean.split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        sm = SECTION_RE.match(stripped)
        if sm:
            current_section = sm.group(1)
            sections.setdefault(current_section, {})
            continue
        if current_section is None:
            errors.append({
                "code": "DIRECTIVE_OUTSIDE_SECTION",
                "severity": "error",
                "line": line_no,
                "message": f"Directive appears before any [Section] header: {stripped!r}.",
            })
            continue
        if "=" not in stripped:
            errors.append({
                "code": "INVALID_DIRECTIVE_LINE",
                "severity": "error",
                "line": line_no,
                "message": f"Line {line_no} is missing '=' separator.",
            })
            continue
        key, val = stripped.split("=", 1)
        k = key.strip()
        v = val.strip()
        sections[current_section].setdefault(k, []).append(v)

    return sections, errors


def _last_val(sections: dict[str, dict[str, list[str]]], section: str, key: str) -> str:
    vals = sections.get(section, {}).get(key, [])
    return vals[-1] if vals else ""


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_unit_file(content: str) -> dict[str, Any]:
    """Audit a single systemd .service unit text."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings; systemd units require LF.",
        })

    sections, parse_errors = _parse_unit(content)
    findings.extend(parse_errors)

    if "Unit" not in sections:
        findings.append({
            "code": "MISSING_UNIT_SECTION",
            "severity": "warning",
            "line": 0,
            "message": "Unit file is missing a [Unit] section.",
        })
    if "Service" not in sections:
        findings.append({
            "code": "MISSING_SERVICE_SECTION",
            "severity": "error",
            "line": 0,
            "message": "Unit file is missing a required [Service] section.",
        })

    desc = _last_val(sections, "Unit", "Description")
    if not desc:
        findings.append({
            "code": "MISSING_DESCRIPTION",
            "severity": "warning",
            "line": 0,
            "message": "[Unit] should define a concise Description=.",
        })

    exec_start = _last_val(sections, "Service", "ExecStart")
    if not exec_start:
        findings.append({
            "code": "MISSING_EXEC_START",
            "severity": "error",
            "line": 0,
            "message": "[Service] requires ExecStart=.",
        })
    else:
        binary = exec_start.lstrip("-@+!:").split()[0]
        if not binary.startswith("/"):
            findings.append({
                "code": "RELATIVE_EXEC_START",
                "severity": "error",
                "line": 0,
                "message": f"ExecStart binary {binary!r} must be an absolute path.",
            })
        elif MNT_RE.match(binary):
            findings.append({
                "code": "MNT_EXEC_START",
                "severity": "warning",
                "line": 0,
                "message": "ExecStart runs from /mnt DrvFs, which may be unmounted or slow at boot.",
            })

    workdir = _last_val(sections, "Service", "WorkingDirectory")
    if workdir and not workdir.startswith("/"):
        findings.append({
            "code": "RELATIVE_WORKING_DIR",
            "severity": "error",
            "line": 0,
            "message": f"WorkingDirectory {workdir!r} must be absolute.",
        })
    elif workdir and MNT_RE.match(workdir):
        findings.append({
            "code": "MNT_WORKING_DIR",
            "severity": "warning",
            "line": 0,
            "message": "WorkingDirectory resides on /mnt cross-FS mount.",
        })

    svc_type = _last_val(sections, "Service", "Type")
    if svc_type and svc_type not in VALID_SERVICE_TYPES:
        findings.append({
            "code": "INVALID_SERVICE_TYPE",
            "severity": "error",
            "line": 0,
            "message": f"Type={svc_type!r} is not a recognized systemd service type.",
        })

    restart = _last_val(sections, "Service", "Restart")
    if not restart:
        findings.append({
            "code": "MISSING_RESTART_POLICY",
            "severity": "info",
            "line": 0,
            "message": "Consider setting Restart=on-failure for long-running services.",
        })
    elif restart not in VALID_RESTART:
        findings.append({
            "code": "INVALID_RESTART_POLICY",
            "severity": "error",
            "line": 0,
            "message": f"Restart={restart!r} is not valid.",
        })
    elif restart in ("always", "on-failure") and not _last_val(sections, "Service", "RestartSec"):
        findings.append({
            "code": "MISSING_RESTART_SEC",
            "severity": "warning",
            "line": 0,
            "message": "Add RestartSec= to avoid tight restart loops.",
        })

    mem_max = _last_val(sections, "Service", "MemoryMax")
    if not mem_max:
        findings.append({
            "code": "MISSING_MEMORY_LIMIT",
            "severity": "info",
            "line": 0,
            "message": "Consider setting MemoryMax= to cap memory growth inside WSL.",
        })
    elif not MEM_SIZE_RE.match(mem_max) and mem_max.lower() != "infinity":
        findings.append({
            "code": "INVALID_MEMORY_MAX",
            "severity": "error",
            "line": 0,
            "message": f"MemoryMax={mem_max!r} is not a valid size spec (e.g. 512M).",
        })

    if not _last_val(sections, "Install", "WantedBy"):
        findings.append({
            "code": "MISSING_WANTED_BY",
            "severity": "info",
            "line": 0,
            "message": "[Install] WantedBy=multi-user.target is needed to enable auto-start.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "sections": sorted(sections),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "health_score": _score(findings),
    }


def detect_ordering_cycles(units: list[dict[str, str]]) -> dict[str, Any]:
    """Detect After=/Before= ordering cycles across multiple unit definitions."""
    if not isinstance(units, list):
        raise ValueError("units must be a list of {name, content} objects")

    edges: dict[str, set[str]] = {}
    for entry in units:
        if not isinstance(entry, dict) or "name" not in entry or "content" not in entry:
            raise ValueError("Each unit requires 'name' and 'content'")
        name = str(entry["name"]).strip()
        sections, _ = _parse_unit(str(entry["content"]))
        edges.setdefault(name, set())

        for raw_after in sections.get("Unit", {}).get("After", []):
            for dep in raw_after.split():
                edges[name].add(dep)
        for raw_before in sections.get("Unit", {}).get("Before", []):
            for target in raw_before.split():
                edges.setdefault(target, set()).add(name)

    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()
    state: dict[str, int] = {}
    stack: list[str] = []

    def _dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(edges.get(node, ())):
            st = state.get(nxt, 0)
            if st == 1:
                idx = stack.index(nxt)
                cyc = stack[idx:]
                sig = tuple(sorted(cyc))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append([*cyc, nxt])
            elif st == 0 and nxt in edges:
                _dfs(nxt)
        stack.pop()
        state[node] = 2

    for node in sorted(edges):
        if state.get(node, 0) == 0:
            _dfs(node)

    return {
        "unit_count": len(units),
        "cycle_count": len(cycles),
        "has_cycles": len(cycles) > 0,
        "cycles": cycles,
    }


def score_hardening(content: str) -> dict[str, Any]:
    """Score systemd unit hardening and list missing recommended directives."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    sections, _ = _parse_unit(content)
    earned = 0
    passed: list[str] = []
    recommendations: list[str] = []

    for check in HARDENING_CHECKS:
        key = check["key"]
        val = _last_val(sections, "Service", key).strip().lower()
        ok = False
        if "good_values" in check:
            ok = val in check["good_values"]
        elif "bad_values" in check:
            ok = val not in check["bad_values"]
        else:
            ok = bool(val)
        if ok:
            earned += check["points"]
            passed.append(key)
        else:
            recommendations.append(check["advice"])

    tier = "strong" if earned >= 80 else ("moderate" if earned >= 50 else "weak")
    return {
        "score": earned,
        "max_score": 100,
        "tier": tier,
        "passed_directives": passed,
        "recommendations": recommendations,
    }


def render_unit_template(
    description: str,
    exec_start: str,
    working_dir: str = "",
    user: str = "appuser",
    service_type: str = "simple",
    restart: str = "on-failure",
    restart_sec: int = 5,
    memory_max: str = "512M",
    after: list[str] | None = None,
    hardened: bool = True,
) -> dict[str, Any]:
    """Render a clean, hardened systemd .service unit template."""
    if service_type not in VALID_SERVICE_TYPES:
        raise ValueError(f"Invalid service_type: {service_type}")
    if restart not in VALID_RESTART:
        raise ValueError(f"Invalid restart policy: {restart}")
    if not exec_start.strip().startswith("/"):
        raise ValueError("exec_start must begin with an absolute POSIX path")

    after_deps = after if after is not None else ["network.target"]
    lines = ["[Unit]", f"Description={description.strip()}"]
    if after_deps:
        lines.append(f"After={' '.join(after_deps)}")
    lines.extend(["", "[Service]", f"Type={service_type}"])
    if user.strip():
        lines.append(f"User={user.strip()}")
    if working_dir.strip():
        lines.append(f"WorkingDirectory={working_dir.strip()}")
    lines.append(f"ExecStart={exec_start.strip()}")
    lines.append(f"Restart={restart}")
    lines.append(f"RestartSec={max(1, int(restart_sec))}")
    if memory_max.strip():
        lines.append(f"MemoryMax={memory_max.strip()}")
    if hardened:
        lines.extend([
            "NoNewPrivileges=true",
            "PrivateTmp=true",
            "ProtectSystem=strict",
        ])
    lines.extend(["", "[Install]", "WantedBy=multi-user.target", ""])
    rendered = "\n".join(lines)
    return {
        "hardened": hardened,
        "unit_text": rendered,
        "audit": audit_unit_file(rendered),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the systemd unit linter."""
    args = arguments or {}
    if name == "audit_unit_file":
        return audit_unit_file(content=args["content"])
    if name == "detect_ordering_cycles":
        return detect_ordering_cycles(units=args["units"])
    if name == "score_hardening":
        return score_hardening(content=args["content"])
    if name == "render_unit_template":
        return render_unit_template(
            description=args["description"],
            exec_start=args["exec_start"],
            working_dir=args.get("working_dir", ""),
            user=args.get("user", "appuser"),
            service_type=args.get("service_type", "simple"),
            restart=args.get("restart", "on-failure"),
            restart_sec=int(args.get("restart_sec", 5)),
            memory_max=args.get("memory_max", "512M"),
            after=args.get("after"),
            hardened=bool(args.get("hardened", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL Systemd & Background Service Linter")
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
