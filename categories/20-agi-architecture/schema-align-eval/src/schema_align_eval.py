"""Batch JSON-Schema conformance grader, field precision/recall lab, and error taxonomy reporter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-schema-align-eval"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "grade_conformance",
        "description": "Batch-grade structured JSON outputs against a JSON Schema subset with field precision/recall and error taxonomy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "outputs": {"type": "array", "items": {"type": "object"}, "description": "List of {id, raw or data}."},
            },
            "required": ["schema", "outputs"],
        },
    },
    {
        "name": "compare_models",
        "description": "Compare multiple models' structured outputs against the same JSON Schema and rank them.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "model_outputs": {"type": "object", "description": "Mapping of {model_name: outputs_list}."},
            },
            "required": ["schema", "model_outputs"],
        },
    },
    {
        "name": "profile_field_errors",
        "description": "Summarize failure rates and top defect codes per schema field from a conformance report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report": {"type": "object"},
            },
            "required": ["report"],
        },
    },
    {
        "name": "summarize_schema_strictness",
        "description": "Inspect a JSON Schema's constraint strictness (required ratio, bounds, enums, additionalProperties).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
]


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


def _validate_value(value: Any, schema: dict[str, Any], path: str, errors: list[dict[str, str]]) -> None:
    stype = schema.get("type")
    if stype is not None:
        allowed = stype if isinstance(stype, list) else [stype]
        if not any(_check_type(value, t) for t in allowed):
            errors.append({"code": "TYPE_MISMATCH", "field": path, "message": f"Expected {allowed}, got {type(value).__name__}."})
            return

    if "enum" in schema and value not in schema["enum"]:
        errors.append({"code": "ENUM_VIOLATION", "field": path, "message": f"Value {value!r} not in enum."})

    if isinstance(value, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        for req in schema.get("required", []):
            if req not in value:
                errors.append({"code": "MISSING_REQUIRED", "field": f"{path}.{req}", "message": f"Missing required field '{req}'."})
        for key, val in value.items():
            if key in props and isinstance(props[key], dict):
                _validate_value(val, props[key], f"{path}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append({"code": "ADDITIONAL_PROPERTY", "field": f"{path}.{key}", "message": f"Unexpected property '{key}'."})

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            errors.append({"code": "MIN_ITEMS", "field": path, "message": f"Item count {len(value)} < {schema['minItems']}."})
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            errors.append({"code": "MAX_ITEMS", "field": path, "message": f"Item count {len(value)} > {schema['maxItems']}."})
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(value):
                _validate_value(item, schema["items"], f"{path}[{idx}]", errors)

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            errors.append({"code": "MIN_LENGTH", "field": path, "message": f"Length {len(value)} < {schema['minLength']}."})
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            errors.append({"code": "MAX_LENGTH", "field": path, "message": f"Length {len(value)} > {schema['maxLength']}."})
        if isinstance(schema.get("pattern"), str):
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append({"code": "PATTERN_MISMATCH", "field": path, "message": "String does not match pattern."})
            except re.error as exc:
                errors.append({"code": "INVALID_PATTERN", "field": path, "message": str(exc)})

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < float(schema["minimum"]):
            errors.append({"code": "BELOW_MINIMUM", "field": path, "message": f"Value {value} < {schema['minimum']}."})
        if "maximum" in schema and value > float(schema["maximum"]):
            errors.append({"code": "ABOVE_MAXIMUM", "field": path, "message": f"Value {value} > {schema['maximum']}."})


def _parse_entry(entry: dict[str, Any]) -> tuple[bool, Any, str]:
    if "data" in entry:
        return True, entry["data"], ""
    raw = entry.get("raw", "")
    if not isinstance(raw, str):
        return False, None, "raw output must be a string"
    try:
        return True, json.loads(raw), ""
    except json.JSONDecodeError as exc:
        return False, None, f"{exc.msg} at line {exc.lineno} col {exc.colno}"


def grade_conformance(schema: dict[str, Any], outputs: list[dict[str, Any]]) -> dict[str, Any]:
    """Batch-grade structured outputs against a JSON Schema subset."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    if not isinstance(outputs, list) or not outputs:
        raise ValueError("outputs must be a non-empty list")

    props = set(schema.get("properties", {}).keys()) if isinstance(schema.get("properties"), dict) else set()
    req_fields = set(schema.get("required", [])) if isinstance(schema.get("required"), list) else set()
    taxonomy: Counter[str] = Counter()
    results: list[dict[str, Any]] = []
    pass_count = 0
    parse_failures = 0
    tp_total = 0
    fp_total = 0
    fn_total = 0

    for idx, entry in enumerate(outputs):
        oid = str(entry.get("id", f"out_{idx + 1}"))
        ok, parsed, parse_err = _parse_entry(entry)
        if not ok:
            parse_failures += 1
            taxonomy["JSON_PARSE_ERROR"] += 1
            fn_total += len(req_fields)
            results.append({"id": oid, "passed": False, "parse_ok": False, "errors": [{"code": "JSON_PARSE_ERROR", "field": "$", "message": parse_err}]})
            continue

        errs: list[dict[str, str]] = []
        _validate_value(parsed, schema, "$", errs)
        for err in errs:
            taxonomy[err["code"]] += 1

        if isinstance(parsed, dict):
            actual_keys = set(parsed.keys())
            err_fields = {e["field"].removeprefix("$.") for e in errs if e["field"].startswith("$.")}
            valid_expected = (actual_keys & props) - err_fields
            tp_total += len(valid_expected)
            fp_total += len(actual_keys - props)
            fn_total += len(req_fields - actual_keys)

        passed = len(errs) == 0
        if passed:
            pass_count += 1
        results.append({"id": oid, "passed": passed, "parse_ok": True, "errors": errs})

    total = len(outputs)
    precision = round(tp_total / (tp_total + fp_total), 4) if (tp_total + fp_total) > 0 else (1.0 if pass_count == total else 0.0)
    recall = round(tp_total / (tp_total + fn_total), 4) if (tp_total + fn_total) > 0 else (1.0 if pass_count == total else 0.0)
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "total_outputs": total,
        "passed_count": pass_count,
        "conformance_rate": round(pass_count / total, 4),
        "parse_failure_count": parse_failures,
        "parse_success_rate": round((total - parse_failures) / total, 4),
        "field_precision": precision,
        "field_recall": recall,
        "field_f1": f1,
        "error_taxonomy": dict(taxonomy.most_common()),
        "results": results,
    }


