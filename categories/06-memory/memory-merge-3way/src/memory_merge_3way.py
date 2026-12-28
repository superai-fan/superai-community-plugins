"""Pure-stdlib structured 3-way memory/document merger with conflict audit trail."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from typing import Any

PLUGIN_ID = "superai-memory-merge-3way"

_MISSING = object()
_VALID_STRATEGIES = frozenset({"manual", "ours", "theirs", "prefer_non_null"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_three_way",
        "description": "Merge base, ours, and theirs JSON objects with field-level conflict detection and audit trail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "ours": {"type": "object"},
                "theirs": {"type": "object"},
                "strategy": {"type": "string", "enum": ["manual", "ours", "theirs", "prefer_non_null"]},
                "list_mode": {"type": "string", "enum": ["set_merge", "atomic"]},
            },
            "required": ["base", "ours", "theirs"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "List conflicting paths and candidate values across base, ours, and theirs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "ours": {"type": "object"},
                "theirs": {"type": "object"},
                "list_mode": {"type": "string", "enum": ["set_merge", "atomic"]},
            },
            "required": ["base", "ours", "theirs"],
        },
    },
    {
        "name": "merge_lists",
        "description": "Perform 3-way set-style reconciliation on base, ours, and theirs lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "array"},
                "ours": {"type": "array"},
                "theirs": {"type": "array"},
            },
            "required": ["base", "ours", "theirs"],
        },
    },
    {
        "name": "apply_resolutions",
        "description": "Apply explicit path-to-value resolutions onto a merged object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merged": {"type": "object"},
                "resolutions": {"type": "object"},
            },
            "required": ["merged", "resolutions"],
        },
    },
    {
        "name": "diff_objects",
        "description": "Compute recursive field-level differences between two objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _key_for(item: Any) -> str:
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def _display(val: Any) -> Any:
    return None if val is _MISSING else copy.deepcopy(val)


def merge_lists(base: list[Any], ours: list[Any], theirs: list[Any]) -> dict[str, Any]:
    """3-way set reconciliation preserving order and honoring concurrent add/remove edits."""
    if not (isinstance(base, list) and isinstance(ours, list) and isinstance(theirs, list)):
        raise ValueError("base, ours, and theirs must be lists")
    b_map = {_key_for(x): x for x in base}
    o_map = {_key_for(x): x for x in ours}
    t_map = {_key_for(x): x for x in theirs}

    b_keys = set(b_map)
    o_keys = set(o_map)
    t_keys = set(t_map)

    removed_ours = b_keys - o_keys
    removed_theirs = b_keys - t_keys
    added_ours = o_keys - b_keys
    added_theirs = t_keys - b_keys

    kept_keys = (b_keys - removed_ours - removed_theirs) | added_ours | added_theirs
    merged: list[Any] = []
    seen: set[str] = set()
    for src in (base, ours, theirs):
        for item in src:
            k = _key_for(item)
            if k in kept_keys and k not in seen:
                seen.add(k)
                merged.append(copy.deepcopy(item))

    return {
        "merged": merged,
        "added_from_ours": [copy.deepcopy(o_map[k]) for k in sorted(added_ours)],
        "added_from_theirs": [copy.deepcopy(t_map[k]) for k in sorted(added_theirs)],
        "removed_by_ours": [copy.deepcopy(b_map[k]) for k in sorted(removed_ours)],
        "removed_by_theirs": [copy.deepcopy(b_map[k]) for k in sorted(removed_theirs)],
    }


def _merge_recursive(
    base: Any,
    ours: Any,
    theirs: Any,
    path: str,
    strategy: str,
    list_mode: str,
    conflicts: list[dict[str, Any]],
    audit: list[dict[str, Any]],
) -> Any:
    if ours == theirs:
        if ours != base:
            audit.append({"path": path or "$", "action": "converged", "value": _display(ours)})
        return _MISSING if ours is _MISSING else copy.deepcopy(ours)
    if ours == base:
        audit.append({"path": path or "$", "action": "take_theirs", "value": _display(theirs)})
        return _MISSING if theirs is _MISSING else copy.deepcopy(theirs)
    if theirs == base:
        audit.append({"path": path or "$", "action": "take_ours", "value": _display(ours)})
        return _MISSING if ours is _MISSING else copy.deepcopy(ours)

    if isinstance(base, dict) and isinstance(ours, dict) and isinstance(theirs, dict):
        result: dict[str, Any] = {}
        all_keys = sorted(set(base).union(ours).union(theirs))
        for k in all_keys:
            sub_path = f"{path}.{k}" if path else k
            bv = base.get(k, _MISSING)
            ov = ours.get(k, _MISSING)
            tv = theirs.get(k, _MISSING)
            val = _merge_recursive(bv, ov, tv, sub_path, strategy, list_mode, conflicts, audit)
            if val is not _MISSING:
                result[k] = val
        return result

    if (
        list_mode == "set_merge"
        and isinstance(base, list)
        and isinstance(ours, list)
        and isinstance(theirs, list)
    ):
        lm = merge_lists(base, ours, theirs)
        audit.append({"path": path or "$", "action": "list_set_merge", "value": lm["merged"]})
        return lm["merged"]

    conflict_entry = {
        "path": path or "$",
        "base": _display(base),
        "ours": _display(ours),
        "theirs": _display(theirs),
        "base_missing": base is _MISSING,
        "ours_missing": ours is _MISSING,
        "theirs_missing": theirs is _MISSING,
    }

    if strategy == "ours":
        audit.append({"path": path or "$", "action": "conflict_resolved_ours", "value": _display(ours)})
        conflicts.append({**conflict_entry, "resolution": "ours"})
        return _MISSING if ours is _MISSING else copy.deepcopy(ours)
    if strategy == "theirs":
        audit.append({"path": path or "$", "action": "conflict_resolved_theirs", "value": _display(theirs)})
        conflicts.append({**conflict_entry, "resolution": "theirs"})
        return _MISSING if theirs is _MISSING else copy.deepcopy(theirs)
    if strategy == "prefer_non_null":
        if ours not in (None, _MISSING) and theirs in (None, _MISSING):
            conflicts.append({**conflict_entry, "resolution": "ours_non_null"})
            audit.append({"path": path or "$", "action": "conflict_resolved_ours_non_null", "value": _display(ours)})
            return copy.deepcopy(ours)
        if theirs not in (None, _MISSING) and ours in (None, _MISSING):
            conflicts.append({**conflict_entry, "resolution": "theirs_non_null"})
            audit.append({"path": path or "$", "action": "conflict_resolved_theirs_non_null", "value": _display(theirs)})
            return copy.deepcopy(theirs)

    conflicts.append({**conflict_entry, "resolution": "unresolved"})
    audit.append({"path": path or "$", "action": "conflict_flagged"})
    return {
        "__conflict__": True,
        "base": _display(base),
        "ours": _display(ours),
        "theirs": _display(theirs),
    }


def merge_three_way(
    base: dict[str, Any],
    ours: dict[str, Any],
    theirs: dict[str, Any],
    strategy: str = "manual",
    list_mode: str = "set_merge",
) -> dict[str, Any]:
    """Perform a 3-way structured merge over base, ours, and theirs dicts."""
    if not (isinstance(base, dict) and isinstance(ours, dict) and isinstance(theirs, dict)):
        raise ValueError("base, ours, and theirs must be objects")
    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {sorted(_VALID_STRATEGIES)}")
    if list_mode not in ("set_merge", "atomic"):
        raise ValueError("list_mode must be 'set_merge' or 'atomic'")
    conflicts: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    merged = _merge_recursive(base, ours, theirs, "", strategy, list_mode, conflicts, audit)
    unresolved = sum(1 for c in conflicts if c["resolution"] == "unresolved")
    return {
        "clean": unresolved == 0,
        "strategy": strategy,
        "list_mode": list_mode,
        "conflict_count": len(conflicts),
        "unresolved_count": unresolved,
        "conflicts": conflicts,
        "audit_trail": audit,
        "merged": merged,
    }


def detect_conflicts(
    base: dict[str, Any],
    ours: dict[str, Any],
    theirs: dict[str, Any],
    list_mode: str = "set_merge",
) -> dict[str, Any]:
    """Return conflict summary without applying automatic overrides."""
    res = merge_three_way(base, ours, theirs, strategy="manual", list_mode=list_mode)
    return {
        "clean": res["clean"],
        "conflict_count": res["conflict_count"],
        "conflicts": res["conflicts"],
    }


def apply_resolutions(merged: dict[str, Any], resolutions: dict[str, Any]) -> dict[str, Any]:
    """Apply dotted-path overrides onto a merged dictionary."""
    if not isinstance(merged, dict) or not isinstance(resolutions, dict):
        raise ValueError("merged and resolutions must be objects")
    out = copy.deepcopy(merged)
    applied = []
    for path, value in sorted(resolutions.items()):
        parts = [p for p in str(path).split(".") if p]
        if not parts:
            raise ValueError(f"Invalid resolution path: {path!r}")
        cursor: dict[str, Any] = out
        for part in parts[:-1]:
            if part not in cursor or not isinstance(cursor[part], dict):
                cursor[part] = {}
            cursor = cursor[part]
        cursor[parts[-1]] = copy.deepcopy(value)
        applied.append(str(path))
    return {"applied_paths": applied, "merged": out}


def diff_objects(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compute recursive field-level differences between two JSON objects."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be objects")
    changes: list[dict[str, Any]] = []

    def walk(a: dict[str, Any], b: dict[str, Any], prefix: str) -> None:
        for key in sorted(set(a).union(b)):
            path = f"{prefix}.{key}" if prefix else key
            if key not in a:
                changes.append({"path": path, "op": "added", "after": copy.deepcopy(b[key])})
            elif key not in b:
                changes.append({"path": path, "op": "removed", "before": copy.deepcopy(a[key])})
            elif isinstance(a[key], dict) and isinstance(b[key], dict):
                walk(a[key], b[key], path)
            elif a[key] != b[key]:
                changes.append({"path": path, "op": "changed", "before": copy.deepcopy(a[key]), "after": copy.deepcopy(b[key])})

    walk(before, after, "")
    return {"change_count": len(changes), "changes": changes}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "merge_three_way":
            result = merge_three_way(
                args["base"],
                args["ours"],
                args["theirs"],
                strategy=str(args.get("strategy", "manual")),
                list_mode=str(args.get("list_mode", "set_merge")),
            )
        elif tool_name == "detect_conflicts":
            result = detect_conflicts(
                args["base"],
                args["ours"],
                args["theirs"],
                list_mode=str(args.get("list_mode", "set_merge")),
            )
        elif tool_name == "merge_lists":
            result = merge_lists(args["base"], args["ours"], args["theirs"])
        elif tool_name == "apply_resolutions":
            result = apply_resolutions(args["merged"], args["resolutions"])
        elif tool_name == "diff_objects":
            result = diff_objects(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Structured 3-way memory merger")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
