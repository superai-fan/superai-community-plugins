#!/usr/bin/env python3
"""Line Ending Doctor: encoding & CRLF/LF auditor, config generator, and planner."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
from pathlib import PurePosixPath
import sys
from typing import Any

PLUGIN_ID = "superai-line-ending-doctor"

_UTF8_BOM = b"\xef\xbb\xbf"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"

_DEFAULT_EXT_POLICY = {
    ".sh": "lf",
    ".py": "lf",
    ".js": "lf",
    ".ts": "lf",
    ".json": "lf",
    ".yml": "lf",
    ".yaml": "lf",
    ".md": "lf",
    ".bat": "crlf",
    ".cmd": "crlf",
    ".ps1": "crlf",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_files",
        "description": "Audit file payloads for encoding, UTF-8/UTF-16 BOM, line-ending style, binary flags, and trailing newlines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                            "content_base64": {"type": "string"},
                        },
                        "required": ["path"],
                    },
                },
            },
            "required": ["files"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_config",
        "description": "Generate .editorconfig and/or .gitattributes for Windows + WSL interoperability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "enum": ["editorconfig", "gitattributes", "both"], "default": "both"},
                "default_eol": {"type": "string", "enum": ["lf", "crlf"], "default": "lf"},
                "script_win_eol": {"type": "string", "enum": ["crlf", "lf"], "default": "crlf"},
                "indent_size": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "charset": {"type": "string", "default": "utf-8"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "plan_normalization",
        "description": "Create a safe dry-run plan to normalize line endings, BOM, and final newlines for audited files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "default_eol": {"type": "string", "enum": ["lf", "crlf"], "default": "lf"},
                "use_extension_rules": {"type": "boolean", "default": True},
                "strip_bom": {"type": "boolean", "default": True},
                "ensure_final_newline": {"type": "boolean", "default": True},
                "include_normalized": {"type": "boolean", "default": False},
            },
            "required": ["files"],
            "additionalProperties": False,
        },
    },
]


def _decode_file_bytes(entry: dict[str, Any]) -> tuple[bytes, str]:
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"].strip():
        raise ValueError("Each file entry must include a non-empty string 'path'")
    path = entry["path"].strip()
    if "content_base64" in entry and entry["content_base64"] is not None:
        try:
            raw = base64.b64decode(str(entry["content_base64"]).encode("ascii"), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError(f"Invalid content_base64 for {path!r}: {exc}") from exc
        return raw, path
    if "content" in entry and entry["content"] is not None:
        if not isinstance(entry["content"], str):
            raise ValueError(f"content must be a string for {path!r}")
        return entry["content"].encode("utf-8"), path
    raise ValueError(f"File entry {path!r} must include 'content' or 'content_base64'")


def _detect_encoding(raw: bytes) -> tuple[str, bool, bool]:
    """Return (encoding_name, has_bom, is_binary)."""
    if raw.startswith(_UTF8_BOM):
        return "utf-8-bom", True, False
    if raw.startswith(_UTF16_LE_BOM):
        return "utf-16-le", True, False
    if raw.startswith(_UTF16_BE_BOM):
        return "utf-16-be", True, False
    if b"\x00" in raw:
        return "binary", False, True
    try:
        decoded = raw.decode("utf-8")
        if all(ord(ch) < 128 for ch in decoded):
            return "ascii", False, False
        return "utf-8", False, False
    except UnicodeDecodeError:
        return "non-utf8", False, False


def _analyze_eols_text(text: str) -> dict[str, Any]:
    crlf = text.count("\r\n")
    without_crlf = text.replace("\r\n", "")
    lf = without_crlf.count("\n")
    cr = without_crlf.count("\r")
    styles = [name for name, count in (("crlf", crlf), ("lf", lf), ("cr", cr)) if count > 0]
    if not styles:
        style = "none"
    elif len(styles) > 1:
        style = "mixed"
    else:
        style = styles[0]
    ends_with_nl = bool(text) and text.endswith(("\n", "\r"))
    return {
        "eol_style": style,
        "eol_counts": {"crlf": crlf, "lf": lf, "cr": cr},
        "ends_with_newline": ends_with_nl,
    }


def _audit_single(entry: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    raw, path = _decode_file_bytes(entry)
    encoding, has_bom, is_binary = _detect_encoding(raw)
    info: dict[str, Any] = {
        "path": path,
        "bytes": len(raw),
        "encoding": encoding,
        "has_bom": has_bom,
        "is_binary": is_binary,
    }
    if is_binary:
        info.update({
            "eol_style": "binary",
            "eol_counts": {"crlf": 0, "lf": 0, "cr": 0},
            "ends_with_newline": False,
        })
        return info, raw

    if encoding == "utf-16-le":
        text = raw.decode("utf-16-le", errors="replace").lstrip("\ufeff")
    elif encoding == "utf-16-be":
        text = raw.decode("utf-16-be", errors="replace").lstrip("\ufeff")
    elif encoding == "utf-8-bom":
        text = raw[3:].decode("utf-8", errors="replace")
    else:
        text = raw.decode("utf-8" if encoding in ("ascii", "utf-8") else "latin-1")

    info.update(_analyze_eols_text(text))
    return info, raw


def audit_files(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit multiple files and summarize line-ending/encoding issues."""
    if not isinstance(files, list):
        raise ValueError("files must be a list")
    reports: list[dict[str, Any]] = []
    style_counts: dict[str, int] = {}
    bom_files: list[str] = []
    mixed_files: list[str] = []

    for entry in files:
        info, _ = _audit_single(entry)
        reports.append(info)
        st = info["eol_style"]
        style_counts[st] = style_counts.get(st, 0) + 1
        if info["has_bom"]:
            bom_files.append(info["path"])
        if st == "mixed":
            mixed_files.append(info["path"])

    return {
        "file_count": len(reports),
        "style_counts": style_counts,
        "bom_files": bom_files,
        "mixed_eol_files": mixed_files,
        "files": reports,
    }


