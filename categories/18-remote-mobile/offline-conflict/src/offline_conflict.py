"""Structured JSON Three-Way Merge & CRDT QA - stdlib only.

Provides recursive key-path three-way JSON merging with conflict classification
and CRDT convergence verifiers for G-Counter, OR-Set, and LWW-Register states.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-offline-conflict"

_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "three_way_json_merge",
        "description": "Recursively perform a deterministic three-way JSON merge (base, local, remote) and report conflict paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object", "description": "Common ancestor JSON object."},
                "local": {"type": "object", "description": "Local branch JSON object."},
                "remote": {"type": "object", "description": "Remote branch JSON object."},
                "strategy": {"type": "string", "enum": ["mark", "local_wins", "remote_wins"], "description": "Conflict resolution policy (default mark)."},
            },
            "required": ["base", "local", "remote"],
        },
    },
    {
        "name": "merge_g_counter",
        "description": "Merge multiple G-Counter replica maps via component-wise max and return the total value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "replicas": {"type": "array", "description": "List of actor -> non-negative integer counter dicts."},
            },
            "required": ["replicas"],
        },
    },
    {
        "name": "merge_or_set",
        "description": "Merge multiple Observed-Remove Set (OR-Set) replica states containing adds and tombstones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "replicas": {"type": "array", "description": "List of {adds: {elem: [tags]}, removes: [tags]} dicts."},
            },
            "required": ["replicas"],
        },
    },
    {
        "name": "verify_crdt_convergence",
        "description": "Verify commutativity, associativity, and idempotence across replica states for g_counter, or_set, or lww_register.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "crdt_type": {"type": "string", "enum": ["g_counter", "or_set", "lww_register"], "description": "CRDT data type."},
                "replicas": {"type": "array", "description": "List of replica state dictionaries (at least 2)."},
            },
            "required": ["crdt_type", "replicas"],
        },
    },
]


def _merge_recursive(
    base: Any,
    local: Any,
    remote: Any,
    path: str,
    strategy: str,
    conflicts: list[dict[str, Any]],
    stats: dict[str, int],
) -> Any:
    if local == remote:
        if local is not _MISSING:
            if base == local:
                stats["unchanged"] += 1
            else:
                stats["convergent"] += 1
        return local

    if local == base:
        if remote is _MISSING:
            stats["deleted"] += 1
        else:
            stats["remote_applied"] += 1
        return remote

    if remote == base:
        if local is _MISSING:
            stats["deleted"] += 1
        else:
            stats["local_applied"] += 1
        return local

    # Both changed differently
    if isinstance(base, dict) and isinstance(local, dict) and isinstance(remote, dict):
        all_keys = sorted(set(base) | set(local) | set(remote))
        out: dict[str, Any] = {}
        for k in all_keys:
            sub_path = f"{path}.{k}" if path else k
            mv = _merge_recursive(
                base.get(k, _MISSING),
                local.get(k, _MISSING),
                remote.get(k, _MISSING),
                sub_path,
                strategy,
                conflicts,
                stats,
            )
            if mv is not _MISSING:
                out[k] = mv
        return out

    # Scalar/type conflict
    if local is _MISSING and remote is not _MISSING:
        ctype = "delete_modify"
    elif remote is _MISSING and local is not _MISSING:
        ctype = "modify_delete"
    elif base is _MISSING:
        ctype = "add_add_divergent"
    else:
        ctype = "modify_modify"

    stats["conflicts"] += 1
    conflicts.append(
        {
            "path": path or "<root>",
            "type": ctype,
            "base": None if base is _MISSING else base,
            "local": None if local is _MISSING else local,
            "remote": None if remote is _MISSING else remote,
        }
    )
    if strategy == "local_wins":
        return local
    if strategy == "remote_wins":
        return remote
    return {
        "__conflict__": True,
        "local": None if local is _MISSING else local,
        "remote": None if remote is _MISSING else remote,
    }


def three_way_json_merge(
    base: dict[str, Any],
    local: dict[str, Any],
    remote: dict[str, Any],
    strategy: str = "mark",
) -> dict[str, Any]:
    """Perform a recursive three-way merge across base, local, and remote dicts."""
    strat = str(strategy or "mark").strip().lower()
    if strat not in ("mark", "local_wins", "remote_wins"):
        raise ValueError(f"Unsupported strategy '{strat}'")
    if not (isinstance(base, dict) and isinstance(local, dict) and isinstance(remote, dict)):
        raise ValueError("base, local, and remote must be JSON objects")

    conflicts: list[dict[str, Any]] = []
    stats = {
        "unchanged": 0,
        "convergent": 0,
        "local_applied": 0,
        "remote_applied": 0,
        "deleted": 0,
        "conflicts": 0,
    }
    merged = _merge_recursive(base, local, remote, "", strat, conflicts, stats)
    return {
        "strategy": strat,
        "has_conflicts": len(conflicts) > 0,
        "conflict_count": len(conflicts),
        "stats": stats,
        "conflicts": conflicts,
        "merged": merged if merged is not _MISSING else {},
    }


def _merge_g_pair(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    keys = sorted(set(a) | set(b))
    return {k: max(int(a.get(k, 0)), int(b.get(k, 0))) for k in keys}


def merge_g_counter(replicas: list[dict[str, int]]) -> dict[str, Any]:
    """Merge multiple G-Counter actor maps via component-wise max."""
    if not isinstance(replicas, list) or not replicas:
        raise ValueError("replicas must be a non-empty list")
    state: dict[str, int] = {}
    for rep in replicas:
        if not isinstance(rep, dict):
            raise ValueError("Each replica must be an object")
        for k, v in rep.items():
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise ValueError(f"Counter value for '{k}' must be a non-negative integer")
        state = _merge_g_pair(state, rep)
    return {
        "crdt_type": "g_counter",
        "replica_count": len(replicas),
        "state": state,
        "value": sum(state.values()),
    }


def _merge_or_pair(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    adds_map: dict[str, set[str]] = {}
    for src in (a.get("adds") or {}, b.get("adds") or {}):
        for elem, tags in src.items():
            adds_map.setdefault(str(elem), set()).update(str(t) for t in tags)
    removes = set(str(t) for t in (a.get("removes") or [])) | set(str(t) for t in (b.get("removes") or []))
    return {
        "adds": {elem: sorted(tags) for elem, tags in sorted(adds_map.items())},
        "removes": sorted(removes),
    }


def merge_or_set(replicas: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge multiple OR-Set replica states and compute surviving elements."""
    if not isinstance(replicas, list) or not replicas:
        raise ValueError("replicas must be a non-empty list")
    state: dict[str, Any] = {"adds": {}, "removes": []}
    for rep in replicas:
        if not isinstance(rep, dict):
            raise ValueError("Each OR-Set replica must be an object")
        state = _merge_or_pair(state, rep)

    removed_set = set(state["removes"])
    live_elements = sorted(
        elem
        for elem, tags in state["adds"].items()
        if any(t not in removed_set for t in tags)
    )
    return {
        "crdt_type": "or_set",
        "replica_count": len(replicas),
        "state": state,
        "elements": live_elements,
        "element_count": len(live_elements),
    }


