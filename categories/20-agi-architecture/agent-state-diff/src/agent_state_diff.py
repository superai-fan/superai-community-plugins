"""Deep state snapshot differ, trajectory divergence finder, invariant checker, and rewind/patch helper."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-state-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_states",
        "description": "Compute recursive structural diff (added, removed, changed, type_changed) between two agent state snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
                "ignore_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "find_divergence",
        "description": "Compare two ordered checkpoint sequences and locate the exact step where state trajectories diverge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_a": {"type": "array", "items": {"type": "object"}},
                "run_b": {"type": "array", "items": {"type": "object"}},
                "ignore_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["run_a", "run_b"],
        },
    },
    {
        "name": "check_invariants",
        "description": "Validate declarative invariants across an ordered sequence of agent checkpoint snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checkpoints": {"type": "array", "items": {"type": "object"}},
                "invariants": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["checkpoints", "invariants"],
        },
    },
    {
        "name": "rewind_and_patch",
        "description": "Rewind to a checkpoint index and apply deterministic set/delete/append updates to fork state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checkpoints": {"type": "array", "items": {"type": "object"}},
                "target_index": {"type": "integer"},
                "patch": {"type": "object"},
            },
            "required": ["checkpoints", "target_index", "patch"],
        },
    },
]


def _hash_obj(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _walk_diff(
    before: Any,
    after: Any,
    path: str,
    ignore: set[str],
    changes: list[dict[str, Any]],
) -> None:
    if path in ignore:
        return
    if type(before) is not type(after):
        changes.append({"path": path, "kind": "type_changed", "before": before, "after": after})
        return
    if isinstance(before, dict):
        all_keys = sorted(set(before.keys()) | set(after.keys()))
        for key in all_keys:
            child_path = f"{path}.{key}" if path != "$" else f"$.{key}"
            if child_path in ignore:
                continue
            if key not in before:
                changes.append({"path": child_path, "kind": "added", "after": after[key]})
            elif key not in after:
                changes.append({"path": child_path, "kind": "removed", "before": before[key]})
            else:
                _walk_diff(before[key], after[key], child_path, ignore, changes)
        return
    if isinstance(before, list):
        min_len = min(len(before), len(after))
        for idx in range(min_len):
            _walk_diff(before[idx], after[idx], f"{path}[{idx}]", ignore, changes)
        for idx in range(min_len, len(after)):
            cpath = f"{path}[{idx}]"
            if cpath not in ignore:
                changes.append({"path": cpath, "kind": "added", "after": after[idx]})
        for idx in range(min_len, len(before)):
            cpath = f"{path}[{idx}]"
            if cpath not in ignore:
                changes.append({"path": cpath, "kind": "removed", "before": before[idx]})
        return
    if before != after:
        changes.append({"path": path, "kind": "changed", "before": before, "after": after})


def diff_states(
    before: dict[str, Any],
    after: dict[str, Any],
    ignore_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Compute a deep recursive diff between two state dictionaries."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be objects")
    ignore = {str(p) if str(p).startswith("$") else f"$.{p}" for p in (ignore_paths or [])}
    changes: list[dict[str, Any]] = []
    _walk_diff(before, after, "$", ignore, changes)

    counts = {"added": 0, "removed": 0, "changed": 0, "type_changed": 0}
    for ch in changes:
        counts[ch["kind"]] += 1

    return {
        "plugin_id": PLUGIN_ID,
        "identical": len(changes) == 0,
        "before_hash": _hash_obj(before),
        "after_hash": _hash_obj(after),
        "change_count": len(changes),
        "counts": counts,
        "changes": changes,
    }


def _extract_state(checkpoint: dict[str, Any]) -> dict[str, Any]:
    if isinstance(checkpoint.get("state"), dict):
        return checkpoint["state"]
    return checkpoint


def find_divergence(
    run_a: list[dict[str, Any]],
    run_b: list[dict[str, Any]],
    ignore_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Locate the earliest checkpoint index where two runs diverge."""
    if not isinstance(run_a, list) or not isinstance(run_b, list):
        raise ValueError("run_a and run_b must be lists")

    common_len = min(len(run_a), len(run_b))
    for idx in range(common_len):
        diff = diff_states(_extract_state(run_a[idx]), _extract_state(run_b[idx]), ignore_paths=ignore_paths)
        if not diff["identical"]:
            return {
                "plugin_id": PLUGIN_ID,
                "diverged": True,
                "divergence_index": idx,
                "length_mismatch": len(run_a) != len(run_b),
                "first_diff": diff,
            }

    if len(run_a) != len(run_b):
        return {
            "plugin_id": PLUGIN_ID,
            "diverged": True,
            "divergence_index": common_len,
            "length_mismatch": True,
            "reason": f"Prefix matched ({common_len} steps) but lengths differ ({len(run_a)} vs {len(run_b)}).",
        }
    return {
        "plugin_id": PLUGIN_ID,
        "diverged": False,
        "divergence_index": None,
        "length_mismatch": False,
        "checked_steps": common_len,
    }


