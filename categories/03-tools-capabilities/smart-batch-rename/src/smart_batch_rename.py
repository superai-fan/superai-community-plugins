"""Template/regex/counter/date batch file rename planner with collision detection and undo plans."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

PLUGIN_ID = "superai-smart-batch-rename"

_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_batch_rename",
        "description": "Generate a dry-run batch rename plan with collision detection, diff preview, and undo plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of file paths or filenames to plan renames for.",
                },
                "directory": {
                    "type": "string",
                    "description": "Optional directory to read filenames from (non-recursive) when 'files' is omitted.",
                },
                "template": {
                    "type": "string",
                    "default": "{name}{ext}",
                    "description": "Output filename template supporting {name}, {ext}, {index}, {index:03d}, {date}, {parent}.",
                },
                "regex_pattern": {"type": "string", "description": "Optional regex applied to filename stem."},
                "regex_replace": {"type": "string", "default": "", "description": "Replacement string for regex_pattern."},
                "case": {
                    "type": "string",
                    "enum": ["keep", "lower", "upper", "title", "slug"],
                    "default": "keep",
                    "description": "Case transform applied to the stem.",
                },
                "start_index": {"type": "integer", "default": 1, "description": "Starting counter index."},
                "step": {"type": "integer", "default": 1, "description": "Counter increment step."},
                "date": {"type": "string", "description": "Optional date string (YYYY-MM-DD) for deterministic {date}."},
                "sort_files": {"type": "boolean", "default": True, "description": "Sort input files before indexing."},
            },
        },
    },
    {
        "name": "validate_rename_plan",
        "description": "Check an explicit list of source/target rename operations for collisions and invalid names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "target": {"type": "string"},
                        },
                        "required": ["source", "target"],
                    },
                    "description": "Rename operations to validate.",
                },
            },
            "required": ["operations"],
        },
    },
    {
        "name": "build_undo_plan",
        "description": "Invert a validated batch rename plan into a reversible undo plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "target": {"type": "string"},
                        },
                        "required": ["source", "target"],
                    },
                },
            },
            "required": ["operations"],
        },
    },
]


def _transform_case(stem: str, mode: str) -> str:
    if mode == "keep":
        return stem
    if mode == "lower":
        return stem.lower()
    if mode == "upper":
        return stem.upper()
    if mode == "title":
        return stem.title()
    if mode == "slug":
        cleaned = re.sub(r"[\s_]+", "-", stem.strip().lower())
        cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff-]+", "", cleaned)
        cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
        return cleaned or "file"
    raise ValueError(f"Unsupported case mode: {mode!r}")


def _validate_filename(name: str) -> list[str]:
    issues: list[str] = []
    if not name or name in (".", ".."):
        issues.append("Filename is empty or a relative traversal token.")
        return issues
    if _INVALID_CHARS.search(name):
        issues.append(f"Filename contains invalid characters: {name!r}")
    if name.endswith(" ") or name.endswith("."):
        issues.append(f"Filename ends with trailing space or dot: {name!r}")
    stem_upper = PurePosixPath(name).stem.upper()
    if stem_upper in _RESERVED_NAMES:
        issues.append(f"Filename uses reserved OS device name: {stem_upper}")
    if len(name) > 255:
        issues.append(f"Filename exceeds 255 characters ({len(name)}).")
    return issues


def validate_operations(operations: list[dict[str, str]]) -> dict[str, Any]:
    """Validate rename operations for collisions, self-loops, and unsafe names."""
    collisions: list[dict[str, Any]] = []
    invalid_targets: list[dict[str, Any]] = []
    seen_targets: dict[str, list[str]] = {}
    source_set = {op["source"].replace("\\", "/").lower() for op in operations}

    for op in operations:
        src = str(op.get("source", "")).replace("\\", "/")
        tgt = str(op.get("target", "")).replace("\\", "/")
        if not src or not tgt:
            invalid_targets.append({"source": src, "target": tgt, "issues": ["Source and target must be non-empty."]})
            continue
        tgt_path = PurePosixPath(tgt)
        if ".." in tgt_path.parts:
            invalid_targets.append({"source": src, "target": tgt, "issues": ["Parent traversal '..' is disallowed."]})
        issues = _validate_filename(tgt_path.name)
        if issues:
            invalid_targets.append({"source": src, "target": tgt, "issues": issues})
        key = tgt.lower()
        seen_targets.setdefault(key, []).append(src)

    for key, sources in seen_targets.items():
        if len(sources) > 1:
            collisions.append({"type": "duplicate_target", "target": key, "sources": sources})

    overwrite_warnings: list[dict[str, str]] = []
    for op in operations:
        src = str(op.get("source", "")).replace("\\", "/")
        tgt = str(op.get("target", "")).replace("\\", "/")
        if tgt.lower() != src.lower() and tgt.lower() in source_set:
            overwrite_warnings.append({"source": src, "target": tgt, "note": "Target matches another source path."})

    safe = not collisions and not invalid_targets
    return {
        "safe": safe,
        "total_operations": len(operations),
        "changed_count": sum(
            1 for op in operations if str(op["source"]).replace("\\", "/") != str(op["target"]).replace("\\", "/")
        ),
        "collisions": collisions,
        "invalid_targets": invalid_targets,
        "cycle_warnings": overwrite_warnings,
    }


def build_undo_plan(operations: list[dict[str, str]]) -> dict[str, Any]:
    """Produce a reversed undo plan for changed operations."""
    undo_ops: list[dict[str, str]] = []
    for op in reversed(operations):
        src = str(op.get("source", "")).replace("\\", "/")
        tgt = str(op.get("target", "")).replace("\\", "/")
        if src != tgt:
            undo_ops.append({"source": tgt, "target": src})
    return {
        "undo_operations": undo_ops,
        "count": len(undo_ops),
        "validation": validate_operations(undo_ops),
    }


def _collect_files(files: list[str] | None, directory: str | None) -> list[str]:
    if files is not None:
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            raise ValueError("'files' must be a list of strings.")
        return [f.replace("\\", "/") for f in files]
    if directory:
        target_dir = Path(directory)
        if not target_dir.is_dir():
            raise ValueError(f"Directory does not exist or is not a directory: {directory}")
        return [entry.name for entry in target_dir.iterdir() if entry.is_file()]
    raise ValueError("Provide either 'files' or 'directory'.")


def plan_batch_rename(
    files: list[str] | None = None,
    directory: str | None = None,
    template: str = "{name}{ext}",
    regex_pattern: str | None = None,
    regex_replace: str = "",
    case: str = "keep",
    start_index: int = 1,
    step: int = 1,
    date: str | None = None,
    sort_files: bool = True,
) -> dict[str, Any]:
    """Plan batch renames without modifying any file on disk."""
    items = _collect_files(files, directory)
    if sort_files:
        items = sorted(items, key=lambda s: s.lower())
    if step == 0:
        raise ValueError("'step' must be non-zero.")

    compiled = None
    if regex_pattern:
        try:
            compiled = re.compile(regex_pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regex_pattern: {exc}") from exc

    date_str = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    operations: list[dict[str, str]] = []
    diff_lines: list[str] = []

    for offset, raw in enumerate(items):
        p = PurePosixPath(raw)
        stem = p.stem
        ext = p.suffix
        parent = "" if str(p.parent) == "." else p.parent.name
        if compiled is not None:
            stem = compiled.sub(regex_replace, stem)
        stem = _transform_case(stem, case)
        ext_out = ext.lower() if case in ("lower", "slug") else (ext.upper() if case == "upper" else ext)
        idx = start_index + offset * step
        try:
            new_name = template.format(
                name=stem,
                ext=ext_out,
                index=idx,
                date=date_str,
                parent=parent,
            )
        except (KeyError, ValueError, IndexError) as exc:
            raise ValueError(f"Invalid template format: {exc}") from exc
        if str(p.parent) == ".":
            new_path = new_name
        else:
            new_path = str(p.parent / new_name)
        changed = raw != new_path
        operations.append({"source": raw, "target": new_path, "changed": changed})  # type: ignore[dict-item]
        marker = "->" if changed else "=="
        diff_lines.append(f"{raw} {marker} {new_path}")

    validation = validate_operations([{"source": o["source"], "target": o["target"]} for o in operations])
    undo = build_undo_plan([{"source": o["source"], "target": o["target"]} for o in operations])
    return {
        "dry_run": True,
        "template": template,
        "date": date_str,
        "operations": operations,
        "diff": "\n".join(diff_lines),
        "validation": validation,
        "undo_plan": undo["undo_operations"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "plan_batch_rename":
            result = plan_batch_rename(
                files=arguments.get("files"),
                directory=arguments.get("directory"),
                template=str(arguments.get("template", "{name}{ext}")),
                regex_pattern=arguments.get("regex_pattern"),
                regex_replace=str(arguments.get("regex_replace", "")),
                case=str(arguments.get("case", "keep")),
                start_index=int(arguments.get("start_index", 1)),
                step=int(arguments.get("step", 1)),
                date=arguments.get("date"),
                sort_files=bool(arguments.get("sort_files", True)),
            )
            return {"ok": True, "result": result}
        if tool_name == "validate_rename_plan":
            ops = arguments.get("operations")
            if not isinstance(ops, list):
                raise ValueError("'operations' must be a list.")
            return {"ok": True, "result": validate_operations(ops)}
        if tool_name == "build_undo_plan":
            ops = arguments.get("operations")
            if not isinstance(ops, list):
                raise ValueError("'operations' must be a list.")
            return {"ok": True, "result": build_undo_plan(ops)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Smart Batch Rename CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
