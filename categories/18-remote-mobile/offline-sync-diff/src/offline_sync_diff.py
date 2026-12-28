"""Client-server JSON snapshot diff, patch, and three-way reconciler (pure stdlib)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-offline-sync-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_json_patch",
        "description": "Compute minimal RFC-6902-style JSON Patch operations between two snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_snapshot": {"description": "Source/client JSON value."},
                "server_snapshot": {"description": "Target/server JSON value."},
                "ignore_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "JSON Pointer prefixes to ignore.",
                },
            },
            "required": ["client_snapshot", "server_snapshot"],
        },
    },
    {
        "name": "apply_json_patch",
        "description": "Apply a JSON Patch list safely and verify an optional post-hash.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {"description": "Starting JSON value."},
                "patch": {"type": "array", "items": {"type": "object"}},
                "expected_post_hash": {"type": "string"},
            },
            "required": ["snapshot", "patch"],
        },
    },
    {
        "name": "reconcile_three_way",
        "description": "Perform three-way merge between base, client, and server snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_snapshot": {"description": "Common ancestor JSON value."},
                "client_snapshot": {"description": "Client branch JSON value."},
                "server_snapshot": {"description": "Server branch JSON value."},
                "conflict_strategy": {"type": "string", "enum": ["manual", "server_wins", "client_wins"]},
            },
            "required": ["base_snapshot", "client_snapshot", "server_snapshot"],
        },
    },
    {
        "name": "canonical_snapshot_hash",
        "description": "Compute canonical SHA-256 hash and structural metrics for a JSON snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {"description": "JSON value to hash."},
            },
            "required": ["snapshot"],
        },
    },
]


def _escape_ptr(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def _unescape_ptr(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _parse_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError(f"Invalid JSON Pointer: {pointer}")
    return [_unescape_ptr(part) for part in pointer[1:].split("/")]


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_value(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _struct_stats(value: Any, depth: int = 0) -> tuple[int, int, int]:
    if isinstance(value, dict):
        nodes = 1
        leaves = 0
        max_d = depth
        for v in value.values():
            cn, cl, cd = _struct_stats(v, depth + 1)
            nodes += cn
            leaves += cl
            max_d = max(max_d, cd)
        return nodes, leaves, max_d
    if isinstance(value, list):
        nodes = 1
        leaves = 0
        max_d = depth
        for v in value:
            cn, cl, cd = _struct_stats(v, depth + 1)
            nodes += cn
            leaves += cl
            max_d = max(max_d, cd)
        return nodes, leaves, max_d
    return 1, 1, depth


def canonical_snapshot_hash(snapshot: Any) -> dict[str, Any]:
    """Compute canonical SHA-256 hash and structural metrics for a snapshot."""
    canon = _canonical_json(snapshot)
    digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    nodes, leaves, max_depth = _struct_stats(snapshot)
    return {
        "plugin_id": PLUGIN_ID,
        "sha256": digest,
        "canonical_bytes": len(canon.encode("utf-8")),
        "node_count": nodes,
        "leaf_count": leaves,
        "max_depth": max_depth,
    }


def _values_equal(a: Any, b: Any) -> bool:
    return type(a) is type(b) and _canonical_json(a) == _canonical_json(b)


def _is_ignored(path: str, ignore_prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p + "/") for p in ignore_prefixes)


def _diff_recursive(
    src: Any,
    dst: Any,
    path: str,
    ignore_prefixes: tuple[str, ...],
    ops: list[dict[str, Any]],
) -> None:
    if path and _is_ignored(path, ignore_prefixes):
        return
    if _values_equal(src, dst):
        return

    if isinstance(src, dict) and isinstance(dst, dict):
        for key in sorted(src.keys()):
            if key not in dst:
                child = f"{path}/{_escape_ptr(key)}"
                if not _is_ignored(child, ignore_prefixes):
                    ops.append({"op": "remove", "path": child})
        for key in sorted(dst.keys()):
            child = f"{path}/{_escape_ptr(key)}"
            if key not in src:
                if not _is_ignored(child, ignore_prefixes):
                    ops.append({"op": "add", "path": child, "value": copy.deepcopy(dst[key])})
            else:
                _diff_recursive(src[key], dst[key], child, ignore_prefixes, ops)
        return

    if isinstance(src, list) and isinstance(dst, list):
        common = min(len(src), len(dst))
        for idx in range(common):
            _diff_recursive(src[idx], dst[idx], f"{path}/{idx}", ignore_prefixes, ops)
        if len(src) > len(dst):
            for idx in range(len(src) - 1, len(dst) - 1, -1):
                child = f"{path}/{idx}"
                if not _is_ignored(child, ignore_prefixes):
                    ops.append({"op": "remove", "path": child})
        elif len(dst) > len(src):
            for idx in range(len(src), len(dst)):
                child = f"{path}/{idx}"
                if not _is_ignored(child, ignore_prefixes):
                    ops.append({"op": "add", "path": child, "value": copy.deepcopy(dst[idx])})
        return

    ops.append({"op": "replace", "path": path, "value": copy.deepcopy(dst)})


def compute_json_patch(
    client_snapshot: Any,
    server_snapshot: Any,
    ignore_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Compute minimal RFC-6902-style JSON Patch delta from client to server state."""
    prefixes = tuple(str(p).rstrip("/") for p in (ignore_paths or []) if str(p))
    ops: list[dict[str, Any]] = []
    _diff_recursive(client_snapshot, server_snapshot, "", prefixes, ops)
    op_counts = {"add": 0, "replace": 0, "remove": 0}
    for op in ops:
        op_counts[op["op"]] += 1

    return {
        "plugin_id": PLUGIN_ID,
        "patch": ops,
        "op_count": len(ops),
        "op_counts": op_counts,
        "pre_hash": _sha256_value(client_snapshot),
        "post_hash": _sha256_value(server_snapshot),
        "in_sync": len(ops) == 0,
    }


