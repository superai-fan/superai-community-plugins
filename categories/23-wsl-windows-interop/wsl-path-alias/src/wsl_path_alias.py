#!/usr/bin/env python3
"""Cross-OS Project Root & Bookmark Registry (pure Python 3.12 stdlib).

Offline bookmark registry mapping logical project aliases across host
forward-slash paths and WSL POSIX/DrvFs paths with POSIX export helpers.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-alias"

BS = chr(92)
ALIAS_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,31}$")
WIN_DRIVE_RE = re.compile(r"^([A-Za-z])[:](/.*)?$")
MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(/.*)?$")
RESERVED_NAMES = frozenset({"cd", "ls", "pwd", "exit", "export", "alias", "unset"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bookmarks",
        "description": (
            "Audit logical project bookmarks for invalid names, duplicates, "
            "overlapping project roots, and /mnt cross-FS latency hints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["bookmarks"],
        },
    },
    {
        "name": "resolve_bookmark",
        "description": (
            "Resolve a project bookmark alias and optional relative subpath "
            "to host forward-slash and WSL path equivalents."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "alias": {"type": "string"},
                "subpath": {"type": "string", "default": ""},
            },
            "required": ["bookmarks", "alias"],
        },
    },
    {
        "name": "convert_path_pair",
        "description": (
            "Convert between a forward-slash Windows drive path and its "
            "WSL /mnt/<drive>/... equivalent."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "export_posix_bookmarks",
        "description": (
            "Emit safely quoted POSIX export variables and jump helper functions "
            "for a project bookmark registry."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "var_prefix": {"type": "string", "default": "PROJ_"},
                "include_jump_funcs": {"type": "boolean", "default": True},
            },
            "required": ["bookmarks"],
        },
    },
]


def _norm_slash(value: str) -> str:
    cleaned = value.replace(BS, "/").strip()
    cleaned = re.sub(r"/+", "/", cleaned)
    if len(cleaned) > 1 and cleaned.endswith("/") and not re.fullmatch(r"[A-Za-z][:]/", cleaned):
        cleaned = cleaned.rstrip("/")
    return cleaned


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def convert_path_pair(path: str) -> dict[str, Any]:
    """Convert a host forward-slash drive path to /mnt or vice versa."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    norm = _norm_slash(path)
    wm = WIN_DRIVE_RE.match(norm)
    if wm:
        drive = wm.group(1).lower()
        rest = wm.group(2) or ""
        if rest == "/":
            rest = ""
        return {
            "input_style": "windows_drive",
            "host_path": f"{drive}:{rest or '/'}",
            "wsl_path": f"/mnt/{drive}{rest}",
            "convertible": True,
        }
    mm = MNT_DRIVE_RE.match(norm)
    if mm:
        drive = mm.group(1).lower()
        rest = mm.group(2) or "/"
        return {
            "input_style": "wsl_mnt",
            "host_path": f"{drive}:{rest}",
            "wsl_path": norm,
            "convertible": True,
        }
    return {
        "input_style": "native_posix",
        "host_path": norm,
        "wsl_path": norm,
        "convertible": False,
    }


