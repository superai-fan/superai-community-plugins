"""Snapshot manifest builder, SHA-256 integrity verifier, upgrade planner, and atomic rollback engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

PLUGIN_ID = "superai-plugin-rollback-mgr"
_CHUNK_SIZE = 65536
_IGNORED_PARTS = {"__pycache__"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_snapshot",
        "description": "Scan a plugin directory and build a SHA-256 snapshot manifest with root digest.",
        "inputSchema": {
            "type": "object",
            "required": ["target_dir"],
            "properties": {
                "target_dir": {"type": "string"},
                "label": {"type": "string", "default": "snapshot"},
                "snapshot_path": {"type": "string"},
                "ignore_suffixes": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "verify_snapshot",
        "description": "Verify a plugin directory against a previously captured snapshot manifest.",
        "inputSchema": {
            "type": "object",
            "required": ["target_dir", "snapshot"],
            "properties": {
                "target_dir": {"type": "string"},
                "snapshot": {"type": "object"},
                "ignore_suffixes": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "plan_upgrade",
        "description": "Generate an ordered upgrade plan between current and target snapshots.",
        "inputSchema": {
            "type": "object",
            "required": ["current_snapshot", "target_snapshot"],
            "properties": {
                "current_snapshot": {"type": "object"},
                "target_snapshot": {"type": "object"},
                "locked_paths": {"type": "array", "items": {"type": "string"}},
                "allow_deletes": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "apply_rollback",
        "description": "Atomically restore a directory from backup_dir verified against a snapshot manifest.",
        "inputSchema": {
            "type": "object",
            "required": ["target_dir", "backup_dir", "snapshot"],
            "properties": {
                "target_dir": {"type": "string"},
                "backup_dir": {"type": "string"},
                "snapshot": {"type": "object"},
                "prune_extra": {"type": "boolean", "default": False},
                "dry_run": {"type": "boolean", "default": False},
            },
        },
    },
]


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _compute_root_digest(files: dict[str, dict[str, Any]]) -> str:
    root = hashlib.sha256()
    for rel in sorted(files):
        meta = files[rel]
        line = f"{rel}:{meta['sha256']}:{meta['size']}\n"
        root.update(line.encode("utf-8"))
    return root.hexdigest()


def _safe_rel_path(root: Path, rel: str) -> Path:
    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts or not posix.parts:
        raise ValueError(f"Unsafe relative path: {rel}")
    resolved_root = root.resolve()
    candidate = (resolved_root / Path(*posix.parts)).resolve()
    if not candidate.is_relative_to(resolved_root):
        raise ValueError(f"Path escapes root directory: {rel}")
    return candidate


def _scan_dir(root: Path, ignore_suffixes: tuple[str, ...] = ()) -> dict[str, dict[str, Any]]:
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Directory does not exist: {root}")
    resolved_root = root.resolve()
    entries: dict[str, dict[str, Any]] = {}
    for current, dirs, files in os.walk(resolved_root):
        dirs[:] = sorted(d for d in dirs if d not in _IGNORED_PARTS)
        cur_path = Path(current)
        for name in sorted(files):
            if any(name.endswith(sfx) for sfx in ignore_suffixes):
                continue
            full = cur_path / name
            if full.is_symlink():
                continue
            rel = full.relative_to(resolved_root).as_posix()
            sha, size = _sha256_file(full)
            entries[rel] = {"sha256": sha, "size": size}
    return entries


def create_snapshot(
    target_dir: str,
    label: str = "snapshot",
    snapshot_path: str | None = None,
    ignore_suffixes: list[str] | None = None,
) -> dict[str, Any]:
    root = Path(target_dir)
    suffixes = tuple(ignore_suffixes or [".pyc"])
    files = _scan_dir(root, suffixes)
    manifest = {
        "schema_version": "1.0",
        "label": str(label),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "file_count": len(files),
        "total_bytes": sum(meta["size"] for meta in files.values()),
        "digest_root": _compute_root_digest(files),
        "files": files,
    }
    if snapshot_path:
        out_path = Path(snapshot_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["saved_to"] = str(out_path)
    return manifest


def verify_snapshot(
    target_dir: str,
    snapshot: dict[str, Any],
    ignore_suffixes: list[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
        raise ValueError("snapshot must be an object containing a 'files' map")
    expected_files: dict[str, dict[str, Any]] = snapshot["files"]
    expected_root = snapshot.get("digest_root")
    computed_expected_root = _compute_root_digest(expected_files)
    manifest_tampered = expected_root is not None and expected_root != computed_expected_root

    actual_files = _scan_dir(Path(target_dir), tuple(ignore_suffixes or [".pyc"]))
    missing = sorted(set(expected_files) - set(actual_files))
    added = sorted(set(actual_files) - set(expected_files))
    modified: list[dict[str, Any]] = []
    size_mismatches: list[dict[str, Any]] = []
    for rel in sorted(set(expected_files) & set(actual_files)):
        exp = expected_files[rel]
        act = actual_files[rel]
        if act["sha256"] != exp.get("sha256"):
            modified.append({"path": rel, "expected": exp.get("sha256"), "actual": act["sha256"]})
        if act["size"] != exp.get("size"):
            size_mismatches.append({"path": rel, "expected": exp.get("size"), "actual": act["size"]})

    actual_root = _compute_root_digest(actual_files)
    intact = not (manifest_tampered or missing or added or modified or size_mismatches)
    return {
        "status": "intact" if intact else "drifted",
        "root_match": actual_root == computed_expected_root and not manifest_tampered,
        "manifest_tampered": manifest_tampered,
        "expected_root": expected_root,
        "actual_root": actual_root,
        "missing": missing,
        "added": added,
        "modified": modified,
        "size_mismatches": size_mismatches,
    }


def plan_upgrade(
    current_snapshot: dict[str, Any],
    target_snapshot: dict[str, Any],
    locked_paths: list[str] | None = None,
    allow_deletes: bool = True,
) -> dict[str, Any]:
    cur_files = current_snapshot.get("files") if isinstance(current_snapshot, dict) else None
    tgt_files = target_snapshot.get("files") if isinstance(target_snapshot, dict) else None
    if not isinstance(cur_files, dict) or not isinstance(tgt_files, dict):
        raise ValueError("current_snapshot and target_snapshot must contain 'files' maps")

    locked = set(locked_paths or [])
    operations: list[dict[str, Any]] = []
    counts = {"add": 0, "update": 0, "delete": 0, "keep": 0, "blocked": 0}

    for rel in sorted(set(cur_files) | set(tgt_files)):
        in_cur = rel in cur_files
        in_tgt = rel in tgt_files
        if in_tgt and not in_cur:
            op = "blocked" if rel in locked else "add"
            operations.append({"op": op, "path": rel, "target_sha256": tgt_files[rel]["sha256"]})
            counts[op] += 1
        elif in_cur and not in_tgt:
            if rel in locked or not allow_deletes:
                op = "blocked" if rel in locked else "keep"
            else:
                op = "delete"
            operations.append({"op": op, "path": rel, "current_sha256": cur_files[rel]["sha256"]})
            counts[op] += 1
        else:
            if cur_files[rel]["sha256"] == tgt_files[rel]["sha256"]:
                operations.append({"op": "keep", "path": rel})
                counts["keep"] += 1
            elif rel in locked:
                operations.append({"op": "blocked", "path": rel, "reason": "locked_path"})
                counts["blocked"] += 1
            else:
                operations.append(
                    {
                        "op": "update",
                        "path": rel,
                        "from_sha256": cur_files[rel]["sha256"],
                        "to_sha256": tgt_files[rel]["sha256"],
                    }
                )
                counts["update"] += 1

    return {
        "from_label": current_snapshot.get("label"),
        "to_label": target_snapshot.get("label"),
        "can_proceed": counts["blocked"] == 0,
        "summary": counts,
        "operations": operations,
    }


def apply_rollback(
    target_dir: str,
    backup_dir: str,
    snapshot: dict[str, Any],
    prune_extra: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
        raise ValueError("snapshot must be an object containing a 'files' map")
    target_root = Path(target_dir)
    backup_root = Path(backup_dir)
    if not backup_root.exists() or not backup_root.is_dir():
        raise ValueError(f"backup_dir does not exist: {backup_dir}")
    expected_files: dict[str, dict[str, Any]] = snapshot["files"]
    if "digest_root" in snapshot and snapshot["digest_root"] != _compute_root_digest(expected_files):
        raise ValueError("snapshot digest_root mismatch; refusing rollback")

    # Pre-validate all backup files before touching target_dir.
    validated_sources: list[tuple[str, Path, Path, str]] = []
    for rel in sorted(expected_files):
        src = _safe_rel_path(backup_root, rel)
        dst = _safe_rel_path(target_root, rel)
        if not src.exists() or not src.is_file():
            raise ValueError(f"Backup file missing: {rel}")
        actual_sha, _ = _sha256_file(src)
        expected_sha = str(expected_files[rel].get("sha256") or "")
        if actual_sha != expected_sha:
            raise ValueError(f"Backup digest mismatch for {rel}")
        validated_sources.append((rel, src, dst, expected_sha))

    restored: list[str] = []
    pruned: list[str] = []
    if not dry_run:
        target_root.mkdir(parents=True, exist_ok=True)
        for rel, src, dst, _ in validated_sources:
            dst.parent.mkdir(parents=True, exist_ok=True)
            data = src.read_bytes()
            fd, tmp_name = tempfile.mkstemp(prefix=".rollback_", dir=str(dst.parent))
            try:
                with os.fdopen(fd, "wb") as tmp_fh:
                    tmp_fh.write(data)
                os.replace(tmp_name, dst)
            except BaseException:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise
            restored.append(rel)
    else:
        restored = [rel for rel, _, _, _ in validated_sources]

    if prune_extra and target_root.exists():
        current = _scan_dir(target_root, (".pyc",))
        extras = sorted(set(current) - set(expected_files))
        for rel in extras:
            if not dry_run:
                _safe_rel_path(target_root, rel).unlink()
            pruned.append(rel)

    return {
        "dry_run": dry_run,
        "restored_count": len(restored),
        "restored": restored,
        "pruned_count": len(pruned),
        "pruned": pruned,
        "digest_root": _compute_root_digest(expected_files),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "create_snapshot":
            return {
                "ok": True,
                "result": create_snapshot(
                    target_dir=args["target_dir"],
                    label=args.get("label", "snapshot"),
                    snapshot_path=args.get("snapshot_path"),
                    ignore_suffixes=args.get("ignore_suffixes"),
                ),
            }
        if tool_name == "verify_snapshot":
            return {
                "ok": True,
                "result": verify_snapshot(
                    target_dir=args["target_dir"],
                    snapshot=args["snapshot"],
                    ignore_suffixes=args.get("ignore_suffixes"),
                ),
            }
        if tool_name == "plan_upgrade":
            return {
                "ok": True,
                "result": plan_upgrade(
                    current_snapshot=args["current_snapshot"],
                    target_snapshot=args["target_snapshot"],
                    locked_paths=args.get("locked_paths"),
                    allow_deletes=bool(args.get("allow_deletes", True)),
                ),
            }
        if tool_name == "apply_rollback":
            return {
                "ok": True,
                "result": apply_rollback(
                    target_dir=args["target_dir"],
                    backup_dir=args["backup_dir"],
                    snapshot=args["snapshot"],
                    prune_extra=bool(args.get("prune_extra", False)),
                    dry_run=bool(args.get("dry_run", False)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin snapshot and atomic rollback manager")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
