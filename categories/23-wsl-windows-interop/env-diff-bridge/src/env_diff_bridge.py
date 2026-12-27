#!/usr/bin/env python3
"""Host vs WSL Environment Variable Diff Tool (pure Python 3.12 stdlib).

Offline comparator for host vs WSL environment snapshots with case-collision
detection, required-key checks, and automatic sensitive-value redaction.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-env-diff-bridge"

SENSITIVE_HINTS = (
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "PASSWD",
    "API_KEY",
    "PRIVATE_KEY",
    "CREDENTIAL",
    "ACCESS_KEY",
    "AUTH_HEADER",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_env_snapshots",
        "description": (
            "Compare host and WSL environment mappings, classifying keys as "
            "host_only, wsl_only, drifted, or matched while redacting sensitive values."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_env": {"type": "object"},
                "wsl_env": {"type": "object"},
                "ignore_keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
                "redact_sensitive": {"type": "boolean", "default": True},
            },
            "required": ["host_env", "wsl_env"],
        },
    },
    {
        "name": "detect_case_collisions",
        "description": (
            "Detect environment keys that collide under case-insensitive matching "
            "(Windows vs POSIX casing hazard)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "env": {"type": "object"},
            },
            "required": ["env"],
        },
    },
    {
        "name": "check_required_keys",
        "description": (
            "Verify that required keys are present and non-empty in both host "
            "and WSL environment snapshots."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_env": {"type": "object"},
                "wsl_env": {"type": "object"},
                "required_keys": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["host_env", "wsl_env", "required_keys"],
        },
    },
    {
        "name": "render_diff_report",
        "description": (
            "Render a redacted host-vs-WSL environment diff report in markdown or json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_env": {"type": "object"},
                "wsl_env": {"type": "object"},
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
                "ignore_keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
            "required": ["host_env", "wsl_env"],
        },
    },
]


def _is_sensitive_key(key: str) -> bool:
    upper = key.upper()
    return any(hint in upper for hint in SENSITIVE_HINTS)


def _format_val(key: str, value: str | None, redact: bool) -> str | None:
    if value is None:
        return None
    if redact and _is_sensitive_key(key):
        return "[REDACTED]" if value else ""
    return value


def detect_case_collisions(env: dict[str, Any]) -> dict[str, Any]:
    """Find environment variable keys that differ only in letter case."""
    if not isinstance(env, dict):
        raise ValueError("env must be an object")

    buckets: dict[str, list[str]] = {}
    for key in env:
        k = str(key)
        buckets.setdefault(k.lower(), []).append(k)

    collisions = [
        {"folded_key": folded, "variants": sorted(names)}
        for folded, names in sorted(buckets.items())
        if len(names) > 1
    ]
    return {
        "key_count": len(env),
        "collision_count": len(collisions),
        "clean": len(collisions) == 0,
        "collisions": collisions,
    }


def diff_env_snapshots(
    host_env: dict[str, Any],
    wsl_env: dict[str, Any],
    ignore_keys: list[str] | None = None,
    redact_sensitive: bool = True,
) -> dict[str, Any]:
    """Diff host and WSL environment dictionaries with optional redaction."""
    if not isinstance(host_env, dict) or not isinstance(wsl_env, dict):
        raise ValueError("host_env and wsl_env must be objects")

    ignored = {str(k) for k in (ignore_keys or [])}
    host_clean = {str(k): str(v) for k, v in host_env.items() if str(k) not in ignored}
    wsl_clean = {str(k): str(v) for k, v in wsl_env.items() if str(k) not in ignored}

    all_keys = sorted(set(host_clean) | set(wsl_clean))
    host_only: list[dict[str, Any]] = []
    wsl_only: list[dict[str, Any]] = []
    drifted: list[dict[str, Any]] = []
    matched: list[str] = []
    redacted_count = 0

    for key in all_keys:
        in_h = key in host_clean
        in_w = key in wsl_clean
        sensitive = _is_sensitive_key(key)
        if sensitive and redact_sensitive:
            redacted_count += 1

        if in_h and not in_w:
            host_only.append({
                "key": key,
                "host_value": _format_val(key, host_clean[key], redact_sensitive),
                "redacted": sensitive and redact_sensitive,
            })
        elif in_w and not in_h:
            wsl_only.append({
                "key": key,
                "wsl_value": _format_val(key, wsl_clean[key], redact_sensitive),
                "redacted": sensitive and redact_sensitive,
            })
        elif host_clean[key] != wsl_clean[key]:
            drifted.append({
                "key": key,
                "host_value": _format_val(key, host_clean[key], redact_sensitive),
                "wsl_value": _format_val(key, wsl_clean[key], redact_sensitive),
                "redacted": sensitive and redact_sensitive,
                "values_equal": False,
            })
        else:
            matched.append(key)

    total = len(all_keys)
    parity_pct = round((len(matched) / total) * 100.0, 1) if total else 100.0
    combined_keys = {**host_clean, **wsl_clean}
    case_issues = detect_case_collisions(combined_keys)

    return {
        "total_keys": total,
        "matched_count": len(matched),
        "host_only_count": len(host_only),
        "wsl_only_count": len(wsl_only),
        "drifted_count": len(drifted),
        "redacted_key_count": redacted_count,
        "parity_pct": parity_pct,
        "in_sync": not (host_only or wsl_only or drifted),
        "host_only": host_only,
        "wsl_only": wsl_only,
        "drifted": drifted,
        "matched": matched,
        "case_collisions": case_issues["collisions"],
    }


def check_required_keys(
    host_env: dict[str, Any],
    wsl_env: dict[str, Any],
    required_keys: list[str],
) -> dict[str, Any]:
    """Verify required keys are present and non-empty on both sides."""
    if not isinstance(host_env, dict) or not isinstance(wsl_env, dict):
        raise ValueError("host_env and wsl_env must be objects")
    if not isinstance(required_keys, list):
        raise ValueError("required_keys must be a list of strings")

    missing_host: list[str] = []
    missing_wsl: list[str] = []

    for raw_key in required_keys:
        key = str(raw_key).strip()
        if not key:
            continue
        if not str(host_env.get(key, "")).strip():
            missing_host.append(key)
        if not str(wsl_env.get(key, "")).strip():
            missing_wsl.append(key)

    return {
        "compliant": not missing_host and not missing_wsl,
        "checked_count": len(required_keys),
        "missing_in_host": sorted(missing_host),
        "missing_in_wsl": sorted(missing_wsl),
    }


def render_diff_report(
    host_env: dict[str, Any],
    wsl_env: dict[str, Any],
    output_format: str = "markdown",
    ignore_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Render a redacted environment diff summary in markdown or json."""
    if output_format not in ("markdown", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    diff = diff_env_snapshots(host_env, wsl_env, ignore_keys=ignore_keys, redact_sensitive=True)
    if output_format == "json":
        rendered = json.dumps(diff, indent=2, ensure_ascii=False)
    else:
        lines = [
            "| Key | Status | Host | WSL |",
            "| --- | --- | --- | --- |",
        ]
        for item in diff["drifted"]:
            lines.append(f"| `{item['key']}` | drifted | `{item['host_value']}` | `{item['wsl_value']}` |")
        for item in diff["host_only"]:
            lines.append(f"| `{item['key']}` | host_only | `{item['host_value']}` | - |")
        for item in diff["wsl_only"]:
            lines.append(f"| `{item['key']}` | wsl_only | - | `{item['wsl_value']}` |")
        for key in diff["matched"]:
            lines.append(f"| `{key}` | matched | (same) | (same) |")
        rendered = "\n".join(lines) + "\n"

    return {
        "output_format": output_format,
        "parity_pct": diff["parity_pct"],
        "rendered": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the env diff bridge."""
    args = arguments or {}
    if name == "diff_env_snapshots":
        return diff_env_snapshots(
            host_env=args["host_env"],
            wsl_env=args["wsl_env"],
            ignore_keys=args.get("ignore_keys"),
            redact_sensitive=bool(args.get("redact_sensitive", True)),
        )
    if name == "detect_case_collisions":
        return detect_case_collisions(env=args["env"])
    if name == "check_required_keys":
        return check_required_keys(
            host_env=args["host_env"],
            wsl_env=args["wsl_env"],
            required_keys=args["required_keys"],
        )
    if name == "render_diff_report":
        return render_diff_report(
            host_env=args["host_env"],
            wsl_env=args["wsl_env"],
            output_format=args.get("output_format", "markdown"),
            ignore_keys=args.get("ignore_keys"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Host vs WSL Environment Variable Diff Tool")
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