def _normalize_bookmark(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Bookmark at index {index} must be an object")
    alias = str(raw.get("alias", "")).strip()
    host_raw = str(raw.get("host_path", "")).strip()
    wsl_raw = str(raw.get("wsl_path", "")).strip()
    desc = str(raw.get("description", "")).strip()

    host_path = _norm_slash(host_raw) if host_raw else ""
    wsl_path = _norm_slash(wsl_raw) if wsl_raw else ""
    if host_path and not wsl_path:
        wsl_path = convert_path_pair(host_path)["wsl_path"]
    elif wsl_path and not host_path:
        pair = convert_path_pair(wsl_path)
        host_path = pair["host_path"] if pair["convertible"] else ""

    return {
        "alias": alias,
        "host_path": host_path,
        "wsl_path": wsl_path,
        "description": desc,
        "index": index,
    }


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_bookmarks(bookmarks: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit bookmark entries for naming, collisions, and /mnt latency."""
    if not isinstance(bookmarks, list):
        raise ValueError("bookmarks must be a list of objects")

    findings: list[dict[str, Any]] = []
    normalized = [_normalize_bookmark(item, i) for i, item in enumerate(bookmarks)]
    seen_alias: dict[str, int] = {}
    seen_wsl: dict[str, str] = {}

    for bm in normalized:
        alias = bm["alias"]
        if not alias or not ALIAS_RE.match(alias):
            findings.append({
                "code": "INVALID_ALIAS_NAME",
                "severity": "error",
                "alias": alias,
                "message": f"Alias {alias!r} must start with a letter and use [A-Za-z0-9_-].",
            })
        elif alias.lower() in RESERVED_NAMES:
            findings.append({
                "code": "RESERVED_ALIAS_NAME",
                "severity": "error",
                "alias": alias,
                "message": f"Alias {alias!r} shadows a reserved shell command.",
            })

        if alias.lower() in seen_alias:
            findings.append({
                "code": "DUPLICATE_ALIAS",
                "severity": "error",
                "alias": alias,
                "message": f"Duplicate alias {alias!r} (first at index {seen_alias[alias.lower()]}).",
            })
        elif alias:
            seen_alias[alias.lower()] = bm["index"]

        if not bm["host_path"] and not bm["wsl_path"]:
            findings.append({
                "code": "EMPTY_BOOKMARK_PATH",
                "severity": "error",
                "alias": alias,
                "message": f"Bookmark {alias!r} requires host_path or wsl_path.",
            })
            continue

        if bm["wsl_path"]:
            wpath = bm["wsl_path"]
            if wpath in seen_wsl:
                findings.append({
                    "code": "DUPLICATE_TARGET_PATH",
                    "severity": "warning",
                    "alias": alias,
                    "message": f"Bookmark {alias!r} maps to same path as {seen_wsl[wpath]!r}.",
                })
            else:
                for prev_path, prev_alias in seen_wsl.items():
                    if wpath.startswith(prev_path.rstrip("/") + "/") or prev_path.startswith(wpath.rstrip("/") + "/"):
                        findings.append({
                            "code": "NESTED_BOOKMARK_ROOT",
                            "severity": "info",
                            "alias": alias,
                            "message": f"Bookmark {alias!r} nests with {prev_alias!r}.",
                        })
                        break
                seen_wsl[wpath] = alias

            if MNT_DRIVE_RE.match(wpath):
                findings.append({
                    "code": "MNT_PROJECT_ROOT",
                    "severity": "info",
                    "alias": alias,
                    "message": f"Bookmark {alias!r} resolves to /mnt DrvFs ({wpath}).",
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "bookmark_count": len(normalized),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def resolve_bookmark(
    bookmarks: list[dict[str, Any]],
    alias: str,
    subpath: str = "",
) -> dict[str, Any]:
    """Resolve an alias plus optional relative subpath to host and WSL paths."""
    if not isinstance(bookmarks, list):
        raise ValueError("bookmarks must be a list of objects")
    target = alias.strip().lower()
    sub = subpath.replace(BS, "/").lstrip("/")
    if ".." in sub.split("/"):
        raise ValueError("subpath must not contain '..' traversal segments")

    for i, raw in enumerate(bookmarks):
        bm = _normalize_bookmark(raw, i)
        if bm["alias"].lower() == target:
            host_out = posixpath.join(bm["host_path"], sub) if (bm["host_path"] and sub) else bm["host_path"]
            wsl_out = posixpath.join(bm["wsl_path"], sub) if (bm["wsl_path"] and sub) else bm["wsl_path"]
            return {
                "found": True,
                "alias": bm["alias"],
                "host_path": host_out,
                "wsl_path": wsl_out,
                "subpath": sub,
            }
    return {
        "found": False,
        "alias": alias,
        "host_path": "",
        "wsl_path": "",
        "subpath": sub,
    }


def export_posix_bookmarks(
    bookmarks: list[dict[str, Any]],
    var_prefix: str = "PROJ_",
    include_jump_funcs: bool = True,
) -> dict[str, Any]:
    """Render POSIX export vars and optional cd helper functions."""
    if not isinstance(bookmarks, list):
        raise ValueError("bookmarks must be a list of objects")
    prefix = re.sub(r"[^A-Za-z0-9_]", "_", var_prefix.strip().upper()) or "PROJ_"
    lines = ["# Generated by superai-wsl-path-alias", ""]
    exported: list[str] = []

    for i, raw in enumerate(bookmarks):
        bm = _normalize_bookmark(raw, i)
        if not bm["alias"] or not ALIAS_RE.match(bm["alias"]) or not bm["wsl_path"]:
            continue
        var_name = prefix + bm["alias"].replace("-", "_").upper()
        lines.append(f"export {var_name}={_shell_quote(bm['wsl_path'])}")
        if include_jump_funcs:
            fn_name = "go_" + bm["alias"].replace("-", "_").lower()
            lines.append(f"{fn_name}() {{ cd {_shell_quote(bm['wsl_path'])}; }}")
        exported.append(var_name)

    return {
        "exported_count": len(exported),
        "variables": exported,
        "script": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the bookmark registry."""
    args = arguments or {}
    if name == "audit_bookmarks":
        return audit_bookmarks(bookmarks=args["bookmarks"])
    if name == "resolve_bookmark":
        return resolve_bookmark(
            bookmarks=args["bookmarks"],
            alias=args["alias"],
            subpath=args.get("subpath", ""),
        )
    if name == "convert_path_pair":
        return convert_path_pair(path=args["path"])
    if name == "export_posix_bookmarks":
        return export_posix_bookmarks(
            bookmarks=args["bookmarks"],
            var_prefix=args.get("var_prefix", "PROJ_"),
            include_jump_funcs=bool(args.get("include_jump_funcs", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Project Root & Bookmark Registry")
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
