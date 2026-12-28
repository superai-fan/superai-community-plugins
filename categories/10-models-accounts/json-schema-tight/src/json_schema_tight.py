"""Pure-stdlib JSON Schema normalizer, strict-mode converter, and complexity auditor."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from typing import Any

PLUGIN_ID = "superai-json-schema-tight"

_UNSUPPORTED_STRICT_KEYWORDS: frozenset[str] = frozenset({
    "patternProperties",
    "unevaluatedProperties",
    "unevaluatedItems",
    "dependentRequired",
    "dependentSchemas",
    "propertyNames",
    "contains",
    "if",
    "then",
    "else",
    "not",
    "oneOf",
})

_METADATA_KEYS: frozenset[str] = frozenset({
    "$schema",
    "$id",
    "$comment",
    "examples",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "tighten_schema",
        "description": "Convert a loose JSON Schema into LLM structured-output strict mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "nullable_optional": {"type": "boolean"},
                "strip_unsupported": {"type": "boolean"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "audit_complexity",
        "description": "Audit nesting depth, property/enum totals, and unsupported strict keywords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "max_depth": {"type": "integer"},
                "max_properties": {"type": "integer"},
                "max_enum_values": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "normalize_schema",
        "description": "Normalize a JSON Schema by stripping metadata keys and canonicalizing structure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "keep_descriptions": {"type": "boolean"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_sample",
        "description": "Generate a deterministic valid sample JSON instance for a schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "check_strict_ready",
        "description": "Verify whether a schema already meets LLM strict-mode constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
]


def _make_nullable(prop_schema: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    node = copy.deepcopy(prop_schema)
    if "type" in node:
        t = node["type"]
        if isinstance(t, str) and t != "null":
            node["type"] = [t, "null"]
            return node, True
        if isinstance(t, list) and "null" not in t:
            node["type"] = t + ["null"]
            return node, True
        return node, False
    if "anyOf" in node and isinstance(node["anyOf"], list):
        if not any(isinstance(b, dict) and b.get("type") == "null" for b in node["anyOf"]):
            node["anyOf"].append({"type": "null"})
            return node, True
        return node, False
    if "enum" in node and isinstance(node["enum"], list) and None not in node["enum"]:
        node["enum"] = node["enum"] + [None]
        return node, True
    return {"anyOf": [node, {"type": "null"}]}, True


def _tighten_node(
    node: Any,
    path: str,
    changes: list[dict[str, str]],
    nullable_optional: bool,
    strip_unsupported: bool,
) -> Any:
    if not isinstance(node, dict):
        return node
    out = copy.deepcopy(node)

    if strip_unsupported:
        for kw in list(out.keys()):
            if kw in _UNSUPPORTED_STRICT_KEYWORDS:
                out.pop(kw, None)
                changes.append({"path": path, "action": "stripped_unsupported", "detail": f"Removed '{kw}'"})

    if out.get("type") == "object" or "properties" in out:
        if out.get("additionalProperties") is not False:
            out["additionalProperties"] = False
            changes.append({"path": path, "action": "set_additional_properties_false", "detail": "Enforced additionalProperties=false"})
        props = out.get("properties")
        if isinstance(props, dict):
            existing_req = set(out.get("required", [])) if isinstance(out.get("required"), list) else set()
            new_props: dict[str, Any] = {}
            all_keys = list(props.keys())
            for k in all_keys:
                pschema = _tighten_node(
                    props[k],
                    f"{path}.{k}",
                    changes,
                    nullable_optional=nullable_optional,
                    strip_unsupported=strip_unsupported,
                )
                if k not in existing_req and nullable_optional and isinstance(pschema, dict):
                    pschema, changed = _make_nullable(pschema)
                    if changed:
                        changes.append({"path": f"{path}.{k}", "action": "made_nullable", "detail": "Wrapped optional property as nullable"})
                new_props[k] = pschema
            out["properties"] = new_props
            if existing_req != set(all_keys):
                out["required"] = all_keys
                changes.append({"path": path, "action": "completed_required", "detail": f"Required list set to {len(all_keys)} properties"})

    if "items" in out and isinstance(out["items"], dict):
        out["items"] = _tighten_node(
            out["items"],
            f"{path}[]",
            changes,
            nullable_optional=nullable_optional,
            strip_unsupported=strip_unsupported,
        )

    for union_kw in ("anyOf", "allOf"):
        if union_kw in out and isinstance(out[union_kw], list):
            out[union_kw] = [
                _tighten_node(b, f"{path}.{union_kw}[{idx}]", changes, nullable_optional=nullable_optional, strip_unsupported=strip_unsupported)
                for idx, b in enumerate(out[union_kw])
            ]

    defs_key = "$defs" if "$defs" in out else ("definitions" if "definitions" in out else None)
    if defs_key and isinstance(out[defs_key], dict):
        out[defs_key] = {
            dk: _tighten_node(dv, f"$.{defs_key}.{dk}", changes, nullable_optional=nullable_optional, strip_unsupported=strip_unsupported)
            for dk, dv in out[defs_key].items()
        }
    return out


def tighten_schema(
    schema: dict[str, Any],
    nullable_optional: bool = True,
    strip_unsupported: bool = True,
) -> dict[str, Any]:
    """Convert a loose JSON Schema into LLM structured-output strict mode."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    changes: list[dict[str, str]] = []
    strict = _tighten_node(
        schema,
        "$",
        changes,
        nullable_optional=nullable_optional,
        strip_unsupported=strip_unsupported,
    )
    readiness = check_strict_ready(strict)
    return {
        "strict_schema": strict,
        "change_count": len(changes),
        "changes": changes,
        "strict_ready": readiness["strict_ready"],
    }


