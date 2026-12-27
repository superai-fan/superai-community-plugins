"""Tree-structured conversation branch manager with checkpointing, diff, and safe rewind."""

from __future__ import annotations

import argparse
import hashlib
import json
from typing import Any

PLUGIN_ID = "superai-chat-branch-rewind"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_branch_ops",
        "description": "Apply append, checkpoint, branch, and checkout operations to a conversation tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "ops": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of ops: append, checkpoint, branch, checkout.",
                },
            },
            "required": ["ops"],
        },
    },
    {
        "name": "diff_branches",
        "description": "Compute lowest common ancestor and diverged messages between two branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "branch_a": {"type": "string"},
                "branch_b": {"type": "string"},
            },
            "required": ["tree", "branch_a", "branch_b"],
        },
    },
    {
        "name": "rewind_to_checkpoint",
        "description": "Safely rewind a branch to a named checkpoint or node ID, creating a backup branch first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "target": {"type": "string", "description": "Checkpoint name or node ID."},
                "branch": {"type": "string"},
                "create_backup": {"type": "boolean", "default": True},
                "backup_name": {"type": "string"},
            },
            "required": ["tree", "target"],
        },
    },
]


def _new_tree() -> dict[str, Any]:
    return {
        "nodes": {},
        "branches": {"main": None},
        "checkpoints": {},
        "active_branch": "main",
        "seq": 0,
    }


def _clone_tree(tree: Any) -> dict[str, Any]:
    if tree is None:
        return _new_tree()
    if not isinstance(tree, dict):
        raise ValueError("'tree' must be an object")
    copied = {
        "nodes": {k: dict(v) for k, v in dict(tree.get("nodes", {})).items()},
        "branches": dict(tree.get("branches", {"main": None})),
        "checkpoints": dict(tree.get("checkpoints", {})),
        "active_branch": str(tree.get("active_branch", "main")),
        "seq": int(tree.get("seq", len(tree.get("nodes", {})))),
    }
    if copied["active_branch"] not in copied["branches"]:
        raise ValueError(f"Active branch not found: {copied['active_branch']}")
    return copied


def _node_digest(parent_hash: str, role: str, content: str, node_id: str) -> str:
    payload = f"{parent_hash}|{node_id}|{role}|{content}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def _path_to_root(tree: dict[str, Any], head_id: str | None) -> list[dict[str, Any]]:
    path: list[dict[str, Any]] = []
    seen: set[str] = set()
    cur = head_id
    while cur is not None:
        if cur in seen:
            raise ValueError(f"Cycle detected at node {cur}")
        seen.add(cur)
        node = tree["nodes"].get(cur)
        if node is None:
            raise ValueError(f"Missing node reference: {cur}")
        path.append(node)
        cur = node.get("parent_id")
    path.reverse()
    return path


def _resolve_target(tree: dict[str, Any], target: str) -> str:
    if target in tree["checkpoints"]:
        return str(tree["checkpoints"][target])
    if target in tree["nodes"]:
        return target
    raise ValueError(f"Unknown checkpoint or node ID: {target}")


def _apply_branch_ops(args: dict[str, Any]) -> dict[str, Any]:
    tree = _clone_tree(args.get("tree"))
    ops = args.get("ops")
    if not isinstance(ops, list):
        raise ValueError("'ops' must be a list of operation objects")

    events: list[dict[str, Any]] = []
    for idx, item in enumerate(ops):
        if not isinstance(item, dict):
            raise ValueError(f"Operation at index {idx} must be an object")
        op = str(item.get("op", "")).strip().lower()

        if op == "append":
            role = str(item.get("role", "")).strip().lower()
            content = str(item.get("content", ""))
            if not role:
                raise ValueError(f"append op at index {idx} requires 'role'")
            branch = str(item.get("branch", tree["active_branch"]))
            if branch not in tree["branches"]:
                raise ValueError(f"Branch not found: {branch}")
            parent_id = tree["branches"][branch]
            parent_hash = tree["nodes"][parent_id]["hash"] if parent_id else "ROOT"
            tree["seq"] += 1
            node_id = f"n{tree['seq']}"
            node_hash = _node_digest(parent_hash, role, content, node_id)
            tree["nodes"][node_id] = {
                "id": node_id,
                "parent_id": parent_id,
                "role": role,
                "content": content,
                "hash": node_hash,
            }
            tree["branches"][branch] = node_id
            events.append({"op": "append", "branch": branch, "node_id": node_id, "hash": node_hash})

        elif op == "checkpoint":
            name = str(item.get("name", "")).strip()
            if not name:
                raise ValueError(f"checkpoint op at index {idx} requires non-empty 'name'")
            branch = str(item.get("branch", tree["active_branch"]))
            if branch not in tree["branches"]:
                raise ValueError(f"Branch not found: {branch}")
            head = tree["branches"][branch]
            if head is None:
                raise ValueError(f"Cannot checkpoint empty branch: {branch}")
            tree["checkpoints"][name] = head
            events.append({"op": "checkpoint", "name": name, "node_id": head, "hash": tree["nodes"][head]["hash"]})

        elif op == "branch":
            name = str(item.get("name", "")).strip()
            if not name:
                raise ValueError(f"branch op at index {idx} requires non-empty 'name'")
            if name in tree["branches"]:
                raise ValueError(f"Branch already exists: {name}")
            from_ref = item.get("from")
            if from_ref is None:
                base_node = tree["branches"][tree["active_branch"]]
            elif from_ref in tree["branches"]:
                base_node = tree["branches"][str(from_ref)]
            else:
                base_node = _resolve_target(tree, str(from_ref))
            tree["branches"][name] = base_node
            if item.get("checkout", False):
                tree["active_branch"] = name
            events.append({"op": "branch", "name": name, "base_node": base_node})

        elif op == "checkout":
            name = str(item.get("name", "")).strip()
            if name not in tree["branches"]:
                raise ValueError(f"Branch not found: {name}")
            tree["active_branch"] = name
            events.append({"op": "checkout", "name": name})

        else:
            raise ValueError(f"Unsupported op at index {idx}: {op}")

    active_path = _path_to_root(tree, tree["branches"][tree["active_branch"]])
    return {
        "tree": tree,
        "events": events,
        "active_branch": tree["active_branch"],
        "active_messages": [{"id": n["id"], "role": n["role"], "content": n["content"]} for n in active_path],
        "branch_count": len(tree["branches"]),
        "checkpoint_count": len(tree["checkpoints"]),
    }


