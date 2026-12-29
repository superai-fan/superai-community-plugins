"""JSON-Schema & OpenAPI Breaking-Change Gate (schema-mig-diff).

Pure Python 3.12 stdlib implementation providing:
- Recursive JSON Schema differ (properties, required, types, enums, bounds, items)
- Breaking vs backward-compatible change classification
- SemVer recommendation and pass/block contract gate evaluator
- Markdown compatibility diff report renderer
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-schema-mig-diff"


def _type_set(schema: dict[str, Any]) -> set[str]:
    raw = schema.get("type")
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, list):
        return {str(t) for t in raw}
    return set()


def _diff_node(
    path: str,
    old_s: dict[str, Any],
    new_s: dict[str, Any],
    changes: list[dict[str, str]],
) -> None:
    def add(severity: str, kind: str, detail: str) -> None:
        changes.append({"path": path, "severity": severity, "kind": kind, "detail": detail})

    old_types = _type_set(old_s)
    new_types = _type_set(new_s)
    if old_types and new_types and old_types != new_types:
        removed_t = sorted(old_types - new_types)
        added_t = sorted(new_types - old_types)
        if removed_t:
            add("breaking", "type_narrowed", f"Removed type(s) {removed_t} (now {sorted(new_types)}).")
        elif added_t:
            add("minor", "type_widened", f"Added type(s) {added_t}.")

    # Enums
    if "enum" in old_s and isinstance(old_s["enum"], list):
        old_enum = old_s["enum"]
        if "enum" in new_s and isinstance(new_s["enum"], list):
            new_enum = new_s["enum"]
            removed_vals = [v for v in old_enum if v not in new_enum]
            added_vals = [v for v in new_enum if v not in old_enum]
            if removed_vals:
                add("breaking", "enum_value_removed", f"Removed enum value(s): {removed_vals}.")
            if added_vals:
                add("minor", "enum_value_added", f"Added enum value(s): {added_vals}.")
    elif "enum" in new_s:
        add("breaking", "enum_constraint_added", f"Added enum restriction: {new_s['enum']}.")

    # Numeric & length bounds
    for key in ("minimum", "minLength", "minItems"):
        if key in new_s and (key not in old_s or new_s[key] > old_s[key]):
            add("breaking", "lower_bound_tightened", f"{key} tightened from {old_s.get(key)} to {new_s[key]}.")
        elif key in old_s and (key not in new_s or new_s[key] < old_s[key]):
            add("minor", "lower_bound_relaxed", f"{key} relaxed from {old_s[key]} to {new_s.get(key)}.")

    for key in ("maximum", "maxLength", "maxItems"):
        if key in new_s and (key not in old_s or new_s[key] < old_s[key]):
            add("breaking", "upper_bound_tightened", f"{key} tightened from {old_s.get(key)} to {new_s[key]}.")
        elif key in old_s and (key not in new_s or new_s[key] > old_s[key]):
            add("minor", "upper_bound_relaxed", f"{key} relaxed from {old_s[key]} to {new_s.get(key)}.")

    if old_s.get("pattern") != new_s.get("pattern"):
        if new_s.get("pattern") and not old_s.get("pattern"):
            add("breaking", "pattern_added", f"Added regex pattern '{new_s['pattern']}'.")
        elif old_s.get("pattern") and new_s.get("pattern"):
            add("breaking", "pattern_changed", f"Pattern changed from '{old_s['pattern']}' to '{new_s['pattern']}'.")
        else:
            add("minor", "pattern_removed", f"Removed regex pattern '{old_s['pattern']}'.")

    # Required fields
    old_req = set(old_s.get("required") or [])
    new_req = set(new_s.get("required") or [])
    for field in sorted(new_req - old_req):
        add("breaking", "required_field_added", f"Field '{field}' became required.")
    for field in sorted(old_req - new_req):
        add("minor", "required_field_removed", f"Field '{field}' became optional.")

    # Object properties
    old_props = old_s.get("properties") if isinstance(old_s.get("properties"), dict) else {}
    new_props = new_s.get("properties") if isinstance(new_s.get("properties"), dict) else {}
    for prop in sorted(old_props):
        if prop not in new_props:
            add("breaking", "property_removed", f"Property '{prop}' was removed.")
        elif isinstance(old_props[prop], dict) and isinstance(new_props[prop], dict):
            _diff_node(f"{path}.{prop}", old_props[prop], new_props[prop], changes)
    for prop in sorted(new_props):
        if prop not in old_props:
            add("minor", "property_added", f"Property '{prop}' was added.")

    # Array items
    if isinstance(old_s.get("items"), dict) and isinstance(new_s.get("items"), dict):
        _diff_node(f"{path}[]", old_s["items"], new_s["items"], changes)

    # additionalProperties tightening
    if old_s.get("additionalProperties", True) is not False and new_s.get("additionalProperties") is False:
        add("breaking", "additional_properties_disallowed", "additionalProperties tightened to false.")


def diff_json_schemas(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
) -> dict[str, Any]:
    """Deep-diff two JSON Schema objects classifying breaking vs minor changes."""
    if not isinstance(old_schema, dict) or not isinstance(new_schema, dict):
        raise ValueError("'old_schema' and 'new_schema' must be JSON objects.")

    changes: list[dict[str, str]] = []
    _diff_node("$", old_schema, new_schema, changes)
    breaking_count = sum(1 for c in changes if c["severity"] == "breaking")
    minor_count = sum(1 for c in changes if c["severity"] == "minor")
    return {
        "has_breaking_changes": breaking_count > 0,
        "breaking_count": breaking_count,
        "minor_count": minor_count,
        "total_changes": len(changes),
        "changes": changes,
    }


def check_enum_and_bounds(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
) -> dict[str, Any]:
    """Filter schema diff specifically to enum and bound/length constraint changes."""
    full = diff_json_schemas(old_schema, new_schema)
    focus_kinds = {
        "enum_value_removed",
        "enum_value_added",
        "enum_constraint_added",
        "lower_bound_tightened",
        "lower_bound_relaxed",
        "upper_bound_tightened",
        "upper_bound_relaxed",
    }
    subset = [c for c in full["changes"] if c["kind"] in focus_kinds]
    return {
        "change_count": len(subset),
        "breaking_count": sum(1 for c in subset if c["severity"] == "breaking"),
        "changes": subset,
    }


def evaluate_contract_gate(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate contract compatibility gate and recommend SemVer bump."""
    diff = diff_json_schemas(old_schema, new_schema)
    if diff["breaking_count"] > 0:
        decision = "block"
        bump = "major"
    elif diff["minor_count"] > 0:
        decision = "pass"
        bump = "minor"
    else:
        decision = "pass"
        bump = "none"
    return {
        "decision": decision,
        "compatible": diff["breaking_count"] == 0,
        "recommended_bump": bump,
        "diff": diff,
    }


