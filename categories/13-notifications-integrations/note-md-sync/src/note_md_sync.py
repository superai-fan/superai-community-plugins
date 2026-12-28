#!/usr/bin/env python3
"""Note Markdown Sync - two-way sync planner, wiki-link normalizer, 3-way resolver."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

PLUGIN_ID = "superai-note-md-sync"

WIKILINK_RE = re.compile(r"\[\[([^\[\]|]+?)(?:\|([^\[\]]+?))?\]\]")
INLINE_TAG_RE = re.compile(r"(?<!\S)#([A-Za-z0-9_\-/\u4e00-\u9fff]+)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_sync",
        "description": "Compute a two-way Markdown sync plan from local/remote directories or in-memory snapshots and an optional base hash map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_dir": {"type": "string"},
                "remote_dir": {"type": "string"},
                "local_notes": {"type": "object"},
                "remote_notes": {"type": "object"},
                "base_hashes": {"type": "object"},
                "normalize_links": {"type": "boolean"},
            },
        },
    },
    {
        "name": "normalize_markdown",
        "description": "Parse frontmatter, normalize wiki links, extract tags/links, and compute canonical SHA-256 hash.",
        "inputSchema": {
            "type": "object",
            "required": ["content"],
            "properties": {
                "content": {"type": "string"},
                "lowercase_links": {"type": "boolean"},
            },
        },
    },
    {
        "name": "resolve_conflict",
        "description": "Resolve a 3-way Markdown note conflict across base, local, and remote versions.",
        "inputSchema": {
            "type": "object",
            "required": ["base", "local", "remote"],
            "properties": {
                "base": {"type": "string"},
                "local": {"type": "string"},
                "remote": {"type": "string"},
                "strategy": {
                    "type": "string",
                    "enum": ["ours", "theirs", "union_frontmatter", "markers"],
                },
            },
        },
    },
]


def _canonical_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(_canonical_text(text).encode("utf-8")).hexdigest()


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    normalized = _canonical_text(text)
    if not normalized.startswith("---\n"):
        return {}, normalized
    end_idx = normalized.find("\n---", 4)
    if end_idx == -1:
        return {}, normalized
    after_delim = end_idx + 4
    if after_delim < len(normalized) and normalized[after_delim] == "\n":
        body = normalized[after_delim + 1 :]
    elif after_delim == len(normalized):
        body = ""
    else:
        return {}, normalized

    meta: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in normalized[4:end_idx].split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- ") and current_list_key is not None:
            item = line[2:].strip().strip("\"'")
            meta.setdefault(current_list_key, []).append(item)
            continue
        if ":" not in line:
            current_list_key = None
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if not val:
            meta[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            items = [p.strip().strip("\"'") for p in val[1:-1].split(",") if p.strip()]
            meta[key] = items
            current_list_key = None
        else:
            meta[key] = val.strip("\"'")
            current_list_key = None
    return meta, body


def _dump_frontmatter(meta: dict[str, Any], body: str) -> str:
    if not meta:
        return body
    lines = ["---"]
    for key in sorted(meta.keys()):
        val = meta[key]
        if isinstance(val, list):
            formatted = ", ".join(str(x) for x in val)
            lines.append(f"{key}: [{formatted}]")
        else:
            lines.append(f"{key}: {val}")
    lines.append("---")
    return "\n".join(lines) + ("\n" + body if body else "")


def _normalize_wikilinks(body: str, lowercase_links: bool = False) -> tuple[str, list[dict[str, str]]]:
    links: list[dict[str, str]] = []

    def _repl(match: re.Match[str]) -> str:
        raw_target = re.sub(r"\s+", " ", match.group(1).strip())
        if lowercase_links:
            target = raw_target.replace(" ", "-").lower()
        else:
            target = raw_target
        alias = re.sub(r"\s+", " ", match.group(2).strip()) if match.group(2) else ""
        links.append({"target": target, "alias": alias})
        if alias and alias != target:
            return f"[[{target}|{alias}]]"
        return f"[[{target}]]"

    return WIKILINK_RE.sub(_repl, body), links


def normalize_markdown(arguments: dict[str, Any]) -> dict[str, Any]:
    content = arguments.get("content")
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    lowercase_links = bool(arguments.get("lowercase_links", False))
    meta, body = _parse_frontmatter(content)
    norm_body, links = _normalize_wikilinks(body, lowercase_links=lowercase_links)
    tags: list[str] = []
    fm_tags = meta.get("tags")
    if isinstance(fm_tags, list):
        tags.extend(str(t).strip() for t in fm_tags if str(t).strip())
    elif isinstance(fm_tags, str) and fm_tags.strip():
        tags.extend(t.strip() for t in fm_tags.split(",") if t.strip())
    for tag in INLINE_TAG_RE.findall(norm_body):
        if tag not in tags:
            tags.append(tag)
    normalized_text = _dump_frontmatter(meta, norm_body)
    return {
        "frontmatter": meta,
        "tags": sorted(set(tags)),
        "wikilinks": links,
        "normalized_content": normalized_text,
        "sha256": _sha256_text(normalized_text),
        "raw_sha256": _sha256_text(content),
    }


def _load_tree_hashes(
    dir_path: str | None,
    notes_map: dict[str, Any] | None,
    normalize_links: bool,
) -> dict[str, str]:
    result: dict[str, str] = {}
    if notes_map is not None:
        if not isinstance(notes_map, dict):
            raise ValueError("notes map must be an object mapping relative path to content")
        for rel, content in sorted(notes_map.items()):
            norm_rel = str(rel).replace("\\", "/").lstrip("/")
            text = str(content)
            if normalize_links:
                text = normalize_markdown({"content": text})["normalized_content"]
            result[norm_rel] = _sha256_text(text)
        return result

    if not dir_path:
        raise ValueError("Provide either *_dir or *_notes for both local and remote sides")
    root = Path(dir_path)
    if not root.is_dir():
        raise ValueError(f"Directory does not exist: {dir_path}")
    for path in sorted(root.rglob("*.md")):
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        if normalize_links:
            text = normalize_markdown({"content": text})["normalized_content"]
        result[rel] = _sha256_text(text)
    return result


def plan_sync(arguments: dict[str, Any]) -> dict[str, Any]:
    normalize_links = bool(arguments.get("normalize_links", True))
    local_hashes = _load_tree_hashes(
        arguments.get("local_dir"),
        arguments.get("local_notes"),
        normalize_links,
    )
    remote_hashes = _load_tree_hashes(
        arguments.get("remote_dir"),
        arguments.get("remote_notes"),
        normalize_links,
    )
    base_hashes = arguments.get("base_hashes") or {}
    if not isinstance(base_hashes, dict):
        raise ValueError("base_hashes must be an object")

    all_paths = sorted(set(local_hashes) | set(remote_hashes) | set(base_hashes))
    actions: list[dict[str, Any]] = []
    summary: dict[str, int] = {}

    for rel in all_paths:
        lh = local_hashes.get(rel)
        rh = remote_hashes.get(rel)
        bh = base_hashes.get(rel)
        if lh == rh:
            action = "skip"
            reason = "local and remote match"
        elif bh is None:
            if lh is not None and rh is None:
                action = "push"
                reason = "new local note"
            elif rh is not None and lh is None:
                action = "pull"
                reason = "new remote note"
            else:
                action = "conflict"
                reason = "both sides added with different content"
        else:
            local_changed = lh != bh
            remote_changed = rh != bh
            if local_changed and not remote_changed:
                action = "delete_remote" if lh is None else "push"
                reason = "changed only on local"
            elif remote_changed and not local_changed:
                action = "delete_local" if rh is None else "pull"
                reason = "changed only on remote"
            else:
                action = "conflict"
                reason = "changed on both sides since base"

        summary[action] = summary.get(action, 0) + 1
        actions.append({
            "path": rel,
            "action": action,
            "reason": reason,
            "local_hash": lh,
            "remote_hash": rh,
            "base_hash": bh,
        })

    return {
        "total_paths": len(all_paths),
        "conflict_count": summary.get("conflict", 0),
        "summary": summary,
        "actions": actions,
    }


def _merge_frontmatter(
    base_meta: dict[str, Any],
    local_meta: dict[str, Any],
    remote_meta: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    merged: dict[str, Any] = {}
    conflicts: list[str] = []
    for key in sorted(set(base_meta) | set(local_meta) | set(remote_meta)):
        bv = base_meta.get(key)
        lv = local_meta.get(key)
        rv = remote_meta.get(key)
        if lv == rv:
            if lv is not None:
                merged[key] = lv
        elif lv == bv:
            if rv is not None:
                merged[key] = rv
        elif rv == bv:
            if lv is not None:
                merged[key] = lv
        elif isinstance(lv, list) and isinstance(rv, list):
            merged[key] = sorted(set(str(x) for x in lv + rv))
        else:
            merged[key] = lv if lv is not None else rv
            conflicts.append(key)
    return merged, conflicts


def resolve_conflict(arguments: dict[str, Any]) -> dict[str, Any]:
    base = arguments.get("base")
    local = arguments.get("local")
    remote = arguments.get("remote")
    if not all(isinstance(x, str) for x in (base, local, remote)):
        raise ValueError("base, local, and remote must all be strings")

    strategy = str(arguments.get("strategy", "union_frontmatter")).strip().lower()
    if strategy not in ("ours", "theirs", "union_frontmatter", "markers"):
        raise ValueError(f"Unsupported strategy: {strategy!r}")

    base_meta, base_body = _parse_frontmatter(base)
    local_meta, local_body = _parse_frontmatter(local)
    remote_meta, remote_body = _parse_frontmatter(remote)

    fm_conflicts: list[str] = []
    body_conflict = False

    if strategy == "ours":
        merged_content = _canonical_text(local)
    elif strategy == "theirs":
        merged_content = _canonical_text(remote)
    else:
        merged_meta, fm_conflicts = _merge_frontmatter(base_meta, local_meta, remote_meta)
        if local_body == remote_body:
            merged_body = local_body
        elif local_body == base_body:
            merged_body = remote_body
        elif remote_body == base_body:
            merged_body = local_body
        else:
            body_conflict = True
            diff_lines = list(
                difflib.unified_diff(
                    local_body.splitlines(),
                    remote_body.splitlines(),
                    fromfile="local",
                    tofile="remote",
                    lineterm="",
                )
            )
            if strategy == "markers":
                merged_body = (
                    "<<<<<<< local\n"
                    f"{local_body.rstrip()}\n"
                    "=======\n"
                    f"{remote_body.rstrip()}\n"
                    ">>>>>>> remote\n"
                )
            else:
                merged_body = local_body.rstrip() + "\n\n<!-- remote-diff\n" + "\n".join(diff_lines) + "\n-->\n"
        merged_content = _dump_frontmatter(merged_meta, merged_body)

    return {
        "strategy": strategy,
        "has_unresolved_conflicts": body_conflict or bool(fm_conflicts),
        "frontmatter_conflicts": fm_conflicts,
        "body_conflict": body_conflict,
        "merged_sha256": _sha256_text(merged_content),
        "merged_content": merged_content,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "plan_sync":
            return {"ok": True, "result": plan_sync(arguments)}
        if tool_name == "normalize_markdown":
            return {"ok": True, "result": normalize_markdown(arguments)}
        if tool_name == "resolve_conflict":
            return {"ok": True, "result": resolve_conflict(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Note Markdown Sync CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    result = handle_tool(args.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
