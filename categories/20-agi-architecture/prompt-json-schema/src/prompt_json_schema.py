"""Prompt-to-JSON-Schema output contract auditor checking field, required, enum, and bound parity."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-json-schema"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_contract_alignment",
        "description": "Audit natural-language prompt output instructions against a JSON Schema contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "schema": {"type": "object"},
            },
            "required": ["prompt", "schema"],
        },
    },
    {
        "name": "extract_schema_contract",
        "description": "Extract flat field names, required keys, enum values, and numeric/length constraints from a JSON Schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_contract_clause",
        "description": "Generate concise, unambiguous prompt instructions matching a JSON Schema contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "language": {"type": "string", "default": "en"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "check_enum_parity",
        "description": "Verify every enum value in a JSON Schema appears verbatim in the prompt instructions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "schema": {"type": "object"},
            },
            "required": ["prompt", "schema"],
        },
    },
]


def _flatten_schema(schema: dict[str, Any], prefix: str = "") -> tuple[dict[str, dict[str, Any]], set[str]]:
    fields: dict[str, dict[str, Any]] = {}
    required_paths: set[str] = set()
    props = schema.get("properties")
    req_list = set(str(r) for r in schema.get("required", []))
    if isinstance(props, dict):
        for key, spec in props.items():
            if not isinstance(spec, dict):
                continue
            full = f"{prefix}.{key}" if prefix else str(key)
            fields[full] = spec
            if key in req_list:
                required_paths.add(full)
            if spec.get("type") == "object" and isinstance(spec.get("properties"), dict):
                sub_f, sub_r = _flatten_schema(spec, prefix=full)
                fields.update(sub_f)
                required_paths.update(sub_r)
            elif spec.get("type") == "array" and isinstance(spec.get("items"), dict):
                items = spec["items"]
                if isinstance(items.get("properties"), dict):
                    sub_f, sub_r = _flatten_schema(items, prefix=f"{full}[]")
                    fields.update(sub_f)
                    required_paths.update(sub_r)
    return fields, required_paths


def _extract_constraints(spec: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    for key in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "pattern", "format"):
        if key in spec:
            notes.append(f"{key}={spec[key]}")
    return notes


def extract_schema_contract(schema: dict[str, Any]) -> dict[str, Any]:
    """Summarize properties, required fields, enums, and bounds in a JSON Schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    fields, required_paths = _flatten_schema(schema)
    field_summaries: list[dict[str, Any]] = []
    enums: dict[str, list[Any]] = {}
    for path, spec in sorted(fields.items()):
        ftype = spec.get("type", "any")
        enum_vals = spec.get("enum")
        if isinstance(enum_vals, list):
            enums[path] = enum_vals
        field_summaries.append({
            "path": path,
            "leaf": path.split(".")[-1].replace("[]", ""),
            "type": ftype,
            "required": path in required_paths,
            "enum": enum_vals if isinstance(enum_vals, list) else None,
            "constraints": _extract_constraints(spec),
        })
    return {
        "plugin_id": PLUGIN_ID,
        "field_count": len(field_summaries),
        "required_count": len(required_paths),
        "required_fields": sorted(required_paths),
        "enums": enums,
        "additional_properties": schema.get("additionalProperties", True),
        "fields": field_summaries,
    }


def _extract_prompt_json_keys(prompt: str) -> set[str]:
    keys: set[str] = set()
    # Match quoted keys like "field_name": and backticked identifiers like `field_name`.
    for m in re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*[:]', prompt):
        keys.add(m)
    for m in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", prompt):
        keys.add(m)
    return keys


def _leaf_mentioned(prompt: str, leaf: str) -> bool:
    pat = r"(?<![A-Za-z0-9_])" + re.escape(leaf) + r"(?![A-Za-z0-9_])"
    return re.search(pat, prompt) is not None


