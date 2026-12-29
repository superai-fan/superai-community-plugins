#!/usr/bin/env python3
"""WSL Conf Optimizer: INI validator, memory planner, and config generator."""

from __future__ import annotations

import argparse
import configparser
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-conf-optimizer"

_SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB)?$", re.IGNORECASE)
_BOOL_VALS = frozenset({"true", "false"})
_NET_MODES = frozenset({"nat", "mirrored", "bridged", "none", "virtioproxy"})
_RECLAIM_MODES = frozenset({"disabled", "gradual", "dropcache"})

_WSLCONFIG_SCHEMA: dict[str, set[str]] = {
    "wsl2": {
        "memory",
        "processors",
        "swap",
        "swapfile",
        "localhostforwarding",
        "networkingmode",
        "dnstunneling",
        "firewall",
        "autoproxy",
        "guiapplications",
        "nestedvirtualization",
        "kernel",
        "kernelcommandline",
        "vmidletimeout",
    },
    "experimental": {
        "automemoryreclaim",
        "sparsevhd",
        "usewindowsdnscache",
        "hostaddressloopback",
        "besteffortdnsparsing",
        "ignoredports",
    },
}

_WSLCONF_SCHEMA: dict[str, set[str]] = {
    "automount": {"enabled", "mountfstab", "root", "options"},
    "network": {"generatehosts", "generateresolvconf", "hostname"},
    "interop": {"enabled", "appendwindowspath"},
    "user": {"default"},
    "boot": {"systemd", "command"},
}

_WORKLOAD_PROFILES: dict[str, dict[str, Any]] = {
    "light": {"vm_ratio": 0.25, "swap_ratio": 0.25, "core_ratio": 0.5, "reclaim": "dropcache", "note": "CLI editing and light scripting"},
    "dev": {"vm_ratio": 0.45, "swap_ratio": 0.25, "core_ratio": 0.75, "reclaim": "gradual", "note": "General development, builds, and containers"},
    "ml_docker": {"vm_ratio": 0.65, "swap_ratio": 0.30, "core_ratio": 0.85, "reclaim": "gradual", "note": "Heavy Docker builds, local ML, or large indices"},
    "server": {"vm_ratio": 0.70, "swap_ratio": 0.25, "core_ratio": 0.90, "reclaim": "disabled", "note": "Dedicated WSL service workloads"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_config",
        "description": "Parse and validate a wsl.conf or .wslconfig INI payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw INI text."},
                "kind": {"type": "string", "enum": ["wslconfig", "wsl.conf"], "default": "wslconfig"},
                "host_ram_gb": {"type": "number", "minimum": 1, "description": "Optional host RAM for over-allocation checks."},
                "host_cores": {"type": "integer", "minimum": 1, "description": "Optional host CPU cores for over-allocation checks."},
            },
            "required": ["content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compute_memory_split",
        "description": "Compute recommended host-vs-VM RAM split, swap size, and processor allocation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_ram_gb": {"type": "number", "minimum": 4, "maximum": 1024},
                "host_cores": {"type": "integer", "minimum": 1, "maximum": 256},
                "workload": {"type": "string", "enum": sorted(_WORKLOAD_PROFILES), "default": "dev"},
                "keep_host_reserve_gb": {"type": "number", "minimum": 2, "maximum": 256, "default": 6.0},
            },
            "required": ["host_ram_gb", "host_cores"],
            "additionalProperties": False,
        },
    },
    {
        "name": "optimize_config",
        "description": "Generate an annotated optimized .wslconfig or wsl.conf and optional unified diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["wslconfig", "wsl.conf"], "default": "wslconfig"},
                "existing_content": {"type": "string", "default": ""},
                "host_ram_gb": {"type": "number", "minimum": 4, "maximum": 1024, "default": 32.0},
                "host_cores": {"type": "integer", "minimum": 1, "maximum": 256, "default": 12},
                "workload": {"type": "string", "enum": sorted(_WORKLOAD_PROFILES), "default": "dev"},
                "keep_host_reserve_gb": {"type": "number", "minimum": 2, "maximum": 256, "default": 6.0},
                "networking_mode": {"type": "string", "enum": ["nat", "mirrored"], "default": "nat"},
                "systemd": {"type": "boolean", "default": True},
                "interop_enabled": {"type": "boolean", "default": True},
                "append_windows_path": {"type": "boolean", "default": False},
                "automount_root": {"type": "string", "default": "/mnt"},
            },
            "additionalProperties": False,
        },
    },
]


def _parse_size_gb(raw: str) -> float | None:
    m = _SIZE_RE.match(raw.strip())
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or "B").upper()
    factors = {"B": 1 / (1024**3), "KB": 1 / (1024**2), "MB": 1 / 1024, "GB": 1.0, "TB": 1024.0}
    return val * factors[unit]


