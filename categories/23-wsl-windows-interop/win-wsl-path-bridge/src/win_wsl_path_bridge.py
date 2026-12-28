#!/usr/bin/env python3
"""Win-WSL Path Bridge: pure-Python bidirectional path converter and linter."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-path-bridge"

_WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):([\\/].*)?$")
_WSL_MNT_RE = re.compile(r"^([/][A-Za-z0-9_.-]+(?:[/][A-Za-z0-9_.-]+)*)/([A-Za-z])(/.*)?$")
_UNC_WSL_RE = re.compile(
    r"^(?:\\\\|//)(wsl\$|wsl\.localhost)[\\/]([^\\/]+)([\\/].*)?$",
    re.IGNORECASE,
)
_WINDOWS_INVALID_CHARS_RE = re.compile(r'[<>:"|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

_ALLOWED_TARGETS = frozenset({"windows", "wsl", "unc_wsl_dollar", "unc_wsl_localhost"})
_ALLOWED_ESCAPES = frozenset({"none", "posix", "win_quote"})
_ALLOWED_WIN_STYLES = frozenset({"backslash", "slash"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_path",
        "description": "Convert a single path between Windows, WSL mount, and WSL UNC formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Input path string."},
                "target": {
                    "type": "string",
                    "enum": sorted(_ALLOWED_TARGETS),
                    "description": "Target path format.",
                },
                "distro": {
                    "type": "string",
                    "default": "Ubuntu",
                    "description": "WSL distribution name for UNC conversions.",
                },
                "mount_root": {
                    "type": "string",
                    "default": "/mnt",
                    "description": "WSL automount root directory (default /mnt).",
                },
                "windows_style": {
                    "type": "string",
                    "enum": sorted(_ALLOWED_WIN_STYLES),
                    "default": "backslash",
                    "description": "Separator style for Windows output.",
                },
                "shell_escape": {
                    "type": "string",
                    "enum": sorted(_ALLOWED_ESCAPES),
                    "default": "none",
                    "description": "Optional escaping mode for shell usage.",
                },
            },
            "required": ["path", "target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "batch_convert_paths",
        "description": "Translate multiple paths at once with per-entry status and summary counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of input paths to translate.",
                },
                "target": {"type": "string", "enum": sorted(_ALLOWED_TARGETS)},
                "distro": {"type": "string", "default": "Ubuntu"},
                "mount_root": {"type": "string", "default": "/mnt"},
                "windows_style": {
                    "type": "string",
                    "enum": sorted(_ALLOWED_WIN_STYLES),
                    "default": "backslash",
                },
                "shell_escape": {
                    "type": "string",
                    "enum": sorted(_ALLOWED_ESCAPES),
                    "default": "none",
                },
                "on_error": {
                    "type": "string",
                    "enum": ["collect", "strict"],
                    "default": "collect",
                },
            },
            "required": ["paths", "target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lint_paths",
        "description": "Lint paths for Windows/WSL interop hazards such as invalid chars, reserved names, length limits, and case collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Paths to analyze.",
                },
                "max_length": {
                    "type": "integer",
                    "default": 260,
                    "minimum": 16,
                    "maximum": 32767,
                },
            },
            "required": ["paths"],
            "additionalProperties": False,
        },
    },
]


def _normalize_mount_root(mount_root: str) -> str:
    root = mount_root.strip().replace("\\", "/")
    if not root.startswith("/"):
        root = "/" + root
    root = re.sub(r"/+", "/", root).rstrip("/")
    if not root:
        raise ValueError("mount_root must be a non-empty POSIX path")
    return root


def _normalize_distro(distro: str) -> str:
    cleaned = distro.strip()
    if not cleaned or any(ch in cleaned for ch in ("/", "\\", "\x00")):
        raise ValueError(f"Invalid WSL distro name: {distro!r}")
    return cleaned


def _clean_segments(raw_rest: str) -> list[str]:
    norm = raw_rest.replace("\\", "/")
    return [seg for seg in norm.split("/") if seg]


def detect_path_kind(raw_path: str, mount_root: str = "/mnt") -> dict[str, Any]:
    """Identify the format and parsed components of an input path."""
    if not isinstance(raw_path, str):
        raise ValueError("path must be a string")
    text = raw_path.strip()
    if not text:
        raise ValueError("path must not be empty")
    if "\x00" in text:
        raise ValueError("path must not contain NUL bytes")

    m_unc = _UNC_WSL_RE.match(text)
    if m_unc:
        share = m_unc.group(1).lower()
        distro = m_unc.group(2)
        segments = _clean_segments(m_unc.group(3) or "")
        return {
            "kind": "unc_wsl_dollar" if share == "wsl$" else "unc_wsl_localhost",
            "drive": None,
            "distro": distro,
            "segments": segments,
        }

    m_win = _WIN_DRIVE_RE.match(text)
    if m_win:
        drive = m_win.group(1).lower()
        segments = _clean_segments(m_win.group(2) or "")
        return {
            "kind": "windows",
            "drive": drive,
            "distro": None,
            "segments": segments,
        }

    norm_root = _normalize_mount_root(mount_root)
    posix_text = text.replace("\\", "/")
    if posix_text == norm_root or posix_text.startswith(norm_root + "/"):
        tail = posix_text[len(norm_root):].lstrip("/")
        parts = [seg for seg in tail.split("/") if seg]
        if parts and len(parts[0]) == 1 and parts[0].isascii() and parts[0].isalpha():
            return {
                "kind": "wsl_mount",
                "drive": parts[0].lower(),
                "distro": None,
                "segments": parts[1:],
            }

    if posix_text.startswith("/"):
        return {
            "kind": "wsl_native",
            "drive": None,
            "distro": None,
            "segments": _clean_segments(posix_text),
        }

    return {
        "kind": "relative",
        "drive": None,
        "distro": None,
        "segments": _clean_segments(posix_text),
    }


def escape_for_shell(path: str, mode: str) -> str:
    """Apply safe quoting for POSIX shells or Windows command lines."""
    if mode == "none":
        return path
    if mode == "posix":
        return shlex.quote(path)
    if mode == "win_quote":
        escaped = path.replace('"', '""')
        return f'"{escaped}"'
    raise ValueError(f"Unsupported shell_escape mode: {mode!r}")


def convert_single_path(
    raw_path: str,
    target: str,
    distro: str = "Ubuntu",
    mount_root: str = "/mnt",
    windows_style: str = "backslash",
    shell_escape: str = "none",
) -> dict[str, Any]:
    """Convert a single path to the requested target representation."""
    if target not in _ALLOWED_TARGETS:
        raise ValueError(f"Unsupported target format: {target!r}")
    if windows_style not in _ALLOWED_WIN_STYLES:
        raise ValueError(f"Unsupported windows_style: {windows_style!r}")
    if shell_escape not in _ALLOWED_ESCAPES:
        raise ValueError(f"Unsupported shell_escape: {shell_escape!r}")

    norm_root = _normalize_mount_root(mount_root)
    norm_distro = _normalize_distro(distro)
    parsed = detect_path_kind(raw_path, mount_root=norm_root)
    kind = parsed["kind"]
    drive = parsed["drive"]
    segments: list[str] = parsed["segments"]
    active_distro = parsed["distro"] or norm_distro

    if target == "windows":
        sep = "\\" if windows_style == "backslash" else "/"
        if kind in ("windows", "wsl_mount") and drive:
            converted = f"{drive.upper()}:{sep}" + sep.join(segments) if segments else f"{drive.upper()}:{sep}"
        elif kind in ("wsl_native", "unc_wsl_dollar", "unc_wsl_localhost"):
            prefix = f"\\\\wsl.localhost\\{active_distro}" if windows_style == "backslash" else f"//wsl.localhost/{active_distro}"
            converted = prefix + (sep + sep.join(segments) if segments else sep)
        else:
            converted = sep.join(segments) if segments else "."
    elif target == "wsl":
        if kind in ("windows", "wsl_mount") and drive:
            converted = f"{norm_root}/{drive}" + ("/" + "/".join(segments) if segments else "")
        elif kind in ("wsl_native", "unc_wsl_dollar", "unc_wsl_localhost"):
            converted = "/" + "/".join(segments) if segments else "/"
        else:
            converted = "/".join(segments) if segments else "."
    else:
        share = "wsl$" if target == "unc_wsl_dollar" else "wsl.localhost"
        if kind == "windows" and drive:
            wsl_segs = [p for p in norm_root.split("/") if p] + [drive] + segments
        elif kind == "wsl_mount" and drive:
            wsl_segs = [p for p in norm_root.split("/") if p] + [drive] + segments
        elif kind == "relative":
            raise ValueError("Cannot convert a relative path to a UNC WSL path")
        else:
            wsl_segs = segments
        converted = f"\\\\{share}\\{active_distro}" + ("\\" + "\\".join(wsl_segs) if wsl_segs else "\\")

    return {
        "input": raw_path,
        "source_kind": kind,
        "target": target,
        "converted": converted,
        "escaped": escape_for_shell(converted, shell_escape),
        "distro": active_distro if target.startswith("unc_") or kind in ("wsl_native", "unc_wsl_dollar", "unc_wsl_localhost") else None,
    }


def lint_interop_paths(paths: list[str], max_length: int = 260) -> dict[str, Any]:
    """Check a list of paths for Windows/WSL interoperability pitfalls."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")
    if not (16 <= max_length <= 32767):
        raise ValueError("max_length must be between 16 and 32767")

    issues: list[dict[str, Any]] = []
    siblings: dict[tuple[str, ...], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    for raw in paths:
        if not isinstance(raw, str) or not raw.strip():
            issues.append({"path": raw, "severity": "error", "code": "empty_path", "detail": "Path is empty or non-string."})
            continue

        norm_for_split = raw.replace("\\", "/")
        win_match = _WIN_DRIVE_RE.match(raw)
        if win_match:
            check_segments = _clean_segments(win_match.group(2) or "")
            parent_prefix = (f"drive:{win_match.group(1).lower()}",)
        else:
            unc_match = _UNC_WSL_RE.match(raw)
            if unc_match:
                check_segments = _clean_segments(unc_match.group(3) or "")
                parent_prefix = (f"unc:{unc_match.group(2).lower()}",)
            else:
                check_segments = _clean_segments(norm_for_split)
                parent_prefix = ("abs",) if norm_for_split.startswith("/") else ("rel",)

        if len(raw) > max_length:
            issues.append({
                "path": raw,
                "severity": "warning",
                "code": "path_too_long",
                "detail": f"Path length {len(raw)} exceeds limit {max_length}.",
            })

        cursor = parent_prefix
        for seg in check_segments:
            siblings[cursor][seg.lower()].add(seg)
            cursor = cursor + (seg.lower(),)

            if _WINDOWS_INVALID_CHARS_RE.search(seg):
                issues.append({
                    "path": raw,
                    "severity": "error",
                    "code": "invalid_windows_char",
                    "detail": f"Segment {seg!r} contains characters forbidden on Windows.",
                })
            if seg.endswith((" ", ".")):
                issues.append({
                    "path": raw,
                    "severity": "error",
                    "code": "trailing_space_or_dot",
                    "detail": f"Segment {seg!r} ends with a space or dot.",
                })
            stem = seg.split(".", 1)[0].upper()
            if stem in _WINDOWS_RESERVED_NAMES:
                issues.append({
                    "path": raw,
                    "severity": "error",
                    "code": "reserved_windows_name",
                    "detail": f"Segment {seg!r} uses reserved Windows device name {stem}.",
                })

    case_collisions: list[dict[str, Any]] = []
    for parent, lowered_map in siblings.items():
        for lowered, variants in lowered_map.items():
            if len(variants) > 1:
                case_collisions.append({
                    "parent": "/".join(parent),
                    "key": lowered,
                    "variants": sorted(variants),
                })
                issues.append({
                    "path": "/".join(parent) + "/" + lowered,
                    "severity": "error",
                    "code": "case_collision",
                    "detail": f"Case-insensitive collision between {sorted(variants)}.",
                })

    error_count = sum(1 for item in issues if item["severity"] == "error")
    warning_count = sum(1 for item in issues if item["severity"] == "warning")
    return {
        "checked": len(paths),
        "ok": error_count == 0,
        "error_count": error_count,
        "warning_count": warning_count,
        "case_collisions": case_collisions,
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "convert_path":
            result = convert_single_path(
                raw_path=args["path"],
                target=args["target"],
                distro=args.get("distro", "Ubuntu"),
                mount_root=args.get("mount_root", "/mnt"),
                windows_style=args.get("windows_style", "backslash"),
                shell_escape=args.get("shell_escape", "none"),
            )
            return {"ok": True, "result": result}

        if tool_name == "batch_convert_paths":
            paths = args["paths"]
            if not isinstance(paths, list):
                return {"ok": False, "error": "paths must be a list"}
            on_error = args.get("on_error", "collect")
            if on_error not in ("collect", "strict"):
                return {"ok": False, "error": f"Invalid on_error mode: {on_error!r}"}

            items: list[dict[str, Any]] = []
            ok_count = 0
            err_count = 0
            for item in paths:
                try:
                    conv = convert_single_path(
                        raw_path=item,
                        target=args["target"],
                        distro=args.get("distro", "Ubuntu"),
                        mount_root=args.get("mount_root", "/mnt"),
                        windows_style=args.get("windows_style", "backslash"),
                        shell_escape=args.get("shell_escape", "none"),
                    )
                    items.append({"ok": True, **conv})
                    ok_count += 1
                except ValueError as exc:
                    if on_error == "strict":
                        return {"ok": False, "error": str(exc)}
                    items.append({"ok": False, "input": item, "error": str(exc)})
                    err_count += 1
            return {
                "ok": True,
                "result": {
                    "total": len(paths),
                    "converted_count": ok_count,
                    "failed_count": err_count,
                    "items": items,
                },
            }

        if tool_name == "lint_paths":
            result = lint_interop_paths(
                paths=args["paths"],
                max_length=int(args.get("max_length", 260)),
            )
            return {"ok": True, "result": result}

        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Win-WSL Path Bridge CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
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
