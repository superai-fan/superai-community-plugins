"""Structured-output JSON Schema evolution differ, parser compatibility checker, and migration planner."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-json-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_output_schemas",
        "description": "Diff two structured-output JSON Schemas classifying breaking, minor, and patch changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_v1": {"type": "object"},
                "schema_v2": {"type": "object"},
            },
            "required": ["schema_v1", "schema_v2"],
        },
    },
    {
        "name": "measure_prompt_complexity",
        "description": "Estimate serialized schema token cost, field count, enum count, and nesting depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "check_parser_compatibility",
        "description": "Check backward compatibility of v2 outputs against legacy consumers expecting schema_v1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_v1": {"type": "object"},
                "schema_v2": {"type": "object"},
            },
            "required": ["schema_v1", "schema_v2"],
        },
    },
    {
        "name": "generate_migration_notes",
        "description": "Generate Markdown migration notes and SemVer bump guidance from two schema revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_v1": {"type": "object"},
                "schema_v2": {"type": "object"},
            },
            "required": ["schema_v1", "schema_v2"],
        },
    },
]


def _flatten(schema: dict[str, Any], prefix: str = "") -> tuple[dict[str, dict[str, Any]], set[str]]:
    fields: dict[str, dict[str, Any]] = {}
    req: set[str] = set()
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    req_names = set(str(r) for r in schema.get("required", [])) if isinstance(schema.get("required"), list) else set()
    for key, spec in props.items():
        if not isinstance(spec, dict):
            continue
        path = f"{prefix}.{key}" if prefix else str(key)
        fields[path] = spec
        if key in req_names:
            req.add(path)
        if spec.get("type") == "object" and isinstance(spec.get("properties"), dict):
            sf, sr = _flatten(spec, path)
            fields.update(sf)
            req.update(sr)
        elif spec.get("type") == "array" and isinstance(spec.get("items"), dict) and isinstance(spec["items"].get("properties"), dict):
            sf, sr = _flatten(spec["items"], f"{path}[]")
            fields.update(sf)
            req.update(sr)
    return fields, req


def _depth(schema: Any, lvl: int = 0) -> int:
    if not isinstance(schema, dict):
        return lvl
    best = lvl
    props = schema.get("properties")
    if isinstance(props, dict):
        for v in props.values():
            best = max(best, _depth(v, lvl + 1))
    items = schema.get("items")
    if isinstance(items, dict):
        best = max(best, _depth(items, lvl + 1))
    return best


def measure_prompt_complexity(schema: dict[str, Any]) -> dict[str, Any]:
    """Estimate token overhead and structural complexity of a JSON Schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    raw = json.dumps(schema, ensure_ascii=False)
    words = len(re.findall(r"[A-Za-z0-9_]+", raw))
    punct = len(re.findall(r"[^\w\s]", raw))
    tokens = max(1, int(math.ceil(words * 1.15 + punct * 0.35)))
    fields, req = _flatten(schema)
    enum_vals = sum(len(s["enum"]) for s in fields.values() if isinstance(s.get("enum"), list))
    return {
        "plugin_id": PLUGIN_ID,
        "estimated_tokens": tokens,
        "field_count": len(fields),
        "required_count": len(req),
        "enum_value_count": enum_vals,
        "nesting_depth": _depth(schema),
    }


