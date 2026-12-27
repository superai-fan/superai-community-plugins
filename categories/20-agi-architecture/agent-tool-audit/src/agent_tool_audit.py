"""MCP tool description ambiguity, parameter clarity, catalog overlap, and nesting depth linter."""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-audit"

VAGUE_PHRASES = (
    "do stuff", "does stuff", "handle things", "misc", "helper",
    "utility", "process data", "run operation", "something", "etc.",
    "各种", "相关操作", "处理数据", "其他",
)

GENERIC_NAMES = frozenset({
    "run", "exec", "do", "call", "handle", "process", "helper", "tool", "do_thing", "action",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tool_spec",
        "description": "Audit a single MCP tool definition for description clarity, parameter docs, and schema constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "object"},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["tool"],
        },
    },
    {
        "name": "audit_tool_catalog",
        "description": "Audit a list of MCP tools for individual clarity issues plus cross-tool naming/description overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "overlap_threshold": {"type": "number", "default": 0.5},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "check_param_depth",
        "description": "Measure JSON Schema nesting depth and total property count for an MCP tool's inputSchema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "suggest_description_fixes",
        "description": "Generate concrete clarity rewrite hints for any issues found in an MCP tool spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "object"},
            },
            "required": ["tool"],
        },
    },
]


def _measure_depth(node: Any, depth: int = 0) -> tuple[int, int]:
    if not isinstance(node, dict):
        return depth, 0
    max_d = depth
    prop_cnt = 0
    props = node.get("properties")
    if isinstance(props, dict):
        prop_cnt += len(props)
        for child in props.values():
            cd, cp = _measure_depth(child, depth + 1)
            max_d = max(max_d, cd)
            prop_cnt += cp
    items = node.get("items")
    if isinstance(items, dict):
        id_, ip = _measure_depth(items, depth + 1)
        max_d = max(max_d, id_)
        prop_cnt += ip
    return max_d, prop_cnt


def check_param_depth(schema: dict[str, Any], max_depth: int = 4) -> dict[str, Any]:
    """Measure nesting depth and total property count of a JSON Schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    depth, props = _measure_depth(schema, depth=0)
    cap = max(1, int(max_depth))
    return {
        "plugin_id": PLUGIN_ID,
        "nesting_depth": depth,
        "total_properties": props,
        "max_depth": cap,
        "too_deep": depth > cap,
        "wide_schema": props > 20,
    }


def _name_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower().replace("_", " ").replace("-", " ")))


def audit_tool_spec(tool: dict[str, Any], max_depth: int = 4) -> dict[str, Any]:
    """Lint one MCP tool spec and compute a 0-100 clarity score."""
    if not isinstance(tool, dict):
        raise ValueError("tool must be a JSON object")
    name = str(tool.get("name", "")).strip()
    desc = str(tool.get("description", "")).strip()
    schema = tool.get("inputSchema", {})
    issues: list[dict[str, str]] = []
    score = 100.0

    if not name:
        issues.append({"severity": "high", "code": "missing_name", "detail": "tool name is empty"})
        score -= 30.0
    elif name.lower() in GENERIC_NAMES or len(name) < 4:
        issues.append({"severity": "medium", "code": "generic_or_short_name", "detail": name})
        score -= 12.0

    if len(desc) < 20:
        issues.append({"severity": "high", "code": "description_too_short", "detail": f"len={len(desc)}"})
        score -= 22.0
    elif len(desc) > 400:
        issues.append({"severity": "low", "code": "description_verbose", "detail": f"len={len(desc)}"})
        score -= 6.0

    low_desc = desc.lower()
    for phrase in VAGUE_PHRASES:
        if phrase in low_desc:
            issues.append({"severity": "medium", "code": "vague_phrase", "detail": phrase})
            score -= 10.0

    if not isinstance(schema, dict):
        issues.append({"severity": "high", "code": "invalid_input_schema", "detail": "inputSchema must be object"})
        score -= 30.0
        depth_info = {"nesting_depth": 0, "total_properties": 0, "too_deep": False, "wide_schema": False}
    else:
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        required = set(str(r) for r in schema.get("required", [])) if isinstance(schema.get("required"), list) else set()
        for r_key in sorted(required - set(props.keys())):
            issues.append({"severity": "high", "code": "required_missing_in_properties", "detail": r_key})
            score -= 15.0
        for p_name, p_spec in sorted(props.items()):
            if not isinstance(p_spec, dict):
                continue
            if "type" not in p_spec and "enum" not in p_spec and "anyOf" not in p_spec:
                issues.append({"severity": "medium", "code": "param_missing_type", "detail": str(p_name)})
                score -= 8.0
            if not str(p_spec.get("description", "")).strip():
                issues.append({"severity": "low", "code": "param_missing_description", "detail": str(p_name)})
                score -= 4.0
            if p_spec.get("type") == "string" and any(k in str(p_name).lower() for k in ("mode", "format", "status", "level")) and "enum" not in p_spec:
                issues.append({"severity": "low", "code": "consider_enum_constraint", "detail": str(p_name)})
                score -= 3.0
        depth_info = check_param_depth(schema, max_depth=max_depth)
        if depth_info["too_deep"]:
            issues.append({"severity": "medium", "code": "schema_too_deep", "detail": f"depth={depth_info['nesting_depth']}"})
            score -= 12.0
        if depth_info["wide_schema"]:
            issues.append({"severity": "low", "code": "schema_too_wide", "detail": f"props={depth_info['total_properties']}"})
            score -= 8.0

    final = round(max(0.0, score), 1)
    grade = "good" if final >= 85.0 else ("warn" if final >= 65.0 else "poor")
    return {
        "plugin_id": PLUGIN_ID,
        "name": name,
        "clarity_score": final,
        "grade": grade,
        "nesting_depth": depth_info["nesting_depth"],
        "property_count": depth_info["total_properties"],
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_tool_catalog(
    tools: list[dict[str, Any]],
    overlap_threshold: float = 0.5,
    max_depth: int = 4,
) -> dict[str, Any]:
    """Audit all tools plus detect cross-tool name collisions and description overlaps."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    reports = [audit_tool_spec(t, max_depth=max_depth) for t in tools]
    seen_names: set[str] = set()
    dup_names: list[str] = []
    for r in reports:
        low = r["name"].lower()
        if low in seen_names:
            dup_names.append(r["name"])
        seen_names.add(low)

    overlaps: list[dict[str, Any]] = []
    tok_pairs = [
        (str(t.get("name", "")), _name_tokens(f"{t.get('name', '')} {t.get('description', '')}"))
        for t in tools
    ]
    thresh = max(0.1, min(1.0, float(overlap_threshold)))
    for (na, sa), (nb, sb) in itertools.combinations(tok_pairs, 2):
        union = sa | sb
        if not union:
            continue
        jac = len(sa & sb) / len(union)
        if jac >= thresh:
            overlaps.append({"tool_a": na, "tool_b": nb, "overlap": round(jac, 4), "shared": sorted(sa & sb)[:8]})

    avg_score = round(sum(r["clarity_score"] for r in reports) / len(reports), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(tools),
        "average_clarity_score": avg_score,
        "duplicate_names": sorted(set(dup_names)),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "reports": reports,
    }


