"""Pure-stdlib MCP TOOL_SPEC JSON-Schema boundary and negative QA case generator."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-tool-arg-fuzz-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_cases_for_tool",
        "description": "Synthesize valid, boundary, and negative argument payloads for a single MCP tool spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "object"},
                "include_extra_key": {"type": "boolean"},
            },
            "required": ["tool_spec"],
        },
    },
    {
        "name": "generate_suite",
        "description": "Synthesize boundary and negative QA cases for every tool in a TOOL_SPEC catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "include_extra_key": {"type": "boolean"},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "evaluate_compliance",
        "description": "Score handler response reports against expected QA case outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
                "outcomes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cases", "outcomes"],
        },
    },
    {
        "name": "summarize_coverage",
        "description": "Summarize schema constraint density and QA case coverage for a TOOL_SPEC list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tools"],
        },
    },
]


def _valid_value(prop_schema: dict[str, Any]) -> Any:
    if "const" in prop_schema:
        return copy.deepcopy(prop_schema["const"])
    if "default" in prop_schema:
        return copy.deepcopy(prop_schema["default"])
    if "enum" in prop_schema and isinstance(prop_schema["enum"], list) and prop_schema["enum"]:
        return copy.deepcopy(prop_schema["enum"][0])
    ptype = prop_schema.get("type", "string")
    if isinstance(ptype, list):
        ptype = next((t for t in ptype if t != "null"), "string")
    if ptype == "integer":
        return int(prop_schema.get("minimum", 1))
    if ptype == "number":
        return float(prop_schema.get("minimum", 1.0))
    if ptype == "boolean":
        return True
    if ptype == "array":
        item_s = prop_schema.get("items", {"type": "string"})
        min_items = max(1, int(prop_schema.get("minItems", 1)))
        return [_valid_value(item_s) if isinstance(item_s, dict) else "item" for _ in range(min_items)]
    if ptype == "object":
        props = prop_schema.get("properties", {}) if isinstance(prop_schema.get("properties"), dict) else {}
        reqs = prop_schema.get("required", []) if isinstance(prop_schema.get("required"), list) else []
        return {k: _valid_value(props[k]) for k in reqs if k in props and isinstance(props[k], dict)}
    min_len = max(1, int(prop_schema.get("minLength", 1)))
    base = "sample"
    return base if len(base) >= min_len else (base + "x" * (min_len - len(base)))


def _wrong_type_value(prop_schema: dict[str, Any]) -> Any:
    ptype = prop_schema.get("type", "string")
    if isinstance(ptype, list):
        ptype = next((t for t in ptype if t != "null"), "string")
    if ptype == "string":
        return 12345
    if ptype in ("integer", "number"):
        return "not-a-number"
    if ptype == "boolean":
        return "not-a-bool"
    if ptype == "array":
        return "not-an-array"
    if ptype == "object":
        return ["not-an-object"]
    return "unexpected"


def generate_cases_for_tool(tool_spec: dict[str, Any], include_extra_key: bool = True) -> dict[str, Any]:
    """Synthesize valid, boundary, and negative payloads for one tool spec."""
    if not isinstance(tool_spec, dict) or not str(tool_spec.get("name", "")).strip():
        raise ValueError("tool_spec must be an object with a non-empty 'name'")
    name = str(tool_spec["name"]).strip()
    schema = tool_spec.get("inputSchema", {})
    if not isinstance(schema, dict):
        raise ValueError("tool_spec.inputSchema must be an object")

    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = [str(r) for r in schema.get("required", [])] if isinstance(schema.get("required"), list) else []

    baseline: dict[str, Any] = {}
    for k, pschema in props.items():
        if isinstance(pschema, dict):
            if k in required or "default" in pschema:
                baseline[k] = _valid_value(pschema)

    cases: list[dict[str, Any]] = [
        {
            "case_id": f"{name}:valid_baseline",
            "tool": name,
            "category": "valid_baseline",
            "expect_ok": True,
            "arguments": copy.deepcopy(baseline),
            "note": "Baseline valid payload satisfying required properties.",
        }
    ]

    # Empty object when required fields exist
    if required:
        cases.append({
            "case_id": f"{name}:empty_args",
            "tool": name,
            "category": "missing_required",
            "expect_ok": False,
            "arguments": {},
            "note": "Empty object omits all required parameters.",
        })

    # Missing each required field one at a time
    for req in required:
        payload = copy.deepcopy(baseline)
        payload.pop(req, None)
        cases.append({
            "case_id": f"{name}:missing_{req}",
            "tool": name,
            "category": "missing_required",
            "expect_ok": False,
            "arguments": payload,
            "note": f"Omits required parameter '{req}'.",
        })

    # Wrong-type, enum-invalid, null, and numeric/string boundary cases
    for key, pschema in props.items():
        if not isinstance(pschema, dict):
            continue
        wt = copy.deepcopy(baseline)
        wt[key] = _wrong_type_value(pschema)
        cases.append({
            "case_id": f"{name}:wrong_type_{key}",
            "tool": name,
            "category": "wrong_type",
            "expect_ok": False,
            "arguments": wt,
            "note": f"Passes incompatible type for '{key}'.",
        })

        if "enum" in pschema and isinstance(pschema["enum"], list) and pschema["enum"]:
            ev = copy.deepcopy(baseline)
            ev[key] = "__INVALID_ENUM_SENTINEL__"
            cases.append({
                "case_id": f"{name}:enum_invalid_{key}",
                "tool": name,
                "category": "enum_invalid",
                "expect_ok": False,
                "arguments": ev,
                "note": f"Passes value outside allowed enum for '{key}'.",
            })

        ptype = pschema.get("type")
        if ptype in ("integer", "number"):
            if "minimum" in pschema:
                edge = copy.deepcopy(baseline)
                edge[key] = pschema["minimum"] - 1
                cases.append({
                    "case_id": f"{name}:below_min_{key}",
                    "tool": name,
                    "category": "range_edge",
                    "expect_ok": False,
                    "arguments": edge,
                    "note": f"Passes value below minimum ({pschema['minimum']}) for '{key}'.",
                })
            if "maximum" in pschema:
                edge = copy.deepcopy(baseline)
                edge[key] = pschema["maximum"] + 1
                cases.append({
                    "case_id": f"{name}:above_max_{key}",
                    "tool": name,
                    "category": "range_edge",
                    "expect_ok": False,
                    "arguments": edge,
                    "note": f"Passes value above maximum ({pschema['maximum']}) for '{key}'.",
                })
        elif ptype == "string":
            if int(pschema.get("minLength", 0)) > 0:
                edge = copy.deepcopy(baseline)
                edge[key] = ""
                cases.append({
                    "case_id": f"{name}:empty_string_{key}",
                    "tool": name,
                    "category": "length_edge",
                    "expect_ok": False,
                    "arguments": edge,
                    "note": f"Passes empty string violating minLength for '{key}'.",
                })

    if include_extra_key and schema.get("additionalProperties") is False:
        extra = copy.deepcopy(baseline)
        extra["__unexpected_qa_field__"] = "x"
        cases.append({
            "case_id": f"{name}:unexpected_property",
            "tool": name,
            "category": "unexpected_property",
            "expect_ok": False,
            "arguments": extra,
            "note": "Adds unexpected property when additionalProperties is false.",
        })

    by_cat = dict(sorted(Counter(c["category"] for c in cases).items()))
    return {
        "tool": name,
        "case_count": len(cases),
        "category_counts": by_cat,
        "cases": cases,
    }


def generate_suite(tools: list[dict[str, Any]], include_extra_key: bool = True) -> dict[str, Any]:
    """Generate boundary and negative QA cases for all tools in a catalog."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list of objects")
    all_cases: list[dict[str, Any]] = []
    per_tool: dict[str, int] = {}
    cat_counts: Counter[str] = Counter()

    for spec in tools:
        rep = generate_cases_for_tool(spec, include_extra_key=include_extra_key)
        all_cases.extend(rep["cases"])
        per_tool[rep["tool"]] = rep["case_count"]
        cat_counts.update(rep["category_counts"])

    return {
        "tool_count": len(tools),
        "total_cases": len(all_cases),
        "cases_per_tool": per_tool,
        "category_counts": dict(sorted(cat_counts.items())),
        "cases": all_cases,
    }


