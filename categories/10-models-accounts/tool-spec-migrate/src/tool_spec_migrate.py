"""Pure-stdlib multi-vendor LLM tool-schema converter."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tool-spec-migrate"

_FORMATS: dict[str, dict[str, str]] = {
    "mcp": {"schema_key": "inputSchema", "envelope": "flat"},
    "openai_chat": {"schema_key": "parameters", "envelope": "function_nested"},
    "openai_responses": {"schema_key": "parameters", "envelope": "typed_flat"},
    "anthropic": {"schema_key": "input_schema", "envelope": "flat"},
    "gemini": {"schema_key": "parameters", "envelope": "flat_upper_types"},
}

_GEMINI_TYPE_MAP: dict[str, str] = {
    "object": "OBJECT",
    "array": "ARRAY",
    "string": "STRING",
    "integer": "INTEGER",
    "number": "NUMBER",
    "boolean": "BOOLEAN",
    "null": "NULL",
}

_GEMINI_UNSUPPORTED: frozenset[str] = frozenset({
    "additionalProperties",
    "pattern",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "default",
    "$schema",
    "$id",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_tools",
        "description": "Convert tool definitions across mcp, openai_chat, openai_responses, anthropic, and gemini formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "target_format": {"type": "string", "enum": ["mcp", "openai_chat", "openai_responses", "anthropic", "gemini"]},
                "source_format": {"type": "string", "enum": ["auto", "mcp", "openai_chat", "openai_responses", "anthropic", "gemini"]},
                "strict": {"type": "boolean"},
            },
            "required": ["tools", "target_format"],
        },
    },
    {
        "name": "detect_format",
        "description": "Detect the vendor schema format of a tool definition list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "check_roundtrip",
        "description": "Verify structural equivalence after converting tools through a target format and back.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "target_format": {"type": "string", "enum": ["mcp", "openai_chat", "openai_responses", "anthropic", "gemini"]},
                "source_format": {"type": "string", "enum": ["auto", "mcp", "openai_chat", "openai_responses", "anthropic", "gemini"]},
            },
            "required": ["tools", "target_format"],
        },
    },
    {
        "name": "list_formats",
        "description": "List supported tool-schema formats and envelope key conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _detect_one(tool: dict[str, Any]) -> str:
    if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
        return "openai_chat"
    if tool.get("type") == "function" and "parameters" in tool:
        return "openai_responses"
    if "input_schema" in tool:
        return "anthropic"
    if "inputSchema" in tool:
        return "mcp"
    params = tool.get("parameters")
    if isinstance(params, dict):
        t = params.get("type")
        if isinstance(t, str) and t.isupper():
            return "gemini"
        return "openai_responses"
    return "mcp"


def detect_format(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Infer the vendor tool-schema format for a list of tool objects."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    per_item = [_detect_one(t) for t in tools if isinstance(t, dict)]
    if not per_item:
        raise ValueError("tools contains no objects")
    dominant = max(set(per_item), key=per_item.count)
    return {
        "detected_format": dominant,
        "mixed_formats": len(set(per_item)) > 1,
        "per_tool_formats": per_item,
    }


def _lowercase_types(node: Any) -> Any:
    if isinstance(node, list):
        return [_lowercase_types(x) for x in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for k, v in node.items():
        if k == "type":
            if isinstance(v, str):
                out[k] = v.lower()
            elif isinstance(v, list):
                out[k] = [str(x).lower() for x in v]
            else:
                out[k] = v
        elif k in ("properties", "$defs", "definitions") and isinstance(v, dict):
            out[k] = {pk: _lowercase_types(pv) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            out[k] = _lowercase_types(v)
        elif k in ("anyOf", "allOf", "oneOf") and isinstance(v, list):
            out[k] = [_lowercase_types(b) for b in v]
        else:
            out[k] = copy.deepcopy(v)
    return out


def _to_gemini_schema(node: Any, tool_name: str, warnings: list[str]) -> Any:
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in _GEMINI_UNSUPPORTED:
            warnings.append(f"{tool_name}: stripped '{k}' for Gemini compatibility.")
            continue
        if k == "type":
            if isinstance(v, list):
                non_null = [str(x).lower() for x in v if str(x).lower() != "null"]
                chosen = non_null[0] if non_null else "string"
                out["type"] = _GEMINI_TYPE_MAP.get(chosen, chosen.upper())
                if "null" in [str(x).lower() for x in v]:
                    out["nullable"] = True
            elif isinstance(v, str):
                out["type"] = _GEMINI_TYPE_MAP.get(v.lower(), v.upper())
        elif k == "properties" and isinstance(v, dict):
            out["properties"] = {pk: _to_gemini_schema(pv, f"{tool_name}.{pk}", warnings) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            out["items"] = _to_gemini_schema(v, f"{tool_name}[]", warnings)
        elif k == "anyOf" and isinstance(v, list):
            non_null = [b for b in v if isinstance(b, dict) and str(b.get("type", "")).lower() != "null"]
            if non_null:
                converted = _to_gemini_schema(non_null[0], tool_name, warnings)
                if isinstance(converted, dict) and len(non_null) < len(v):
                    converted["nullable"] = True
                warnings.append(f"{tool_name}: simplified anyOf union for Gemini.")
                return converted
        else:
            out[k] = copy.deepcopy(v)
    return out


def _apply_strict(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return schema
    out = copy.deepcopy(schema)
    if out.get("type") == "object" or "properties" in out:
        out["additionalProperties"] = False
        props = out.get("properties")
        if isinstance(props, dict):
            out["required"] = list(props.keys())
            out["properties"] = {k: _apply_strict(v) for k, v in props.items()}
    if "items" in out and isinstance(out["items"], dict):
        out["items"] = _apply_strict(out["items"])
    return out


def _to_canonical(tool: dict[str, Any], fmt: str) -> dict[str, Any]:
    if fmt == "openai_chat":
        fn = tool.get("function", {}) if isinstance(tool.get("function"), dict) else {}
        return {
            "name": str(fn.get("name", tool.get("name", ""))).strip(),
            "description": str(fn.get("description", tool.get("description", ""))).strip(),
            "schema": _lowercase_types(fn.get("parameters", {"type": "object", "properties": {}})),
        }
    if fmt == "openai_responses":
        return {
            "name": str(tool.get("name", "")).strip(),
            "description": str(tool.get("description", "")).strip(),
            "schema": _lowercase_types(tool.get("parameters", {"type": "object", "properties": {}})),
        }
    if fmt == "anthropic":
        return {
            "name": str(tool.get("name", "")).strip(),
            "description": str(tool.get("description", "")).strip(),
            "schema": _lowercase_types(tool.get("input_schema", {"type": "object", "properties": {}})),
        }
    if fmt == "gemini":
        return {
            "name": str(tool.get("name", "")).strip(),
            "description": str(tool.get("description", "")).strip(),
            "schema": _lowercase_types(tool.get("parameters", {"type": "object", "properties": {}})),
        }
    return {
        "name": str(tool.get("name", "")).strip(),
        "description": str(tool.get("description", "")).strip(),
        "schema": _lowercase_types(tool.get("inputSchema", {"type": "object", "properties": {}})),
    }


def _from_canonical(canon: dict[str, Any], target_fmt: str, strict: bool, warnings: list[str]) -> dict[str, Any]:
    name = canon["name"]
    desc = canon["description"]
    schema = copy.deepcopy(canon["schema"])
    if strict and target_fmt in ("openai_chat", "openai_responses", "mcp"):
        schema = _apply_strict(schema)

    if target_fmt == "mcp":
        return {"name": name, "description": desc, "inputSchema": schema}
    if target_fmt == "anthropic":
        return {"name": name, "description": desc, "input_schema": schema}
    if target_fmt == "openai_chat":
        fn: dict[str, Any] = {"name": name, "description": desc, "parameters": schema}
        if strict:
            fn["strict"] = True
        return {"type": "function", "function": fn}
    if target_fmt == "openai_responses":
        obj: dict[str, Any] = {"type": "function", "name": name, "description": desc, "parameters": schema}
        if strict:
            obj["strict"] = True
        return obj
    if target_fmt == "gemini":
        return {"name": name, "description": desc, "parameters": _to_gemini_schema(schema, name, warnings)}
    raise ValueError(f"Unsupported target_format: '{target_fmt}'")


def convert_tools(
    tools: list[dict[str, Any]],
    target_format: str,
    source_format: str = "auto",
    strict: bool = False,
) -> dict[str, Any]:
    """Convert tool specs between supported vendor formats."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    if target_format not in _FORMATS:
        raise ValueError(f"target_format must be one of {sorted(_FORMATS.keys())}")
    if source_format != "auto" and source_format not in _FORMATS:
        raise ValueError(f"source_format must be 'auto' or one of {sorted(_FORMATS.keys())}")

    src_fmt = detect_format(tools)["detected_format"] if source_format == "auto" else source_format
    converted: list[dict[str, Any]] = []
    warnings: list[str] = []

    for idx, tool in enumerate(tools):
        if not isinstance(tool, dict):
            raise ValueError(f"tool[{idx}] must be an object")
        item_fmt = _detect_one(tool) if source_format == "auto" else src_fmt
        canon = _to_canonical(tool, item_fmt)
        if not canon["name"]:
            raise ValueError(f"tool[{idx}] missing non-empty name")
        converted.append(_from_canonical(canon, target_format, strict=strict, warnings=warnings))

    return {
        "source_format": src_fmt,
        "target_format": target_format,
        "tool_count": len(converted),
        "strict": strict,
        "warning_count": len(warnings),
        "warnings": warnings,
        "tools": converted,
    }


