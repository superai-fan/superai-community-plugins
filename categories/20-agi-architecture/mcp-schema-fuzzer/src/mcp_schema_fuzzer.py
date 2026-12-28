"""MCP tool inputSchema contract auditor, deterministic boundary generator, and token-bloat analyzer."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-schema-fuzzer"

VALID_JSON_TYPES = frozenset({"object", "array", "string", "integer", "number", "boolean", "null"})
AMBIGUOUS_PHRASES = (
    "etc.", "and so on", "misc", "stuff", "things", "whatever", "maybe", "probably",
    "some data", "any value", "appropriate value", "if needed",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tool_specs",
        "description": "Audit MCP tool definitions for schema defects, missing descriptions, ambiguous phrasing, and naming issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}, "description": "List of MCP tool spec objects."},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "generate_boundary_cases",
        "description": "Generate deterministic valid, boundary, and negative test payloads from an MCP tool inputSchema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "object", "description": "MCP tool spec with name and inputSchema."},
                "include_negative": {"type": "boolean", "default": True},
            },
            "required": ["tool"],
        },
    },
    {
        "name": "validate_payload",
        "description": "Validate a JSON argument payload against an inputSchema subset and report field-level errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "payload": {"type": "object"},
            },
            "required": ["schema", "payload"],
        },
    },
    {
        "name": "analyze_token_bloat",
        "description": "Estimate context token cost of MCP tool definitions and highlight bloat and compaction opportunities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "budget_tokens": {"type": "integer", "default": 1500},
                "max_desc_chars": {"type": "integer", "default": 200},
            },
            "required": ["tools"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    ascii_chunks = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + ascii_chunks * 1.2 + punct * 0.45)))


def _check_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _schema_depth(schema: Any, depth: int = 1) -> int:
    if not isinstance(schema, dict):
        return depth
    max_d = depth
    props = schema.get("properties")
    if isinstance(props, dict):
        for sub in props.values():
            max_d = max(max_d, _schema_depth(sub, depth + 1))
    items = schema.get("items")
    if isinstance(items, dict):
        max_d = max(max_d, _schema_depth(items, depth + 1))
    return max_d


def _check_ambiguous(text: str) -> list[str]:
    lower = text.lower()
    return [phrase for phrase in AMBIGUOUS_PHRASES if phrase in lower]


def _audit_single_schema(schema: dict[str, Any], path: str, issues: list[dict[str, str]]) -> None:
    stype = schema.get("type")
    if stype is None:
        issues.append({"severity": "warning", "code": "MISSING_TYPE", "path": path, "message": "Schema omits explicit 'type'."})
    else:
        types = stype if isinstance(stype, list) else [stype]
        for t in types:
            if t not in VALID_JSON_TYPES:
                issues.append({"severity": "error", "code": "INVALID_TYPE", "path": path, "message": f"Invalid JSON type '{t}'."})

    if "enum" in schema:
        enum_vals = schema["enum"]
        if not isinstance(enum_vals, list) or not enum_vals:
            issues.append({"severity": "error", "code": "EMPTY_ENUM", "path": path, "message": "enum must be a non-empty list."})
        elif isinstance(stype, str):
            for val in enum_vals:
                if not _check_type(val, stype):
                    issues.append({"severity": "error", "code": "ENUM_TYPE_MISMATCH", "path": path, "message": f"Enum value {val!r} does not match type '{stype}'."})

    if "minimum" in schema and "maximum" in schema:
        if float(schema["minimum"]) > float(schema["maximum"]):
            issues.append({"severity": "error", "code": "IMPOSSIBLE_NUMERIC_BOUNDS", "path": path, "message": "minimum exceeds maximum."})

    if "minLength" in schema and "maxLength" in schema:
        if int(schema["minLength"]) > int(schema["maxLength"]):
            issues.append({"severity": "error", "code": "IMPOSSIBLE_LENGTH_BOUNDS", "path": path, "message": "minLength exceeds maxLength."})

    if stype == "object" or "properties" in schema:
        props = schema.get("properties", {})
        required = schema.get("required", [])
        if not isinstance(props, dict):
            issues.append({"severity": "error", "code": "INVALID_PROPERTIES", "path": path, "message": "properties must be an object."})
            return
        if isinstance(required, list):
            for req_key in required:
                if req_key not in props:
                    issues.append({"severity": "error", "code": "REQUIRED_NOT_DEFINED", "path": f"{path}.{req_key}", "message": f"Required key '{req_key}' missing from properties."})
        for prop_name, prop_schema in props.items():
            if not isinstance(prop_schema, dict):
                issues.append({"severity": "error", "code": "INVALID_PROP_SCHEMA", "path": f"{path}.{prop_name}", "message": "Property schema must be an object."})
                continue
            pdesc = str(prop_schema.get("description", ""))
            if not pdesc.strip():
                issues.append({"severity": "info", "code": "MISSING_PROP_DESC", "path": f"{path}.{prop_name}", "message": "Property lacks a description."})
            else:
                for phrase in _check_ambiguous(pdesc):
                    issues.append({"severity": "warning", "code": "AMBIGUOUS_DESCRIPTION", "path": f"{path}.{prop_name}", "message": f"Description contains ambiguous phrase '{phrase}'."})
            _audit_single_schema(prop_schema, f"{path}.{prop_name}", issues)

    if stype == "array" and isinstance(schema.get("items"), dict):
        _audit_single_schema(schema["items"], f"{path}[]", issues)


def audit_tool_specs(tools: list[dict[str, Any]], max_depth: int = 4) -> dict[str, Any]:
    """Audit a list of MCP tool specifications for contract and schema defects."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")

    seen_names: set[str] = set()
    reports: list[dict[str, Any]] = []
    total_errors = 0
    total_warnings = 0

    for idx, tool in enumerate(tools):
        issues: list[dict[str, str]] = []
        name = str(tool.get("name", ""))
        if not name or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,63}", name):
            issues.append({"severity": "error", "code": "INVALID_TOOL_NAME", "path": f"tools[{idx}].name", "message": f"Tool name '{name}' violates identifier rules."})
        if name in seen_names:
            issues.append({"severity": "error", "code": "DUPLICATE_TOOL_NAME", "path": f"tools[{idx}].name", "message": f"Duplicate tool name '{name}'."})
        seen_names.add(name)

        desc = str(tool.get("description", ""))
        if len(desc.strip()) < 10:
            issues.append({"severity": "warning", "code": "WEAK_TOOL_DESCRIPTION", "path": f"{name}.description", "message": "Tool description should be at least 10 characters."})
        for phrase in _check_ambiguous(desc):
            issues.append({"severity": "warning", "code": "AMBIGUOUS_DESCRIPTION", "path": f"{name}.description", "message": f"Tool description uses ambiguous phrase '{phrase}'."})

        schema = tool.get("inputSchema")
        depth = 0
        if not isinstance(schema, dict):
            issues.append({"severity": "error", "code": "MISSING_INPUT_SCHEMA", "path": name, "message": "Tool lacks an object inputSchema."})
        else:
            if schema.get("type") != "object":
                issues.append({"severity": "error", "code": "ROOT_NOT_OBJECT", "path": name, "message": "Root inputSchema.type must be 'object'."})
            depth = _schema_depth(schema)
            if depth > max_depth:
                issues.append({"severity": "warning", "code": "SCHEMA_TOO_DEEP", "path": name, "message": f"Schema nesting depth ({depth}) exceeds max_depth ({max_depth})."})
            _audit_single_schema(schema, name, issues)

        errs = sum(1 for i in issues if i["severity"] == "error")
        warns = sum(1 for i in issues if i["severity"] == "warning")
        total_errors += errs
        total_warnings += warns
        reports.append({"name": name or f"tool_{idx}", "depth": depth, "error_count": errs, "warning_count": warns, "passed": errs == 0, "issues": issues})

    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(tools),
        "all_passed": total_errors == 0,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "reports": reports,
    }


