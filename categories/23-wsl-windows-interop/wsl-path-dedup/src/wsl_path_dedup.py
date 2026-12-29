#!/usr/bin/env python3
"""Cross-OS Duplicate File & Hash Triage Kit (pure Python 3.12 stdlib).

Offline duplicate-file analyzer over size + SHA-256 inventory snapshots across
native WSL ext4 and /mnt DrvFs trees.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-dedup"

BS = chr(92)
MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(?:/|$)")
WIN_DRIVE_RE = re.compile(r"^([A-Za-z])[:](?:/|$)")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_duplicate_groups",
        "description": (
            "Group inventory file entries by exact (size_bytes, sha256) and "
            "report wasted bytes, duplicate counts, and cross-FS overlap."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "min_size_bytes": {"type": "integer", "default": 1},
            },
            "required": ["files"],
        },
    },
    {
        "name": "identify_hardlink_candidates",
        "description": (
            "Classify duplicate groups into same-filesystem hardlink candidates "
            "versus cross-filesystem copy-only duplicates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "min_size_bytes": {"type": "integer", "default": 1},
            },
            "required": ["files"],
        },
    },
    {
        "name": "build_retention_plan",
        "description": (
            "Select one canonical keeper per duplicate group and generate a "
            "safe dry-run prune or hardlink retention plan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "prefer_tier": {
                    "type": "string",
                    "enum": ["native_ext4", "drvfs", "shortest"],
                    "default": "native_ext4",
                },
                "min_size_bytes": {"type": "integer", "default": 1},
            },
            "required": ["files"],
        },
    },
    {
        "name": "summarize_bloat_by_dir",
        "description": (
            "Aggregate wasted duplicate bytes by directory prefix up to a "
            "chosen path depth."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "depth": {"type": "integer", "default": 2},
            },
            "required": ["files"],
        },
    },
]


def _fs_bucket(norm_path: str) -> str:
    m = MNT_DRIVE_RE.match(norm_path)
    if m:
        return f"drvfs:{m.group(1).lower()}"
    w = WIN_DRIVE_RE.match(norm_path)
    if w:
        return f"drvfs:{w.group(1).lower()}"
    if norm_path.startswith("/"):
        return "native_ext4"
    return "relative"


def _norm_entry(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"File entry at index {idx} must be an object")
    path = str(raw.get("path", "")).replace(BS, "/").strip()
    if not path:
        raise ValueError(f"File entry at index {idx} is missing path")
    size_bytes = int(raw.get("size_bytes", 0))
    if size_bytes < 0:
        raise ValueError("size_bytes must be >= 0")
    sha = str(raw.get("sha256", "")).strip().lower()
    if not SHA256_RE.match(sha):
        raise ValueError(f"Invalid sha256 digest for {path!r}")
    bucket = str(raw.get("fs_id") or _fs_bucket(path))
    tier = "native_ext4" if bucket == "native_ext4" else "drvfs"
    return {
        "path": path,
        "size_bytes": size_bytes,
        "sha256": sha,
        "fs_bucket": bucket,
        "tier": tier,
    }


def find_duplicate_groups(
    files: list[dict[str, Any]],
    min_size_bytes: int = 1,
) -> dict[str, Any]:
    """Group files with identical (size_bytes, sha256) and measure wasted bytes."""
    if not isinstance(files, list):
        raise ValueError("files must be a list of objects")

    buckets: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for idx, raw in enumerate(files):
        entry = _norm_entry(raw, idx)
        if entry["size_bytes"] < min_size_bytes:
            continue
        key = (entry["size_bytes"], entry["sha256"])
        buckets.setdefault(key, []).append(entry)

    groups: list[dict[str, Any]] = []
    total_wasted = 0
    cross_fs_groups = 0

    for (size_bytes, sha), members in buckets.items():
        if len(members) < 2:
            continue
        unique_paths = sorted(members, key=lambda x: x["path"])
        wasted = size_bytes * (len(unique_paths) - 1)
        total_wasted += wasted
        fs_set = sorted({m["fs_bucket"] for m in unique_paths})
        is_cross = len(fs_set) > 1
        if is_cross:
            cross_fs_groups += 1
        groups.append({
            "sha256": sha,
            "size_bytes": size_bytes,
            "copy_count": len(unique_paths),
            "wasted_bytes": wasted,
            "fs_buckets": fs_set,
            "cross_fs": is_cross,
            "paths": [m["path"] for m in unique_paths],
            "members": unique_paths,
        })

    groups.sort(key=lambda g: (-g["wasted_bytes"], g["sha256"]))
    return {
        "scanned_files": len(files),
        "duplicate_group_count": len(groups),
        "cross_fs_group_count": cross_fs_groups,
        "total_wasted_bytes": total_wasted,
        "groups": [
            {k: v for k, v in g.items() if k != "members"}
            for g in groups
        ],
    }


def identify_hardlink_candidates(
    files: list[dict[str, Any]],
    min_size_bytes: int = 1,
) -> dict[str, Any]:
    """Separate duplicate groups into same-FS hardlinkable vs cross-FS groups."""
    grouped = find_duplicate_groups(files, min_size_bytes=min_size_bytes)
    hardlinkable: list[dict[str, Any]] = []
    cross_fs_only: list[dict[str, Any]] = []
    hardlink_savings = 0

    for group in grouped["groups"]:
        if group["cross_fs"]:
            cross_fs_only.append(group)
        else:
            hardlinkable.append(group)
            hardlink_savings += group["wasted_bytes"]

    return {
        "hardlinkable_group_count": len(hardlinkable),
        "cross_fs_group_count": len(cross_fs_only),
        "hardlink_savings_bytes": hardlink_savings,
        "hardlinkable": hardlinkable,
        "cross_fs_only": cross_fs_only,
    }


def build_retention_plan(
    files: list[dict[str, Any]],
    prefer_tier: str = "native_ext4",
    min_size_bytes: int = 1,
) -> dict[str, Any]:
    """Choose one keeper per duplicate group and emit a safe dry-run plan."""
    if prefer_tier not in ("native_ext4", "drvfs", "shortest"):
        raise ValueError(f"Unsupported prefer_tier: {prefer_tier}")

    grouped = find_duplicate_groups(files, min_size_bytes=min_size_bytes)
    actions: list[dict[str, Any]] = []
    planned_reclaim = 0

    def _rank(path: str) -> tuple[int, int, str]:
        bucket = _fs_bucket(path)
        tier = "native_ext4" if bucket == "native_ext4" else "drvfs"
        if prefer_tier == "shortest":
            return (0, len(path), path)
        return (0 if tier == prefer_tier else 1, len(path), path)

    for group in grouped["groups"]:
        ordered = sorted(group["paths"], key=_rank)
        keeper = ordered[0]
        keeper_fs = _fs_bucket(keeper)
        for victim in ordered[1:]:
            same_fs = _fs_bucket(victim) == keeper_fs
            actions.append({
                "sha256": group["sha256"],
                "keep": keeper,
                "target": victim,
                "suggested_action": "dry_run_hardlink" if same_fs else "dry_run_remove",
                "reclaim_bytes": group["size_bytes"],
            })
            planned_reclaim += group["size_bytes"]

    return {
        "dry_run": True,
        "prefer_tier": prefer_tier,
        "action_count": len(actions),
        "planned_reclaim_bytes": planned_reclaim,
        "actions": actions,
    }


def summarize_bloat_by_dir(
    files: list[dict[str, Any]],
    depth: int = 2,
) -> dict[str, Any]:
    """Aggregate wasted duplicate bytes by directory prefix."""
    if depth < 1:
        raise ValueError("depth must be >= 1")
    grouped = find_duplicate_groups(files)
    bloat: dict[str, int] = {}

    for group in grouped["groups"]:
        for path in group["paths"][1:]:
            parts = [p for p in path.lstrip("/").split("/")[:-1] if p]
            prefix = "/" + "/".join(parts[:depth]) if parts else "/"
            bloat[prefix] = bloat.get(prefix, 0) + group["size_bytes"]

    ranked = [
        {"directory": d, "wasted_bytes": b}
        for d, b in sorted(bloat.items(), key=lambda x: (-x[1], x[0]))
    ]
    return {
        "depth": depth,
        "directory_count": len(ranked),
        "total_wasted_bytes": sum(bloat.values()),
        "hotspots": ranked,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the duplicate file triage kit."""
    args = arguments or {}
    if name == "find_duplicate_groups":
        return find_duplicate_groups(
            files=args["files"],
            min_size_bytes=int(args.get("min_size_bytes", 1)),
        )
    if name == "identify_hardlink_candidates":
        return identify_hardlink_candidates(
            files=args["files"],
            min_size_bytes=int(args.get("min_size_bytes", 1)),
        )
    if name == "build_retention_plan":
        return build_retention_plan(
            files=args["files"],
            prefer_tier=args.get("prefer_tier", "native_ext4"),
            min_size_bytes=int(args.get("min_size_bytes", 1)),
        )
    if name == "summarize_bloat_by_dir":
        return summarize_bloat_by_dir(
            files=args["files"],
            depth=int(args.get("depth", 2)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Duplicate File & Hash Triage Kit")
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
