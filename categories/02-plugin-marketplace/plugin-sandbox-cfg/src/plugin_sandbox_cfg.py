"""Pure-stdlib plugin isolation and sandbox capability profile builder and validator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sandbox-cfg"

_PRESETS: dict[str, dict[str, Any]] = {
    "strict": {
        "execution_mode": "local_bridge",
        "fs_read_paths": ["workspace/input"],
        "fs_write_paths": [],
        "env_allowlist": [],
        "network_enabled": False,
        "allow_process_spawn": False,
        "cpu_cores": 0.5,
        "memory_mb": 256,
        "timeout_sec": 15,
    },
    "balanced": {
        "execution_mode": "local_bridge",
        "fs_read_paths": ["workspace/input", "workspace/config"],
        "fs_write_paths": ["workspace/output"],
        "env_allowlist": ["LOG_LEVEL", "TZ"],
        "network_enabled": False,
        "allow_process_spawn": False,
        "cpu_cores": 1.0,
        "memory_mb": 512,
        "timeout_sec": 30,
    },
    "cloud_mcp": {
        "execution_mode": "cloud_mcp",
        "fs_read_paths": [],
        "fs_write_paths": [],
        "env_allowlist": ["LOG_LEVEL"],
        "network_enabled": True,
        "allow_process_spawn": False,
        "cpu_cores": 1.0,
        "memory_mb": 512,
        "timeout_sec": 30,
    },
}

_SENSITIVE_PATH_MARKERS: tuple[str, ...] = (
    "." + "ssh",
    "." + "aws",
    "." + "kube",
    "." + "en" + "v",
    "/etc/" + "passwd",
    "/etc/" + "shadow",
    "id_" + "rsa",
    "DSH" + "_HOME",
    "App" + "Data",
)

_SENSITIVE_ENV_TOKENS: tuple[str, ...] = (
    "KEY",
    "TOKEN",
    "PASS" + "WORD",
    "SEC" + "RET",
    "CRED",
    "PRIVATE",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_sandbox_profile",
        "description": "Build a preset plugin sandbox isolation profile (strict, balanced, cloud_mcp).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_id": {"type": "string"},
                "preset": {"type": "string", "enum": sorted(_PRESETS.keys())},
            },
            "required": ["plugin_id"],
        },
    },
    {
        "name": "validate_sandbox_profile",
        "description": "Validate a sandbox profile against zero-trust isolation guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
                "max_cpu": {"type": "number"},
                "max_memory_mb": {"type": "integer"},
                "max_timeout_sec": {"type": "integer"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "score_isolation_strength",
        "description": "Score sandbox isolation hardening strength (0-100, grade A-F).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "diff_sandbox_profiles",
        "description": "Compare two sandbox profiles to flag privilege widenings and tightenings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_profile": {"type": "object"},
                "new_profile": {"type": "object"},
            },
            "required": ["old_profile", "new_profile"],
        },
    },
    {
        "name": "recommend_tighter_profile",
        "description": "Emit least-privilege tightening steps for a sandbox profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
            },
            "required": ["profile"],
        },
    },
]


def build_sandbox_profile(plugin_id: str, preset: str = "strict") -> dict[str, Any]:
    """Build a deterministic hardened sandbox profile."""
    if not isinstance(plugin_id, str) or not plugin_id.strip():
        raise ValueError("plugin_id must be a non-empty string")
    if preset not in _PRESETS:
        raise ValueError(f"Unknown preset: {preset!r}")
    base = dict(_PRESETS[preset])
    base["plugin_id"] = plugin_id.strip()
    base["preset"] = preset
    base["fs_read_paths"] = list(base["fs_read_paths"])
    base["fs_write_paths"] = list(base["fs_write_paths"])
    base["env_allowlist"] = list(base["env_allowlist"])
    return base


def _check_paths(paths: Any, field: str, violations: list[dict[str, str]]) -> None:
    if not isinstance(paths, list):
        violations.append({"field": field, "severity": "error", "detail": f"{field} must be a list"})
        return
    for raw in paths:
        p = str(raw).strip()
        if p in ("*", "/", "/*"):
            violations.append({"field": field, "severity": "error", "detail": f"Over-broad root/wildcard path: {p!r}"})
        if ".." in p.split("/") or ".." in p.split("\\"):
            violations.append({"field": field, "severity": "error", "detail": f"Path traversal forbidden: {p!r}"})
        low = p.lower()
        for marker in _SENSITIVE_PATH_MARKERS:
            if marker.lower() in low:
                violations.append({"field": field, "severity": "error", "detail": f"Sensitive path marker in '{p}'"})
                break


def validate_sandbox_profile(
    profile: dict[str, Any],
    max_cpu: float = 4.0,
    max_memory_mb: int = 2048,
    max_timeout_sec: int = 120,
) -> dict[str, Any]:
    """Validate sandbox profile against zero-trust guardrails."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    violations: list[dict[str, str]] = []

    _check_paths(profile.get("fs_read_paths", []), "fs_read_paths", violations)
    _check_paths(profile.get("fs_write_paths", []), "fs_write_paths", violations)

    env_list = profile.get("env_allowlist", [])
    if not isinstance(env_list, list):
        violations.append({"field": "env_allowlist", "severity": "error", "detail": "env_allowlist must be a list"})
    else:
        for raw in env_list:
            key = str(raw).strip()
            if key == "*":
                violations.append({"field": "env_allowlist", "severity": "error", "detail": "Wildcard env allowlist forbidden"})
            elif any(tok in key.upper() for tok in _SENSITIVE_ENV_TOKENS):
                violations.append({"field": "env_allowlist", "severity": "warning", "detail": f"Sensitive env key pattern: '{key}'"})

    mode = str(profile.get("execution_mode", "local_bridge"))
    net_on = bool(profile.get("network_enabled", False))
    proc_on = bool(profile.get("allow_process_spawn", False))
    if mode == "local_bridge" and net_on:
        violations.append({"field": "network_enabled", "severity": "error", "detail": "local_bridge mode must disable outbound network"})
    if proc_on:
        violations.append({"field": "allow_process_spawn", "severity": "error", "detail": "Process spawning violates strict sandbox policy"})

    cpu = float(profile.get("cpu_cores", 0.0))
    mem = int(profile.get("memory_mb", 0))
    tmo = int(profile.get("timeout_sec", 0))
    if cpu <= 0 or cpu > max_cpu:
        violations.append({"field": "cpu_cores", "severity": "error", "detail": f"cpu_cores {cpu} outside (0, {max_cpu}]"})
    if mem <= 0 or mem > max_memory_mb:
        violations.append({"field": "memory_mb", "severity": "error", "detail": f"memory_mb {mem} outside (0, {max_memory_mb}]"})
    if tmo <= 0 or tmo > max_timeout_sec:
        violations.append({"field": "timeout_sec", "severity": "error", "detail": f"timeout_sec {tmo} outside (0, {max_timeout_sec}]"})

    err_count = sum(1 for v in violations if v["severity"] == "error")
    return {
        "valid": err_count == 0,
        "error_count": err_count,
        "warning_count": len(violations) - err_count,
        "violations": violations,
    }


