"""Cross-Shell Path Quoting & Argv Escaper plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-wsl-path-escape"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):/(.*)$")
WSL_MNT_RE = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")
GLOB_CHARS = set("*?[]")
SHELL_META_CHARS = set(";|&$><`()!{}~")
QUOTE_CHARS = set("'\"")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
PROGRAM_NAME_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
TARGET_OS_MODES = ("posix", "wsl_mnt", "win_slash")


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "escape_path_posix",
        "description": "Safely quote paths using POSIX shlex.quote, prefixing optional './' for leading-dash filenames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of paths or filenames to quote safely.",
                },
                "guard_leading_dash": {
                    "type": "boolean",
                    "description": "Prefix filenames starting with '-' with './' (default true).",
                },
                "normalize_slashes": {
                    "type": "boolean",
                    "description": "Convert backslashes to forward slashes before quoting (default true).",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "build_safe_argv",
        "description": "Build a validated cross-OS JSON argv array and POSIX-quoted preview without shell interpolation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "program": {
                    "type": "string",
                    "description": "Executable name or normalized path.",
                },
                "args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered argument strings.",
                },
                "insert_double_dash": {
                    "type": "boolean",
                    "description": "Insert '--' before trailing positional args if any start with '-' (default false).",
                },
                "allow_control_chars": {
                    "type": "boolean",
                    "description": "Allow newlines or control characters instead of raising error (default false).",
                },
            },
            "required": ["program"],
        },
    },
    {
        "name": "audit_path_metachars",
        "description": "Audit path strings for spaces, shell metacharacters, quotes, globs, leading hyphens, unicode, and control chars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of path strings to scan.",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "normalize_argv_paths",
        "description": "Convert path arguments in an argv list between WSL /mnt/<drive>/... and forward-slash drive paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "argv": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "JSON argv list.",
                },
                "target_os": {
                    "type": "string",
                    "enum": ["posix", "wsl_mnt", "win_slash"],
                    "description": "Target path style (default wsl_mnt).",
                },
            },
            "required": ["argv"],
        },
    },
]


def _classify_hazards(path: str) -> list[dict[str, str]]:
    hazards: list[dict[str, str]] = []
    if "\x00" in path:
        hazards.append({"code": "NUL_BYTE", "severity": "error", "message": "Contains NUL byte."})
    if CONTROL_RE.search(path.replace("\x00", "")):
        hazards.append(
            {"code": "CONTROL_CHAR", "severity": "error", "message": "Contains newline or control character."}
        )
    if path.startswith("-"):
        hazards.append(
            {
                "code": "LEADING_DASH",
                "severity": "warning",
                "message": "Leading '-' may be parsed as a CLI option unless guarded by '--' or './'.",
            }
        )
    if " " in path or "\t" in path:
        hazards.append({"code": "WHITESPACE", "severity": "info", "message": "Contains whitespace."})
    if any(ch in SHELL_META_CHARS for ch in path):
        hazards.append(
            {
                "code": "SHELL_METACHAR",
                "severity": "warning",
                "message": "Contains shell metacharacters requiring strict quoting or argv array.",
            }
        )
    if any(ch in QUOTE_CHARS for ch in path):
        hazards.append(
            {"code": "EMBEDDED_QUOTE", "severity": "warning", "message": "Contains single or double quote."}
        )
    if any(ch in GLOB_CHARS for ch in path):
        hazards.append(
            {"code": "GLOB_CHARACTER", "severity": "info", "message": "Contains wildcard glob character."}
        )
    if BS in path:
        hazards.append(
            {
                "code": "BACKSLASH_CHAR",
                "severity": "warning",
                "message": "Contains backslash which changes semantics across POSIX and Windows.",
            }
        )
    if any(ord(ch) > 127 for ch in path):
        hazards.append(
            {"code": "NON_ASCII_UNICODE", "severity": "info", "message": "Contains non-ASCII unicode characters."}
        )
        if unicodedata.normalize("NFC", path) != path:
            hazards.append(
                {
                    "code": "UNICODE_NON_NFC",
                    "severity": "warning",
                    "message": "Unicode string is not NFC-normalized (macOS/Linux mismatch risk).",
                }
            )
    return hazards


def _convert_single_path(arg: str, target_os: str) -> tuple[str, bool]:
    norm = arg.replace(BS, "/")
    if target_os == "wsl_mnt":
        m = WIN_DRIVE_RE.match(norm)
        if m:
            drive = m.group(1).lower()
            rest = m.group(2)
            return (f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"), True
        return norm, norm != arg
    if target_os == "win_slash":
        m = WSL_MNT_RE.match(norm)
        if m:
            drive = m.group(1).lower()
            rest = m.group(2) or ""
            return (f"{drive}:/{rest}" if rest else f"{drive}:/"), True
        return norm, norm != arg
    return norm, norm != arg


def escape_path_posix(
    paths: list[str],
    guard_leading_dash: bool = True,
    normalize_slashes: bool = True,
) -> dict[str, Any]:
    """Safely quote path strings for POSIX shells using shlex.quote."""
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError("paths must be a list of strings")

    items: list[dict[str, Any]] = []
    for raw in paths:
        if "\x00" in raw:
            raise ValueError("path contains disallowed NUL byte")
        working = raw.replace(BS, "/") if normalize_slashes else raw
        dash_guarded = False
        if guard_leading_dash and working.startswith("-"):
            working = f"./{working}"
            dash_guarded = True
        quoted = shlex.quote(working)
        hazards = _classify_hazards(raw)
        items.append(
            {
                "original": raw,
                "normalized": working,
                "quoted": quoted,
                "dash_guarded": dash_guarded,
                "needs_quoting": quoted != working,
                "hazard_codes": [h["code"] for h in hazards],
            }
        )

    return {
        "count": len(items),
        "items": items,
        "joined": " ".join(item["quoted"] for item in items),
    }


def build_safe_argv(
    program: str,
    args: list[str] | None = None,
    insert_double_dash: bool = False,
    allow_control_chars: bool = False,
) -> dict[str, Any]:
    """Construct a safe cross-OS JSON argv array and POSIX-quoted preview."""
    if not isinstance(program, str) or not program.strip():
        raise ValueError("program must be a non-empty string")
    prog = program.strip().replace(BS, "/")
    if CONTROL_RE.search(prog):
        raise ValueError("program contains disallowed control characters")
    if not PROGRAM_NAME_RE.match(prog) and not WIN_DRIVE_RE.match(prog):
        raise ValueError(f"program '{prog}' contains unexpected characters")

    raw_args = args or []
    if not isinstance(raw_args, list) or not all(isinstance(a, str) for a in raw_args):
        raise ValueError("args must be a list of strings")

    clean_args: list[str] = []
    warnings: list[dict[str, str]] = []
    for idx, arg in enumerate(raw_args):
        if "\x00" in arg:
            raise ValueError(f"arg[{idx}] contains disallowed NUL byte")
        if not allow_control_chars and CONTROL_RE.search(arg):
            raise ValueError(f"arg[{idx}] contains disallowed control character")
        for hz in _classify_hazards(arg):
            if hz["severity"] in {"warning", "error"}:
                warnings.append({"arg_index": str(idx), "code": hz["code"], "message": hz["message"]})
        clean_args.append(arg)

    if insert_double_dash and clean_args and any(a.startswith("-") for a in clean_args) and "--" not in clean_args:
        final_args = ["--"] + clean_args
    else:
        final_args = clean_args

    argv = [prog] + final_args
    return {
        "argv": argv,
        "arg_count": len(final_args),
        "posix_preview": " ".join(shlex.quote(tok) for tok in argv),
        "json_argv": json.dumps(argv, ensure_ascii=False),
        "warnings": warnings,
    }


def audit_path_metachars(paths: list[str]) -> dict[str, Any]:
    """Audit path list for shell metacharacters, quoting hazards, and unicode issues."""
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError("paths must be a list of strings")

    results: list[dict[str, Any]] = []
    error_count = 0
    warning_count = 0
    for path in paths:
        hazards = _classify_hazards(path)
        errs = sum(1 for h in hazards if h["severity"] == "error")
        warns = sum(1 for h in hazards if h["severity"] == "warning")
        error_count += errs
        warning_count += warns
        results.append(
            {
                "path": path,
                "safe_for_unquoted": not hazards,
                "error_count": errs,
                "warning_count": warns,
                "hazards": hazards,
            }
        )

    return {
        "path_count": len(paths),
        "error_count": error_count,
        "warning_count": warning_count,
        "status": "pass" if error_count == 0 else "fail",
        "results": results,
    }


def normalize_argv_paths(argv: list[str], target_os: str = "wsl_mnt") -> dict[str, Any]:
    """Convert drive-prefixed path tokens inside argv to target_os style."""
    if not isinstance(argv, list) or not argv or not all(isinstance(t, str) for t in argv):
        raise ValueError("argv must be a non-empty list of strings")
    mode = target_os.strip().lower() if isinstance(target_os, str) else ""
    if mode not in TARGET_OS_MODES:
        raise ValueError(f"target_os must be one of {TARGET_OS_MODES}")

    converted: list[str] = []
    changed_indices: list[int] = []
    for idx, tok in enumerate(argv):
        new_tok, changed = _convert_single_path(tok, mode)
        converted.append(new_tok)
        if changed:
            changed_indices.append(idx)

    return {
        "target_os": mode,
        "original_argv": argv,
        "argv": converted,
        "changed_count": len(changed_indices),
        "changed_indices": changed_indices,
        "posix_preview": " ".join(shlex.quote(tok) for tok in converted),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "escape_path_posix":
        return escape_path_posix(
            paths=args["paths"],
            guard_leading_dash=bool(args.get("guard_leading_dash", True)),
            normalize_slashes=bool(args.get("normalize_slashes", True)),
        )
    if name == "build_safe_argv":
        return build_safe_argv(
            program=args["program"],
            args=args.get("args"),
            insert_double_dash=bool(args.get("insert_double_dash", False)),
            allow_control_chars=bool(args.get("allow_control_chars", False)),
        )
    if name == "audit_path_metachars":
        return audit_path_metachars(paths=args["paths"])
    if name == "normalize_argv_paths":
        return normalize_argv_paths(
            argv=args["argv"],
            target_os=args.get("target_os", "wsl_mnt"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Shell Path Quoting & Argv Escaper CLI")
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
