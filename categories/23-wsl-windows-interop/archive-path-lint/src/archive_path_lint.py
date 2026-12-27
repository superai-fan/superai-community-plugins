#!/usr/bin/env python3
"""Cross-OS Zip/Tar Archive Path Safety Auditor (pure Python 3.12 stdlib).

Offline safety auditor for archive entry manifests checking path traversal,
Windows naming compatibility, case collisions, UTF-8 encoding, and zip-bomb ratios.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-archive-path-lint"

BS = chr(92)
WINDOWS_RESERVED = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
ILLEGAL_WIN_CHARS = frozenset('<>:"|?*')
DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z][:]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_archive_entries",
        "description": (
            "Audit Zip/Tar entry metadata for Zip-Slip traversal, absolute paths, "
            "Windows reserved names, illegal chars, case collisions, and risky symlinks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "max_path_len": {"type": "integer", "default": 260},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_compression_ratios",
        "description": (
            "Check per-entry and aggregate compression expansion ratios and "
            "uncompressed size limits to detect zip-bomb anomalies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "max_entry_ratio": {"type": "number", "default": 100.0},
                "max_total_mb": {"type": "number", "default": 1024.0},
                "max_entry_count": {"type": "integer", "default": 10000},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "audit_filename_encodings",
        "description": (
            "Check archive filenames for missing UTF-8 flags on non-ASCII names, "
            "replacement characters, control bytes, and NFC/NFD normalization drift."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "plan_safe_extraction",
        "description": (
            "Filter unsafe archive entries and generate a deterministic, "
            "collision-free safe extraction mapping plan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "target_root": {"type": "string", "default": "safe_extract"},
            },
            "required": ["entries"],
        },
    },
]


def _entry_name(entry: Any) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        return str(entry.get("name", ""))
    raise ValueError("Archive entries must be strings or objects")


def _is_reserved(part: str) -> bool:
    stripped = part.rstrip(" .")
    if not stripped:
        return False
    return stripped.split(".", 1)[0].upper() in WINDOWS_RESERVED


def _has_traversal(slash_name: str) -> bool:
    parts = slash_name.split("/")
    depth = 0
    for seg in parts:
        if seg in ("", "."):
            continue
        if seg == "..":
            return True
        depth += 1
    return False


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_archive_entries(
    entries: list[Any],
    max_path_len: int = 260,
) -> dict[str, Any]:
    """Audit archive member names for cross-OS safety and extraction hazards."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")

    findings: list[dict[str, Any]] = []
    seen_folded: dict[str, list[str]] = {}
    blocked_count = 0

    for idx, entry in enumerate(entries):
        raw_name = _entry_name(entry)
        slash = raw_name.replace(BS, "/")
        entry_blocked = False

        if not raw_name.strip():
            findings.append({
                "code": "EMPTY_ENTRY_NAME",
                "severity": "error",
                "entry": raw_name,
                "message": f"Entry at index {idx} has an empty name.",
            })
            blocked_count += 1
            continue

        if BS in raw_name:
            findings.append({
                "code": "BACKSLASH_SEPARATOR",
                "severity": "warning",
                "entry": raw_name,
                "message": "Entry uses backslash separators; POSIX/Windows extractors diverge.",
            })

        if slash.startswith("/") or DRIVE_PREFIX_RE.match(slash):
            entry_blocked = True
            findings.append({
                "code": "ABSOLUTE_ENTRY_PATH",
                "severity": "error",
                "entry": raw_name,
                "message": "Archive entry uses an absolute or drive-qualified path.",
            })

        if _has_traversal(slash):
            entry_blocked = True
            findings.append({
                "code": "PATH_TRAVERSAL",
                "severity": "error",
                "entry": raw_name,
                "message": "Archive entry contains '..' path traversal segment (Zip-Slip risk).",
            })

        if len(slash) > max_path_len:
            findings.append({
                "code": "MAX_PATH_EXCEEDED",
                "severity": "error",
                "entry": raw_name,
                "message": f"Entry path length {len(slash)} exceeds {max_path_len}.",
            })

        for part in [p for p in slash.split("/") if p and p not in (".", "..")]:
            if _is_reserved(part):
                entry_blocked = True
                findings.append({
                    "code": "WINDOWS_RESERVED_NAME",
                    "severity": "error",
                    "entry": raw_name,
                    "message": f"Segment {part!r} uses a Windows reserved device name.",
                })
            if any((ch in ILLEGAL_WIN_CHARS or ord(ch) < 32) for ch in part):
                entry_blocked = True
                findings.append({
                    "code": "ILLEGAL_WINDOWS_CHAR",
                    "severity": "error",
                    "entry": raw_name,
                    "message": f"Segment {part!r} contains characters forbidden on Windows.",
                })
            if part.endswith(" ") or part.endswith("."):
                findings.append({
                    "code": "TRAILING_DOT_OR_SPACE",
                    "severity": "warning",
                    "entry": raw_name,
                    "message": f"Segment {part!r} ends with a trailing dot or space.",
                })

        if isinstance(entry, dict) and entry.get("is_symlink"):
            target = str(entry.get("link_target", "")).replace(BS, "/")
            if target.startswith("/") or _has_traversal(target) or DRIVE_PREFIX_RE.match(target):
                entry_blocked = True
                findings.append({
                    "code": "UNSAFE_SYMLINK_TARGET",
                    "severity": "error",
                    "entry": raw_name,
                    "message": f"Symlink target {target!r} escapes archive extraction root.",
                })

        folded = slash.rstrip("/").lower()
        bucket = seen_folded.setdefault(folded, [])
        if slash not in bucket:
            bucket.append(slash)

        if entry_blocked:
            blocked_count += 1

    collisions: list[dict[str, Any]] = []
    for folded, variants in sorted(seen_folded.items()):
        if len(variants) > 1:
            collisions.append({"folded_path": folded, "variants": sorted(variants)})
            findings.append({
                "code": "CASE_COLLISION",
                "severity": "error",
                "entry": folded,
                "message": f"Case-insensitive collision between {sorted(variants)}.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "entry_count": len(entries),
        "blocked_entry_count": blocked_count,
        "case_collision_count": len(collisions),
        "safe": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "safety_score": _score(findings),
    }


def check_compression_ratios(
    entries: list[dict[str, Any]],
    max_entry_ratio: float = 100.0,
    max_total_mb: float = 1024.0,
    max_entry_count: int = 10000,
) -> dict[str, Any]:
    """Flag zip-bomb compression expansion ratios and excessive total size."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")

    findings: list[dict[str, Any]] = []
    total_compressed = 0
    total_uncompressed = 0

    if len(entries) > max_entry_count:
        findings.append({
            "code": "EXCESSIVE_ENTRY_COUNT",
            "severity": "error",
            "entry": "*",
            "message": f"Archive has {len(entries)} entries (limit {max_entry_count}).",
        })

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", ""))
        comp = max(0, int(entry.get("compressed_bytes", 0)))
        uncomp = max(0, int(entry.get("uncompressed_bytes", 0)))
        total_compressed += comp
        total_uncompressed += uncomp
        ratio = (uncomp / comp) if comp > 0 else (float(uncomp) if uncomp > 0 else 1.0)
        if ratio > max_entry_ratio:
            findings.append({
                "code": "HIGH_COMPRESSION_RATIO",
                "severity": "error",
                "entry": name,
                "ratio": round(ratio, 2),
                "message": f"Entry {name} ratio {ratio:.1f}x exceeds limit {max_entry_ratio:.1f}x.",
            })

    total_mb = total_uncompressed / (1024.0 * 1024.0)
    if total_mb > max_total_mb:
        findings.append({
            "code": "TOTAL_SIZE_LIMIT_EXCEEDED",
            "severity": "error",
            "entry": "*",
            "message": f"Total uncompressed size {total_mb:.2f}MB exceeds {max_total_mb:.2f}MB.",
        })

    overall_ratio = (total_uncompressed / total_compressed) if total_compressed > 0 else 1.0
    return {
        "entry_count": len(entries),
        "total_compressed_bytes": total_compressed,
        "total_uncompressed_bytes": total_uncompressed,
        "overall_ratio": round(overall_ratio, 2),
        "safe": len(findings) == 0,
        "findings": findings,
    }


def audit_filename_encodings(entries: list[Any]) -> dict[str, Any]:
    """Detect non-UTF8 archive name risks, replacement chars, and NFC/NFD drift."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")

    findings: list[dict[str, Any]] = []
    non_ascii_count = 0

    for entry in entries:
        name = _entry_name(entry)
        utf8_flag = bool(entry.get("utf8_flag", True)) if isinstance(entry, dict) else True
        is_ascii = all(ord(ch) < 128 for ch in name)
        if not is_ascii:
            non_ascii_count += 1
            if not utf8_flag:
                findings.append({
                    "code": "NON_ASCII_WITHOUT_UTF8_FLAG",
                    "severity": "error",
                    "entry": name,
                    "message": "Non-ASCII filename lacks UTF-8 header flag (mojibake risk across OSes).",
                })
            if unicodedata.normalize("NFC", name) != name:
                findings.append({
                    "code": "NON_NFC_NORMALIZATION",
                    "severity": "warning",
                    "entry": name,
                    "message": "Filename is not NFC-normalized (macOS NFD vs Linux/Windows NFC mismatch).",
                })

        if "\ufffd" in name:
            findings.append({
                "code": "REPLACEMENT_CHAR_FOUND",
                "severity": "error",
                "entry": name,
                "message": "Filename contains U+FFFD replacement character from prior decode failure.",
            })

        if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
            findings.append({
                "code": "CONTROL_CHAR_IN_NAME",
                "severity": "error",
                "entry": name,
                "message": "Filename contains ASCII control character.",
            })

    return {
        "entry_count": len(entries),
        "non_ascii_count": non_ascii_count,
        "clean": len(findings) == 0,
        "findings": findings,
    }


