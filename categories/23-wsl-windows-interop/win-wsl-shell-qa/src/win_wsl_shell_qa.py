"""Cross-OS Env Export & Shell Quote Linter plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-shell-qa"

BS = chr(92)
POSIX_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
EXPORT_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z0-9_.-]+)=(.*)$")
SHELL_META_RE = re.compile(r"[;|&$><`()!{}*?\[\]]")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
UNQUOTED_DOLLAR_RE = re.compile(r"(?<!\\)\$[A-Za-z_][A-Za-z0-9_]*")
WIN_DRIVE_BS_RE = re.compile(r"[A-Za-z]:" + re.escape(BS))
RESERVED_KEYS = frozenset({"PATH", "IFS", "LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONPATH"})
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_env_exports",
        "description": "Audit a declarative env export mapping for invalid identifiers, Windows case collisions, quoting hazards, and newlines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exports": {
                    "type": "object",
                    "description": "Mapping of env var key to string value.",
                },
                "allow_lowercase": {
                    "type": "boolean",
                    "description": "Suppress info hints for lowercase env keys (default false).",
                },
            },
            "required": ["exports"],
        },
    },
    {
        "name": "render_safe_exports",
        "description": "Render POSIX single-quoted export lines and validated JSON config map from declarative env specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "exports": {
                    "type": "object",
                    "description": "Mapping of env var key to string value.",
                },
                "sort_keys": {
                    "type": "boolean",
                    "description": "Sort exported keys alphabetically (default true).",
                },
                "include_export_prefix": {
                    "type": "boolean",
                    "description": "Prefix each line with 'export ' (default true).",
                },
            },
            "required": ["exports"],
        },
    },
    {
        "name": "lint_raw_export_lines",
        "description": "Parse and lint raw 'export KEY=value' lines for unquoted spaces, unquoted expansions, duplicates, and malformed lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Raw shell export lines.",
                },
            },
            "required": ["lines"],
        },
    },
    {
        "name": "diff_env_export_maps",
        "description": "Compare baseline and target env export maps reporting added, removed, changed values, and case-drift keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {
                    "type": "object",
                    "description": "Baseline env export dict.",
                },
                "target": {
                    "type": "object",
                    "description": "Updated env export dict.",
                },
            },
            "required": ["base", "target"],
        },
    },
]


def _validate_exports(exports: Any) -> dict[str, str]:
    if not isinstance(exports, dict):
        raise ValueError("exports must be a JSON object")
    out: dict[str, str] = {}
    for k, v in exports.items():
        if not isinstance(k, str):
            raise ValueError("export keys must be strings")
        if not isinstance(v, str):
            raise ValueError(f"export value for '{k}' must be a string")
        out[k] = v
    return out


def audit_env_exports(
    exports: dict[str, str],
    allow_lowercase: bool = False,
) -> dict[str, Any]:
    """Audit declarative env exports for identifiers, collisions, and quoting risks."""
    data = _validate_exports(exports)
    findings: list[dict[str, str]] = []
    lower_seen: dict[str, str] = {}

    for key, val in sorted(data.items()):
        if not POSIX_IDENT_RE.match(key):
            findings.append(
                {
                    "code": "INVALID_IDENTIFIER",
                    "severity": "error",
                    "key": key,
                    "message": f"Key '{key}' is not a valid POSIX shell identifier.",
                }
            )
        low = key.lower()
        if low in lower_seen and lower_seen[low] != key:
            findings.append(
                {
                    "code": "CASE_COLLISION_KEY",
                    "severity": "error",
                    "key": key,
                    "message": f"Key '{key}' collides case-insensitively with '{lower_seen[low]}' on Windows.",
                }
            )
        else:
            lower_seen[low] = key

        if not allow_lowercase and any(ch.islower() for ch in key):
            findings.append(
                {
                    "code": "LOWERCASE_ENV_KEY",
                    "severity": "info",
                    "key": key,
                    "message": f"Key '{key}' contains lowercase letters; UPPER_SNAKE_CASE is standard across OSes.",
                }
            )
        if key.upper() in RESERVED_KEYS and key != key.upper():
            findings.append(
                {
                    "code": "RESERVED_KEY_CASE_DRIFT",
                    "severity": "warning",
                    "key": key,
                    "message": f"Key '{key}' differs only by case from reserved variable '{key.upper()}'.",
                }
            )
        if "\n" in val or "\r" in val or CONTROL_RE.search(val):
            findings.append(
                {
                    "code": "MULTILINE_OR_CONTROL_VALUE",
                    "severity": "error",
                    "key": key,
                    "message": f"Value for '{key}' contains newline or control characters.",
                }
            )
        if any(ch.isspace() for ch in val):
            findings.append(
                {
                    "code": "VALUE_NEEDS_QUOTING",
                    "severity": "info",
                    "key": key,
                    "message": f"Value for '{key}' contains whitespace and requires strict quoting.",
                }
            )
        if SHELL_META_RE.search(val) or "'" in val or '"' in val:
            findings.append(
                {
                    "code": "SHELL_META_IN_VALUE",
                    "severity": "warning",
                    "key": key,
                    "message": f"Value for '{key}' contains shell metacharacters or quotes.",
                }
            )
        if WIN_DRIVE_BS_RE.search(val):
            findings.append(
                {
                    "code": "WIN_BACKSLASH_VALUE",
                    "severity": "warning",
                    "key": key,
                    "message": f"Value for '{key}' contains a Windows drive backslash path.",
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
        "key_count": len(data),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def render_safe_exports(
    exports: dict[str, str],
    sort_keys: bool = True,
    include_export_prefix: bool = True,
) -> dict[str, Any]:
    """Render quote-safe POSIX export statements from validated env mapping."""
    data = _validate_exports(exports)
    keys = sorted(data) if sort_keys else list(data)
    lines: list[str] = []
    safe_map: dict[str, str] = {}

    for key in keys:
        if not POSIX_IDENT_RE.match(key):
            raise ValueError(f"invalid env identifier: {key}")
        val = data[key]
        if "\n" in val or "\r" in val or CONTROL_RE.search(val):
            raise ValueError(f"value for '{key}' contains disallowed newline or control characters")
        quoted = shlex.quote(val)
        prefix = "export " if include_export_prefix else ""
        lines.append(f"{prefix}{key}={quoted}")
        safe_map[key] = val

    return {
        "line_count": len(lines),
        "exports": safe_map,
        "lines": lines,
        "snippet": "\n".join(lines) + ("\n" if lines else ""),
    }


def lint_raw_export_lines(lines: list[str]) -> dict[str, Any]:
    """Parse and lint raw 'export KEY=value' shell lines."""
    if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
        raise ValueError("lines must be a list of strings")

    findings: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    parsed: dict[str, str] = {}

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = EXPORT_LINE_RE.match(raw)
        if not m:
            findings.append(
                {
                    "line": lineno,
                    "code": "MALFORMED_EXPORT_LINE",
                    "severity": "error",
                    "message": "Line does not match KEY=value syntax.",
                }
            )
            continue
        key, rhs = m.group(1), m.group(2).strip()
        if not POSIX_IDENT_RE.match(key):
            findings.append(
                {
                    "line": lineno,
                    "code": "INVALID_IDENTIFIER",
                    "severity": "error",
                    "message": f"Invalid identifier '{key}'.",
                }
            )
        if key in seen:
            findings.append(
                {
                    "line": lineno,
                    "code": "DUPLICATE_EXPORT_KEY",
                    "severity": "info",
                    "message": f"Key '{key}' already defined on line {seen[key]}.",
                }
            )
        else:
            seen[key] = lineno

        is_quoted = len(rhs) >= 2 and rhs[0] == rhs[-1] and rhs[0] in {"'", '"'}
        if not is_quoted and any(ch.isspace() for ch in rhs):
            findings.append(
                {
                    "line": lineno,
                    "code": "UNQUOTED_WHITESPACE",
                    "severity": "error",
                    "message": f"Unquoted whitespace in value for '{key}'.",
                }
            )
        if not is_quoted and UNQUOTED_DOLLAR_RE.search(rhs):
            findings.append(
                {
                    "line": lineno,
                    "code": "UNQUOTED_EXPANSION",
                    "severity": "warning",
                    "message": f"Unquoted variable expansion in '{key}'.",
                }
            )
        parsed[key] = rhs[1:-1] if is_quoted else rhs

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "parsed_count": len(parsed),
        "parsed": parsed,
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def diff_env_export_maps(base: dict[str, str], target: dict[str, str]) -> dict[str, Any]:
    """Diff two env export dictionaries including case-only key drifts."""
    b_map = _validate_exports(base)
    t_map = _validate_exports(target)
    b_keys = set(b_map)
    t_keys = set(t_map)
    added = {k: t_map[k] for k in sorted(t_keys - b_keys)}
    removed = {k: b_map[k] for k in sorted(b_keys - t_keys)}
    changed = {
        k: {"from": b_map[k], "to": t_map[k]}
        for k in sorted(b_keys & t_keys)
        if b_map[k] != t_map[k]
    }
    base_low = {k.lower(): k for k in b_keys}
    case_drifts = [
        {"base_key": base_low[k.lower()], "target_key": k}
        for k in sorted(t_keys - b_keys)
        if k.lower() in base_low and base_low[k.lower()] != k
    ]
    return {
        "has_changes": bool(added or removed or changed),
        "added": added,
        "removed": removed,
        "changed": changed,
        "case_drifts": case_drifts,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_env_exports":
        return audit_env_exports(
            exports=args["exports"],
            allow_lowercase=bool(args.get("allow_lowercase", False)),
        )
    if name == "render_safe_exports":
        return render_safe_exports(
            exports=args["exports"],
            sort_keys=bool(args.get("sort_keys", True)),
            include_export_prefix=bool(args.get("include_export_prefix", True)),
        )
    if name == "lint_raw_export_lines":
        return lint_raw_export_lines(lines=args["lines"])
    if name == "diff_env_export_maps":
        return diff_env_export_maps(base=args["base"], target=args["target"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Env Export & Shell Quote Linter CLI")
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
