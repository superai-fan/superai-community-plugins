"""Pure-Python Rope balanced-tree text buffer with split, concat, slice, and snapshots."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rope-text-buffer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_edits",
        "description": "Apply insert, delete, and replace edits to a Rope buffer and return text plus telemetry.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "default": ""},
                "edits": {"type": "array", "default": []},
                "leaf_size": {"type": "integer", "default": 16},
            },
        },
    },
    {
        "name": "slice_text",
        "description": "Extract [start, end) slices directly from a Rope reporting leaves touched.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "ranges": {"type": "array"},
                "leaf_size": {"type": "integer", "default": 16},
            },
            "required": ["text", "ranges"],
        },
    },
    {
        "name": "split_concat",
        "description": "Split a Rope at index or concatenate text chunks into a balanced Rope.",
        "parameters": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "default": "split"},
                "text": {"type": "string", "default": ""},
                "index": {"type": "integer", "default": 0},
                "chunks": {"type": "array", "default": []},
                "leaf_size": {"type": "integer", "default": 16},
            },
        },
    },
    {
        "name": "undo_redo_replay",
        "description": "Replay insert, delete, snapshot, and restore operations on a persistent-style Rope.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "default": ""},
                "ops": {"type": "array"},
                "leaf_size": {"type": "integer", "default": 16},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "inspect_structure",
        "description": "Inspect Rope height, ideal depth, leaf count, and chunk previews.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "leaf_size": {"type": "integer", "default": 16},
            },
            "required": ["text"],
        },
    },
]


class _RopeNode:
    __slots__ = ("weight", "length", "text", "left", "right")

    def __init__(
        self,
        text: str | None = None,
        left: _RopeNode | None = None,
        right: _RopeNode | None = None,
    ) -> None:
        if text is not None:
            self.text: str | None = text
            self.left = None
            self.right = None
            self.length = len(text)
            self.weight = len(text)
        else:
            self.text = None
            self.left = left
            self.right = right
            l_len = left.length if left is not None else 0
            r_len = right.length if right is not None else 0
            self.weight = l_len
            self.length = l_len + r_len

    @property
    def is_leaf(self) -> bool:
        return self.text is not None


def _build_balanced(chunks: list[str]) -> _RopeNode | None:
    if not chunks:
        return None
    if len(chunks) == 1:
        return _RopeNode(text=chunks[0])
    mid = len(chunks) // 2
    return _RopeNode(left=_build_balanced(chunks[:mid]), right=_build_balanced(chunks[mid:]))


def _chunk_text(text: str, leaf_size: int) -> list[str]:
    if not text:
        return []
    step = max(2, leaf_size)
    return [text[i:i + step] for i in range(0, len(text), step)]


def _concat(left: _RopeNode | None, right: _RopeNode | None) -> _RopeNode | None:
    if left is None:
        return right
    if right is None:
        return left
    return _RopeNode(left=left, right=right)


def _split(node: _RopeNode | None, index: int) -> tuple[_RopeNode | None, _RopeNode | None]:
    if node is None:
        return None, None
    if index <= 0:
        return None, node
    if index >= node.length:
        return node, None
    if node.is_leaf:
        t = node.text or ""
        return _RopeNode(text=t[:index]), _RopeNode(text=t[index:])
    if index < node.weight:
        ll, lr = _split(node.left, index)
        return ll, _concat(lr, node.right)
    if index == node.weight:
        return node.left, node.right
    rl, rr = _split(node.right, index - node.weight)
    return _concat(node.left, rl), rr


def _slice_node(node: _RopeNode | None, start: int, end: int) -> tuple[str, int]:
    if node is None or end <= start or start >= node.length or end <= 0:
        return "", 0
    s = max(0, start)
    e = min(node.length, end)
    if node.is_leaf:
        return (node.text or "")[s:e], 1
    out: list[str] = []
    touched = 0
    if s < node.weight:
        part, t1 = _slice_node(node.left, s, min(e, node.weight))
        out.append(part)
        touched += t1
    if e > node.weight:
        part, t2 = _slice_node(node.right, max(0, s - node.weight), e - node.weight)
        out.append(part)
        touched += t2
    return "".join(out), touched


def _collect_leaves(node: _RopeNode | None) -> list[str]:
    if node is None:
        return []
    if node.is_leaf:
        return [node.text or ""]
    return _collect_leaves(node.left) + _collect_leaves(node.right)


def _to_text(node: _RopeNode | None) -> str:
    return "".join(_collect_leaves(node))


def _rope_stats(node: _RopeNode | None, leaf_size: int) -> dict[str, Any]:
    if node is None:
        return {
            "length": 0,
            "node_count": 0,
            "leaf_count": 0,
            "height": 0,
            "ideal_height": 0,
            "avg_leaf_length": 0.0,
            "needs_rebalance": False,
        }
    nodes = 0
    leaves = 0
    max_h = 0

    def walk(n: _RopeNode | None, depth: int) -> None:
        nonlocal nodes, leaves, max_h
        if n is None:
            return
        nodes += 1
        if depth > max_h:
            max_h = depth
        if n.is_leaf:
            leaves += 1
        else:
            walk(n.left, depth + 1)
            walk(n.right, depth + 1)

    walk(node, 1)
    ideal = max(1, math.ceil(math.log2(max(2, leaves)))) if leaves > 1 else 1
    return {
        "length": node.length,
        "node_count": nodes,
        "leaf_count": leaves,
        "leaf_size": leaf_size,
        "height": max_h,
        "ideal_height": ideal,
        "avg_leaf_length": round(node.length / float(max(1, leaves)), 3),
        "needs_rebalance": max_h > max(3, ideal * 2),
    }


def _rebalance(node: _RopeNode | None, leaf_size: int) -> _RopeNode | None:
    if node is None:
        return None
    return _build_balanced(_chunk_text(_to_text(node), leaf_size))


def _apply_one_edit(root: _RopeNode | None, edit: dict[str, Any], leaf_size: int) -> _RopeNode | None:
    op = str(edit.get("op", "")).lower()
    if op == "insert":
        pos = int(edit["pos"])
        txt = str(edit["text"])
        left, right = _split(root, pos)
        mid = _build_balanced(_chunk_text(txt, leaf_size))
        return _concat(_concat(left, mid), right)
    if op == "delete":
        start, end = int(edit["start"]), int(edit["end"])
        if start > end:
            raise ValueError("delete requires start <= end")
        left, rest = _split(root, start)
        _, right = _split(rest, max(0, end - start))
        return _concat(left, right)
    if op == "replace":
        start, end = int(edit["start"]), int(edit["end"])
        if start > end:
            raise ValueError("replace requires start <= end")
        txt = str(edit["text"])
        left, rest = _split(root, start)
        _, right = _split(rest, max(0, end - start))
        mid = _build_balanced(_chunk_text(txt, leaf_size))
        return _concat(_concat(left, mid), right)
    raise ValueError(f"unsupported edit op: '{op}'")


def _tool_apply_edits(args: dict[str, Any]) -> dict[str, Any]:
    leaf_size = max(2, int(args.get("leaf_size", 16)))
    root = _build_balanced(_chunk_text(str(args.get("text", "")), leaf_size))
    edits = args.get("edits", [])
    if not isinstance(edits, list):
        raise ValueError("edits must be a list")
    for edit in edits:
        root = _apply_one_edit(root, edit, leaf_size)
    stats_before = _rope_stats(root, leaf_size)
    if stats_before["needs_rebalance"]:
        root = _rebalance(root, leaf_size)
    return {
        "edit_count": len(edits),
        "text": _to_text(root),
        "stats": _rope_stats(root, leaf_size),
    }


def _tool_slice_text(args: dict[str, Any]) -> dict[str, Any]:
    leaf_size = max(2, int(args.get("leaf_size", 16)))
    root = _build_balanced(_chunk_text(str(args.get("text", "")), leaf_size))
    ranges = args.get("ranges")
    if not isinstance(ranges, list) or not ranges:
        raise ValueError("ranges must be a non-empty list")
    total_leaves = _rope_stats(root, leaf_size)["leaf_count"]
    out = []
    for rng in ranges:
        s, e = (int(rng[0]), int(rng[1])) if isinstance(rng, list) else (int(rng["start"]), int(rng["end"]))
        text_slice, touched = _slice_node(root, s, e)
        out.append({"start": s, "end": e, "text": text_slice, "leaves_touched": touched, "total_leaves": total_leaves})
    return {"slices": out}


def _tool_split_concat(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode", "split")).lower()
    leaf_size = max(2, int(args.get("leaf_size", 16)))
    if mode == "split":
        root = _build_balanced(_chunk_text(str(args.get("text", "")), leaf_size))
        idx = int(args.get("index", 0))
        left, right = _split(root, idx)
        return {
            "mode": "split",
            "index": idx,
            "left_text": _to_text(left),
            "right_text": _to_text(right),
            "left_stats": _rope_stats(left, leaf_size),
            "right_stats": _rope_stats(right, leaf_size),
        }
    if mode == "concat":
        chunks = [str(c) for c in args.get("chunks", [])]
        if not chunks:
            raise ValueError("chunks must be a non-empty list")
        root: _RopeNode | None = None
        for ch in chunks:
            root = _concat(root, _build_balanced(_chunk_text(ch, leaf_size)))
        root = _rebalance(root, leaf_size)
        return {"mode": "concat", "text": _to_text(root), "stats": _rope_stats(root, leaf_size)}
    raise ValueError("mode must be 'split' or 'concat'")


def _tool_undo_redo_replay(args: dict[str, Any]) -> dict[str, Any]:
    leaf_size = max(2, int(args.get("leaf_size", 16)))
    ops = args.get("ops")
    if not isinstance(ops, list) or not ops:
        raise ValueError("ops must be a non-empty list")
    root = _build_balanced(_chunk_text(str(args.get("text", "")), leaf_size))
    snapshots: dict[str, _RopeNode | None] = {}
    trace = []
    for idx, step in enumerate(ops):
        kind = str(step.get("op", "")).lower()
        if kind == "snapshot":
            name = str(step["name"])
            snapshots[name] = root
            trace.append({"step": idx, "op": "snapshot", "name": name, "length": root.length if root else 0})
        elif kind == "restore":
            name = str(step["name"])
            if name not in snapshots:
                raise ValueError(f"unknown snapshot: {name}")
            root = snapshots[name]
            trace.append({"step": idx, "op": "restore", "name": name, "length": root.length if root else 0})
        else:
            root = _apply_one_edit(root, step, leaf_size)
            trace.append({"step": idx, "op": kind, "length": root.length if root else 0})
    return {"final_text": _to_text(root), "snapshot_names": sorted(snapshots.keys()), "trace": trace}


def _tool_inspect_structure(args: dict[str, Any]) -> dict[str, Any]:
    leaf_size = max(2, int(args.get("leaf_size", 16)))
    root = _build_balanced(_chunk_text(str(args.get("text", "")), leaf_size))
    leaves = _collect_leaves(root)
    return {**_rope_stats(root, leaf_size), "leaf_previews": [lv[:24] for lv in leaves[:20]]}


_HANDLERS = {
    "apply_edits": _tool_apply_edits,
    "slice_text": _tool_slice_text,
    "split_concat": _tool_split_concat,
    "undo_redo_replay": _tool_undo_redo_replay,
    "inspect_structure": _tool_inspect_structure,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rope Balanced Text Buffer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