def generate_config(
    target: str = "both",
    default_eol: str = "lf",
    script_win_eol: str = "crlf",
    indent_size: int = 4,
    charset: str = "utf-8",
) -> dict[str, Any]:
    """Generate .editorconfig and/or .gitattributes content."""
    if target not in ("editorconfig", "gitattributes", "both"):
        raise ValueError(f"Unsupported target: {target!r}")
    if default_eol not in ("lf", "crlf") or script_win_eol not in ("lf", "crlf"):
        raise ValueError("EOL settings must be 'lf' or 'crlf'")
    if not (1 <= indent_size <= 8):
        raise ValueError("indent_size must be between 1 and 8")

    out: dict[str, str] = {}
    if target in ("editorconfig", "both"):
        out["editorconfig"] = "\n".join([
            "root = true",
            "",
            "[*]",
            f"charset = {charset}",
            f"end_of_line = {default_eol}",
            "insert_final_newline = true",
            "trim_trailing_whitespace = true",
            "indent_style = space",
            f"indent_size = {indent_size}",
            "",
            "[*.sh]",
            "end_of_line = lf",
            "",
            "[*.{bat,cmd,ps1}]",
            f"end_of_line = {script_win_eol}",
            "",
            "[Makefile]",
            "indent_style = tab",
            "",
        ])
    if target in ("gitattributes", "both"):
        out["gitattributes"] = "\n".join([
            f"* text=auto eol={default_eol}",
            "*.sh text eol=lf",
            "*.py text eol=lf",
            "*.md text eol=lf",
            "*.json text eol=lf",
            f"*.bat text eol={script_win_eol}",
            f"*.cmd text eol={script_win_eol}",
            f"*.ps1 text eol={script_win_eol}",
            "*.png binary",
            "*.jpg binary",
            "*.zip binary",
            "*.wasm binary",
            "",
        ])
    return {"target": target, "configs": out}


def plan_normalization(
    files: list[dict[str, Any]],
    default_eol: str = "lf",
    use_extension_rules: bool = True,
    strip_bom: bool = True,
    ensure_final_newline: bool = True,
    include_normalized: bool = False,
) -> dict[str, Any]:
    """Generate a dry-run normalization plan for cross-OS text files."""
    if not isinstance(files, list):
        raise ValueError("files must be a list")
    if default_eol not in ("lf", "crlf"):
        raise ValueError("default_eol must be 'lf' or 'crlf'")

    actions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    unchanged = 0

    for entry in files:
        info, raw = _audit_single(entry)
        path = info["path"]
        if info["is_binary"] or info["encoding"] in ("non-utf8", "utf-16-le", "utf-16-be"):
            skipped.append({"path": path, "reason": f"Skipped encoding={info['encoding']}"})
            continue

        ext = PurePosixPath(path.replace("\\", "/")).suffix.lower()
        target_eol = _DEFAULT_EXT_POLICY.get(ext, default_eol) if use_extension_rules else default_eol
        text = raw[3:].decode("utf-8") if info["encoding"] == "utf-8-bom" else raw.decode("utf-8")

        operations: list[str] = []
        if info["has_bom"] and strip_bom:
            operations.append("strip_utf8_bom")

        unified = text.replace("\r\n", "\n").replace("\r", "\n")
        if ensure_final_newline and unified and not unified.endswith("\n"):
            unified += "\n"
            operations.append("add_final_newline")

        target_sep = "\r\n" if target_eol == "crlf" else "\n"
        normalized = unified.replace("\n", target_sep)
        if info["eol_style"] not in ("none", target_eol):
            operations.append(f"convert_eol_{info['eol_style']}_to_{target_eol}")

        new_bytes = normalized.encode("utf-8") if strip_bom or not info["has_bom"] else _UTF8_BOM + normalized.encode("utf-8")
        if new_bytes == raw:
            unchanged += 1
            continue

        action: dict[str, Any] = {
            "path": path,
            "target_eol": target_eol,
            "operations": operations,
            "original_bytes": len(raw),
            "normalized_bytes": len(new_bytes),
            "byte_delta": len(new_bytes) - len(raw),
        }
        if include_normalized:
            action["normalized_content"] = normalized
        actions.append(action)

    return {
        "total_files": len(files),
        "change_count": len(actions),
        "unchanged_count": unchanged,
        "skipped_count": len(skipped),
        "actions": actions,
        "skipped": skipped,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "audit_files":
            return {"ok": True, "result": audit_files(args["files"])}
        if tool_name == "generate_config":
            return {
                "ok": True,
                "result": generate_config(
                    target=args.get("target", "both"),
                    default_eol=args.get("default_eol", "lf"),
                    script_win_eol=args.get("script_win_eol", "crlf"),
                    indent_size=int(args.get("indent_size", 4)),
                    charset=str(args.get("charset", "utf-8")),
                ),
            }
        if tool_name == "plan_normalization":
            return {
                "ok": True,
                "result": plan_normalization(
                    files=args["files"],
                    default_eol=args.get("default_eol", "lf"),
                    use_extension_rules=bool(args.get("use_extension_rules", True)),
                    strip_bom=bool(args.get("strip_bom", True)),
                    ensure_final_newline=bool(args.get("ensure_final_newline", True)),
                    include_normalized=bool(args.get("include_normalized", False)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Line Ending Doctor CLI")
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