def render_schema_diff_md(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
    contract_name: str = "schema",
) -> dict[str, Any]:
    """Render a Markdown compatibility report for a JSON Schema diff."""
    gate = evaluate_contract_gate(old_schema, new_schema)
    diff = gate["diff"]
    lines = [
        f"## Schema Contract Diff: `{contract_name}` — `{gate['decision'].upper()}`",
        "",
        f"- **Recommended Bump**: `{gate['recommended_bump']}` | Breaking: {diff['breaking_count']} | Minor: {diff['minor_count']}",
    ]
    breaking = [c for c in diff["changes"] if c["severity"] == "breaking"]
    minor = [c for c in diff["changes"] if c["severity"] == "minor"]
    if breaking:
        lines.extend(["", "### Breaking Changes"])
        for c in breaking:
            lines.append(f"- `{c['path']}` (`{c['kind']}`): {c['detail']}")
    if minor:
        lines.extend(["", "### Compatible Changes"])
        for c in minor:
            lines.append(f"- `{c['path']}` (`{c['kind']}`): {c['detail']}")
    return {
        "gate": gate,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_json_schemas",
        "description": "Recursively diff two JSON Schemas classifying breaking vs minor changes.",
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
        "name": "check_enum_and_bounds",
        "description": "Inspect enum literal removals and numeric/length bound tightenings.",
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
        "name": "evaluate_contract_gate",
        "description": "Evaluate breaking-change contract gate and recommend SemVer bump.",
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
        "name": "render_schema_diff_md",
        "description": "Render a Markdown contract-diff report highlighting breaking paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
                "contract_name": {"type": "string", "default": "schema"},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "diff_json_schemas":
        return diff_json_schemas(old_schema=args["old_schema"], new_schema=args["new_schema"])
    if name == "check_enum_and_bounds":
        return check_enum_and_bounds(old_schema=args["old_schema"], new_schema=args["new_schema"])
    if name == "evaluate_contract_gate":
        return evaluate_contract_gate(old_schema=args["old_schema"], new_schema=args["new_schema"])
    if name == "render_schema_diff_md":
        return render_schema_diff_md(
            old_schema=args["old_schema"],
            new_schema=args["new_schema"],
            contract_name=str(args.get("contract_name", "schema")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="JSON-Schema & OpenAPI Breaking-Change Gate MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