def compare_models(schema: dict[str, Any], model_outputs: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Compare multiple models on the same JSON Schema conformance task."""
    if not isinstance(model_outputs, dict) or not model_outputs:
        raise ValueError("model_outputs must be a non-empty object")
    rows = []
    for name, outs in model_outputs.items():
        report = grade_conformance(schema, outs)
        rows.append(
            {
                "model": str(name),
                "conformance_rate": report["conformance_rate"],
                "parse_success_rate": report["parse_success_rate"],
                "field_precision": report["field_precision"],
                "field_recall": report["field_recall"],
                "field_f1": report["field_f1"],
                "total_outputs": report["total_outputs"],
            }
        )
    rows.sort(key=lambda r: (-r["conformance_rate"], -r["field_f1"], r["model"]))
    return {"plugin_id": PLUGIN_ID, "winner": rows[0]["model"], "leaderboard": rows}


def profile_field_errors(report: dict[str, Any]) -> dict[str, Any]:
    """Aggregate per-field error counts and top defect codes from a grade_conformance report."""
    if not isinstance(report, dict) or "results" not in report:
        raise ValueError("report must contain results")
    field_counts: Counter[str] = Counter()
    field_codes: dict[str, Counter[str]] = {}
    total = max(1, int(report.get("total_outputs", len(report["results"]))))
    for row in report["results"]:
        for err in row.get("errors", []):
            fld = str(err.get("field", "$"))
            code = str(err.get("code", "UNKNOWN"))
            field_counts[fld] += 1
            field_codes.setdefault(fld, Counter())[code] += 1

    profiles = [
        {
            "field": fld,
            "error_count": cnt,
            "error_rate": round(cnt / total, 4),
            "top_codes": dict(field_codes[fld].most_common(3)),
        }
        for fld, cnt in field_counts.most_common()
    ]
    return {"plugin_id": PLUGIN_ID, "problem_field_count": len(profiles), "fields": profiles}


def summarize_schema_strictness(schema: dict[str, Any]) -> dict[str, Any]:
    """Score how tightly constrained a JSON Schema object is."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required", []) if isinstance(schema.get("required"), list) else []
    prop_count = len(props)
    req_ratio = round(len(set(required) & set(props.keys())) / prop_count, 4) if prop_count > 0 else 0.0
    constrained = 0
    for ps in props.values():
        if isinstance(ps, dict) and any(k in ps for k in ("enum", "minimum", "maximum", "minLength", "maxLength", "pattern", "minItems", "maxItems")):
            constrained += 1
    constrained_ratio = round(constrained / prop_count, 4) if prop_count > 0 else 0.0
    add_props_closed = schema.get("additionalProperties") is False
    score = round(100.0 * (0.4 * req_ratio + 0.4 * constrained_ratio + (0.2 if add_props_closed else 0.0)), 2)
    return {
        "plugin_id": PLUGIN_ID,
        "property_count": prop_count,
        "required_ratio": req_ratio,
        "constrained_property_ratio": constrained_ratio,
        "additional_properties_closed": add_props_closed,
        "strictness_score": score,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "grade_conformance":
        return grade_conformance(schema=args["schema"], outputs=args["outputs"])
    if name == "compare_models":
        return compare_models(schema=args["schema"], model_outputs=args["model_outputs"])
    if name == "profile_field_errors":
        return profile_field_errors(report=args["report"])
    if name == "summarize_schema_strictness":
        return summarize_schema_strictness(schema=args["schema"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Structured Output JSON-Schema Conformance Lab CLI")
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
