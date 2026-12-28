#!/usr/bin/env python3
"""SuperAI Timeline Rewind — Clean-room branching conversation timeline, checkpoint diff & rewind engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from typing import Any

PLUGIN_ID = "superai-timeline-rewind"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_checkpoint",
        "description": "Create an immutable turn checkpoint containing a stable state digest and metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turn_index": {"type": "integer"},
                "summary": {"type": "string"},
                "file_digests": {"type": "object"},
                "branch": {"type": "string"},
            },
            "required": ["turn_index", "summary"],
        },
    },
    {
        "name": "plan_timeline_rewind",
        "description": "Compute exact rollback/keep sets when rewinding a timeline to an earlier checkpoint index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checkpoints": {"type": "array"},
                "target_turn": {"type": "integer"},
                "fork_branch": {"type": "string"},
            },
            "required": ["checkpoints", "target_turn"],
        },
    },
    {
        "name": "diff_checkpoints",
        "description": "Compare workspace file digests between two timeline checkpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before_digests": {"type": "object"},
                "after_digests": {"type": "object"},
            },
            "required": ["before_digests", "after_digests"],
        },
    },
]


def create_checkpoint(
    turn_index: int,
    summary: str,
    file_digests: dict[str, str] | None = None,
    branch: str = "main",
) -> dict[str, Any]:
    digests = {str(k): str(v) for k, v in sorted((file_digests or {}).items())}
    raw = json.dumps({"turn": int(turn_index), "branch": branch, "summary": summary, "digests": digests}, sort_keys=True)
    cp_id = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return {
        "ok": True,
        "checkpoint": {
            "id": cp_id,
            "turn_index": int(turn_index),
            "branch": branch.strip() or "main",
            "summary": summary.strip()[:200],
            "file_digests": digests,
            "created_at": round(time.time(), 2),
        },
    }


def plan_timeline_rewind(
    checkpoints: list[dict[str, Any]],
    target_turn: int,
    fork_branch: str = "",
) -> dict[str, Any]:
    if not isinstance(checkpoints, list) or not checkpoints:
        return {"ok": False, "error": "checkpoints must be a non-empty list"}
    ordered = sorted(checkpoints, key=lambda c: int(c.get("turn_index", 0)))
    target = int(target_turn)
    kept = [c for c in ordered if int(c.get("turn_index", 0)) <= target]
    reverted = [c for c in ordered if int(c.get("turn_index", 0)) > target]
    if not kept:
        return {"ok": False, "error": f"No checkpoint found at or before turn {target}"}
    anchor = kept[-1]
    return {
        "ok": True,
        "anchor_checkpoint_id": anchor.get("id"),
        "anchor_turn": anchor.get("turn_index"),
        "new_branch": fork_branch.strip() or f"rewind-t{anchor.get('turn_index')}",
        "kept_count": len(kept),
        "reverted_count": len(reverted),
        "reverted_turns": [c.get("turn_index") for c in reverted],
    }


def diff_checkpoints(before_digests: dict[str, str], after_digests: dict[str, str]) -> dict[str, Any]:
    b_keys = set(before_digests.keys())
    a_keys = set(after_digests.keys())
    added = sorted(a_keys - b_keys)
    removed = sorted(b_keys - a_keys)
    modified = sorted(k for k in (a_keys & b_keys) if before_digests[k] != after_digests[k])
    return {
        "ok": True,
        "added": added,
        "removed": removed,
        "modified": modified,
        "total_changes": len(added) + len(removed) + len(modified),
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "create_checkpoint": create_checkpoint,
        "plan_timeline_rewind": plan_timeline_rewind,
        "diff_checkpoints": diff_checkpoints,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Timeline Rewind Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