def _sample_value(schema: dict[str, Any], mode: str = "valid") -> Any:
    if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
        if mode == "invalid":
            return "__invalid_enum__"
        return schema["enum"][0] if mode != "max" else schema["enum"][-1]
    if "default" in schema and mode == "valid":
        return copy.deepcopy(schema["default"])

    stype = schema.get("type", "string")
    if isinstance(stype, list):
        stype = stype[0] if stype else "string"

    if mode == "invalid":
        return 12345 if stype == "string" else "unexpected_string"

    if stype == "string":
        min_len = int(schema.get("minLength", 1))
        max_len = int(schema.get("maxLength", max(min_len, 12)))
        target = min_len if mode == "min" else (min(max_len, 24) if mode == "max" else max(min_len, 4))
        return "a" * max(0, target)
    if stype == "integer":
        low = int(schema.get("minimum", 0))
        high = int(schema.get("maximum", max(low, 100)))
        return low if mode == "min" else (high if mode == "max" else (low + high) // 2)
    if stype == "number":
        low = float(schema.get("minimum", 0.0))
        high = float(schema.get("maximum", max(low, 1.0)))
        return low if mode == "min" else (high if mode == "max" else round((low + high) / 2.0, 2))
    if stype == "boolean":
        return mode != "min"
    if stype == "array":
        item_schema = schema.get("items", {"type": "string"})
        min_items = int(schema.get("minItems", 0))
        count = min_items if mode == "min" else max(1, min_items)
        return [_sample_value(item_schema, "valid") for _ in range(count)]
    if stype == "object":
        props = schema.get("properties", {})
        req = schema.get("required", [])
        obj: dict[str, Any] = {}
        keys = req if mode == "min" else list(props.keys())
        for k in keys:
            if k in props and isinstance(props[k], dict):
                obj[k] = _sample_value(props[k], mode)
        return obj
    return None


def generate_boundary_cases(tool: dict[str, Any], include_negative: bool = True) -> dict[str, Any]:
    """Generate deterministic positive, boundary, and negative test payloads for a tool."""
    if not isinstance(tool, dict) or not isinstance(tool.get("inputSchema"), dict):
        raise ValueError("tool must be an object containing inputSchema")
    name = str(tool.get("name", "tool"))
    schema = tool["inputSchema"]
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = list(schema.get("required", [])) if isinstance(schema.get("required"), list) else []

    minimal_valid = {k: _sample_value(props[k], "min") for k in required if k in props}
    full_valid = {k: _sample_value(ps, "valid") for k, ps in props.items() if isinstance(ps, dict)}
    max_valid = {k: _sample_value(ps, "max") for k, ps in props.items() if isinstance(ps, dict)}

    cases: list[dict[str, Any]] = [
        {"id": f"{name}_valid_minimal", "expect_valid": True, "kind": "positive_minimal", "payload": minimal_valid},
        {"id": f"{name}_valid_full", "expect_valid": True, "kind": "positive_full", "payload": full_valid},
        {"id": f"{name}_valid_max", "expect_valid": True, "kind": "boundary_max", "payload": max_valid},
    ]

    if include_negative:
        for req_key in required:
            missing_payload = copy.deepcopy(minimal_valid)
            missing_payload.pop(req_key, None)
            cases.append({"id": f"{name}_missing_{req_key}", "expect_valid": False, "kind": "missing_required", "target_field": req_key, "payload": missing_payload})
        for prop_key, prop_schema in sorted(props.items()):
            if not isinstance(prop_schema, dict):
                continue
            bad_payload = copy.deepcopy(full_valid)
            bad_payload[prop_key] = _sample_value(prop_schema, "invalid")
            cases.append({"id": f"{name}_bad_type_{prop_key}", "expect_valid": False, "kind": "wrong_type_or_enum", "target_field": prop_key, "payload": bad_payload})
            if "minimum" in prop_schema and prop_schema.get("type") in {"integer", "number"}:
                below = copy.deepcopy(full_valid)
                below[prop_key] = prop_schema["minimum"] - 1
                cases.append({"id": f"{name}_below_min_{prop_key}", "expect_valid": False, "kind": "below_minimum", "target_field": prop_key, "payload": below})
            if "maximum" in prop_schema and prop_schema.get("type") in {"integer", "number"}:
                above = copy.deepcopy(full_valid)
                above[prop_key] = prop_schema["maximum"] + 1
                cases.append({"id": f"{name}_above_max_{prop_key}", "expect_valid": False, "kind": "above_maximum", "target_field": prop_key, "payload": above})

    return {
        "plugin_id": PLUGIN_ID,
        "tool": name,
        "case_count": len(cases),
        "positive_count": sum(1 for c in cases if c["expect_valid"]),
        "negative_count": sum(1 for c in cases if not c["expect_valid"]),
        "cases": cases,
    }


def _validate_node(value: Any, schema: dict[str, Any], path: str, errors: list[str]) -> None:
    expected = schema.get("type")
    if expected is not None:
        allowed = expected if isinstance(expected, list) else [expected]
        if not any(_check_type(value, t) for t in allowed):
            errors.append(f"{path}: expected {allowed}, got {type(value).__name__}")
            return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required field '{req}'")
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props and isinstance(props[k], dict):
                _validate_node(v, props[k], f"{path}.{k}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected field '{k}'")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < float(schema["minimum"]):
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > float(schema["maximum"]):
            errors.append(f"{path}: {value} > maximum {schema['maximum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            errors.append(f"{path}: length {len(value)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            errors.append(f"{path}: length {len(value)} > maxLength {schema['maxLength']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            errors.append(f"{path}: len {len(value)} < minItems {schema['minItems']}")
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value):
                _validate_node(item, schema["items"], f"{path}[{idx}]", errors)


def validate_payload(schema: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Validate a payload dictionary against a JSON Schema subset."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    errors: list[str] = []
    _validate_node(payload, schema, "$", errors)
    return {
        "plugin_id": PLUGIN_ID,
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
    }


def analyze_token_bloat(
    tools: list[dict[str, Any]],
    budget_tokens: int = 1500,
    max_desc_chars: int = 200,
) -> dict[str, Any]:
    """Estimate schema prompt token overhead and recommend compaction actions."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    per_tool: list[dict[str, Any]] = []
    total_tokens = 0
    for tool in tools:
        raw = json.dumps(tool, ensure_ascii=False, separators=(",", ":"))
        toks = _estimate_tokens(raw)
        total_tokens += toks
        desc = str(tool.get("description", ""))
        props = tool.get("inputSchema", {}).get("properties", {}) if isinstance(tool.get("inputSchema"), dict) else {}
        tips: list[str] = []
        if len(desc) > max_desc_chars:
            tips.append(f"Trim tool description from {len(desc)} chars to <= {max_desc_chars}.")
        long_props = [k for k, v in props.items() if isinstance(v, dict) and len(str(v.get("description", ""))) > 120]
        if long_props:
            tips.append(f"Shorten verbose property descriptions: {long_props}.")
        if len(props) > 10:
            tips.append(f"Consider splitting tool with {len(props)} parameters into smaller tools.")
        per_tool.append(
            {
                "name": str(tool.get("name", "unnamed")),
                "estimated_tokens": toks,
                "char_count": len(raw),
                "param_count": len(props),
                "compaction_tips": tips,
            }
        )

    per_tool.sort(key=lambda item: (-item["estimated_tokens"], item["name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(tools),
        "total_estimated_tokens": total_tokens,
        "budget_tokens": budget_tokens,
        "within_budget": total_tokens <= budget_tokens,
        "overage_tokens": max(0, total_tokens - budget_tokens),
        "tools": per_tool,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tool_specs":
        return audit_tool_specs(tools=args["tools"], max_depth=int(args.get("max_depth", 4)))
    if name == "generate_boundary_cases":
        return generate_boundary_cases(tool=args["tool"], include_negative=bool(args.get("include_negative", True)))
    if name == "validate_payload":
        return validate_payload(schema=args["schema"], payload=args["payload"])
    if name == "analyze_token_bloat":
        return analyze_token_bloat(
            tools=args["tools"],
            budget_tokens=int(args.get("budget_tokens", 1500)),
            max_desc_chars=int(args.get("max_desc_chars", 200)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="MCP Tool Schema Contract & Edge-Case Tester CLI")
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
