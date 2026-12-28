#!/usr/bin/env python3
"""Cross-OS Filename & Path Sanitizer Kit (pure Python 3.12 stdlib).

Offline sanitizer for Windows, Linux, and macOS filename and path safety:
illegal chars, reserved device names, NFC normalization, and UTF-8 byte limits.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-win-path-sanitize"

BS = chr(92)
WINDOWS_RESERVED = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
ILLEGAL_CHARS = frozenset('<>:"/\\|?*')
DEFAULT_MAX_BYTES = 255
DEFAULT_MAX_PATH = 260

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sanitize_filename",
        "description": (
            "Sanitize a single filename for Windows, Linux, and macOS safety: "
            "NFC normalization, illegal char replacement, reserved-name guard, "
            "trailing dot/space trimming, and extension-preserving UTF-8 byte limit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "replacement": {"type": "string", "default": "_"},
                "max_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
                "preserve_extension": {"type": "boolean", "default": True},
                "slugify_spaces": {"type": "boolean", "default": False},
            },
            "required": ["filename"],
        },
    },
    {
        "name": "sanitize_path",
        "description": (
            "Normalize separators to forward slashes and sanitize each segment "
            "of a relative path, flagging traversal segments and MAX_PATH limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "replacement": {"type": "string", "default": "_"},
                "max_component_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
                "max_path_chars": {"type": "integer", "default": DEFAULT_MAX_PATH},
            },
            "required": ["path"],
        },
    },
    {
        "name": "batch_sanitize_manifest",
        "description": (
            "Sanitize a batch of filenames or paths while resolving case-insensitive "
            "collisions with deterministic numeric suffixes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "mode": {
                    "type": "string",
                    "enum": ["filename", "path"],
                    "default": "filename",
                },
                "replacement": {"type": "string", "default": "_"},
                "max_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
            },
            "required": ["names"],
        },
    },
    {
        "name": "validate_portability",
        "description": (
            "Validate whether a filename or path satisfies Windows, Linux, and "
            "macOS storage rules without modifying it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "max_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
            },
            "required": ["name"],
        },
    },
]


def _is_reserved_base(name: str) -> bool:
    stripped = name.rstrip(" .")
    if not stripped:
        return False
    return stripped.split(".", 1)[0].upper() in WINDOWS_RESERVED


def _truncate_utf8(text: str, limit: int) -> str:
    if len(text.encode("utf-8")) <= limit:
        return text
    out: list[str] = []
    used = 0
    for ch in text:
        size = len(ch.encode("utf-8"))
        if used + size > limit:
            break
        out.append(ch)
        used += size
    return "".join(out)


def _split_ext(name: str) -> tuple[str, str]:
    if name.startswith(".") and name.count(".") == 1:
        return name, ""
    idx = name.rfind(".")
    if idx <= 0:
        return name, ""
    return name[:idx], name[idx:]


def sanitize_filename(
    filename: str,
    replacement: str = "_",
    max_bytes: int = DEFAULT_MAX_BYTES,
    preserve_extension: bool = True,
    slugify_spaces: bool = False,
) -> dict[str, Any]:
    """Sanitize a single filename for cross-OS storage compatibility."""
    if not isinstance(filename, str):
        raise ValueError("filename must be a string")
    if max_bytes < 8:
        raise ValueError("max_bytes must be >= 8")
    rep = replacement if replacement and replacement not in ILLEGAL_CHARS else "_"

    actions: list[str] = []
    nfc = unicodedata.normalize("NFC", filename)
    if nfc != filename:
        actions.append("nfc_normalized")

    chars: list[str] = []
    replaced_illegal = False
    for ch in nfc:
        if ch in ILLEGAL_CHARS or ord(ch) < 32 or ord(ch) == 127:
            chars.append(rep)
            replaced_illegal = True
        elif slugify_spaces and ch.isspace():
            chars.append("-")
            actions.append("spaces_slugified")
        else:
            chars.append(ch)
    if replaced_illegal:
        actions.append("illegal_chars_replaced")

    cleaned = "".join(chars)
    trimmed = cleaned.rstrip(" .").lstrip(" ")
    if trimmed != cleaned:
        actions.append("trimmed_edge_dots_or_spaces")
    cleaned = trimmed

    if not cleaned:
        cleaned = "untitled"
        actions.append("fallback_name_used")

    if _is_reserved_base(cleaned):
        cleaned = f"_{cleaned}"
        actions.append("reserved_name_prefixed")

    if len(cleaned.encode("utf-8")) > max_bytes:
        if preserve_extension:
            stem, ext = _split_ext(cleaned)
            ext_bytes = len(ext.encode("utf-8"))
            if ext and ext_bytes < max_bytes - 1:
                stem = _truncate_utf8(stem, max_bytes - ext_bytes).rstrip(" .") or "file"
                cleaned = stem + ext
            else:
                cleaned = _truncate_utf8(cleaned, max_bytes).rstrip(" .") or "file"
        else:
            cleaned = _truncate_utf8(cleaned, max_bytes).rstrip(" .") or "file"
        actions.append("truncated_utf8_bytes")

    if _is_reserved_base(cleaned):
        cleaned = "_" + _truncate_utf8(cleaned, max_bytes - 1)
        actions.append("post_truncation_reserved_guard")

    return {
        "original": filename,
        "sanitized": cleaned,
        "changed": cleaned != filename,
        "utf8_bytes": len(cleaned.encode("utf-8")),
        "actions": list(dict.fromkeys(actions)),
    }


def sanitize_path(
    path: str,
    replacement: str = "_",
    max_component_bytes: int = DEFAULT_MAX_BYTES,
    max_path_chars: int = DEFAULT_MAX_PATH,
) -> dict[str, Any]:
    """Sanitize every segment of a relative path into forward-slash form."""
    if not isinstance(path, str):
        raise ValueError("path must be a string")

    slash = path.replace(BS, "/").strip()
    actions: list[str] = []
    if BS in path:
        actions.append("backslashes_to_forward_slashes")

    if len(slash) >= 2 and slash[0].isalpha() and slash[1] == ":":
        slash = slash[2:]
        actions.append("drive_prefix_stripped")
    if slash.startswith("/"):
        slash = slash.lstrip("/")
        actions.append("leading_slash_stripped")

    parts: list[str] = []
    for seg in slash.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            actions.append("traversal_segment_removed")
            continue
        res = sanitize_filename(seg, replacement=replacement, max_bytes=max_component_bytes)
        parts.append(res["sanitized"])
        actions.extend(res["actions"])

    sanitized = posixpath.join(*parts) if parts else "untitled"
    exceeds_max_path = len(sanitized) > max_path_chars
    if exceeds_max_path:
        actions.append("exceeds_max_path_warning")

    return {
        "original": path,
        "sanitized": sanitized,
        "changed": sanitized != path,
        "length_chars": len(sanitized),
        "exceeds_max_path": exceeds_max_path,
        "actions": list(dict.fromkeys(actions)),
    }


def batch_sanitize_manifest(
    names: list[str],
    mode: str = "filename",
    replacement: str = "_",
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    """Sanitize multiple filenames/paths and resolve case-insensitive collisions."""
    if not isinstance(names, list):
        raise ValueError("names must be a list of strings")
    if mode not in ("filename", "path"):
        raise ValueError(f"Unsupported mode: {mode}")

    used: set[str] = set()
    mappings: list[dict[str, Any]] = []
    collision_resolutions = 0

    for raw in names:
        if mode == "filename":
            base = sanitize_filename(str(raw), replacement=replacement, max_bytes=max_bytes)["sanitized"]
        else:
            base = sanitize_path(str(raw), replacement=replacement, max_component_bytes=max_bytes)["sanitized"]

        candidate = base
        folded = candidate.lower()
        collided = False
        if folded in used:
            collided = True
            collision_resolutions += 1
            parent = posixpath.dirname(base) if mode == "path" else ""
            leaf = posixpath.basename(base) if mode == "path" else base
            stem, ext = _split_ext(leaf)
            counter = 1
            while True:
                suffix = f"_{counter}"
                room = max_bytes - len(ext.encode("utf-8")) - len(suffix.encode("utf-8"))
                trimmed_stem = _truncate_utf8(stem, max(1, room)).rstrip(" .") or "file"
                trial_leaf = f"{trimmed_stem}{suffix}{ext}"
                trial = posixpath.join(parent, trial_leaf) if parent else trial_leaf
                if trial.lower() not in used:
                    candidate = trial
                    folded = candidate.lower()
                    break
                counter += 1

        used.add(folded)
        mappings.append({
            "original": raw,
            "sanitized": candidate,
            "collision_resolved": collided,
        })

    return {
        "mode": mode,
        "count": len(mappings),
        "collision_resolutions": collision_resolutions,
        "mappings": mappings,
    }


def validate_portability(
    name: str,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    """Validate whether a filename or path satisfies cross-OS rules."""
    if not isinstance(name, str):
        raise ValueError("name must be a string")

    issues: list[dict[str, str]] = []
    if not name.strip():
        issues.append({"code": "EMPTY_NAME", "message": "Name is empty."})
    if unicodedata.normalize("NFC", name) != name:
        issues.append({"code": "NON_NFC_UNICODE", "message": "Name is not NFC-normalized."})
    if any((ch in ILLEGAL_CHARS or ord(ch) < 32 or ord(ch) == 127) for ch in name):
        issues.append({"code": "ILLEGAL_CHAR", "message": "Contains characters disallowed on Windows/POSIX."})
    if name.endswith(" ") or name.endswith("."):
        issues.append({"code": "TRAILING_DOT_OR_SPACE", "message": "Trailing dot or space is stripped by Windows."})
    if _is_reserved_base(name):
        issues.append({"code": "WINDOWS_RESERVED_NAME", "message": "Matches a Windows reserved device name."})
    if len(name.encode("utf-8")) > max_bytes:
        issues.append({"code": "EXCEEDS_MAX_BYTES", "message": f"Exceeds {max_bytes} UTF-8 bytes."})

    return {
        "name": name,
        "portable": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the filename sanitizer."""
    args = arguments or {}
    if name == "sanitize_filename":
        return sanitize_filename(
            filename=args["filename"],
            replacement=args.get("replacement", "_"),
            max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
            preserve_extension=bool(args.get("preserve_extension", True)),
            slugify_spaces=bool(args.get("slugify_spaces", False)),
        )
    if name == "sanitize_path":
        return sanitize_path(
            path=args["path"],
            replacement=args.get("replacement", "_"),
            max_component_bytes=int(args.get("max_component_bytes", DEFAULT_MAX_BYTES)),
            max_path_chars=int(args.get("max_path_chars", DEFAULT_MAX_PATH)),
        )
    if name == "batch_sanitize_manifest":
        return batch_sanitize_manifest(
            names=args["names"],
            mode=args.get("mode", "filename"),
            replacement=args.get("replacement", "_"),
            max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
        )
    if name == "validate_portability":
        return validate_portability(
            name=args["name"],
            max_bytes=int(args.get("max_bytes", DEFAULT_MAX_BYTES)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Filename & Path Sanitizer Kit")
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