def plan_safe_extraction(
    entries: list[Any],
    target_root: str = "safe_extract",
) -> dict[str, Any]:
    """Produce a safe normalized extraction plan omitting dangerous entries."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")

    root = target_root.replace(BS, "/").strip("/") or "safe_extract"
    accepted: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    used_folded: set[str] = set()

    for entry in entries:
        raw_name = _entry_name(entry)
        slash = raw_name.replace(BS, "/")
        if not slash.strip():
            rejected.append({"entry": raw_name, "reason": "empty_name"})
            continue
        if slash.startswith("/") or DRIVE_PREFIX_RE.match(slash):
            rejected.append({"entry": raw_name, "reason": "absolute_path"})
            continue
        if _has_traversal(slash):
            rejected.append({"entry": raw_name, "reason": "path_traversal"})
            continue
        if isinstance(entry, dict) and entry.get("is_symlink"):
            target = str(entry.get("link_target", "")).replace(BS, "/")
            if target.startswith("/") or _has_traversal(target) or DRIVE_PREFIX_RE.match(target):
                rejected.append({"entry": raw_name, "reason": "unsafe_symlink"})
                continue

        safe_parts: list[str] = []
        for part in slash.split("/"):
            if not part or part == ".":
                continue
            cleaned = "".join("_" if (ch in ILLEGAL_WIN_CHARS or ord(ch) < 32) else ch for ch in part)
            cleaned = cleaned.rstrip(" .") or "item"
            if _is_reserved(cleaned):
                cleaned = f"_{cleaned}"
            safe_parts.append(cleaned)

        rel = posixpath.join(*safe_parts) if safe_parts else "item"
        folded = rel.lower()
        if folded in used_folded:
            parent = posixpath.dirname(rel)
            leaf = posixpath.basename(rel)
            stem, dot, ext = leaf.partition(".")
            n = 1
            while True:
                trial_leaf = f"{stem}_{n}{dot}{ext}" if dot else f"{stem}_{n}"
                trial_rel = posixpath.join(parent, trial_leaf) if parent else trial_leaf
                if trial_rel.lower() not in used_folded:
                    rel = trial_rel
                    folded = rel.lower()
                    break
                n += 1
        used_folded.add(folded)
        accepted.append({
            "original": raw_name,
            "destination": posixpath.join(root, rel),
        })

    return {
        "target_root": root,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted": accepted,
        "rejected": rejected,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the archive path linter."""
    args = arguments or {}
    if name == "audit_archive_entries":
        return audit_archive_entries(
            entries=args["entries"],
            max_path_len=int(args.get("max_path_len", 260)),
        )
    if name == "check_compression_ratios":
        return check_compression_ratios(
            entries=args["entries"],
            max_entry_ratio=float(args.get("max_entry_ratio", 100.0)),
            max_total_mb=float(args.get("max_total_mb", 1024.0)),
            max_entry_count=int(args.get("max_entry_count", 10000)),
        )
    if name == "audit_filename_encodings":
        return audit_filename_encodings(entries=args["entries"])
    if name == "plan_safe_extraction":
        return plan_safe_extraction(
            entries=args["entries"],
            target_root=args.get("target_root", "safe_extract"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Zip/Tar Archive Path Safety Auditor")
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