def _apply_single_op(doc: Any, op: dict[str, Any], idx: int) -> Any:
    if not isinstance(op, dict):
        raise ValueError(f"patch[{idx}] must be an object")
    kind = op.get("op")
    path = op.get("path")
    if kind not in {"add", "replace", "remove"}:
        raise ValueError(f"patch[{idx}] unsupported op: {kind}")
    tokens = _parse_pointer(path)
    if not tokens:
        if kind == "remove":
            raise ValueError("Cannot remove root document")
        if "value" not in op:
            raise ValueError(f"patch[{idx}] missing value")
        return copy.deepcopy(op["value"])

    parent = doc
    for step in tokens[:-1]:
        if isinstance(parent, dict):
            if step not in parent:
                raise ValueError(f"patch[{idx}] missing parent key: {step}")
            parent = parent[step]
        elif isinstance(parent, list):
            pos = int(step)
            parent = parent[pos]
        else:
            raise ValueError(f"patch[{idx}] cannot traverse non-container at {step}")

    leaf = tokens[-1]
    if isinstance(parent, dict):
        if kind == "add":
            if "value" not in op:
                raise ValueError(f"patch[{idx}] missing value")
            parent[leaf] = copy.deepcopy(op["value"])
        elif kind == "replace":
            if leaf not in parent or "value" not in op:
                raise ValueError(f"patch[{idx}] invalid replace at {path}")
            parent[leaf] = copy.deepcopy(op["value"])
        else:
            if leaf not in parent:
                raise ValueError(f"patch[{idx}] missing key to remove: {path}")
            del parent[leaf]
    elif isinstance(parent, list):
        if kind == "add":
            if "value" not in op:
                raise ValueError(f"patch[{idx}] missing value")
            if leaf == "-":
                parent.append(copy.deepcopy(op["value"]))
            else:
                pos = int(leaf)
                if pos < 0 or pos > len(parent):
                    raise ValueError(f"patch[{idx}] list index out of range: {pos}")
                parent.insert(pos, copy.deepcopy(op["value"]))
        elif kind == "replace":
            pos = int(leaf)
            if pos < 0 or pos >= len(parent) or "value" not in op:
                raise ValueError(f"patch[{idx}] invalid list replace at {path}")
            parent[pos] = copy.deepcopy(op["value"])
        else:
            pos = int(leaf)
            if pos < 0 or pos >= len(parent):
                raise ValueError(f"patch[{idx}] list index out of range: {pos}")
            del parent[pos]
    else:
        raise ValueError(f"patch[{idx}] target parent is not a container")
    return doc