def _get_path(obj: Any, path: str) -> tuple[bool, Any]:
    parts = [p for p in str(path).lstrip("$.").split(".") if p]
    cur = obj
    for part in parts:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def check_invariants(checkpoints: list[dict[str, Any]], invariants: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify declarative invariants across a sequence of checkpoints."""
    if not isinstance(checkpoints, list) or not checkpoints:
        raise ValueError("checkpoints must be a non-empty list")
    if not isinstance(invariants, list) or not invariants:
        raise ValueError("invariants must be a non-empty list")

    violations: list[dict[str, Any]] = []
    prev_numeric: dict[str, float] = {}

    for step_idx, cp in enumerate(checkpoints):
        state = _extract_state(cp)
        for inv in invariants:
            rule = str(inv.get("rule", ""))
            field = str(inv.get("field", ""))
            exists, val = _get_path(state, field)

            if rule == "exists" and not exists:
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "message": f"Field '{field}' missing."})
            elif rule == "eq" and (not exists or val != inv.get("value")):
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "actual": val, "expected": inv.get("value")})
            elif rule == "ne" and exists and val == inv.get("value"):
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "actual": val})
            elif rule == "max_len" and exists and hasattr(val, "__len__") and len(val) > int(inv["value"]):
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "actual_len": len(val), "limit": int(inv["value"])})
            elif rule == "min_val" and exists and isinstance(val, (int, float)) and val < float(inv["value"]):
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "actual": val, "limit": float(inv["value"])})
            elif rule == "max_val" and exists and isinstance(val, (int, float)) and val > float(inv["value"]):
                violations.append({"step_index": step_idx, "field": field, "rule": rule, "actual": val, "limit": float(inv["value"])})
            elif rule == "monotonic_non_decreasing" and exists and isinstance(val, (int, float)):
                if field in prev_numeric and val < prev_numeric[field]:
                    violations.append({"step_index": step_idx, "field": field, "rule": rule, "previous": prev_numeric[field], "actual": val})
                prev_numeric[field] = float(val)

    return {
        "plugin_id": PLUGIN_ID,
        "checkpoint_count": len(checkpoints),
        "invariant_count": len(invariants),
        "all_satisfied": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
    }


def rewind_and_patch(checkpoints: list[dict[str, Any]], target_index: int, patch: dict[str, Any]) -> dict[str, Any]:
    """Rewind to a checkpoint index and apply deterministic updates to fork state."""
    if not isinstance(checkpoints, list) or not checkpoints:
        raise ValueError("checkpoints must be a non-empty list")
    if target_index < 0 or target_index >= len(checkpoints):
        raise ValueError(f"target_index {target_index} out of range [0, {len(checkpoints) - 1}]")
    if not isinstance(patch, dict):
        raise ValueError("patch must be an object")

    base_state = copy.deepcopy(_extract_state(checkpoints[target_index]))
    branched = copy.deepcopy(base_state)
    applied = []
    for key, spec in patch.items():
        if isinstance(spec, dict) and "$op" in spec:
            op = spec["$op"]
            if op == "delete":
                branched.pop(key, None)
                applied.append(f"delete:{key}")
            elif op == "append":
                cur = branched.get(key)
                if not isinstance(cur, list):
                    cur = []
                cur.append(copy.deepcopy(spec.get("value")))
                branched[key] = cur
                applied.append(f"append:{key}")
            elif op == "set":
                branched[key] = copy.deepcopy(spec.get("value"))
                applied.append(f"set:{key}")
        else:
            branched[key] = copy.deepcopy(spec)
            applied.append(f"set:{key}")

    return {
        "plugin_id": PLUGIN_ID,
        "rewound_to_index": target_index,
        "base_hash": _hash_obj(base_state),
        "branched_hash": _hash_obj(branched),
        "applied_ops": applied,
        "branched_state": branched,
        "diff": diff_states(base_state, branched)["changes"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_states":
        return diff_states(before=args["before"], after=args["after"], ignore_paths=args.get("ignore_paths"))
    if name == "find_divergence":
        return find_divergence(run_a=args["run_a"], run_b=args["run_b"], ignore_paths=args.get("ignore_paths"))
    if name == "check_invariants":
        return check_invariants(checkpoints=args["checkpoints"], invariants=args["invariants"])
    if name == "rewind_and_patch":
        return rewind_and_patch(checkpoints=args["checkpoints"], target_index=int(args["target_index"]), patch=args["patch"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Agent Checkpoint State Diff & Time-Travel Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