def audit_complexity(
    schema: dict[str, Any],
    max_depth: int = 6,
    max_properties: int = 40,
    max_enum_values: int = 50,
) -> dict[str, Any]:
    """Audit schema nesting depth, property/enum counts, and strict-mode compatibility."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    stats = {
        "max_depth": 0,
        "total_properties": 0,
        "total_enum_values": 0,
        "union_branches": 0,
        "unsupported_keywords": [],
    }
    warnings: list[str] = []

    def _walk(node: Any, depth: int, path: str) -> None:
        if not isinstance(node, dict):
            return
        if depth > stats["max_depth"]:
            stats["max_depth"] = depth
        for kw in _UNSUPPORTED_STRICT_KEYWORDS:
            if kw in node:
                stats["unsupported_keywords"].append({"path": path, "keyword": kw})
        if "enum" in node and isinstance(node["enum"], list):
            stats["total_enum_values"] += len(node["enum"])
            if len(node["enum"]) > max_enum_values:
                warnings.append(f"{path}: enum has {len(node['enum'])} values (limit {max_enum_values})")
        props = node.get("properties")
        if isinstance(props, dict):
            stats["total_properties"] += len(props)
            for k, v in props.items():
                _walk(v, depth + 1, f"{path}.{k}")
        if "items" in node and isinstance(node["items"], dict):
            _walk(node["items"], depth + 1, f"{path}[]")
        for ukw in ("anyOf", "allOf", "oneOf"):
            if ukw in node and isinstance(node[ukw], list):
                stats["union_branches"] += len(node[ukw])
                for idx, branch in enumerate(node[ukw]):
                    _walk(branch, depth + 1, f"{path}.{ukw}[{idx}]")
        for dkw in ("$defs", "definitions"):
            if dkw in node and isinstance(node[dkw], dict):
                for dk, dv in node[dkw].items():
                    _walk(dv, depth + 1, f"$.{dkw}.{dk}")

    _walk(schema, 1, "$")
    if stats["max_depth"] > max_depth:
        warnings.append(f"nesting depth {stats['max_depth']} exceeds max_depth {max_depth}")
    if stats["total_properties"] > max_properties:
        warnings.append(f"total properties {stats['total_properties']} exceeds max_properties {max_properties}")
    if stats["unsupported_keywords"]:
        warnings.append(f"found {len(stats['unsupported_keywords'])} unsupported strict-mode keyword(s)")

    return {
        "stats": stats,
        "within_limits": len(warnings) == 0,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


def _normalize_node(node: Any, keep_descriptions: bool) -> Any:
    if isinstance(node, list):
        return [_normalize_node(item, keep_descriptions) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned: dict[str, Any] = {}
    for k in sorted(node.keys()):
        if k in _METADATA_KEYS:
            continue
        if not keep_descriptions and k in ("description", "title"):
            continue
        cleaned[k] = _normalize_node(node[k], keep_descriptions)
    if "required" in cleaned and isinstance(cleaned["required"], list):
        cleaned["required"] = sorted({str(x) for x in cleaned["required"]})
    return cleaned


def normalize_schema(schema: dict[str, Any], keep_descriptions: bool = True) -> dict[str, Any]:
    """Strip non-structural metadata and sort keys deterministically."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    normalized = _normalize_node(schema, keep_descriptions=keep_descriptions)
    return {"normalized_schema": normalized, "keep_descriptions": keep_descriptions}