def _diff_branches(args: dict[str, Any]) -> dict[str, Any]:
    tree = _clone_tree(args.get("tree"))
    branch_a = str(args.get("branch_a", "")).strip()
    branch_b = str(args.get("branch_b", "")).strip()
    if branch_a not in tree["branches"]:
        raise ValueError(f"Branch not found: {branch_a}")
    if branch_b not in tree["branches"]:
        raise ValueError(f"Branch not found: {branch_b}")

    path_a = _path_to_root(tree, tree["branches"][branch_a])
    path_b = _path_to_root(tree, tree["branches"][branch_b])

    common_len = 0
    for na, nb in zip(path_a, path_b):
        if na["id"] == nb["id"]:
            common_len += 1
        else:
            break

    lca_id = path_a[common_len - 1]["id"] if common_len > 0 else None
    only_a = [{"id": n["id"], "role": n["role"], "content": n["content"]} for n in path_a[common_len:]]
    only_b = [{"id": n["id"], "role": n["role"], "content": n["content"]} for n in path_b[common_len:]]
    return {
        "branch_a": branch_a,
        "branch_b": branch_b,
        "common_ancestor": lca_id,
        "shared_depth": common_len,
        "only_in_a": only_a,
        "only_in_b": only_b,
        "identical": len(only_a) == 0 and len(only_b) == 0,
    }


def _rewind_to_checkpoint(args: dict[str, Any]) -> dict[str, Any]:
    tree = _clone_tree(args.get("tree"))
    target = str(args.get("target", "")).strip()
    if not target:
        raise ValueError("'target' checkpoint or node ID is required")
    branch = str(args.get("branch", tree["active_branch"])).strip()
    if branch not in tree["branches"]:
        raise ValueError(f"Branch not found: {branch}")

    target_node = _resolve_target(tree, target)
    prev_head = tree["branches"][branch]
    prev_path = _path_to_root(tree, prev_head)
    target_path = _path_to_root(tree, target_node)
    target_ids = {n["id"] for n in target_path}
    rolled_back = [{"id": n["id"], "role": n["role"], "content": n["content"]} for n in prev_path if n["id"] not in target_ids]

    backup_branch = None
    if bool(args.get("create_backup", True)) and prev_head != target_node:
        candidate = str(args.get("backup_name", "")).strip() or f"backup-{branch}-{prev_head or 'empty'}"
        suffix = 1
        backup_branch = candidate
        while backup_branch in tree["branches"]:
            suffix += 1
            backup_branch = f"{candidate}-{suffix}"
        tree["branches"][backup_branch] = prev_head

    tree["branches"][branch] = target_node
    tree["active_branch"] = branch
    return {
        "tree": tree,
        "branch": branch,
        "previous_head": prev_head,
        "new_head": target_node,
        "backup_branch": backup_branch,
        "rolled_back_count": len(rolled_back),
        "rolled_back_messages": rolled_back,
        "active_messages": [{"id": n["id"], "role": n["role"], "content": n["content"]} for n in target_path],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "apply_branch_ops":
            return {"ok": True, "result": _apply_branch_ops(args)}
        if tool_name == "diff_branches":
            return {"ok": True, "result": _diff_branches(args)}
        if tool_name == "rewind_to_checkpoint":
            return {"ok": True, "result": _rewind_to_checkpoint(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Branch Rewind MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(parsed.tool, arguments)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
