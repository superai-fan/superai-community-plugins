#!/usr/bin/env python3
"""Bandwidth-aware directory delta sync planner using pure Python 3.12 stdlib.

Computes SHA-256 manifest diffs, include/exclude glob filtering, resume chunk estimates,
dry-run execution plans, and deterministic rollback manifests. Zero network sockets.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
from pathlib import Path
import posixpath
import sys
from typing import Any

PLUGIN_ID = "superai-remote-sync-plan"


def _norm_rel_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").lstrip("/")
    norm = posixpath.normpath(cleaned)
    if norm in ("", ".") or norm.startswith("../") or norm == "..":
        raise ValueError(f"Unsafe relative path: {path!r}")
    return norm


def _matches_filters(rel_path: str, include_globs: list[str], exclude_globs: list[str]) -> bool:
    if include_globs and not any(fnmatch.fnmatch(rel_path, pat) for pat in include_globs):
        return False
    if exclude_globs and any(fnmatch.fnmatch(rel_path, pat) for pat in exclude_globs):
        return False
    return True


def _index_manifest(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for entry in entries:
        rel = _norm_rel_path(entry["path"])
        size = int(entry.get("size", 0))
        if size < 0:
            raise ValueError(f"Negative file size for {rel!r}")
        digest = str(entry.get("sha256", "")).lower()
        indexed[rel] = {
            "path": rel,
            "size": size,
            "sha256": digest,
            "mtime": entry.get("mtime"),
        }
    return indexed


def estimate_resume_chunks(
    file_size_bytes: int,
    chunk_size_kb: int = 256,
    completed_indices: list[int] | None = None,
    bandwidth_kbps: float = 1024.0,
    overhead_factor: float = 1.08,
) -> dict[str, Any]:
    size = int(file_size_bytes)
    if size < 0:
        raise ValueError("file_size_bytes must be >= 0")
    chunk_bytes = int(chunk_size_kb) * 1024
    if chunk_bytes <= 0:
        raise ValueError("chunk_size_kb must be > 0")
    bw_bytes_per_sec = (float(bandwidth_kbps) * 1000.0) / 8.0
    if bw_bytes_per_sec <= 0:
        raise ValueError("bandwidth_kbps must be > 0")
    overhead = max(1.0, float(overhead_factor))

    total_chunks = math.ceil(size / chunk_bytes) if size > 0 else 0
    done = {int(i) for i in (completed_indices or []) if 0 <= int(i) < total_chunks}

    remaining_ranges: list[dict[str, int]] = []
    remaining_bytes = 0
    for idx in range(total_chunks):
        if idx in done:
            continue
        offset = idx * chunk_bytes
        length = min(chunk_bytes, size - offset)
        remaining_ranges.append({"index": idx, "offset": offset, "length": length})
        remaining_bytes += length

    completed_bytes = size - remaining_bytes
    eta_seconds = round((remaining_bytes * overhead) / bw_bytes_per_sec, 2) if remaining_bytes else 0.0
    pct = round((completed_bytes / size) * 100.0, 2) if size > 0 else 100.0
    return {
        "file_size_bytes": size,
        "chunk_size_bytes": chunk_bytes,
        "total_chunks": total_chunks,
        "completed_chunks": len(done),
        "remaining_chunks": len(remaining_ranges),
        "completed_bytes": completed_bytes,
        "remaining_bytes": remaining_bytes,
        "completion_pct": pct,
        "eta_seconds": eta_seconds,
        "ranges": remaining_ranges,
    }


def plan_delta_sync(
    source_manifest: list[dict[str, Any]],
    target_manifest: list[dict[str, Any]],
    include_globs: list[str] | None = None,
    exclude_globs: list[str] | None = None,
    delete_extra: bool = False,
    bandwidth_kbps: float = 2048.0,
    chunk_size_kb: int = 256,
    resume_state: dict[str, list[int]] | None = None,
    overhead_factor: float = 1.08,
) -> dict[str, Any]:
    inc = list(include_globs or [])
    exc = list(exclude_globs or [])
    resumed = resume_state or {}
    bw_bytes_per_sec = (float(bandwidth_kbps) * 1000.0) / 8.0
    if bw_bytes_per_sec <= 0:
        raise ValueError("bandwidth_kbps must be > 0")
    overhead = max(1.0, float(overhead_factor))

    src = {p: e for p, e in _index_manifest(source_manifest).items() if _matches_filters(p, inc, exc)}
    dst = {p: e for p, e in _index_manifest(target_manifest).items() if _matches_filters(p, inc, exc)}

    actions: list[dict[str, Any]] = []
    transfer_bytes = 0
    total_chunks = 0
    counts = {"upload": 0, "update": 0, "resume": 0, "skip": 0, "delete": 0}

    for path in sorted(src.keys()):
        s_entry = src[path]
        d_entry = dst.get(path)
        if d_entry and d_entry["sha256"] and s_entry["sha256"] and d_entry["sha256"] == s_entry["sha256"]:
            counts["skip"] += 1
            actions.append({"action": "skip", "path": path, "bytes": 0, "chunks": 0, "reason": "sha256_match"})
            continue

        partial = resumed.get(path)
        if partial:
            est = estimate_resume_chunks(s_entry["size"], chunk_size_kb, partial, bandwidth_kbps, overhead)
            counts["resume"] += 1
            transfer_bytes += est["remaining_bytes"]
            total_chunks += est["remaining_chunks"]
            actions.append({
                "action": "resume",
                "path": path,
                "bytes": est["remaining_bytes"],
                "chunks": est["remaining_chunks"],
                "sha256": s_entry["sha256"],
                "completed_chunks": est["completed_chunks"],
            })
        elif d_entry is None:
            est = estimate_resume_chunks(s_entry["size"], chunk_size_kb, None, bandwidth_kbps, overhead)
            counts["upload"] += 1
            transfer_bytes += est["remaining_bytes"]
            total_chunks += est["remaining_chunks"]
            actions.append({
                "action": "upload",
                "path": path,
                "bytes": s_entry["size"],
                "chunks": est["total_chunks"],
                "sha256": s_entry["sha256"],
            })
        else:
            est = estimate_resume_chunks(s_entry["size"], chunk_size_kb, None, bandwidth_kbps, overhead)
            counts["update"] += 1
            transfer_bytes += est["remaining_bytes"]
            total_chunks += est["remaining_chunks"]
            actions.append({
                "action": "update",
                "path": path,
                "bytes": s_entry["size"],
                "chunks": est["total_chunks"],
                "sha256": s_entry["sha256"],
                "previous_sha256": d_entry["sha256"],
            })

    if delete_extra:
        for path in sorted(dst.keys()):
            if path not in src:
                counts["delete"] += 1
                actions.append({
                    "action": "delete",
                    "path": path,
                    "bytes": 0,
                    "chunks": 0,
                    "previous_sha256": dst[path]["sha256"],
                })

    eta_seconds = round((transfer_bytes * overhead) / bw_bytes_per_sec, 2) if transfer_bytes else 0.0
    plan_payload = json.dumps(actions, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "dry_run": True,
        "plan_id": hashlib.sha256(plan_payload).hexdigest()[:12],
        "counts": counts,
        "transfer_bytes": transfer_bytes,
        "total_chunks": total_chunks,
        "bandwidth_kbps": float(bandwidth_kbps),
        "eta_seconds": eta_seconds,
        "actions": actions,
    }


def build_rollback_manifest(
    plan: dict[str, Any],
    previous_target_manifest: list[dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(plan, dict) or "actions" not in plan:
        raise ValueError("plan must be an object returned by plan_delta_sync")
    prev = _index_manifest(previous_target_manifest)
    steps: list[dict[str, Any]] = []
    restore_bytes = 0

    for item in plan["actions"]:
        act = item.get("action")
        path = _norm_rel_path(item["path"])
        if act == "upload":
            steps.append({"rollback": "remove_created", "path": path, "restore_sha256": None})
        elif act in ("update", "resume"):
            old = prev.get(path)
            if old:
                restore_bytes += old["size"]
                steps.append({
                    "rollback": "restore_previous",
                    "path": path,
                    "restore_sha256": old["sha256"],
                    "size": old["size"],
                })
            else:
                steps.append({"rollback": "remove_created", "path": path, "restore_sha256": None})
        elif act == "delete":
            old = prev.get(path)
            if old:
                restore_bytes += old["size"]
                steps.append({
                    "rollback": "recreate_deleted",
                    "path": path,
                    "restore_sha256": old["sha256"],
                    "size": old["size"],
                })

    return {
        "plan_id": plan.get("plan_id"),
        "step_count": len(steps),
        "restore_bytes": restore_bytes,
        "steps": steps,
    }


def build_directory_manifest(
    root_dir: str,
    include_hidden: bool = False,
    max_files: int = 500,
) -> dict[str, Any]:
    root = Path(root_dir).resolve()
    if not root.is_dir():
        raise ValueError(f"Directory does not exist: {root_dir!r}")
    limit = max(1, min(int(max_files), 5000))
    entries: list[dict[str, Any]] = []
    truncated = False

    for item in sorted(root.rglob("*")):
        if item.is_symlink() or not item.is_file():
            continue
        rel_parts = item.relative_to(root).parts
        if not include_hidden and any(p.startswith(".") for p in rel_parts):
            continue
        if len(entries) >= limit:
            truncated = True
            break
        rel = "/".join(rel_parts)
        h = hashlib.sha256()
        with item.open("rb") as fh:
            for block in iter(lambda: fh.read(65536), b""):
                h.update(block)
        st = item.stat()
        entries.append({
            "path": rel,
            "size": st.st_size,
            "sha256": h.hexdigest(),
            "mtime": int(st.st_mtime),
        })

    return {
        "file_count": len(entries),
        "total_bytes": sum(e["size"] for e in entries),
        "truncated": truncated,
        "entries": entries,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_delta_sync",
        "description": "Compute a bandwidth-aware dry-run delta sync plan between source and target SHA-256 manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_manifest": {"type": "array", "items": {"type": "object"}},
                "target_manifest": {"type": "array", "items": {"type": "object"}},
                "include_globs": {"type": "array", "items": {"type": "string"}},
                "exclude_globs": {"type": "array", "items": {"type": "string"}},
                "delete_extra": {"type": "boolean", "default": False},
                "bandwidth_kbps": {"type": "number", "default": 2048.0},
                "chunk_size_kb": {"type": "integer", "default": 256},
                "resume_state": {"type": "object"},
                "overhead_factor": {"type": "number", "default": 1.08},
            },
            "required": ["source_manifest", "target_manifest"],
        },
    },
    {
        "name": "build_rollback_manifest",
        "description": "Generate a rollback manifest to revert a delta sync plan using the prior target manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
                "previous_target_manifest": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["plan", "previous_target_manifest"],
        },
    },
    {
        "name": "estimate_resume_chunks",
        "description": "Estimate remaining byte ranges, completion percentage, and ETA for a resumable chunked upload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_size_bytes": {"type": "integer", "minimum": 0},
                "chunk_size_kb": {"type": "integer", "default": 256},
                "completed_indices": {"type": "array", "items": {"type": "integer"}},
                "bandwidth_kbps": {"type": "number", "default": 1024.0},
                "overhead_factor": {"type": "number", "default": 1.08},
            },
            "required": ["file_size_bytes"],
        },
    },
    {
        "name": "build_directory_manifest",
        "description": "Walk a local directory safely (no symlinks, skipping hidden files by default) and compute SHA-256 manifest entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_dir": {"type": "string"},
                "include_hidden": {"type": "boolean", "default": False},
                "max_files": {"type": "integer", "default": 500},
            },
            "required": ["root_dir"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "plan_delta_sync":
            return {
                "ok": True,
                "result": plan_delta_sync(
                    source_manifest=args["source_manifest"],
                    target_manifest=args["target_manifest"],
                    include_globs=args.get("include_globs"),
                    exclude_globs=args.get("exclude_globs"),
                    delete_extra=args.get("delete_extra", False),
                    bandwidth_kbps=args.get("bandwidth_kbps", 2048.0),
                    chunk_size_kb=args.get("chunk_size_kb", 256),
                    resume_state=args.get("resume_state"),
                    overhead_factor=args.get("overhead_factor", 1.08),
                ),
            }
        if tool_name == "build_rollback_manifest":
            return {
                "ok": True,
                "result": build_rollback_manifest(args["plan"], args["previous_target_manifest"]),
            }
        if tool_name == "estimate_resume_chunks":
            return {
                "ok": True,
                "result": estimate_resume_chunks(
                    file_size_bytes=args["file_size_bytes"],
                    chunk_size_kb=args.get("chunk_size_kb", 256),
                    completed_indices=args.get("completed_indices"),
                    bandwidth_kbps=args.get("bandwidth_kbps", 1024.0),
                    overhead_factor=args.get("overhead_factor", 1.08),
                ),
            }
        if tool_name == "build_directory_manifest":
            return {
                "ok": True,
                "result": build_directory_manifest(
                    root_dir=args["root_dir"],
                    include_hidden=args.get("include_hidden", False),
                    max_files=args.get("max_files", 500),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PLUGIN_ID} CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