def _merge_lww_pair(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    ta, tb = int(a.get("ts", 0)), int(b.get("ts", 0))
    aa, ab = str(a.get("actor") or ""), str(b.get("actor") or "")
    if (ta, aa) >= (tb, ab):
        return {"value": a.get("value"), "ts": ta, "actor": aa}
    return {"value": b.get("value"), "ts": tb, "actor": ab}


def verify_crdt_convergence(
    crdt_type: str,
    replicas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify commutativity, associativity, and idempotence for a CRDT type."""
    ctype = str(crdt_type or "").strip().lower()
    if ctype not in ("g_counter", "or_set", "lww_register"):
        raise ValueError(f"Unsupported crdt_type '{ctype}'")
    if not isinstance(replicas, list) or len(replicas) < 2:
        raise ValueError("replicas must contain at least 2 states")

    if ctype == "g_counter":
        merge_fn = _merge_g_pair
    elif ctype == "or_set":
        merge_fn = _merge_or_pair
    else:
        merge_fn = _merge_lww_pair

    a, b = replicas[0], replicas[1]
    commutative = merge_fn(a, b) == merge_fn(b, a)
    idempotent = merge_fn(a, a) == merge_fn(merge_fn(a, a), a)
    if ctype == "g_counter":
        idempotent = idempotent and (merge_fn(a, a) == {k: int(v) for k, v in sorted(a.items())})

    associative = True
    if len(replicas) >= 3:
        c = replicas[2]
        left = merge_fn(merge_fn(a, b), c)
        right = merge_fn(a, merge_fn(b, c))
        associative = (left == right)

    folded = replicas[0]
    for nxt in replicas[1:]:
        folded = merge_fn(folded, nxt)

    return {
        "crdt_type": ctype,
        "converged": commutative and associative and idempotent,
        "commutative": commutative,
        "associative": associative,
        "idempotent": idempotent,
        "replica_count": len(replicas),
        "merged_state": folded,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "three_way_json_merge":
        return three_way_json_merge(
            base=args["base"],
            local=args["local"],
            remote=args["remote"],
            strategy=args.get("strategy", "mark"),
        )
    if name == "merge_g_counter":
        return merge_g_counter(replicas=args["replicas"])
    if name == "merge_or_set":
        return merge_or_set(replicas=args["replicas"])
    if name == "verify_crdt_convergence":
        return verify_crdt_convergence(
            crdt_type=args["crdt_type"],
            replicas=args["replicas"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Structured JSON Three-Way Merge & CRDT QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