def evaluate_compliance(cases: list[dict[str, Any]], outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Score actual handler outcome records against expected QA case outcomes."""
    if not isinstance(cases, list) or not isinstance(outcomes, list):
        raise ValueError("cases and outcomes must be lists")
    outcome_map = {str(o.get("case_id")): o for o in outcomes if isinstance(o, dict) and "case_id" in o}
    passed = 0
    failed: list[dict[str, Any]] = []
    missing: list[str] = []

    for c in cases:
        cid = str(c.get("case_id", ""))
        expect_ok = bool(c.get("expect_ok", False))
        if cid not in outcome_map:
            missing.append(cid)
            continue
        actual = outcome_map[cid]
        actual_ok = bool(actual.get("ok", False))
        crashed = bool(actual.get("exception") or actual.get("crashed"))
        if crashed:
            failed.append({"case_id": cid, "reason": "unhandled_exception", "expect_ok": expect_ok, "actual_ok": actual_ok})
        elif actual_ok == expect_ok:
            passed += 1
        else:
            reason = "accepted_invalid_input" if not expect_ok else "rejected_valid_input"
            failed.append({"case_id": cid, "reason": reason, "expect_ok": expect_ok, "actual_ok": actual_ok})

    evaluated = len(cases) - len(missing)
    return {
        "total_cases": len(cases),
        "evaluated": evaluated,
        "passed": passed,
        "failed_count": len(failed),
        "missing_outcomes": missing,
        "compliance_score_pct": round((passed / evaluated * 100.0) if evaluated else 0.0, 2),
        "failures": failed,
    }


def summarize_coverage(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize parameter types and constraint coverage across a TOOL_SPEC list."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    type_counts: Counter[str] = Counter()
    total_params = 0
    constrained_params = 0
    required_params = 0

    for spec in tools:
        schema = spec.get("inputSchema", {}) if isinstance(spec, dict) else {}
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        reqs = set(schema.get("required", [])) if isinstance(schema.get("required"), list) else set()
        required_params += len(reqs)
        for pval in props.values():
            if not isinstance(pval, dict):
                continue
            total_params += 1
            t = pval.get("type", "untyped")
            type_counts[str(t)] += 1
            if any(k in pval for k in ("enum", "minimum", "maximum", "minLength", "maxLength", "pattern", "const")):
                constrained_params += 1

    return {
        "tool_count": len(tools),
        "total_parameters": total_params,
        "required_parameters": required_params,
        "constrained_parameters": constrained_params,
        "constraint_ratio": round((constrained_params / total_params) if total_params else 0.0, 4),
        "type_distribution": dict(sorted(type_counts.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_cases_for_tool":
            result = generate_cases_for_tool(
                tool_spec=args["tool_spec"],
                include_extra_key=bool(args.get("include_extra_key", True)),
            )
        elif tool_name == "generate_suite":
            result = generate_suite(
                tools=args["tools"],
                include_extra_key=bool(args.get("include_extra_key", True)),
            )
        elif tool_name == "evaluate_compliance":
            result = evaluate_compliance(args["cases"], args["outcomes"])
        elif tool_name == "summarize_coverage":
            result = summarize_coverage(args["tools"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="MCP TOOL_SPEC boundary & negative QA generator")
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
