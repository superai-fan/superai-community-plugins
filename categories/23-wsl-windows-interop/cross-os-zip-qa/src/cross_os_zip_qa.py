"""Release Archive Layout & Permission Audit plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-zip-qa"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
OCTAL_MODE_RE = re.compile(r"^0?[0-7]{3,4}$")
WIN_RESERVED_STEMS = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)
WIN_BAD_CHARS = set('<>"|?*')
JUNK_FILENAMES = frozenset(
    {".ds_store", "thumbs.db", "desktop.ini", "icon\r", ".spotlight-v100", ".trashes"}
)
JUNK_DIR_SEGMENTS = frozenset({"__macosx", "__pycache__", ".pytest_cache", ".git", ".svn"})
SCRIPT_EXTS = (".sh", ".bash", ".zsh", ".py")
DOC_EXTS = (".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv", ".svg", ".png")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_release_archive",
        "description": "Audit zip/tar release entry manifests for layout wrapping, traversal, Windows compatibility, junk files, and mode bits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of entry objects with path, optional mode (octal string or int), and optional type ('file'/'dir'/'symlink').",
                },
                "expected_root": {
                    "type": "string",
                    "description": "Optional expected single top-level directory name.",
                },
                "allow_symlinks": {
                    "type": "boolean",
                    "description": "Allow symlink entries without warning (default false).",
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_root_wrapping",
        "description": "Verify that all archive paths live under a single top-level folder (preventing tar bombs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of archive member paths.",
                },
                "expected_root": {
                    "type": "string",
                    "description": "Optional expected top-level directory name.",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "audit_archive_permissions",
        "description": "Check octal permission modes for missing executable bits, world-writable 0777 modes, and unreadable files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of entry objects with path, mode, and optional type.",
                },
                "exec_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional exact paths or prefixes required to have executable bits.",
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "suggest_archive_cleanup",
        "description": "Build a clean archive manifest excluding OS junk/unsafe paths and recommending normalized octal modes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of archive entry objects.",
                },
                "root_name": {
                    "type": "string",
                    "description": "Optional top-level folder name to wrap flat archives.",
                },
            },
            "required": ["entries"],
        },
    },
]


def _parse_mode(raw: Any) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError("mode must be an octal string or integer")
    if isinstance(raw, int):
        if raw < 0 or raw > 0o7777:
            raise ValueError(f"mode integer out of range: {raw}")
        return raw & 0o777
    if isinstance(raw, str):
        text = raw.strip().lower()
        if not text:
            return None
        if text.startswith("0o"):
            text = text[2:]
        if not OCTAL_MODE_RE.match(text):
            raise ValueError(f"invalid octal mode string: {raw}")
        return int(text, 8) & 0o777
    raise ValueError("mode must be an octal string or integer")


def _normalize_entries(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(entries):
        if isinstance(item, str):
            raw_path, mode_raw, kind = item, None, "dir" if item.endswith("/") else "file"
        elif isinstance(item, dict):
            raw_path = item.get("path", "")
            mode_raw = item.get("mode")
            kind = str(item.get("type", "dir" if str(raw_path).endswith("/") else "file")).lower()
        else:
            raise ValueError(f"entry at index {idx} must be an object or path string")
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError(f"entry at index {idx} must include non-empty path")
        normalized.append(
            {
                "raw_path": raw_path,
                "posix_path": raw_path.replace(BS, "/"),
                "has_backslash": BS in raw_path,
                "mode": _parse_mode(mode_raw),
                "type": kind,
            }
        )
    return normalized


def _is_junk_entry(posix_path: str) -> str | None:
    parts = [p for p in posix_path.strip("/").split("/") if p]
    for seg in parts[:-1]:
        if seg.lower() in JUNK_DIR_SEGMENTS:
            return f"junk_dir:{seg}"
    if parts:
        base = parts[-1].lower()
        if base in JUNK_FILENAMES or base in JUNK_DIR_SEGMENTS:
            return f"junk_file:{parts[-1]}"
        if base.startswith("._"):
            return f"appledouble:{parts[-1]}"
    return None


def _strip_dot_slash(path: str) -> str:
    cleaned = path
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _is_expected_executable(posix_path: str, exec_paths: set[str]) -> bool:
    clean = _strip_dot_slash(posix_path)
    if clean in exec_paths:
        return True
    parts = [p.lower() for p in clean.split("/") if p]
    if "bin" in parts[:-1]:
        return True
    low = clean.lower()
    return any(low.endswith(ext) for ext in SCRIPT_EXTS)


def check_root_wrapping(paths: list[str], expected_root: str | None = None) -> dict[str, Any]:
    """Verify whether all archive paths share a single top-level directory."""
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError("paths must be a list of strings")

    top_dirs: set[str] = set()
    root_files: list[str] = []
    for raw in paths:
        norm = _strip_dot_slash(raw.replace(BS, "/"))
        if not norm:
            continue
        if "/" in norm.rstrip("/"):
            first = norm.split("/", 1)[0]
            top_dirs.add(first)
        elif norm.endswith("/"):
            top_dirs.add(norm.rstrip("/"))
        else:
            root_files.append(norm)

    single_root = len(top_dirs) == 1 and not root_files
    detected_root = next(iter(top_dirs)) if single_root else None
    matches_expected = True if expected_root is None else (detected_root == expected_root)
    return {
        "wrapped": single_root,
        "detected_root": detected_root,
        "top_dirs": sorted(top_dirs),
        "root_files": sorted(root_files),
        "expected_root": expected_root,
        "matches_expected": matches_expected,
    }


def audit_archive_permissions(
    entries: list[dict[str, Any]],
    exec_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Validate octal permission bits across archive entries."""
    norm_entries = _normalize_entries(entries)
    exec_set = {_strip_dot_slash(p.replace(BS, "/")) for p in (exec_paths or []) if isinstance(p, str)}
    findings: list[dict[str, Any]] = []
    checked = 0

    for item in norm_entries:
        mode = item["mode"]
        if mode is None:
            continue
        checked += 1
        path = item["posix_path"]
        kind = item["type"]
        if mode == 0o777 and kind != "symlink":
            findings.append(
                {
                    "code": "WORLD_WRITABLE_0777",
                    "severity": "warning",
                    "target": path,
                    "mode": f"{mode:04o}",
                    "message": "Entry has overly broad 0777 permissions.",
                }
            )
        if not (mode & 0o400):
            findings.append(
                {
                    "code": "OWNER_NOT_READABLE",
                    "severity": "error",
                    "target": path,
                    "mode": f"{mode:04o}",
                    "message": "Owner read bit is missing.",
                }
            )
        if kind == "dir" and not (mode & 0o100):
            findings.append(
                {
                    "code": "DIR_NOT_TRAVERSABLE",
                    "severity": "error",
                    "target": path,
                    "mode": f"{mode:04o}",
                    "message": "Directory is missing owner execute/traverse bit.",
                }
            )
        if kind == "file":
            low = path.lower()
            should_exec = _is_expected_executable(path, exec_set)
            is_exec = bool(mode & 0o111)
            if should_exec and not is_exec:
                findings.append(
                    {
                        "code": "MISSING_EXEC_BIT",
                        "severity": "warning",
                        "target": path,
                        "mode": f"{mode:04o}",
                        "message": "Script or bin/ executable is missing execute bit.",
                    }
                )
            elif any(low.endswith(ext) for ext in DOC_EXTS) and is_exec:
                findings.append(
                    {
                        "code": "UNEXPECTED_EXEC_BIT",
                        "severity": "info",
                        "target": path,
                        "mode": f"{mode:04o}",
                        "message": "Data/doc file carries executable bit.",
                    }
                )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "checked_count": checked,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def audit_release_archive(
    entries: list[dict[str, Any]],
    expected_root: str | None = None,
    allow_symlinks: bool = False,
) -> dict[str, Any]:
    """Run comprehensive layout, cross-OS path, junk, and permission audit."""
    norm_entries = _normalize_entries(entries)
    findings: list[dict[str, Any]] = []
    seen_lower: dict[str, str] = {}

    for item in norm_entries:
        path = item["posix_path"]
        raw = item["raw_path"]
        if item["has_backslash"]:
            findings.append(
                {
                    "code": "BACKSLASH_SEPARATOR",
                    "severity": "error",
                    "target": raw,
                    "message": "Archive member uses backslash separator instead of POSIX '/'.",
                }
            )
        if path.startswith("/") or WIN_DRIVE_RE.match(path):
            findings.append(
                {
                    "code": "ABSOLUTE_ARCHIVE_PATH",
                    "severity": "error",
                    "target": path,
                    "message": "Archive member uses an absolute path.",
                }
            )
        segments = [s for s in path.split("/") if s]
        if any(seg == ".." for seg in segments):
            findings.append(
                {
                    "code": "PATH_TRAVERSAL",
                    "severity": "error",
                    "target": path,
                    "message": "Archive member contains '..' traversal segment.",
                }
            )
        if item["type"] == "symlink" and not allow_symlinks:
            findings.append(
                {
                    "code": "SYMLINK_IN_ARCHIVE",
                    "severity": "warning",
                    "target": path,
                    "message": "Symlinks may break extraction on Windows hosts.",
                }
            )
        junk = _is_junk_entry(path)
        if junk:
            findings.append(
                {
                    "code": "OS_JUNK_ENTRY",
                    "severity": "warning",
                    "target": path,
                    "message": f"Hidden or OS junk entry detected ({junk}).",
                }
            )
        for seg in segments:
            stem = seg.split(".", 1)[0].lower()
            if stem in WIN_RESERVED_STEMS:
                findings.append(
                    {
                        "code": "WIN_RESERVED_NAME",
                        "severity": "error",
                        "target": path,
                        "message": f"Segment '{seg}' is a reserved Windows device name.",
                    }
                )
            if any(ch in WIN_BAD_CHARS for ch in seg) or seg.endswith((" ", ".")):
                if seg != ".":
                    findings.append(
                        {
                            "code": "WIN_INVALID_CHAR",
                            "severity": "warning",
                            "target": path,
                            "message": f"Segment '{seg}' contains Windows-unsafe characters or trailing space/dot.",
                        }
                    )
        low_key = path.rstrip("/").lower()
        if low_key in seen_lower and seen_lower[low_key] != path.rstrip("/"):
            findings.append(
                {
                    "code": "CASE_COLLISION",
                    "severity": "error",
                    "target": path,
                    "message": f"Case-insensitive collision with '{seen_lower[low_key]}'.",
                }
            )
        else:
            seen_lower[low_key] = path.rstrip("/")

    wrapping = check_root_wrapping([e["posix_path"] for e in norm_entries], expected_root)
    if not wrapping["wrapped"]:
        findings.append(
            {
                "code": "UNWRAPPED_ROOT_LAYOUT",
                "severity": "warning",
                "target": "archive_root",
                "message": "Archive entries are not wrapped in a single top-level directory.",
            }
        )
    elif expected_root and not wrapping["matches_expected"]:
        findings.append(
            {
                "code": "ROOT_PREFIX_MISMATCH",
                "severity": "warning",
                "target": str(wrapping["detected_root"]),
                "message": f"Detected root '{wrapping['detected_root']}' does not match '{expected_root}'.",
            }
        )

    perm_audit = audit_archive_permissions(entries)
    findings.extend(perm_audit["findings"])

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "entry_count": len(norm_entries),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "wrapping": wrapping,
        "findings": findings,
    }


