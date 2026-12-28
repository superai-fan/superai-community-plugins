"""Rule-driven directory organizer with dry-run plan, execution, and rollback."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-folder-auto-archive"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_archive",
        "description": "Build a dry-run archive plan using extension, date/age, size, and regex rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_dir": {"type": "string"},
                "rules": {"type": "array", "items": {"type": "object"}},
                "now_ts": {"type": "number"},
                "conflict_policy": {"type": "string", "enum": ["rename", "skip"], "default": "rename"},
            },
            "required": ["root_dir", "rules"],
        },
    },
    {
        "name": "execute_archive",
        "description": "Execute a prepared archive plan (dry_run defaults to true) and return a rollback log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_dir": {"type": "string"},
                "plan": {"type": "object"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["root_dir", "plan"],
        },
    },
    {
        "name": "rollback_archive",
        "description": "Reverse file moves recorded in a rollback log within root_dir.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_dir": {"type": "string"},
                "rollback_log": {"type": "array", "items": {"type": "object"}},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["root_dir", "rollback_log"],
        },
    },
]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_resolve_child(root: Path, rel_path: str) -> Path:
    candidate = (root / rel_path).resolve()
    root_resolved = root.resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"Path escapes root_dir: {rel_path!r}") from exc
    return candidate


def _matches_rule(file_path: Path, stat_size: int, mtime: float, rule: dict[str, Any], now_ts: float) -> bool:
    exts = rule.get("extensions")
    if exts is not None:
        normalized_exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts}
        if file_path.suffix.lower() not in normalized_exts:
            return False

    pattern = rule.get("regex")
    if pattern is not None:
        if not re.search(str(pattern), file_path.name):
            return False

    min_size = rule.get("min_size_bytes")
    if min_size is not None and stat_size < int(min_size):
        return False
    max_size = rule.get("max_size_bytes")
    if max_size is not None and stat_size > int(max_size):
        return False

    age_days = max(0.0, (now_ts - mtime) / 86400.0)
    min_age = rule.get("min_age_days")
    if min_age is not None and age_days < float(min_age):
        return False
    max_age = rule.get("max_age_days")
    if max_age is not None and age_days > float(max_age):
        return False

    return True


def _render_target_subdir(template: str, file_path: Path, mtime: float) -> str:
    dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
    ext_name = file_path.suffix.lstrip(".").lower() or "noext"
    rendered = template.format(
        year=f"{dt.year:04d}",
        month=f"{dt.month:02d}",
        day=f"{dt.day:02d}",
        ext=ext_name,
    )
    cleaned = rendered.strip().replace("\\", "/")
    if cleaned.startswith("/") or ".." in Path(cleaned).parts:
        raise ValueError(f"Unsafe target_subdir template result: {cleaned!r}")
    return cleaned


def _dedupe_destination(dest: Path, reserved: set[Path]) -> Path:
    if not dest.exists() and dest not in reserved:
        return dest
    stem, suffix = dest.stem, dest.suffix
    counter = 1
    while True:
        candidate = dest.with_name(f"{stem}_{counter}{suffix}")
        if not candidate.exists() and candidate not in reserved:
            return candidate
        counter += 1


def build_archive_plan(
    root_dir: str,
    rules: list[dict[str, Any]],
    now_ts: float | None = None,
    conflict_policy: str = "rename",
) -> dict[str, Any]:
    root = Path(root_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"root_dir does not exist or is not a directory: {root_dir!r}")
    if not rules:
        raise ValueError("rules must be a non-empty list")
    if conflict_policy not in {"rename", "skip"}:
        raise ValueError(f"Unsupported conflict_policy: {conflict_policy!r}")

    ref_ts = float(now_ts) if now_ts is not None else datetime.now(timezone.utc).timestamp()
    sorted_rules = sorted(
        rules,
        key=lambda r: (int(r.get("priority", 100)), str(r.get("name", ""))),
    )
    actions: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    reserved: set[Path] = set()

    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        st = entry.stat()
        matched_rule: dict[str, Any] | None = None
        for rule in sorted_rules:
            if _matches_rule(entry, st.st_size, st.st_mtime, rule, ref_ts):
                matched_rule = rule
                break
        if matched_rule is None:
            continue

        subdir = _render_target_subdir(str(matched_rule.get("target_subdir", "archive")), entry, st.st_mtime)
        dest_dir = _safe_resolve_child(root, subdir)
        raw_dest = _safe_resolve_child(root, f"{subdir}/{entry.name}")
        if raw_dest == entry.resolve():
            skipped.append({"src": entry.name, "reason": "already_at_target"})
            continue

        if raw_dest.exists() or raw_dest in reserved:
            if conflict_policy == "skip":
                skipped.append({"src": entry.name, "reason": "destination_conflict"})
                continue
            final_dest = _dedupe_destination(raw_dest, reserved)
        else:
            final_dest = raw_dest

        reserved.add(final_dest)
        actions.append(
            {
                "rule": str(matched_rule.get("name", "unnamed")),
                "src": entry.relative_to(root).as_posix(),
                "dst": final_dest.relative_to(root).as_posix(),
                "target_dir": dest_dir.relative_to(root).as_posix(),
                "size_bytes": st.st_size,
                "sha256": _sha256_file(entry),
            }
        )

    return {
        "dry_run": True,
        "conflict_policy": conflict_policy,
        "planned_moves": len(actions),
        "skipped": skipped,
        "actions": actions,
    }


def execute_archive_plan(root_dir: str, plan: dict[str, Any], dry_run: bool = True) -> dict[str, Any]:
    root = Path(root_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"root_dir does not exist or is not a directory: {root_dir!r}")
    actions = plan.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("plan.actions must be a list")

    moved: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for item in actions:
        src_rel = str(item.get("src", ""))
        dst_rel = str(item.get("dst", ""))
        src = _safe_resolve_child(root, src_rel)
        dst = _safe_resolve_child(root, dst_rel)
        if not src.exists():
            errors.append({"src": src_rel, "error": "source_missing"})
            continue
        if dry_run:
            moved.append({"src": src_rel, "dst": dst_rel, "sha256": item.get("sha256"), "status": "would_move"})
            continue
        digest = _sha256_file(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        moved.append({"src": src_rel, "dst": dst_rel, "sha256": digest, "status": "moved"})

    return {
        "dry_run": dry_run,
        "moved_count": len(moved),
        "error_count": len(errors),
        "errors": errors,
        "rollback_log": moved if not dry_run else [],
        "actions": moved,
    }


def rollback_archive_moves(
    root_dir: str,
    rollback_log: list[dict[str, Any]],
    dry_run: bool = False,
) -> dict[str, Any]:
    root = Path(root_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"root_dir does not exist or is not a directory: {root_dir!r}")

    restored: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    for item in reversed(rollback_log):
        src_rel = str(item.get("src", ""))
        dst_rel = str(item.get("dst", ""))
        orig_path = _safe_resolve_child(root, src_rel)
        curr_path = _safe_resolve_child(root, dst_rel)
        if not curr_path.exists():
            errors.append({"dst": dst_rel, "error": "archived_file_missing"})
            continue
        expected_hash = item.get("sha256")
        if expected_hash and _sha256_file(curr_path) != expected_hash:
            errors.append({"dst": dst_rel, "error": "sha256_mismatch"})
            continue
        if orig_path.exists():
            errors.append({"src": src_rel, "error": "original_path_occupied"})
            continue
        if not dry_run:
            orig_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(curr_path), str(orig_path))
        restored.append({"from": dst_rel, "to": src_rel, "status": "would_restore" if dry_run else "restored"})

    return {
        "dry_run": dry_run,
        "restored_count": len(restored),
        "error_count": len(errors),
        "restored": restored,
        "errors": errors,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "plan_archive":
            result = build_archive_plan(
                root_dir=str(args.get("root_dir", "")),
                rules=args.get("rules", []),
                now_ts=args.get("now_ts"),
                conflict_policy=str(args.get("conflict_policy", "rename")),
            )
            return {"ok": True, "result": result}
        if tool_name == "execute_archive":
            result = execute_archive_plan(
                root_dir=str(args.get("root_dir", "")),
                plan=args.get("plan", {}),
                dry_run=bool(args.get("dry_run", True)),
            )
            return {"ok": True, "result": result}
        if tool_name == "rollback_archive":
            result = rollback_archive_moves(
                root_dir=str(args.get("root_dir", "")),
                rollback_log=args.get("rollback_log", []),
                dry_run=bool(args.get("dry_run", False)),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, re.error, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Folder Auto Archive plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
