"""Pure-stdlib bidirectional converter and validator for MCP, OpenAI, Anthropic, and DSH tool schemas."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-schema-bridge"

SUPPORTED_FORMATS: tuple[str, ...] = ("mcp", "openai", "anthropic", "dsh")
VALID_JSON_TYPES: tuple[str, ...] = ("object", "array", "string", "integer", "number", "boolean", "null")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_tool_schema",
        "description": "Convert a single tool descriptor between mcp, openai, anthropic, and dsh formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "object", "description": "Source tool descriptor object."},
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "target_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "strict": {"type": "boolean", "description": "Enable OpenAI strict schema normalization."},
                "plugin_id": {"type": "string", "description": "Optional DSH plugin identifier."},
            },
            "required": ["tool", "target_format"],
        },
    },
    {
        "name": "convert_batch_schemas",
        "description": "Batch-convert a list of tool descriptors with per-item error isolation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "target_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "strict": {"type": "boolean"},
                "plugin_id": {"type": "string"},
            },
            "required": ["tools", "target_format"],
        },
    },
    {
        "name": "validate_json_schema",
        "description": "Validate JSON Schema structural constraints and optionally validate a sample payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "payload": {"description": "Optional JSON value to validate against the schema."},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "diff_tool_schemas",
        "description": "Compare old and new tool schemas to classify breaking and non-breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_tool": {"type": "object"},
                "new_tool": {"type": "object"},
                "old_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "new_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
            },
            "required": ["old_tool", "new_tool"],
        },
    },
    {
        "name": "generate_sample_payload",
        "description": "Generate a minimal valid JSON payload satisfying a JSON Schema definition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "include_optional": {"type": "boolean"},
            },
            "required": ["schema"],
        },
    },
]


def _detect_format(tool: dict[str, Any]) -> str:
    if not isinstance(tool, dict):
        raise ValueError("tool must be an object")
    if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
        return "openai"
    if "input_schema" in tool and "name" in tool:
        return "anthropic"
    if "parameters" in tool and ("tool_name" in tool or "plugin_id" in tool or "handler" in tool):
        return "dsh"
    if "inputSchema" in tool and "name" in tool:
        return "mcp"
    if "parameters" in tool and "name" in tool:
        return "dsh"
    raise ValueError("Unable to auto-detect tool format; specify source_format explicitly")


def _extract_canonical(tool: dict[str, Any], source_format: str | None = None) -> tuple[str, dict[str, Any]]:
    if not isinstance(tool, dict):
        raise ValueError("tool must be an object")
    fmt = source_format or _detect_format(tool)
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported source_format: {fmt}")

    if fmt == "mcp":
        name = tool.get("name")
        description = str(tool.get("description", ""))
        schema = tool.get("inputSchema")
        meta = {k: copy.deepcopy(v) for k, v in tool.items() if k not in {"name", "description", "inputSchema"}}
    elif fmt == "openai":
        fn = tool.get("function")
        if not isinstance(fn, dict):
            raise ValueError("OpenAI tool descriptor must contain a 'function' object")
        name = fn.get("name")
        description = str(fn.get("description", ""))
        schema = fn.get("parameters")
        meta = {k: copy.deepcopy(v) for k, v in fn.items() if k not in {"name", "description", "parameters"}}
    elif fmt == "anthropic":
        name = tool.get("name")
        description = str(tool.get("description", ""))
        schema = tool.get("input_schema")
        meta = {k: copy.deepcopy(v) for k, v in tool.items() if k not in {"name", "description", "input_schema"}}
    else:  # dsh
        name = tool.get("name") or tool.get("tool_name")
        description = str(tool.get("description", ""))
        schema = tool.get("parameters") if "parameters" in tool else tool.get("inputSchema")
        meta = {
            k: copy.deepcopy(v)
            for k, v in tool.items()
            if k not in {"name", "tool_name", "description", "parameters", "inputSchema"}
        }

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Tool name must be a non-empty string")
    if schema is None:
        schema = {"type": "object", "properties": {}}
    if not isinstance(schema, dict):
        raise ValueError("Tool parameter schema must be an object")

    canonical = {
        "name": name.strip(),
        "description": description,
        "schema": copy.deepcopy(schema),
        "meta": meta,
    }
    return fmt, canonical


def _normalize_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(schema)
    if out.get("type") == "object" or "properties" in out:
        out.setdefault("type", "object")
        props = out.get("properties")
        if isinstance(props, dict):
            normalized_props: dict[str, Any] = {}
            for key, sub in props.items():
                normalized_props[key] = _normalize_strict_schema(sub) if isinstance(sub, dict) else sub
            out["properties"] = normalized_props
            out["required"] = list(props.keys())
        out["additionalProperties"] = False
    elif out.get("type") == "array" and isinstance(out.get("items"), dict):
        out["items"] = _normalize_strict_schema(out["items"])
    return out


def _render_target(
    canonical: dict[str, Any],
    target_format: str,
    *,
    strict: bool = False,
    plugin_id: str | None = None,
) -> dict[str, Any]:
    if target_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported target_format: {target_format}")
    name = canonical["name"]
    desc = canonical["description"]
    schema = copy.deepcopy(canonical["schema"])
    if strict and target_format == "openai":
        schema = _normalize_strict_schema(schema)

    if target_format == "mcp":
        return {"name": name, "description": desc, "inputSchema": schema}
    if target_format == "openai":
        fn_obj: dict[str, Any] = {"name": name, "description": desc, "parameters": schema}
        if strict:
            fn_obj["strict"] = True
        return {"type": "function", "function": fn_obj}
    if target_format == "anthropic":
        return {"name": name, "description": desc, "input_schema": schema}

    dsh_obj: dict[str, Any] = {"name": name, "description": desc, "parameters": schema}
    resolved_plugin = plugin_id or canonical["meta"].get("plugin_id")
    if resolved_plugin:
        dsh_obj["plugin_id"] = str(resolved_plugin)
    return dsh_obj


def convert_tool_schema(
    tool: dict[str, Any],
    target_format: str,
    source_format: str | None = None,
    strict: bool = False,
    plugin_id: str | None = None,
) -> dict[str, Any]:
    """Convert one tool schema between supported specifications."""
    detected, canonical = _extract_canonical(tool, source_format)
    converted = _render_target(canonical, target_format, strict=strict, plugin_id=plugin_id)
    schema_check = validate_json_schema(canonical["schema"])
    return {
        "source_format": detected,
        "target_format": target_format,
        "tool_name": canonical["name"],
        "strict": bool(strict and target_format == "openai"),
        "schema_valid": schema_check["valid"],
        "warnings": schema_check["errors"],
        "converted": converted,
    }


def convert_batch_schemas(
    tools: list[dict[str, Any]],
    target_format: str,
    source_format: str | None = None,
    strict: bool = False,
    plugin_id: str | None = None,
) -> dict[str, Any]:
    """Convert multiple tool descriptors with per-item error isolation."""
    if not isinstance(tools, list):
        raise ValueError("tools must be a list of tool objects")
    if target_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported target_format: {target_format}")
    converted: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for idx, item in enumerate(tools):
        try:
            res = convert_tool_schema(
                item,
                target_format=target_format,
                source_format=source_format,
                strict=strict,
                plugin_id=plugin_id,
            )
            converted.append(res["converted"])
        except (KeyError, TypeError, ValueError) as exc:
            errors.append({"index": idx, "error": str(exc)})
    return {
        "target_format": target_format,
        "total": len(tools),
        "succeeded": len(converted),
        "failed": len(errors),
        "converted": converted,
        "errors": errors,
    }


def _value_matches_type(value: Any, json_type: str) -> bool:
    if json_type == "null":
        return value is None
    if json_type == "boolean":
        return isinstance(value, bool)
    if json_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if json_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if json_type == "string":
        return isinstance(value, str)
    if json_type == "array":
        return isinstance(value, list)
    if json_type == "object":
        return isinstance(value, dict)
    return False


def _validate_schema_node(node: Any, path: str, errors: list[str]) -> None:
    if not isinstance(node, dict):
        errors.append(f"{path}: schema node must be an object")
        return
    declared_type = node.get("type")
    if declared_type is not None:
        if isinstance(declared_type, str):
            if declared_type not in VALID_JSON_TYPES:
                errors.append(f"{path}: unsupported type '{declared_type}'")
        elif isinstance(declared_type, list):
            if not declared_type:
                errors.append(f"{path}: type array cannot be empty")
            for t in declared_type:
                if t not in VALID_JSON_TYPES:
                    errors.append(f"{path}: unsupported type '{t}' in type array")
        else:
            errors.append(f"{path}: type must be a string or list of strings")

    enum_vals = node.get("enum")
    if enum_vals is not None:
        if not isinstance(enum_vals, list) or not enum_vals:
            errors.append(f"{path}: enum must be a non-empty list")
        else:
            seen: list[str] = []
            for item in enum_vals:
                marker = json.dumps(item, sort_keys=True)
                if marker in seen:
                    errors.append(f"{path}: enum contains duplicate value {marker}")
                seen.append(marker)
                if isinstance(declared_type, str) and declared_type in VALID_JSON_TYPES:
                    if not _value_matches_type(item, declared_type):
                        errors.append(f"{path}: enum value {marker} does not match type '{declared_type}'")

    for bound_lo, bound_hi in (("minimum", "maximum"), ("minLength", "maxLength"), ("minItems", "maxItems")):
        if bound_lo in node and bound_hi in node:
            lo, hi = node[bound_lo], node[bound_hi]
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and lo > hi:
                errors.append(f"{path}: {bound_lo} ({lo}) exceeds {bound_hi} ({hi})")

    props = node.get("properties")
    if props is not None:
        if not isinstance(props, dict):
            errors.append(f"{path}.properties: must be an object")
        else:
            for key, sub in props.items():
                _validate_schema_node(sub, f"{path}.properties.{key}", errors)

    required = node.get("required")
    if required is not None:
        if not isinstance(required, list) or not all(isinstance(k, str) for k in required):
            errors.append(f"{path}.required: must be a list of strings")
        elif isinstance(props, dict):
            for req_key in required:
                if req_key not in props:
                    errors.append(f"{path}.required: '{req_key}' is missing from properties")
        elif declared_type == "object":
            errors.append(f"{path}.required: object defines required keys without properties")

    items = node.get("items")
    if items is not None:
        if isinstance(items, dict):
            _validate_schema_node(items, f"{path}.items", errors)
        elif isinstance(items, list):
            for idx, sub in enumerate(items):
                _validate_schema_node(sub, f"{path}.items[{idx}]", errors)
        else:
            errors.append(f"{path}.items: must be an object or array of objects")

    for comb in ("oneOf", "anyOf", "allOf"):
        branches = node.get(comb)
        if branches is not None:
            if not isinstance(branches, list) or not branches:
                errors.append(f"{path}.{comb}: must be a non-empty list")
            else:
                for idx, sub in enumerate(branches):
                    _validate_schema_node(sub, f"{path}.{comb}[{idx}]", errors)


def _validate_payload_node(value: Any, schema: dict[str, Any], path: str, errors: list[str]) -> None:
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and isinstance(schema["enum"], list) and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']!r}")

    declared_type = schema.get("type")
    if isinstance(declared_type, str) and not _value_matches_type(value, declared_type):
        errors.append(f"{path}: expected type '{declared_type}', got {type(value).__name__}")
        return
    if isinstance(declared_type, list) and not any(_value_matches_type(value, t) for t in declared_type):
        errors.append(f"{path}: value does not match allowed types {declared_type}")
        return

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: length {len(value)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: length {len(value)} > maxLength {schema['maxLength']}")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: value {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: value {value} > maximum {schema['maximum']}")
    elif isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: items {len(value)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: items {len(value)} > maxItems {schema['maxItems']}")
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value):
                _validate_payload_node(item, schema["items"], f"{path}[{idx}]", errors)
    elif isinstance(value, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        for req_key in schema.get("required", []):
            if req_key not in value:
                errors.append(f"{path}: missing required property '{req_key}'")
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    errors.append(f"{path}: unexpected additional property '{key}'")
        for key, item in value.items():
            if key in props and isinstance(props[key], dict):
                _validate_payload_node(item, props[key], f"{path}.{key}", errors)


def validate_json_schema(schema: dict[str, Any], payload: Any = None, *, _has_payload: bool = False) -> dict[str, Any]:
    """Validate JSON Schema syntax and optionally check a payload against it."""
    errors: list[str] = []
    _validate_schema_node(schema, "$", errors)
    payload_errors: list[str] = []
    if _has_payload and not errors and isinstance(schema, dict):
        _validate_payload_node(payload, schema, "$", payload_errors)
    return {
        "valid": len(errors) == 0 and len(payload_errors) == 0,
        "schema_valid": len(errors) == 0,
        "payload_valid": (len(payload_errors) == 0) if _has_payload else None,
        "errors": errors,
        "payload_errors": payload_errors,
    }


def _diff_schema_nodes(old: dict[str, Any], new: dict[str, Any], path: str, changes: list[dict[str, Any]]) -> None:
    old_type, new_type = old.get("type"), new.get("type")
    if old_type != new_type:
        old_set = {old_type} if isinstance(old_type, str) else set(old_type or [])
        new_set = {new_type} if isinstance(new_type, str) else set(new_type or [])
        removed_types = sorted(old_set - new_set)
        severity = "breaking" if removed_types else "non_breaking"
        changes.append({"path": path, "kind": "type_changed", "severity": severity, "old": old_type, "new": new_type})

    if "enum" in old or "enum" in new:
        old_enum = list(old.get("enum", []))
        new_enum = list(new.get("enum", []))
        if "enum" in old and "enum" not in new:
            changes.append({"path": path, "kind": "enum_removed", "severity": "non_breaking"})
        elif "enum" not in old and "enum" in new:
            changes.append({"path": path, "kind": "enum_added", "severity": "breaking", "new": new_enum})
        else:
            dropped = [v for v in old_enum if v not in new_enum]
            added = [v for v in new_enum if v not in old_enum]
            if dropped:
                changes.append({"path": path, "kind": "enum_values_removed", "severity": "breaking", "values": dropped})
            if added:
                changes.append({"path": path, "kind": "enum_values_added", "severity": "non_breaking", "values": added})

    old_req = set(old.get("required", []) or [])
    new_req = set(new.get("required", []) or [])
    for key in sorted(new_req - old_req):
        changes.append({"path": f"{path}.{key}", "kind": "required_added", "severity": "breaking"})
    for key in sorted(old_req - new_req):
        changes.append({"path": f"{path}.{key}", "kind": "required_removed", "severity": "non_breaking"})

    old_props = old.get("properties", {}) if isinstance(old.get("properties"), dict) else {}
    new_props = new.get("properties", {}) if isinstance(new.get("properties"), dict) else {}
    for key in sorted(set(old_props) - set(new_props)):
        changes.append({"path": f"{path}.{key}", "kind": "property_removed", "severity": "breaking"})
    for key in sorted(set(new_props) - set(old_props)):
        sev = "breaking" if key in new_req else "non_breaking"
        changes.append({"path": f"{path}.{key}", "kind": "property_added", "severity": sev})
    for key in sorted(set(old_props) & set(new_props)):
        if isinstance(old_props[key], dict) and isinstance(new_props[key], dict):
            _diff_schema_nodes(old_props[key], new_props[key], f"{path}.{key}", changes)

    if isinstance(old.get("items"), dict) and isinstance(new.get("items"), dict):
        _diff_schema_nodes(old["items"], new["items"], f"{path}[]", changes)

    for tighter_key in ("minimum", "minLength", "minItems"):
        if tighter_key in new and (tighter_key not in old or new[tighter_key] > old[tighter_key]):
            changes.append({"path": path, "kind": f"{tighter_key}_tightened", "severity": "breaking"})
    for upper_key in ("maximum", "maxLength", "maxItems"):
        if upper_key in new and (upper_key not in old or new[upper_key] < old[upper_key]):
            changes.append({"path": path, "kind": f"{upper_key}_tightened", "severity": "breaking"})


def diff_tool_schemas(
    old_tool: dict[str, Any],
    new_tool: dict[str, Any],
    old_format: str | None = None,
    new_format: str | None = None,
) -> dict[str, Any]:
    """Diff two tool specifications and classify breaking vs non-breaking changes."""
    _, old_canon = _extract_canonical(old_tool, old_format)
    _, new_canon = _extract_canonical(new_tool, new_format)
    changes: list[dict[str, Any]] = []
    if old_canon["name"] != new_canon["name"]:
        changes.append({"path": "$name", "kind": "tool_renamed", "severity": "breaking", "old": old_canon["name"], "new": new_canon["name"]})
    _diff_schema_nodes(old_canon["schema"], new_canon["schema"], "$", changes)
    breaking_count = sum(1 for c in changes if c["severity"] == "breaking")
    return {
        "old_name": old_canon["name"],
        "new_name": new_canon["name"],
        "has_breaking_changes": breaking_count > 0,
        "breaking_count": breaking_count,
        "non_breaking_count": len(changes) - breaking_count,
        "changes": changes,
    }


def _synthesize_node(schema: dict[str, Any], include_optional: bool) -> Any:
    if not isinstance(schema, dict):
        return None
    if "const" in schema:
        return copy.deepcopy(schema["const"])
    if "default" in schema:
        return copy.deepcopy(schema["default"])
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return copy.deepcopy(schema["enum"][0])
    if isinstance(schema.get("oneOf"), list) and schema["oneOf"]:
        return _synthesize_node(schema["oneOf"][0], include_optional)
    if isinstance(schema.get("anyOf"), list) and schema["anyOf"]:
        return _synthesize_node(schema["anyOf"][0], include_optional)

    t = schema.get("type")
    if isinstance(t, list) and t:
        t = t[0]
    if t is None and "properties" in schema:
        t = "object"
    if t == "boolean":
        return False
    if t == "null":
        return None
    if t == "integer":
        val = int(schema.get("minimum", 0))
        if "maximum" in schema and val > schema["maximum"]:
            val = int(schema["maximum"])
        return val
    if t == "number":
        val_f = float(schema.get("minimum", 0.0))
        if "maximum" in schema and val_f > schema["maximum"]:
            val_f = float(schema["maximum"])
        return val_f
    if t == "string":
        fmt = schema.get("format", "")
        if fmt == "email":
            sample = "user@example.com"
        elif fmt == "uri":
            sample = "https://example.com"
        elif fmt == "date":
            sample = "2026-01-01"
        else:
            sample = "sample"
        min_len = int(schema.get("minLength", 0))
        if len(sample) < min_len:
            sample = sample.ljust(min_len, "x")
        if "maxLength" in schema:
            sample = sample[: int(schema["maxLength"])]
        return sample
    if t == "array":
        count = max(1 if include_optional else 0, int(schema.get("minItems", 0)))
        item_schema = schema.get("items", {"type": "string"})
        if isinstance(item_schema, dict):
            return [_synthesize_node(item_schema, include_optional) for _ in range(count)]
        return []
    if t == "object":
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        required = set(schema.get("required", []) or [])
        result: dict[str, Any] = {}
        for key, sub in props.items():
            if include_optional or key in required:
                result[key] = _synthesize_node(sub, include_optional)
        return result
    return None


def generate_sample_payload(schema: dict[str, Any], include_optional: bool = False) -> dict[str, Any]:
    """Generate a minimal valid JSON payload from a JSON Schema."""
    check = validate_json_schema(schema)
    payload = _synthesize_node(schema, include_optional=include_optional)
    return {
        "schema_valid": check["schema_valid"],
        "include_optional": bool(include_optional),
        "payload": payload,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "convert_tool_schema":
            res = convert_tool_schema(
                args["tool"],
                str(args["target_format"]),
                source_format=args.get("source_format"),
                strict=bool(args.get("strict", False)),
                plugin_id=args.get("plugin_id"),
            )
        elif tool_name == "convert_batch_schemas":
            res = convert_batch_schemas(
                args["tools"],
                str(args["target_format"]),
                source_format=args.get("source_format"),
                strict=bool(args.get("strict", False)),
                plugin_id=args.get("plugin_id"),
            )
        elif tool_name == "validate_json_schema":
            has_payload = "payload" in args
            res = validate_json_schema(args["schema"], args.get("payload"), _has_payload=has_payload)
        elif tool_name == "diff_tool_schemas":
            res = diff_tool_schemas(
                args["old_tool"],
                args["new_tool"],
                old_format=args.get("old_format"),
                new_format=args.get("new_format"),
            )
        elif tool_name == "generate_sample_payload":
            res = generate_sample_payload(args["schema"], include_optional=bool(args.get("include_optional", False)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="MCP / OpenAI / Anthropic / DSH schema bridge")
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
