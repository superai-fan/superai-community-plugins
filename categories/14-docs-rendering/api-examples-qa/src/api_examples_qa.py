"""OpenAPI 3.x inline JSON example validator against component schemas."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-examples-qa"

_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_openapi_examples",
        "description": "Validate all inline requestBody and response JSON examples in an OpenAPI 3.x spec.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "validate_payload_against_schema",
        "description": "Validate a single JSON payload against a JSON Schema / OpenAPI Schema object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {},
                "schema": {"type": "object"},
                "spec": {"type": "object"},
            },
            "required": ["payload", "schema"],
        },
    },
    {
        "name": "find_missing_examples",
        "description": "Identify OpenAPI operations and response schemas that lack inline JSON examples.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "render_example_qa_report",
        "description": "Render a Markdown QA report combining example coverage and schema drift findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}, "title": {"type": "string"}},
            "required": ["spec"],
        },
    },
]


def _resolve_ref(spec: dict[str, Any] | None, schema: dict[str, Any], depth: int = 0) -> dict[str, Any]:
    if not isinstance(schema, dict) or depth > 8:
        return {}
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/") and isinstance(spec, dict):
        node: Any = spec
        for part in ref[2:].split("/"):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return {}
        if isinstance(node, dict):
            return _resolve_ref(spec, node, depth + 1)
    return schema


def _check_value(
    val: Any,
    schema: dict[str, Any],
    spec: dict[str, Any] | None,
    path: str,
    errors: list[dict[str, str]],
    depth: int = 0,
) -> None:
    if depth > 12:
        return
    resolved = _resolve_ref(spec, schema)
    if not resolved:
        return

    if val is None:
        if resolved.get("nullable") is True or resolved.get("type") == "null":
            return
        errors.append({"path": path, "code": "unexpected_null", "message": "Value is null but schema is not nullable"})
        return

    if "enum" in resolved and isinstance(resolved["enum"], list):
        if val not in resolved["enum"]:
            errors.append(
                {
                    "path": path,
                    "code": "enum_mismatch",
                    "message": f"Value {val!r} not in allowed enum {resolved['enum']}",
                }
            )

    stype = resolved.get("type")
    if stype == "string":
        if not isinstance(val, str):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected string, got {type(val).__name__}"})
            return
        min_l = resolved.get("minLength")
        max_l = resolved.get("maxLength")
        if isinstance(min_l, int) and len(val) < min_l:
            errors.append({"path": path, "code": "min_length", "message": f"Length {len(val)} < minLength {min_l}"})
        if isinstance(max_l, int) and len(val) > max_l:
            errors.append({"path": path, "code": "max_length", "message": f"Length {len(val)} > maxLength {max_l}"})
        pat = resolved.get("pattern")
        if isinstance(pat, str) and not re.search(pat, val):
            errors.append({"path": path, "code": "pattern_mismatch", "message": f"Value does not match pattern {pat}"})
        return

    if stype == "integer":
        if isinstance(val, bool) or not isinstance(val, int):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected integer, got {type(val).__name__}"})
            return
    elif stype == "number":
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected number, got {type(val).__name__}"})
            return
    elif stype == "boolean":
        if not isinstance(val, bool):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected boolean, got {type(val).__name__}"})
            return

    if stype in ("integer", "number"):
        lo = resolved.get("minimum")
        hi = resolved.get("maximum")
        if isinstance(lo, (int, float)) and val < lo:
            errors.append({"path": path, "code": "minimum", "message": f"Value {val} < minimum {lo}"})
        if isinstance(hi, (int, float)) and val > hi:
            errors.append({"path": path, "code": "maximum", "message": f"Value {val} > maximum {hi}"})
        return

    if stype == "array" or "items" in resolved:
        if not isinstance(val, list):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected array, got {type(val).__name__}"})
            return
        item_schema = resolved.get("items")
        if isinstance(item_schema, dict):
            for idx, elem in enumerate(val):
                _check_value(elem, item_schema, spec, f"{path}[{idx}]", errors, depth + 1)
        return

    if stype == "object" or "properties" in resolved or "required" in resolved:
        if not isinstance(val, dict):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected object, got {type(val).__name__}"})
            return
        req = resolved.get("required") or []
        for field in req:
            if field not in val:
                errors.append({"path": f"{path}.{field}", "code": "missing_required", "message": f"Missing required property '{field}'"})
        props = resolved.get("properties") or {}
        for k, v in val.items():
            if k in props and isinstance(props[k], dict):
                _check_value(v, props[k], spec, f"{path}.{k}", errors, depth + 1)
            elif resolved.get("additionalProperties") is False:
                errors.append({"path": f"{path}.{k}", "code": "additional_property", "message": f"Unexpected property '{k}'"})


def validate_payload_against_schema(
    payload: Any,
    schema: dict[str, Any],
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate one JSON value against a schema definition."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a dict")
    errors: list[dict[str, str]] = []
    _check_value(payload, schema, spec, "$", errors)
    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
    }


def _extract_media_examples(media: dict[str, Any]) -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    if "example" in media:
        found.append(("example", media["example"]))
    examples = media.get("examples")
    if isinstance(examples, dict):
        for name, obj in examples.items():
            if isinstance(obj, dict) and "value" in obj:
                found.append((f"examples.{name}", obj["value"]))
    schema = media.get("schema")
    if isinstance(schema, dict) and "example" in schema:
        found.append(("schema.example", schema["example"]))
    return found


def validate_openapi_examples(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate all inline JSON body and response examples in an OpenAPI spec."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    checked = 0
    failed = 0
    findings: list[dict[str, Any]] = []

    for route, path_item in (spec.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        for method in _METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            loc_base = f"{method.upper()} {route}"

            rb = op.get("requestBody") or {}
            if isinstance(rb, dict):
                for mtype, media in (rb.get("content") or {}).items():
                    if not isinstance(media, dict) or "json" not in mtype.lower():
                        continue
                    schema = media.get("schema")
                    if not isinstance(schema, dict):
                        continue
                    for ex_name, ex_val in _extract_media_examples(media):
                        checked += 1
                        res = validate_payload_against_schema(ex_val, schema, spec=spec)
                        if not res["valid"]:
                            failed += 1
                            findings.append({"location": f"{loc_base} body ({ex_name})", "errors": res["errors"]})

            for code, resp in (op.get("responses") or {}).items():
                if not isinstance(resp, dict):
                    continue
                for mtype, media in (resp.get("content") or {}).items():
                    if not isinstance(media, dict) or "json" not in mtype.lower():
                        continue
                    schema = media.get("schema")
                    if not isinstance(schema, dict):
                        continue
                    for ex_name, ex_val in _extract_media_examples(media):
                        checked += 1
                        res = validate_payload_against_schema(ex_val, schema, spec=spec)
                        if not res["valid"]:
                            failed += 1
                            findings.append({"location": f"{loc_base} resp {code} ({ex_name})", "errors": res["errors"]})

    return {
        "valid": failed == 0,
        "examples_checked": checked,
        "examples_failed": failed,
        "findings": findings,
    }


def find_missing_examples(spec: dict[str, Any]) -> dict[str, Any]:
    """List OpenAPI JSON request/response entries without inline examples."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    missing: list[str] = []
    total_slots = 0
    for route, path_item in (spec.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        for method in _METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            loc = f"{method.upper()} {route}"
            rb = op.get("requestBody") or {}
            if isinstance(rb, dict):
                for mtype, media in (rb.get("content") or {}).items():
                    if isinstance(media, dict) and "json" in mtype.lower():
                        total_slots += 1
                        if not _extract_media_examples(media):
                            missing.append(f"{loc} requestBody")
            for code, resp in (op.get("responses") or {}).items():
                if not isinstance(resp, dict):
                    continue
                for mtype, media in (resp.get("content") or {}).items():
                    if isinstance(media, dict) and "json" in mtype.lower():
                        total_slots += 1
                        if not _extract_media_examples(media):
                            missing.append(f"{loc} response {code}")
    cov = round(((total_slots - len(missing)) / total_slots) * 100.0, 1) if total_slots else 100.0
    return {
        "total_json_slots": total_slots,
        "missing_count": len(missing),
        "coverage_pct": cov,
        "missing": missing,
    }


def render_example_qa_report(spec: dict[str, Any], title: str = "OpenAPI Example QA Report") -> dict[str, Any]:
    """Format validation results and missing-example coverage as Markdown."""
    val = validate_openapi_examples(spec)
    cov = find_missing_examples(spec)
    status = "PASS" if val["valid"] else "FAIL"
    lines = [
        f"# {title}",
        "",
        f"- **Status:** {status} | **Checked:** {val['examples_checked']} | **Failed:** {val['examples_failed']} | **Coverage:** {cov['coverage_pct']:.1f}%",
    ]
    if val["findings"]:
        lines.extend(["", "## Schema Drift Findings", ""])
        for item in val["findings"]:
            lines.append(f"- **{item['location']}**")
            for err in item["errors"]:
                lines.append(f"  - `{err['path']}` [{err['code']}]: {err['message']}")
    if cov["missing"]:
        lines.extend(["", "## Missing Examples", ""])
        for m in cov["missing"]:
            lines.append(f"- `{m}`")
    return {
        "valid": val["valid"],
        "coverage_pct": cov["coverage_pct"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_openapi_examples":
        return validate_openapi_examples(args.get("spec"))
    if name == "validate_payload_against_schema":
        return validate_payload_against_schema(
            args.get("payload"),
            args.get("schema"),
            spec=args.get("spec"),
        )
    if name == "find_missing_examples":
        return find_missing_examples(args.get("spec"))
    if name == "render_example_qa_report":
        return render_example_qa_report(args.get("spec"), title=str(args.get("title", "OpenAPI Example QA Report")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenAPI example schema validator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
