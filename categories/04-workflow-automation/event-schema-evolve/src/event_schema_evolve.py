"""Pure-stdlib event-driven JSON-Schema compatibility and evolution checker."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-event-schema-evolve"

_VALID_MODES = (
    "backward",
    "forward",
    "full",
    "backward_transitive",
    "forward_transitive",
    "full_transitive",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_schemas",
        "description": "Compute deep structural differences between two JSON Schema objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
    {
        "name": "check_compatibility",
        "description": "Check backward, forward, or full compatibility between old_schema and new_schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
    {
        "name": "check_evolution_chain",
        "description": "Check adjacent and transitive compatibility across an ordered list of schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schemas": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
            },
            "required": ["schemas"],
        },
    },
    {
        "name": "suggest_migration",
        "description": "Generate expand-and-contract migration advice for breaking schema mutations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
    {
        "name": "validate_event_payload",
        "description": "Validate a concrete event payload against a JSON Schema subset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "payload": {"type": "object"},
            },
            "required": ["schema", "payload"],
        },
    },
]


def _type_set(schema: dict[str, Any]) -> set[str]:
    raw = schema.get("type")
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, list):
        return {str(t) for t in raw}
    return set()


def _types_compatible(writer_types: set[str], reader_types: set[str]) -> bool:
    """Return True if every value produced under writer_types is accepted by reader_types."""
    if not reader_types:
        return True
    if not writer_types:
        return False
    for wt in writer_types:
        if wt in reader_types:
            continue
        if wt == "integer" and "number" in reader_types:
            continue
        return False
    return True


def _diff_node(old: dict[str, Any], new: dict[str, Any], path: str, changes: list[dict[str, Any]]) -> None:
    old_props = old.get("properties", {}) if isinstance(old.get("properties"), dict) else {}
    new_props = new.get("properties", {}) if isinstance(new.get("properties"), dict) else {}
    old_req = set(old.get("required", [])) if isinstance(old.get("required"), list) else set()
    new_req = set(new.get("required", [])) if isinstance(new.get("required"), list) else set()

    for key in sorted(set(old_props.keys()) | set(new_props.keys())):
        fpath = f"{path}.{key}" if path else key
        if key not in old_props:
            changes.append({
                "path": fpath,
                "change": "field_added",
                "required": key in new_req,
                "has_default": "default" in new_props[key],
                "new_schema": new_props[key],
            })
            continue
        if key not in new_props:
            changes.append({
                "path": fpath,
                "change": "field_removed",
                "was_required": key in old_req,
                "had_default": "default" in old_props[key],
            })
            continue

        op, np = old_props[key], new_props[key]
        if (key in old_req) != (key in new_req):
            changes.append({
                "path": fpath,
                "change": "required_added" if key in new_req else "required_removed",
                "has_default": "default" in np,
            })

        ot, nt = _type_set(op), _type_set(np)
        if ot != nt:
            changes.append({"path": fpath, "change": "type_changed", "old_type": sorted(ot), "new_type": sorted(nt)})

        old_enum = op.get("enum")
        new_enum = np.get("enum")
        if old_enum != new_enum and (old_enum is not None or new_enum is not None):
            old_set = set(json.dumps(x, sort_keys=True) for x in old_enum) if isinstance(old_enum, list) else set()
            new_set = set(json.dumps(x, sort_keys=True) for x in new_enum) if isinstance(new_enum, list) else set()
            changes.append({
                "path": fpath,
                "change": "enum_changed",
                "enum_removed": len(old_set - new_set),
                "enum_added": len(new_set - old_set),
                "old_enum": old_enum,
                "new_enum": new_enum,
            })

        if "object" in ot and "object" in nt:
            _diff_node(op, np, fpath, changes)

    old_add = old.get("additionalProperties", True)
    new_add = new.get("additionalProperties", True)
    if old_add != new_add:
        changes.append({
            "path": path or "$",
            "change": "additional_properties_changed",
            "old_value": old_add,
            "new_value": new_add,
        })


def diff_schemas(old_schema: dict[str, Any], new_schema: dict[str, Any]) -> dict[str, Any]:
    """Compute deep structural differences between two JSON Schema objects."""
    if not isinstance(old_schema, dict) or not isinstance(new_schema, dict):
        raise ValueError("old_schema and new_schema must be objects")
    changes: list[dict[str, Any]] = []
    _diff_node(old_schema, new_schema, "", changes)
    return {
        "identical": len(changes) == 0,
        "change_count": len(changes),
        "changes": changes,
    }


def _check_directional(writer: dict[str, Any], reader: dict[str, Any], direction_label: str) -> list[dict[str, str]]:
    """Verify payloads written with writer schema can be safely consumed by reader schema."""
    issues: list[dict[str, str]] = []
    diff = diff_schemas(writer, reader)
    for ch in diff["changes"]:
        kind = ch["change"]
        path = ch["path"]
        if kind == "field_added" and ch["required"] and not ch["has_default"]:
            issues.append({
                "direction": direction_label,
                "path": path,
                "code": "added_required_without_default",
                "message": f"Reader requires new field '{path}' with no default value.",
            })
        elif kind == "required_added" and not ch["has_default"]:
            issues.append({
                "direction": direction_label,
                "path": path,
                "code": "made_required_without_default",
                "message": f"Field '{path}' became required without a default value.",
            })
        elif kind == "field_removed" and reader.get("additionalProperties") is False:
            issues.append({
                "direction": direction_label,
                "path": path,
                "code": "removed_field_rejected",
                "message": f"Reader disallows additionalProperties and dropped '{path}'.",
            })
        elif kind == "type_changed":
            if not _types_compatible(set(ch["old_type"]), set(ch["new_type"])):
                issues.append({
                    "direction": direction_label,
                    "path": path,
                    "code": "incompatible_type_change",
                    "message": f"Type change {ch['old_type']} -> {ch['new_type']} breaks {direction_label} reads.",
                })
        elif kind == "enum_changed":
            if ch["new_enum"] is not None and ch["old_enum"] is None:
                issues.append({
                    "direction": direction_label,
                    "path": path,
                    "code": "enum_introduced",
                    "message": f"Enum constraint added on '{path}' may reject existing values.",
                })
            elif ch["enum_removed"] > 0:
                issues.append({
                    "direction": direction_label,
                    "path": path,
                    "code": "enum_value_removed",
                    "message": f"Reader removed {ch['enum_removed']} enum value(s) from '{path}'.",
                })
        elif kind == "additional_properties_changed" and ch["new_value"] is False and ch["old_value"] is not False:
            issues.append({
                "direction": direction_label,
                "path": path,
                "code": "disallowed_additional_properties",
                "message": f"Setting additionalProperties=False at '{path}' may reject existing fields.",
            })
    return issues


def check_compatibility(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
    mode: str = "backward",
) -> dict[str, Any]:
    """Check backward, forward, or full compatibility between two schemas."""
    if mode not in _VALID_MODES:
        raise ValueError(f"mode must be one of {_VALID_MODES}")
    base_mode = mode.replace("_transitive", "")
    violations: list[dict[str, str]] = []
    if base_mode in ("backward", "full"):
        violations.extend(_check_directional(old_schema, new_schema, "backward"))
    if base_mode in ("forward", "full"):
        violations.extend(_check_directional(new_schema, old_schema, "forward"))
    return {
        "mode": mode,
        "compatible": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
    }


def check_evolution_chain(schemas: list[dict[str, Any]], mode: str = "backward") -> dict[str, Any]:
    """Check compatibility across an ordered list of schema versions."""
    if not isinstance(schemas, list) or len(schemas) < 2:
        raise ValueError("schemas must be a list of at least 2 schema objects")
    if mode not in _VALID_MODES:
        raise ValueError(f"mode must be one of {_VALID_MODES}")

    is_transitive = mode.endswith("_transitive")
    transitions: list[dict[str, Any]] = []
    for i in range(1, len(schemas)):
        candidate = schemas[i]
        targets = range(i) if is_transitive else range(i - 1, i)
        pair_violations: list[dict[str, str]] = []
        for j in targets:
            res = check_compatibility(schemas[j], candidate, mode=mode)
            for v in res["violations"]:
                pair_violations.append({"against_version": f"v{j + 1}", **v})
        transitions.append({
            "version": f"v{i + 1}",
            "compatible": len(pair_violations) == 0,
            "violation_count": len(pair_violations),
            "violations": pair_violations,
        })

    all_ok = all(t["compatible"] for t in transitions)
    return {
        "mode": mode,
        "version_count": len(schemas),
        "compatible": all_ok,
        "transitions": transitions,
    }


def suggest_migration(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
    mode: str = "full",
) -> dict[str, Any]:
    """Generate expand-and-contract migration advice for breaking changes."""
    chk = check_compatibility(old_schema, new_schema, mode=mode)
    steps: list[dict[str, str]] = []
    for v in chk["violations"]:
        code = v["code"]
        path = v["path"]
        if code in ("added_required_without_default", "made_required_without_default"):
            steps.append({"path": path, "strategy": "add_optional_with_default_first", "detail": f"Add '{path}' as optional or provide a default before marking required."})
        elif code == "incompatible_type_change":
            steps.append({"path": path, "strategy": "dual_field_expand_contract", "detail": f"Introduce a new versioned field alongside '{path}', backfill/dual-write, then deprecate."})
        elif code == "enum_value_removed":
            steps.append({"path": path, "strategy": "deprecate_before_removal", "detail": f"Keep legacy enum values on '{path}' until all producers migrate."})
        else:
            steps.append({"path": path, "strategy": "staged_rollout", "detail": v["message"]})

    return {
        "mode": mode,
        "compatible_as_is": chk["compatible"],
        "migration_step_count": len(steps),
        "migration_steps": steps,
    }


def _matches_json_type(val: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(val, str)
    if expected == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if expected == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if expected == "boolean":
        return isinstance(val, bool)
    if expected == "array":
        return isinstance(val, list)
    if expected == "object":
        return isinstance(val, dict)
    if expected == "null":
        return val is None
    return True


def _validate_node(schema: dict[str, Any], payload: Any, path: str, errors: list[str]) -> None:
    types = _type_set(schema)
    if types and not any(_matches_json_type(payload, t) for t in types):
        errors.append(f"{path}: expected type {sorted(types)}, got {type(payload).__name__}")
        return
    if "enum" in schema and isinstance(schema["enum"], list) and payload not in schema["enum"]:
        errors.append(f"{path}: value {payload!r} not in enum {schema['enum']}")
    if isinstance(payload, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        req = schema.get("required", []) if isinstance(schema.get("required"), list) else []
        for rk in req:
            if rk not in payload:
                errors.append(f"{path}.{rk}: missing required field")
        if schema.get("additionalProperties") is False:
            for k in payload:
                if k not in props:
                    errors.append(f"{path}.{k}: additional property not allowed")
        for k, sub_s in props.items():
            if k in payload and isinstance(sub_s, dict):
                _validate_node(sub_s, payload[k], f"{path}.{k}", errors)


def validate_event_payload(schema: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Validate an event payload against a JSON Schema subset."""
    if not isinstance(schema, dict) or not isinstance(payload, dict):
        raise ValueError("schema and payload must be objects")
    errors: list[str] = []
    _validate_node(schema, payload, "$", errors)
    return {"valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_schemas":
            result = diff_schemas(args["old_schema"], args["new_schema"])
        elif tool_name == "check_compatibility":
            result = check_compatibility(args["old_schema"], args["new_schema"], str(args.get("mode", "backward")))
        elif tool_name == "check_evolution_chain":
            result = check_evolution_chain(args["schemas"], str(args.get("mode", "backward")))
        elif tool_name == "suggest_migration":
            result = suggest_migration(args["old_schema"], args["new_schema"], str(args.get("mode", "full")))
        elif tool_name == "validate_event_payload":
            result = validate_event_payload(args["schema"], args["payload"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Event JSON-Schema evolution checker")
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