def _parse_ini(content: str) -> configparser.ConfigParser:
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # preserve original casing for reporting
    try:
        parser.read_string(content.lstrip("\ufeff"))
    except configparser.Error as exc:
        raise ValueError(f"Invalid INI syntax: {exc}") from exc
    return parser


def analyze_config(
    content: str,
    kind: str = "wslconfig",
    host_ram_gb: float | None = None,
    host_cores: int | None = None,
) -> dict[str, Any]:
    """Validate sections, keys, and values for .wslconfig or wsl.conf."""
    if kind not in ("wslconfig", "wsl.conf"):
        raise ValueError(f"Unsupported kind: {kind!r}")
    parser = _parse_ini(content)
    schema = _WSLCONFIG_SCHEMA if kind == "wslconfig" else _WSLCONF_SCHEMA
    issues: list[dict[str, str]] = []
    parsed_sections: dict[str, dict[str, str]] = {}

    for sec in parser.sections():
        sec_l = sec.lower()
        items = dict(parser.items(sec))
        parsed_sections[sec] = items
        if sec_l not in schema:
            issues.append({"severity": "warning", "section": sec, "key": "*", "detail": f"Unknown section [{sec}] for {kind}."})
            continue
        allowed_keys = schema[sec_l]
        for key, val in items.items():
            key_l = key.lower()
            val_l = val.strip().lower()
            if key_l not in allowed_keys:
                issues.append({"severity": "warning", "section": sec, "key": key, "detail": f"Unknown key '{key}' in [{sec}]."})
                continue

            if kind == "wslconfig":
                if key_l in ("memory", "swap"):
                    gb = _parse_size_gb(val)
                    if gb is None:
                        issues.append({"severity": "error", "section": sec, "key": key, "detail": f"Invalid size value {val!r}."})
                    elif key_l == "memory" and host_ram_gb and gb > host_ram_gb * 0.85:
                        issues.append({"severity": "warning", "section": sec, "key": key, "detail": f"VM memory {gb:.1f}GB exceeds 85% of host {host_ram_gb:.1f}GB."})
                elif key_l == "processors":
                    if not val.strip().isdigit() or int(val.strip()) < 1:
                        issues.append({"severity": "error", "section": sec, "key": key, "detail": f"processors must be a positive integer (got {val!r})."})
                    elif host_cores and int(val.strip()) > host_cores:
                        issues.append({"severity": "error", "section": sec, "key": key, "detail": f"processors={val} exceeds host_cores={host_cores}."})
                elif key_l == "networkingmode" and val_l not in _NET_MODES:
                    issues.append({"severity": "error", "section": sec, "key": key, "detail": f"Invalid networkingMode {val!r}."})
                elif key_l == "automemoryreclaim" and val_l not in _RECLAIM_MODES:
                    issues.append({"severity": "error", "section": sec, "key": key, "detail": f"Invalid autoMemoryReclaim {val!r}."})
                elif key_l in ("localhostforwarding", "dnstunneling", "firewall", "autoproxy", "guiapplications", "sparsevhd", "hostaddressloopback"):
                    if val_l not in _BOOL_VALS:
                        issues.append({"severity": "error", "section": sec, "key": key, "detail": f"Boolean expected for '{key}', got {val!r}."})
            else:
                if key_l in ("enabled", "mountfstab", "generatehosts", "generateresolvconf", "appendwindowspath", "systemd"):
                    if val_l not in _BOOL_VALS:
                        issues.append({"severity": "error", "section": sec, "key": key, "detail": f"Boolean expected for '{key}', got {val!r}."})
                if key_l == "root" and not val.strip().startswith("/"):
                    issues.append({"severity": "error", "section": sec, "key": key, "detail": "automount.root must be an absolute POSIX path."})
                if key_l == "appendwindowspath" and val_l == "true":
                    issues.append({"severity": "info", "section": sec, "key": key, "detail": "appendWindowsPath=true exposes host PATH inside WSL and may slow lookups."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "kind": kind,
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": warnings,
        "sections": parsed_sections,
        "issues": issues,
    }


def compute_memory_split(
    host_ram_gb: float,
    host_cores: int,
    workload: str = "dev",
    keep_host_reserve_gb: float = 6.0,
) -> dict[str, Any]:
    """Compute balanced host vs WSL VM resource limits."""
    if host_ram_gb < 4:
        raise ValueError("host_ram_gb must be at least 4")
    if host_cores < 1:
        raise ValueError("host_cores must be at least 1")
    if workload not in _WORKLOAD_PROFILES:
        raise ValueError(f"Unsupported workload: {workload!r}")

    prof = _WORKLOAD_PROFILES[workload]
    reserve = min(max(2.0, keep_host_reserve_gb), host_ram_gb - 2.0)
    raw_vm = host_ram_gb * prof["vm_ratio"]
    vm_ram_gb = max(2, int(round(min(raw_vm, host_ram_gb - reserve))))
    host_free_gb = round(host_ram_gb - vm_ram_gb, 1)
    swap_gb = max(1, min(16, int(round(vm_ram_gb * prof["swap_ratio"]))))
    processors = max(1, min(host_cores, int(round(host_cores * prof["core_ratio"]))))

    return {
        "workload": workload,
        "profile_note": prof["note"],
        "host_ram_gb": host_ram_gb,
        "vm_memory_gb": vm_ram_gb,
        "host_reserved_gb": host_free_gb,
        "swap_gb": swap_gb,
        "processors": processors,
        "auto_memory_reclaim": prof["reclaim"],
    }


def optimize_config(
    kind: str = "wslconfig",
    existing_content: str = "",
    host_ram_gb: float = 32.0,
    host_cores: int = 12,
    workload: str = "dev",
    keep_host_reserve_gb: float = 6.0,
    networking_mode: str = "nat",
    systemd: bool = True,
    interop_enabled: bool = True,
    append_windows_path: bool = False,
    automount_root: str = "/mnt",
) -> dict[str, Any]:
    """Generate an annotated optimized INI config and unified diff."""
    if kind not in ("wslconfig", "wsl.conf"):
        raise ValueError(f"Unsupported kind: {kind!r}")
    if networking_mode not in ("nat", "mirrored"):
        raise ValueError("networking_mode must be 'nat' or 'mirrored'")
    if not automount_root.startswith("/"):
        raise ValueError("automount_root must start with '/'")

    if kind == "wslconfig":
        plan = compute_memory_split(host_ram_gb, host_cores, workload, keep_host_reserve_gb)
        generated = "\n".join([
            "# Optimized .wslconfig generated by SuperAI wsl-conf-optimizer",
            f"# Profile: {workload} ({plan['profile_note']})",
            "[wsl2]",
            f"memory={plan['vm_memory_gb']}GB",
            f"processors={plan['processors']}",
            f"swap={plan['swap_gb']}GB",
            "localhostForwarding=true",
            f"networkingMode={networking_mode}",
            "",
            "[experimental]",
            f"autoMemoryReclaim={plan['auto_memory_reclaim']}",
            "sparseVhd=true",
            "",
        ])
    else:
        plan = None
        generated = "\n".join([
            "# Optimized /etc/wsl.conf generated by SuperAI wsl-conf-optimizer",
            "[automount]",
            "enabled=true",
            "mountFsTab=true",
            f"root={automount_root}",
            "options=metadata,umask=22,fmask=11",
            "",
            "[interop]",
            f"enabled={'true' if interop_enabled else 'false'}",
            f"appendWindowsPath={'true' if append_windows_path else 'false'}",
            "",
            "[network]",
            "generateHosts=true",
            "generateResolvConf=true",
            "",
            "[boot]",
            f"systemd={'true' if systemd else 'false'}",
            "",
        ])

    diff_lines = list(
        difflib.unified_diff(
            existing_content.splitlines(keepends=True),
            generated.splitlines(keepends=True),
            fromfile=f"before/{kind}",
            tofile=f"after/{kind}",
        )
    )
    analysis = analyze_config(generated, kind=kind, host_ram_gb=host_ram_gb, host_cores=host_cores)
    return {
        "kind": kind,
        "allocation": plan,
        "config_text": generated,
        "unified_diff": "".join(diff_lines),
        "validation": analysis,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_config":
            return {
                "ok": True,
                "result": analyze_config(
                    content=args["content"],
                    kind=args.get("kind", "wslconfig"),
                    host_ram_gb=float(args["host_ram_gb"]) if "host_ram_gb" in args and args["host_ram_gb"] is not None else None,
                    host_cores=int(args["host_cores"]) if "host_cores" in args and args["host_cores"] is not None else None,
                ),
            }
        if tool_name == "compute_memory_split":
            return {
                "ok": True,
                "result": compute_memory_split(
                    host_ram_gb=float(args["host_ram_gb"]),
                    host_cores=int(args["host_cores"]),
                    workload=args.get("workload", "dev"),
                    keep_host_reserve_gb=float(args.get("keep_host_reserve_gb", 6.0)),
                ),
            }
        if tool_name == "optimize_config":
            return {
                "ok": True,
                "result": optimize_config(
                    kind=args.get("kind", "wslconfig"),
                    existing_content=str(args.get("existing_content", "")),
                    host_ram_gb=float(args.get("host_ram_gb", 32.0)),
                    host_cores=int(args.get("host_cores", 12)),
                    workload=args.get("workload", "dev"),
                    keep_host_reserve_gb=float(args.get("keep_host_reserve_gb", 6.0)),
                    networking_mode=args.get("networking_mode", "nat"),
                    systemd=bool(args.get("systemd", True)),
                    interop_enabled=bool(args.get("interop_enabled", True)),
                    append_windows_path=bool(args.get("append_windows_path", False)),
                    automount_root=str(args.get("automount_root", "/mnt")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL Conf Optimizer CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