def suggest_description_fixes(tool: dict[str, Any]) -> dict[str, Any]:
    """Produce actionable rewrite guidance for flagged tool spec issues."""
    audit = audit_tool_spec(tool)
    hints_map = {
        "missing_name": "Provide a descriptive snake_case verb_noun tool name.",
        "generic_or_short_name": "Replace generic verb with a domain-specific verb_object name.",
        "description_too_short": "Expand description to state action, inputs, output format, and key constraints.",
        "description_verbose": "Trim description under 300 chars and move examples into parameter docs.",
        "vague_phrase": "Replace vague phrasing with exact operations and expected return fields.",
        "param_missing_type": "Add explicit JSON Schema 'type' (string/integer/number/boolean/array/object).",
        "param_missing_description": "Document the parameter's meaning, units, and default behavior.",
        "consider_enum_constraint": "Add an 'enum' list to prevent invalid free-text values.",
        "schema_too_deep": "Flatten nested objects or split into smaller single-purpose tools.",
        "schema_too_wide": "Group related optional parameters or drop unused legacy options.",
        "required_missing_in_properties": "Declare every 'required' field inside 'properties'.",
        "invalid_input_schema": "Provide a valid JSON Schema object with type='object' and properties.",
    }
    suggestions = [
        {"code": iss["code"], "target": iss["detail"], "suggestion": hints_map.get(iss["code"], "Review schema clarity.")}
        for iss in audit["issues"]
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "name": audit["name"],
        "clarity_score": audit["clarity_score"],
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tool_spec":
        return audit_tool_spec(tool=args["tool"], max_depth=int(args.get("max_depth", 4)))
    if name == "audit_tool_catalog":
        return audit_tool_catalog(
            tools=args["tools"],
            overlap_threshold=float(args.get("overlap_threshold", 0.5)),
            max_depth=int(args.get("max_depth", 4)),
        )
    if name == "check_param_depth":
        return check_param_depth(schema=args["schema"], max_depth=int(args.get("max_depth", 4)))
    if name == "suggest_description_fixes":
        return suggest_description_fixes(tool=args["tool"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="MCP Tool Description Ambiguity Linter CLI")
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