def _gen_value(node: dict[str, Any], depth: int = 0) -> Any:
    if depth > 6:
        return None
    if "const" in node:
        return copy.deepcopy(node["const"])
    if "default" in node:
        return copy.deepcopy(node["default"])
    if "enum" in node and isinstance(node["enum"], list) and node["enum"]:
        return copy.deepcopy(node["enum"][0])
    if "anyOf" in node and isinstance(node["anyOf"], list) and node["anyOf"]:
        non_null = [b for b in node["anyOf"] if isinstance(b, dict) and b.get("type") != "null"]
        return _gen_value(non_null[0] if non_null else node["anyOf"][0], depth + 1)

    t = node.get("type")
    if isinstance(t, list):
        non_null_t = [x for x in t if x != "null"]
        t = non_null_t[0] if non_null_t else "null"

    if t == "null":
        return None
    if t == "boolean":
        return False
    if t == "integer":
        return int(node.get("minimum", 0))
    if t == "number":
        return float(node.get("minimum", 0.0))
    if t == "string":
        min_len = int(node.get("minLength", 0))
        base = "sample"
        return base if len(base) >= min_len else (base + "_" * (min_len - len(base)))
    if t == "array":
        min_items = max(1, int(node.get("minItems", 1)))
        item_schema = node.get("items") if isinstance(node.get("items"), dict) else {"type": "string"}
        return [_gen_value(item_schema, depth + 1) for _ in range(min_items)]
    if t == "object" or "properties" in node:
        props = node.get("properties", {}) if isinstance(node.get("properties"), dict) else {}
        return {k: _gen_value(v, depth + 1) for k, v in props.items() if isinstance(v, dict)}
    return None


def generate_sample(schema: dict[str, Any]) -> dict[str, Any]:
    """Generate a deterministic valid sample instance matching the given schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    sample = _gen_value(schema, 0)
    return {"sample": sample, "serialized_json": json.dumps(sample, ensure_ascii=False)}


def check_strict_ready(schema: dict[str, Any]) -> dict[str, Any]:
    """Verify whether a schema satisfies LLM structured-output strict-mode rules."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    issues: list[dict[str, str]] = []

    def _check(node: Any, path: str) -> None:
        if not isinstance(node, dict):
            return
        for kw in _UNSUPPORTED_STRICT_KEYWORDS:
            if kw in node:
                issues.append({"path": path, "code": "unsupported_keyword", "message": f"Keyword '{kw}' is not strict-safe."})
        if node.get("type") == "object" or "properties" in node:
            if node.get("additionalProperties") is not False:
                issues.append({"path": path, "code": "missing_additional_properties_false", "message": "Object schema must set additionalProperties to false."})
            props = node.get("properties")
            if isinstance(props, dict):
                req = set(node.get("required", [])) if isinstance(node.get("required"), list) else set()
                missing_req = sorted(set(props.keys()) - req)
                if missing_req:
                    issues.append({"path": path, "code": "incomplete_required", "message": f"Properties missing from required: {missing_req}"})
                for k, v in props.items():
                    _check(v, f"{path}.{k}")
        if "items" in node and isinstance(node["items"], dict):
            _check(node["items"], f"{path}[]")
        for ukw in ("anyOf", "allOf"):
            if ukw in node and isinstance(node[ukw], list):
                for idx, branch in enumerate(node[ukw]):
                    _check(branch, f"{path}.{ukw}[{idx}]")

    _check(schema, "$")
    return {"strict_ready": len(issues) == 0, "issue_count": len(issues), "issues": issues}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "tighten_schema":
            result = tighten_schema(
                args["schema"],
                nullable_optional=bool(args.get("nullable_optional", True)),
                strip_unsupported=bool(args.get("strip_unsupported", True)),
            )
        elif tool_name == "audit_complexity":
            result = audit_complexity(
                args["schema"],
                max_depth=int(args.get("max_depth", 6)),
                max_properties=int(args.get("max_properties", 40)),
                max_enum_values=int(args.get("max_enum_values", 50)),
            )
        elif tool_name == "normalize_schema":
            result = normalize_schema(args["schema"], keep_descriptions=bool(args.get("keep_descriptions", True)))
        elif tool_name == "generate_sample":
            result = generate_sample(args["schema"])
        elif tool_name == "check_strict_ready":
            result = check_strict_ready(args["schema"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="JSON Schema strict-mode tightener and auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