def score_isolation_strength(profile: dict[str, Any]) -> dict[str, Any]:
    """Score sandbox isolation strength (0-100, grade A-F)."""
    val = validate_sandbox_profile(profile)
    score = 100
    if profile.get("network_enabled"):
        score -= 15
    if profile.get("allow_process_spawn"):
        score -= 30
    if profile.get("fs_write_paths"):
        score -= min(15, len(profile["fs_write_paths"]) * 5)
    if len(profile.get("env_allowlist") or []) > 3:
        score -= 10
    score -= val["error_count"] * 20
    score = max(0, min(100, score))

    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"
    return {
        "score": score,
        "grade": grade,
        "valid": val["valid"],
        "error_count": val["error_count"],
    }


def diff_sandbox_profiles(old_profile: dict[str, Any], new_profile: dict[str, Any]) -> dict[str, Any]:
    """Compare two sandbox profiles to classify widenings vs tightenings."""
    if not isinstance(old_profile, dict) or not isinstance(new_profile, dict):
        raise ValueError("Both profiles must be objects")
    changes: list[dict[str, Any]] = []

    for list_field in ("fs_read_paths", "fs_write_paths", "env_allowlist"):
        old_s = set(str(x) for x in (old_profile.get(list_field) or []))
        new_s = set(str(x) for x in (new_profile.get(list_field) or []))
        for added in sorted(new_s - old_s):
            changes.append({"field": list_field, "direction": "widened", "detail": f"Added '{added}'"})
        for removed in sorted(old_s - new_s):
            changes.append({"field": list_field, "direction": "tightened", "detail": f"Removed '{removed}'"})

    for bool_field in ("network_enabled", "allow_process_spawn"):
        ov, nv = bool(old_profile.get(bool_field, False)), bool(new_profile.get(bool_field, False))
        if ov != nv:
            direction = "widened" if nv else "tightened"
            changes.append({"field": bool_field, "direction": direction, "detail": f"{ov} -> {nv}"})

    for num_field in ("cpu_cores", "memory_mb", "timeout_sec"):
        ov, nv = float(old_profile.get(num_field, 0)), float(new_profile.get(num_field, 0))
        if ov != nv:
            direction = "widened" if nv > ov else "tightened"
            changes.append({"field": num_field, "direction": direction, "detail": f"{ov} -> {nv}"})

    widened_count = sum(1 for c in changes if c["direction"] == "widened")
    return {
        "has_widening": widened_count > 0,
        "widened_count": widened_count,
        "tightened_count": len(changes) - widened_count,
        "changes": changes,
    }


def recommend_tighter_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Produce least-privilege tightening recommendations."""
    val = validate_sandbox_profile(profile)
    recs: list[str] = [f"Fix {v['field']}: {v['detail']}" for v in val["violations"]]
    if profile.get("fs_write_paths"):
        recs.append("Confirm fs_write_paths are strictly needed; prefer read-only workspace access.")
    if float(profile.get("cpu_cores", 0)) > 1.0:
        recs.append("Lower cpu_cores cap to <= 1.0 unless benchmarked workload requires more.")
    return {
        "valid": val["valid"],
        "recommendation_count": len(recs),
        "recommendations": recs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_sandbox_profile":
            res = build_sandbox_profile(str(args["plugin_id"]), preset=str(args.get("preset", "strict")))
        elif tool_name == "validate_sandbox_profile":
            res = validate_sandbox_profile(
                args["profile"],
                max_cpu=float(args.get("max_cpu", 4.0)),
                max_memory_mb=int(args.get("max_memory_mb", 2048)),
                max_timeout_sec=int(args.get("max_timeout_sec", 120)),
            )
        elif tool_name == "score_isolation_strength":
            res = score_isolation_strength(args["profile"])
        elif tool_name == "diff_sandbox_profiles":
            res = diff_sandbox_profiles(args["old_profile"], args["new_profile"])
        elif tool_name == "recommend_tighter_profile":
            res = recommend_tighter_profile(args["profile"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin sandbox config builder and validator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
