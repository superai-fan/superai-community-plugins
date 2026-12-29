"""Cross-OS Env Key & WSLENV Sync Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-env-sync"

BS = chr(92)
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
WSL_MNT_RE = re.compile(r"^/mnt/[a-zA-Z](?:/|$)")
VALID_FLAGS = frozenset({"p", "l", "u", "w"})
FLAG_ORDER = ("p", "l", "u", "w")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_wslenv_spec",
        "description": "Parse a colon-separated WSLENV string into structured variable names, flags (/p, /l, /u, /w), and validation findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "wslenv": {
                    "type": "string",
                    "description": "Raw WSLENV string (e.g. 'APP_ROOT/p:EXTRA_PATHS/l').",
                },
            },
            "required": ["wslenv"],
        },
    },
    {
        "name": "audit_wslenv_sync",
        "description": "Audit WSLENV entries alongside host_env and wsl_env maps for duplicates, flag conflicts, missing keys, and path-flag mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "wslenv": {
                    "type": "string",
                    "description": "Raw WSLENV string.",
                },
                "host_env": {
                    "type": "object",
                    "description": "Optional Windows host environment dictionary.",
                },
                "wsl_env": {
                    "type": "object",
                    "description": "Optional WSL environment dictionary.",
                },
            },
            "required": ["wslenv"],
        },
    },
    {
        "name": "diff_host_wsl_envs",
        "description": "Compare host_env and wsl_env dictionaries reporting host-only keys, WSL-only keys, value diffs, and case-drift pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_env": {
                    "type": "object",
                    "description": "Windows host environment dictionary.",
                },
                "wsl_env": {
                    "type": "object",
                    "description": "WSL environment dictionary.",
                },
            },
            "required": ["host_env", "wsl_env"],
        },
    },
    {
        "name": "build_wslenv_string",
        "description": "Build a clean, deduplicated, validated WSLENV string from structured {name, flags} entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of objects with name and optional flags list.",
                },
            },
            "required": ["entries"],
        },
    },
]


def _looks_like_path(val: str) -> bool:
    norm = val.strip().replace(BS, "/")
    return bool(WIN_DRIVE_RE.match(norm) or WSL_MNT_RE.match(norm) or norm.startswith("/"))


def _looks_like_path_list(val: str) -> bool:
    if ";" in val:
        parts = [p for p in val.split(";") if p.strip()]
        return len(parts) >= 2 and all(_looks_like_path(p) for p in parts)
    if ":" in val and not WIN_DRIVE_RE.match(val.strip().replace(BS, "/")):
        parts = [p for p in val.split(":") if p.strip()]
        return len(parts) >= 2 and all(_looks_like_path(p) for p in parts)
    return False


def parse_wslenv_spec(wslenv: str) -> dict[str, Any]:
    """Parse raw WSLENV value into structured items and findings."""
    if not isinstance(wslenv, str):
        raise ValueError("wslenv must be a string")

    entries: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []
    seen: dict[str, int] = {}

    if not wslenv.strip():
        return {"entry_count": 0, "entries": [], "error_count": 0, "status": "pass", "findings": []}

    for idx, raw_part in enumerate(wslenv.split(":")):
        part = raw_part.strip()
        if not part:
            findings.append(
                {
                    "code": "EMPTY_WSLENV_ENTRY",
                    "severity": "warning",
                    "target": f"index:{idx}",
                    "message": "Empty colon-separated segment in WSLENV.",
                }
            )
            continue
        segs = part.split("/")
        name = segs[0].strip()
        raw_flags = [f.strip().lower() for f in segs[1:] if f.strip()]
        if not IDENT_RE.match(name):
            findings.append(
                {
                    "code": "INVALID_VAR_NAME",
                    "severity": "error",
                    "target": name or part,
                    "message": f"Invalid environment variable name '{name}' in WSLENV.",
                }
            )
            continue
        invalid_flags = [f for f in raw_flags if f not in VALID_FLAGS]
        if invalid_flags:
            findings.append(
                {
                    "code": "UNKNOWN_WSLENV_FLAG",
                    "severity": "error",
                    "target": name,
                    "message": f"Unknown WSLENV flag(s) {invalid_flags} for '{name}'.",
                }
            )
        valid_flags = sorted({f for f in raw_flags if f in VALID_FLAGS}, key=lambda x: FLAG_ORDER.index(x))
        if len(valid_flags) < len([f for f in raw_flags if f in VALID_FLAGS]):
            findings.append(
                {
                    "code": "DUPLICATE_FLAG",
                    "severity": "info",
                    "target": name,
                    "message": f"Duplicate flag repeated on '{name}'.",
                }
            )
        if "p" in valid_flags and "l" in valid_flags:
            findings.append(
                {
                    "code": "CONFLICTING_PATH_FLAGS",
                    "severity": "error",
                    "target": name,
                    "message": f"'{name}' specifies both /p and /l; choose one path translation flag.",
                }
            )
        if "u" in valid_flags and "w" in valid_flags:
            findings.append(
                {
                    "code": "CONFLICTING_DIRECTION_FLAGS",
                    "severity": "error",
                    "target": name,
                    "message": f"'{name}' specifies both /u and /w; bidirectional sharing should omit both.",
                }
            )
        key_low = name.lower()
        if key_low in seen:
            findings.append(
                {
                    "code": "DUPLICATE_WSLENV_VAR",
                    "severity": "warning",
                    "target": name,
                    "message": f"Variable '{name}' appears multiple times in WSLENV.",
                }
            )
        else:
            seen[key_low] = idx

        entries.append(
            {
                "name": name,
                "flags": valid_flags,
                "raw": part,
                "path_translate": "p" in valid_flags or "l" in valid_flags,
                "direction": "win_to_wsl" if "u" in valid_flags else ("wsl_to_win" if "w" in valid_flags else "both"),
            }
        )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "entry_count": len(entries),
        "entries": entries,
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def audit_wslenv_sync(
    wslenv: str,
    host_env: dict[str, str] | None = None,
    wsl_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit WSLENV synchronization against host and WSL environment dictionaries."""
    parsed = parse_wslenv_spec(wslenv)
    findings = list(parsed["findings"])
    h_map = {str(k): str(v) for k, v in (host_env or {}).items()}
    w_map = {str(k): str(v) for k, v in (wsl_env or {}).items()}

    for entry in parsed["entries"]:
        name = entry["name"]
        flags = set(entry["flags"])
        in_host = name in h_map
        in_wsl = name in w_map
        if host_env is not None and entry["direction"] == "win_to_wsl" and not in_host:
            findings.append(
                {
                    "code": "MISSING_HOST_SOURCE_VAR",
                    "severity": "warning",
                    "target": name,
                    "message": f"WSLENV '{name}/u' expects '{name}' in host_env, but it is absent.",
                }
            )
        if wsl_env is not None and entry["direction"] == "wsl_to_win" and not in_wsl:
            findings.append(
                {
                    "code": "MISSING_WSL_SOURCE_VAR",
                    "severity": "warning",
                    "target": name,
                    "message": f"WSLENV '{name}/w' expects '{name}' in wsl_env, but it is absent.",
                }
            )
        sample_val = h_map.get(name) if in_host else w_map.get(name)
        if sample_val is not None:
            is_list = _looks_like_path_list(sample_val)
            is_path = _looks_like_path(sample_val)
            if is_list and "l" not in flags:
                findings.append(
                    {
                        "code": "MISSING_LIST_PATH_FLAG",
                        "severity": "warning",
                        "target": name,
                        "message": f"Value of '{name}' looks like a path list; add '/l' flag.",
                    }
                )
            elif is_path and not is_list and "p" not in flags and "l" not in flags:
                findings.append(
                    {
                        "code": "MISSING_PATH_FLAG",
                        "severity": "warning",
                        "target": name,
                        "message": f"Value of '{name}' looks like a filesystem path; add '/p' flag.",
                    }
                )
            elif ("p" in flags or "l" in flags) and not is_path and not is_list:
                findings.append(
                    {
                        "code": "UNEXPECTED_PATH_FLAG",
                        "severity": "info",
                        "target": name,
                        "message": f"'{name}' carries a path flag but sample value does not look like a path.",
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
        "entry_count": parsed["entry_count"],
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def diff_host_wsl_envs(
    host_env: dict[str, str],
    wsl_env: dict[str, str],
) -> dict[str, Any]:
    """Compare host and WSL environment maps reporting drift and case collisions."""
    if not isinstance(host_env, dict) or not isinstance(wsl_env, dict):
        raise ValueError("host_env and wsl_env must be JSON objects")

    h_map = {str(k): str(v) for k, v in host_env.items()}
    w_map = {str(k): str(v) for k, v in wsl_env.items()}
    h_keys = set(h_map)
    w_keys = set(w_map)

    host_only = sorted(h_keys - w_keys)
    wsl_only = sorted(w_keys - h_keys)
    changed = {
        k: {"host": h_map[k], "wsl": w_map[k]}
        for k in sorted(h_keys & w_keys)
        if h_map[k] != w_map[k]
    }
    h_low = {k.lower(): k for k in h_keys}
    case_drifts = [
        {"host_key": h_low[k.lower()], "wsl_key": k}
        for k in wsl_only
        if k.lower() in h_low and h_low[k.lower()] != k
    ]
    return {
        "aligned_count": len([k for k in h_keys & w_keys if h_map[k] == w_map[k]]),
        "host_only": host_only,
        "wsl_only": wsl_only,
        "changed": changed,
        "case_drifts": case_drifts,
    }


def build_wslenv_string(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a clean deduplicated WSLENV string from structured entries."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list of objects")

    parts: list[str] = []
    seen: set[str] = set()
    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            raise ValueError(f"entry at index {idx} must be an object")
        name = str(raw.get("name", "")).strip()
        if not IDENT_RE.match(name):
            raise ValueError(f"invalid variable name: {name}")
        raw_flags = raw.get("flags", [])
        if not isinstance(raw_flags, list):
            raise ValueError(f"flags for '{name}' must be a list")
        clean_flags = sorted({str(f).strip().lstrip("/").lower() for f in raw_flags if str(f).strip()})
        for f in clean_flags:
            if f not in VALID_FLAGS:
                raise ValueError(f"unsupported WSLENV flag '{f}' for '{name}'")
        if "p" in clean_flags and "l" in clean_flags:
            raise ValueError(f"conflicting /p and /l flags for '{name}'")
        if "u" in clean_flags and "w" in clean_flags:
            raise ValueError(f"conflicting /u and /w flags for '{name}'")
        ordered_flags = [f for f in FLAG_ORDER if f in clean_flags]
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        parts.append(name + "".join(f"/{f}" for f in ordered_flags))

    wslenv = ":".join(parts)
    return {"entry_count": len(parts), "wslenv": wslenv}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "parse_wslenv_spec":
        return parse_wslenv_spec(wslenv=args["wslenv"])
    if name == "audit_wslenv_sync":
        return audit_wslenv_sync(
            wslenv=args["wslenv"],
            host_env=args.get("host_env"),
            wsl_env=args.get("wsl_env"),
        )
    if name == "diff_host_wsl_envs":
        return diff_host_wsl_envs(host_env=args["host_env"], wsl_env=args["wsl_env"])
    if name == "build_wslenv_string":
        return build_wslenv_string(entries=args["entries"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Env Key & WSLENV Sync Auditor CLI")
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