def apply_json_patch(
    snapshot: Any,
    patch: list[dict[str, Any]],
    expected_post_hash: str | None = None,
) -> dict[str, Any]:
    """Apply JSON Patch operations to a deep copy and optionally verify SHA-256 post-hash."""
    if not isinstance(patch, list):
        raise ValueError("patch must be a list")
    working = copy.deepcopy(snapshot)
    for idx, op in enumerate(patch):
        working = _apply_single_op(working, op, idx)

    post_hash = _sha256_value(working)
    hash_verified = True if expected_post_hash is None else (post_hash == expected_post_hash.strip().lower())
    return {
        "plugin_id": PLUGIN_ID,
        "applied_ops": len(patch),
        "result": working,
        "post_hash": post_hash,
        "hash_verified": hash_verified,
    }


def _three_way_merge(
    base: Any,
    client: Any,
    server: Any,
    path: str,
    strategy: str,
    conflicts: list[dict[str, Any]],
) -> Any:
    if _values_equal(client, server):
        return copy.deepcopy(client)
    if _values_equal(base, client):
        return copy.deepcopy(server)
    if _values_equal(base, server):
        return copy.deepcopy(client)

    if isinstance(base, dict) and isinstance(client, dict) and isinstance(server, dict):
        merged: dict[str, Any] = {}
        all_keys = sorted(set(base.keys()) | set(client.keys()) | set(server.keys()))
        _missing = object()
        for key in all_keys:
            bval = base.get(key, _missing)
            cval = client.get(key, _missing)
            sval = server.get(key, _missing)
            child_path = f"{path}/{_escape_ptr(key)}"
            if cval is _missing and sval is _missing:
                continue
            if bval is _missing:
                if cval is _missing:
                    merged[key] = copy.deepcopy(sval)
                elif sval is _missing:
                    merged[key] = copy.deepcopy(cval)
                elif _values_equal(cval, sval):
                    merged[key] = copy.deepcopy(cval)
                else:
                    conflicts.append({
                        "path": child_path,
                        "type": "add_add_conflict",
                        "client_value": copy.deepcopy(cval),
                        "server_value": copy.deepcopy(sval),
                    })
                    merged[key] = copy.deepcopy(sval if strategy in {"manual", "server_wins"} else cval)
            elif cval is _missing:
                if _values_equal(bval, sval):
                    continue
                conflicts.append({
                    "path": child_path,
                    "type": "delete_modify_conflict",
                    "base_value": copy.deepcopy(bval),
                    "client_value": None,
                    "server_value": copy.deepcopy(sval),
                })
                if strategy in {"manual", "server_wins"}:
                    merged[key] = copy.deepcopy(sval)
            elif sval is _missing:
                if _values_equal(bval, cval):
                    continue
                conflicts.append({
                    "path": child_path,
                    "type": "modify_delete_conflict",
                    "base_value": copy.deepcopy(bval),
                    "client_value": copy.deepcopy(cval),
                    "server_value": None,
                })
                if strategy == "client_wins":
                    merged[key] = copy.deepcopy(cval)
            else:
                merged[key] = _three_way_merge(bval, cval, sval, child_path, strategy, conflicts)
        return merged

    conflicts.append({
        "path": path or "/",
        "type": "value_conflict",
        "base_value": copy.deepcopy(base),
        "client_value": copy.deepcopy(client),
        "server_value": copy.deepcopy(server),
    })
    return copy.deepcopy(server if strategy in {"manual", "server_wins"} else client)


def reconcile_three_way(
    base_snapshot: Any,
    client_snapshot: Any,
    server_snapshot: Any,
    conflict_strategy: str = "manual",
) -> dict[str, Any]:
    """Reconcile base, client, and server snapshots with explicit conflict reporting."""
    if conflict_strategy not in {"manual", "server_wins", "client_wins"}:
        raise ValueError("conflict_strategy must be manual, server_wins, or client_wins")
    conflicts: list[dict[str, Any]] = []
    merged = _three_way_merge(base_snapshot, client_snapshot, server_snapshot, "", conflict_strategy, conflicts)
    client_patch = compute_json_patch(client_snapshot, merged)["patch"]
    server_patch = compute_json_patch(server_snapshot, merged)["patch"]

    return {
        "plugin_id": PLUGIN_ID,
        "conflict_strategy": conflict_strategy,
        "clean_merge": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "merged_snapshot": merged,
        "merged_hash": _sha256_value(merged),
        "client_patch": client_patch,
        "server_patch": server_patch,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for offline-sync-diff."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_json_patch":
        return compute_json_patch(**args)
    if name == "apply_json_patch":
        return apply_json_patch(**args)
    if name == "reconcile_three_way":
        return reconcile_three_way(**args)
    if name == "canonical_snapshot_hash":
        return canonical_snapshot_hash(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Client-server JSON snapshot reconciler.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
