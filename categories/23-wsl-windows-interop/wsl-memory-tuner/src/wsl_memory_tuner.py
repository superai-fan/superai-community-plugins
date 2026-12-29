#!/usr/bin/env python3
"""WSL2 Memory, Swap & CPU Resource Calculator (pure Python 3.12 stdlib).

Computes balanced wslconfig resource limits, audits existing INI configs,
models multi-service OOM headroom, and renders validated LF templates.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-memory-tuner"

PROFILES: dict[str, dict[str, float]] = {
    "lightweight": {"ram_ratio": 0.25, "cpu_ratio": 0.50, "swap_ratio": 0.25, "min_host_gb": 4.0},
    "general": {"ram_ratio": 0.45, "cpu_ratio": 0.65, "swap_ratio": 0.25, "min_host_gb": 4.0},
    "compile": {"ram_ratio": 0.60, "cpu_ratio": 0.80, "swap_ratio": 0.25, "min_host_gb": 6.0},
    "containers": {"ram_ratio": 0.55, "cpu_ratio": 0.75, "swap_ratio": 0.30, "min_host_gb": 6.0},
    "ml_dev": {"ram_ratio": 0.70, "cpu_ratio": 0.75, "swap_ratio": 0.50, "min_host_gb": 8.0},
}

KNOWN_WSL2_KEYS = frozenset({
    "memory",
    "processors",
    "swap",
    "swapfile",
    "localhostforwarding",
    "networkingmode",
    "dnstunneling",
    "firewall",
    "autoproxy",
    "pagereporting",
    "nestedvirtualization",
    "guiapplications",
    "debugconsole",
    "kernel",
    "kernelcommandline",
    "vmidletimeout",
})
KNOWN_EXPERIMENTAL_KEYS = frozenset({
    "automemoryreclaim",
    "sparsevhd",
    "usewindowsdnschache",
    "hostaddressloopback",
    "besteffortdnsParsing".lower(),
})
VALID_RECLAIM_MODES = frozenset({"disabled", "gradual", "dropcache"})
VALID_NET_MODES = frozenset({"nat", "mirrored"})

SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB)?$", re.IGNORECASE)
SECTION_RE = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]*)\]$")

UNIT_TO_GB: dict[str, float] = {
    "B": 1.0 / (1024.0 ** 3),
    "KB": 1.0 / (1024.0 ** 2),
    "MB": 1.0 / 1024.0,
    "GB": 1.0,
    "TB": 1024.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "recommend_wslconfig",
        "description": (
            "Compute recommended wslconfig memory, swap, and processor limits from "
            "host RAM, host CPUs, and workload profile."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_ram_gb": {"type": "number"},
                "host_cpus": {"type": "integer"},
                "profile": {
                    "type": "string",
                    "enum": ["lightweight", "general", "compile", "containers", "ml_dev"],
                    "default": "general",
                },
                "reserve_host_gb": {"type": "number", "default": 0.0},
            },
            "required": ["host_ram_gb", "host_cpus"],
        },
    },
    {
        "name": "audit_wslconfig",
        "description": (
            "Audit wslconfig INI text for CRLF endings, invalid sizes, host "
            "starvation, CPU over-allocation, and unknown keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "host_ram_gb": {"type": "number", "default": 0.0},
                "host_cpus": {"type": "integer", "default": 0},
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_oom_headroom",
        "description": (
            "Estimate peak memory pressure across planned WSL services and compute "
            "headroom against configured memory and swap limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_gb": {"type": "number"},
                "swap_gb": {"type": "number", "default": 0.0},
                "services": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["memory_gb", "services"],
        },
    },
    {
        "name": "render_wslconfig",
        "description": (
            "Render a clean LF-normalized wslconfig INI template for [wsl2] "
            "and optional [experimental] directives."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_gb": {"type": "integer"},
                "swap_gb": {"type": "integer"},
                "processors": {"type": "integer"},
                "networking_mode": {"type": "string", "default": "mirrored"},
                "localhost_forwarding": {"type": "boolean", "default": True},
                "auto_memory_reclaim": {"type": "string", "default": "gradual"},
                "sparse_vhd": {"type": "boolean", "default": True},
            },
            "required": ["memory_gb", "swap_gb", "processors"],
        },
    },
]


def _parse_size_gb(raw: str) -> float | None:
    match = SIZE_RE.match(raw.strip())
    if not match:
        return None
    val = float(match.group(1))
    unit = (match.group(2) or "B").upper()
    return val * UNIT_TO_GB[unit]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def recommend_wslconfig(
    host_ram_gb: float,
    host_cpus: int,
    profile: str = "general",
    reserve_host_gb: float = 0.0,
) -> dict[str, Any]:
    """Recommend balanced memory, swap, and CPU limits for a WSL2 host."""
    if host_ram_gb <= 0 or host_cpus < 1:
        raise ValueError("host_ram_gb must be > 0 and host_cpus >= 1")
    if profile not in PROFILES:
        raise ValueError(f"Unsupported profile: {profile}")
    if reserve_host_gb < 0:
        raise ValueError("reserve_host_gb must be >= 0")

    spec = PROFILES[profile]
    host_floor = max(spec["min_host_gb"], reserve_host_gb)
    max_safe_ram = max(1.0, host_ram_gb - host_floor)
    target_ram = min(max_safe_ram, host_ram_gb * spec["ram_ratio"])
    rec_ram_gb = max(1, int(math.floor(target_ram)))
    rec_swap_gb = max(1, int(round(rec_ram_gb * spec["swap_ratio"])))
    rec_swap_gb = min(rec_swap_gb, 16)
    rec_cpus = max(1, min(host_cpus - 1 if host_cpus > 2 else host_cpus, int(round(host_cpus * spec["cpu_ratio"]))))

    host_left_gb = round(host_ram_gb - rec_ram_gb, 2)
    notes: list[str] = []
    if host_ram_gb <= 8:
        notes.append("Low host RAM detected; close heavy browser tabs during builds.")
    if profile == "ml_dev":
        notes.append("Keep swap enabled as a transient safety cushion for dataset loading.")

    return {
        "profile": profile,
        "host_ram_gb": round(host_ram_gb, 2),
        "host_cpus": host_cpus,
        "recommended_memory_gb": rec_ram_gb,
        "recommended_swap_gb": rec_swap_gb,
        "recommended_processors": rec_cpus,
        "host_ram_headroom_gb": host_left_gb,
        "wsl_ram_share_pct": round((rec_ram_gb / host_ram_gb) * 100.0, 1),
        "notes": notes,
    }


def audit_wslconfig(
    content: str,
    host_ram_gb: float = 0.0,
    host_cpus: int = 0,
) -> dict[str, Any]:
    """Parse and audit wslconfig INI text against safety thresholds."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "warning",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings; LF is cleaner across editors.",
        })

    sections: dict[str, dict[str, str]] = {}
    current: str | None = None
    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        sm = SECTION_RE.match(stripped)
        if sm:
            current = sm.group(1).lower()
            sections.setdefault(current, {})
            continue
        if current is None or "=" not in stripped:
            findings.append({
                "code": "MALFORMED_INI_LINE",
                "severity": "error",
                "line": line_no,
                "message": f"Malformed wslconfig line: {stripped!r}.",
            })
            continue
        k, v = stripped.split("=", 1)
        sections[current][k.strip().lower()] = v.strip()

    wsl2 = sections.get("wsl2", {})
    if not wsl2:
        findings.append({
            "code": "MISSING_WSL2_SECTION",
            "severity": "warning",
            "line": 0,
            "message": "Config does not define a [wsl2] section.",
        })

    for key in sorted(wsl2):
        if key not in KNOWN_WSL2_KEYS:
            findings.append({
                "code": "UNKNOWN_WSL2_KEY",
                "severity": "warning",
                "line": 0,
                "message": f"Unknown [wsl2] key: {key!r}.",
            })

    if "memory" in wsl2:
        mem_gb = _parse_size_gb(wsl2["memory"])
        if mem_gb is None or mem_gb <= 0:
            findings.append({
                "code": "INVALID_MEMORY_SIZE",
                "severity": "error",
                "line": 0,
                "message": f"Invalid memory size value: {wsl2['memory']!r}.",
            })
        elif host_ram_gb > 0:
            ratio = mem_gb / host_ram_gb
            if mem_gb >= host_ram_gb:
                findings.append({
                    "code": "MEMORY_EXCEEDS_HOST",
                    "severity": "error",
                    "line": 0,
                    "message": f"memory={wsl2['memory']} leaves no RAM for host OS ({host_ram_gb}GB).",
                })
            elif ratio > 0.80:
                findings.append({
                    "code": "HOST_RAM_STARVATION_RISK",
                    "severity": "warning",
                    "line": 0,
                    "message": f"memory allocates {ratio * 100:.1f}% of host RAM; recommend <=80%.",
                })
    else:
        findings.append({
            "code": "UNBOUNDED_MEMORY",
            "severity": "info",
            "line": 0,
            "message": "Consider setting an explicit memory= cap.",
        })

    if "swap" in wsl2:
        swap_gb = _parse_size_gb(wsl2["swap"])
        if swap_gb is None or swap_gb < 0:
            findings.append({
                "code": "INVALID_SWAP_SIZE",
                "severity": "error",
                "line": 0,
                "message": f"Invalid swap size value: {wsl2['swap']!r}.",
            })
        elif swap_gb == 0:
            findings.append({
                "code": "SWAP_DISABLED",
                "severity": "info",
                "line": 0,
                "message": "swap=0 disables burst overflow protection against OOM kills.",
            })

    if "processors" in wsl2:
        raw_cpu = wsl2["processors"]
        if not raw_cpu.isdigit() or int(raw_cpu) < 1:
            findings.append({
                "code": "INVALID_PROCESSORS",
                "severity": "error",
                "line": 0,
                "message": f"processors={raw_cpu!r} must be a positive integer.",
            })
        elif host_cpus > 0 and int(raw_cpu) > host_cpus:
            findings.append({
                "code": "PROCESSORS_EXCEED_HOST",
                "severity": "error",
                "line": 0,
                "message": f"processors={raw_cpu} exceeds host logical CPUs ({host_cpus}).",
            })

    exp = sections.get("experimental", {})
    if "automemoryreclaim" in exp and exp["automemoryreclaim"].lower() not in VALID_RECLAIM_MODES:
        findings.append({
            "code": "INVALID_RECLAIM_MODE",
            "severity": "error",
            "line": 0,
            "message": f"Invalid autoMemoryReclaim value: {exp['automemoryreclaim']!r}.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "sections": sorted(sections),
        "severity_counts": severity_counts,
        "findings": findings,
        "config_score": _score(findings),
    }


def check_oom_headroom(
    memory_gb: float,
    services: list[dict[str, Any]],
    swap_gb: float = 0.0,
) -> dict[str, Any]:
    """Check whether combined peak service RAM fits inside memory + swap."""
    if memory_gb <= 0 or swap_gb < 0:
        raise ValueError("memory_gb must be > 0 and swap_gb >= 0")
    if not isinstance(services, list):
        raise ValueError("services must be a list of objects")

    peak_total = 0.0
    breakdown: list[dict[str, Any]] = []
    for idx, svc in enumerate(services):
        name = str(svc.get("name", f"svc-{idx}")).strip()
        peak = float(svc.get("peak_gb", 0.0))
        if peak < 0:
            raise ValueError("Service peak_gb must be >= 0")
        peak_total += peak
        breakdown.append({"name": name, "peak_gb": round(peak, 2)})

    effective_budget = memory_gb + swap_gb
    ram_margin = round(memory_gb - peak_total, 2)
    total_margin = round(effective_budget - peak_total, 2)

    if peak_total > effective_budget:
        status = "oom_likely"
    elif peak_total > memory_gb:
        status = "swap_pressure"
    elif peak_total > memory_gb * 0.85:
        status = "tight"
    else:
        status = "healthy"

    return {
        "memory_gb": round(memory_gb, 2),
        "swap_gb": round(swap_gb, 2),
        "peak_total_gb": round(peak_total, 2),
        "ram_headroom_gb": ram_margin,
        "total_headroom_gb": total_margin,
        "status": status,
        "services": breakdown,
    }


def render_wslconfig(
    memory_gb: int,
    swap_gb: int,
    processors: int,
    networking_mode: str = "mirrored",
    localhost_forwarding: bool = True,
    auto_memory_reclaim: str = "gradual",
    sparse_vhd: bool = True,
) -> dict[str, Any]:
    """Render a clean LF-normalized wslconfig INI template."""
    if memory_gb < 1 or swap_gb < 0 or processors < 1:
        raise ValueError("memory_gb >= 1, swap_gb >= 0, processors >= 1 required")
    if networking_mode not in VALID_NET_MODES:
        raise ValueError(f"Unsupported networking_mode: {networking_mode}")
    if auto_memory_reclaim not in VALID_RECLAIM_MODES:
        raise ValueError(f"Unsupported auto_memory_reclaim: {auto_memory_reclaim}")

    lines = [
        "# Generated by superai-wsl-memory-tuner",
        "[wsl2]",
        f"memory={memory_gb}GB",
        f"processors={processors}",
        f"swap={swap_gb}GB",
        f"networkingMode={networking_mode}",
        f"localhostForwarding={'true' if localhost_forwarding else 'false'}",
        "",
        "[experimental]",
        f"autoMemoryReclaim={auto_memory_reclaim}",
        f"sparseVhd={'true' if sparse_vhd else 'false'}",
        "",
    ]
    rendered = "\n".join(lines)
    return {
        "content": rendered,
        "audit": audit_wslconfig(rendered),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the WSL2 memory tuner."""
    args = arguments or {}
    if name == "recommend_wslconfig":
        return recommend_wslconfig(
            host_ram_gb=float(args["host_ram_gb"]),
            host_cpus=int(args["host_cpus"]),
            profile=args.get("profile", "general"),
            reserve_host_gb=float(args.get("reserve_host_gb", 0.0)),
        )
    if name == "audit_wslconfig":
        return audit_wslconfig(
            content=args["content"],
            host_ram_gb=float(args.get("host_ram_gb", 0.0)),
            host_cpus=int(args.get("host_cpus", 0)),
        )
    if name == "check_oom_headroom":
        return check_oom_headroom(
            memory_gb=float(args["memory_gb"]),
            services=args["services"],
            swap_gb=float(args.get("swap_gb", 0.0)),
        )
    if name == "render_wslconfig":
        return render_wslconfig(
            memory_gb=int(args["memory_gb"]),
            swap_gb=int(args["swap_gb"]),
            processors=int(args["processors"]),
            networking_mode=args.get("networking_mode", "mirrored"),
            localhost_forwarding=bool(args.get("localhost_forwarding", True)),
            auto_memory_reclaim=args.get("auto_memory_reclaim", "gradual"),
            sparse_vhd=bool(args.get("sparse_vhd", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL2 Memory, Swap & CPU Resource Calculator")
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