def check_roundtrip(
    tools: list[dict[str, Any]],
    target_format: str,
    source_format: str = "auto",
) -> dict[str, Any]:
    """Verify core schema equivalence across source -> target -> source."""
    src_fmt = detect_format(tools)["detected_format"] if source_format == "auto" else source_format
    fwd = convert_tools(tools, target_format=target_format, source_format=src_fmt)
    back = convert_tools(fwd["tools"], target_format=src_fmt, source_format=target_format)

    diffs: list[str] = []
    for orig, rt in zip(tools, back["tools"]):
        c1 = _to_canonical(orig, src_fmt)
        c2 = _to_canonical(rt, src_fmt)
        if c1["name"] != c2["name"]:
            diffs.append(f"name mismatch: {c1['name']} != {c2['name']}")
        if c1["schema"].get("required", []) != c2["schema"].get("required", []):
            diffs.append(f"{c1['name']}: required list changed")
        p1 = sorted((c1["schema"].get("properties") or {}).keys())
        p2 = sorted((c2["schema"].get("properties") or {}).keys())
        if p1 != p2:
            diffs.append(f"{c1['name']}: properties changed ({p1} vs {p2})")

    return {
        "source_format": src_fmt,
        "target_format": target_format,
        "lossless_core": len(diffs) == 0,
        "diffs": diffs,
        "conversion_warnings": fwd["warnings"],
    }


def list_formats() -> dict[str, Any]:
    """Return supported vendor formats and metadata."""
    return {"format_count": len(_FORMATS), "formats": _FORMATS}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "convert_tools":
            result = convert_tools(
                tools=args["tools"],
                target_format=str(args["target_format"]),
                source_format=str(args.get("source_format", "auto")),
                strict=bool(args.get("strict", False)),
            )
        elif tool_name == "detect_format":
            result = detect_format(args["tools"])
        elif tool_name == "check_roundtrip":
            result = check_roundtrip(
                tools=args["tools"],
                target_format=str(args["target_format"]),
                source_format=str(args.get("source_format", "auto")),
            )
        elif tool_name == "list_formats":
            result = list_formats()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-vendor tool schema converter")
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