def diff_output_schemas(schema_v1: dict[str, Any], schema_v2: dict[str, Any]) -> dict[str, Any]:
    """Compare two JSON Schemas and classify breaking vs additive changes."""
    if not isinstance(schema_v1, dict) or not isinstance(schema_v2, dict):
        raise ValueError("schema_v1 and schema_v2 must be JSON objects")
    f1, r1 = _flatten(schema_v1)
    f2, r2 = _flatten(schema_v2)
    breaking: list[dict[str, str]] = []
    additive: list[dict[str, str]] = []

    for path in sorted(set(f1) - set(f2)):
        breaking.append({"path": path, "kind": "field_removed", "detail": "removed from schema"})
    for path in sorted(set(f2) - set(f1)):
        if path in r2:
            breaking.append({"path": path, "kind": "new_required_field", "detail": "added as required"})
        else:
            additive.append({"path": path, "kind": "field_added_optional", "detail": "added as optional"})

    for path in sorted(set(f1) & set(f2)):
        s1, s2 = f1[path], f2[path]
        t1, t2 = s1.get("type"), s2.get("type")
        if t1 != t2:
            breaking.append({"path": path, "kind": "type_changed", "detail": f"{t1} -> {t2}"})
        if path not in r1 and path in r2:
            breaking.append({"path": path, "kind": "became_required", "detail": "optional -> required"})
        elif path in r1 and path not in r2:
            additive.append({"path": path, "kind": "became_optional", "detail": "required -> optional"})
        e1 = s1.get("enum")
        e2 = s2.get("enum")
        if isinstance(e1, list) and isinstance(e2, list):
            removed_vals = [v for v in e1 if v not in e2]
            added_vals = [v for v in e2 if v not in e1]
            if removed_vals:
                breaking.append({"path": path, "kind": "enum_values_removed", "detail": str(removed_vals)})
            if added_vals:
                additive.append({"path": path, "kind": "enum_values_added", "detail": str(added_vals)})
        for bound, stricter in (("maximum", "lt"), ("maxLength", "lt"), ("minimum", "gt"), ("minLength", "gt")):
            if bound in s1 and bound in s2:
                v1, v2 = float(s1[bound]), float(s2[bound])
                if (stricter == "lt" and v2 < v1) or (stricter == "gt" and v2 > v1):
                    breaking.append({"path": path, "kind": "constraint_tightened", "detail": f"{bound}: {v1} -> {v2}"})

    c1 = measure_prompt_complexity(schema_v1)
    c2 = measure_prompt_complexity(schema_v2)
    semver = "major" if breaking else ("minor" if additive else "patch")
    return {
        "plugin_id": PLUGIN_ID,
        "semver_bump": semver,
        "breaking_count": len(breaking),
        "additive_count": len(additive),
        "token_delta": c2["estimated_tokens"] - c1["estimated_tokens"],
        "breaking_changes": breaking,
        "additive_changes": additive,
    }


def check_parser_compatibility(schema_v1: dict[str, Any], schema_v2: dict[str, Any]) -> dict[str, Any]:
    """Assess whether existing v1 JSON parsers safely handle v2 model outputs."""
    diff = diff_output_schemas(schema_v1, schema_v2)
    risks: list[str] = []
    for ch in diff["breaking_changes"]:
        if ch["kind"] in ("field_removed", "type_changed", "enum_values_removed"):
            risks.append(f"{ch['kind']}:{ch['path']}")
    strict_v1 = schema_v1.get("additionalProperties") is False
    if strict_v1 and any(a["kind"] == "field_added_optional" for a in diff["additive_changes"]):
        risks.append("v1_forbids_additional_properties")
    return {
        "plugin_id": PLUGIN_ID,
        "backward_compatible": len(risks) == 0,
        "semver_bump": diff["semver_bump"],
        "parser_risk_count": len(risks),
        "parser_risks": risks,
    }


def generate_migration_notes(schema_v1: dict[str, Any], schema_v2: dict[str, Any]) -> dict[str, Any]:
    """Emit structured Markdown migration checklist from schema diff."""
    diff = diff_output_schemas(schema_v1, schema_v2)
    lines = [
        f"## Schema Evolution Summary (`{diff['semver_bump'].upper()}`)",
        "",
        f"- Breaking changes: {diff['breaking_count']}",
        f"- Additive changes: {diff['additive_count']}",
        f"- Estimated prompt token delta: {diff['token_delta']:+d}",
        "",
    ]
    if diff["breaking_changes"]:
        lines.append("### Breaking Changes")
        for b in diff["breaking_changes"]:
            lines.append(f"- `{b['path']}` ({b['kind']}): {b['detail']}")
        lines.append("")
    if diff["additive_changes"]:
        lines.append("### Additive Changes")
        for a in diff["additive_changes"]:
            lines.append(f"- `{a['path']}` ({a['kind']}): {a['detail']}")
    return {
        "plugin_id": PLUGIN_ID,
        "semver_bump": diff["semver_bump"],
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_output_schemas":
        return diff_output_schemas(schema_v1=args["schema_v1"], schema_v2=args["schema_v2"])
    if name == "measure_prompt_complexity":
        return measure_prompt_complexity(schema=args["schema"])
    if name == "check_parser_compatibility":
        return check_parser_compatibility(schema_v1=args["schema_v1"], schema_v2=args["schema_v2"])
    if name == "generate_migration_notes":
        return generate_migration_notes(schema_v1=args["schema_v1"], schema_v2=args["schema_v2"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Structured Output Schema Evolution QA CLI")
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