def check_enum_parity(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Verify schema enum values appear in the prompt text."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    contract = extract_schema_contract(schema)
    missing: dict[str, list[Any]] = {}
    checked = 0
    for path, vals in sorted(contract["enums"].items()):
        absent = []
        for val in vals:
            checked += 1
            if str(val) not in prompt:
                absent.append(val)
        if absent:
            missing[path] = absent
    return {
        "plugin_id": PLUGIN_ID,
        "enum_fields_count": len(contract["enums"]),
        "enum_values_checked": checked,
        "missing_enum_values": missing,
        "parity_ok": len(missing) == 0,
    }


def audit_contract_alignment(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Compare prompt instructions against JSON Schema fields, required flags, enums, and bounds."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    contract = extract_schema_contract(schema)
    schema_leaves = {f["leaf"] for f in contract["fields"]}
    required_leaves = {f["leaf"] for f in contract["fields"] if f["required"]}
    prompt_keys = _extract_prompt_json_keys(prompt)

    missing_required = sorted(k for k in required_leaves if not _leaf_mentioned(prompt, k))
    missing_optional = sorted(k for k in (schema_leaves - required_leaves) if not _leaf_mentioned(prompt, k))
    phantom_keys = sorted(k for k in prompt_keys if k not in schema_leaves)
    enum_report = check_enum_parity(prompt, schema)

    undocumented_bounds: list[dict[str, str]] = []
    for f in contract["fields"]:
        for c in f["constraints"]:
            _, val = c.split("=", 1)
            if val and val not in prompt:
                undocumented_bounds.append({"field": f["path"], "constraint": c})

    score = 100.0
    score -= len(missing_required) * 20.0
    score -= len(phantom_keys) * 15.0
    score -= len(missing_optional) * 6.0
    score -= sum(len(v) for v in enum_report["missing_enum_values"].values()) * 8.0
    score -= min(15.0, len(undocumented_bounds) * 3.0)
    final_score = round(max(0.0, score), 1)
    verdict = "aligned" if final_score >= 90.0 and not missing_required and not phantom_keys else (
        "warn" if final_score >= 65.0 else "mismatch"
    )

    if schema.get("additionalProperties") is False and "only" not in prompt.lower() and "额外" not in prompt and "no extra" not in prompt.lower():
        strict_note = "Schema sets additionalProperties=false; prompt should forbid extra keys."
    else:
        strict_note = ""

    return {
        "plugin_id": PLUGIN_ID,
        "alignment_score": final_score,
        "verdict": verdict,
        "missing_required_fields": missing_required,
        "missing_optional_fields": missing_optional,
        "phantom_prompt_keys": phantom_keys,
        "missing_enum_values": enum_report["missing_enum_values"],
        "undocumented_constraints": undocumented_bounds,
        "additional_properties_note": strict_note,
    }


def generate_contract_clause(schema: dict[str, Any], language: str = "en") -> dict[str, Any]:
    """Generate a concise canonical prompt output clause from a JSON Schema."""
    contract = extract_schema_contract(schema)
    lang = language.lower()
    lines: list[str] = []
    if lang.startswith("zh"):
        lines.append("请严格返回一个符合以下契约的 JSON 对象，不要包含额外字段：" if contract["additional_properties"] is False else "请返回符合以下契约的 JSON 对象：")
    else:
        lines.append("Return a strict JSON object with no extra keys matching:" if contract["additional_properties"] is False else "Return a valid JSON object matching:")

    for f in contract["fields"]:
        req_lbl = ("必填" if f["required"] else "可选") if lang.startswith("zh") else ("required" if f["required"] else "optional")
        parts = [f"- `{f['path']}` ({f['type']}, {req_lbl})"]
        if f["enum"] is not None:
            joined = ", ".join(json.dumps(v, ensure_ascii=False) for v in f["enum"])
            parts.append(f"enum: [{joined}]")
        if f["constraints"]:
            parts.append("; ".join(f["constraints"]))
        lines.append(" ".join(parts))

    return {
        "plugin_id": PLUGIN_ID,
        "language": lang,
        "field_count": contract["field_count"],
        "clause": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_contract_alignment":
        return audit_contract_alignment(prompt=args["prompt"], schema=args["schema"])
    if name == "extract_schema_contract":
        return extract_schema_contract(schema=args["schema"])
    if name == "generate_contract_clause":
        return generate_contract_clause(schema=args["schema"], language=str(args.get("language", "en")))
    if name == "check_enum_parity":
        return check_enum_parity(prompt=args["prompt"], schema=args["schema"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt-to-JSON-Schema Output Contract QA CLI")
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