def suggest_archive_cleanup(
    entries: list[dict[str, Any]],
    root_name: str | None = None,
) -> dict[str, Any]:
    """Emit a cleaned release entry plan with normalized modes and root wrapping."""
    norm_entries = _normalize_entries(entries)
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, str]] = []
    wrapping = check_root_wrapping([e["posix_path"] for e in norm_entries])

    for item in norm_entries:
        path = _strip_dot_slash(item["posix_path"])
        if not path:
            continue
        if path.startswith("/") or WIN_DRIVE_RE.match(path) or ".." in path.split("/"):
            dropped.append({"path": item["raw_path"], "reason": "unsafe_path"})
            continue
        junk = _is_junk_entry(path)
        if junk:
            dropped.append({"path": item["raw_path"], "reason": junk})
            continue
        if root_name and not wrapping["wrapped"]:
            path = f"{root_name.strip('/')}/{path}"
        if item["type"] == "dir":
            rec_mode = "0755"
        elif _is_expected_executable(path, set()):
            rec_mode = "0755"
        else:
            rec_mode = "0644"
        orig_mode = f"{item['mode']:04o}" if item["mode"] is not None else None
        kept.append(
            {
                "path": path,
                "type": item["type"],
                "original_mode": orig_mode,
                "recommended_mode": rec_mode,
                "mode_changed": orig_mode is not None and orig_mode != rec_mode,
            }
        )

    return {
        "kept_count": len(kept),
        "dropped_count": len(dropped),
        "dropped": dropped,
        "entries": kept,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_release_archive":
        return audit_release_archive(
            entries=args["entries"],
            expected_root=args.get("expected_root"),
            allow_symlinks=bool(args.get("allow_symlinks", False)),
        )
    if name == "check_root_wrapping":
        return check_root_wrapping(
            paths=args["paths"],
            expected_root=args.get("expected_root"),
        )
    if name == "audit_archive_permissions":
        return audit_archive_permissions(
            entries=args["entries"],
            exec_paths=args.get("exec_paths"),
        )
    if name == "suggest_archive_cleanup":
        return suggest_archive_cleanup(
            entries=args["entries"],
            root_name=args.get("root_name"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release Archive Layout & Permission Audit CLI")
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
