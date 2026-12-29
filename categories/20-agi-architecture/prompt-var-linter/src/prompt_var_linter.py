"""Prompt template variable, brace hygiene, schema inference, and safe placeholder renderer."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-var-linter"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_template",
        "description": "Lint {{var}} and {var} prompt templates for undeclared/unused vars, brace errors, and style mixing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "declared_vars": {"type": "array", "items": {"type": "string"}},
                "defaults": {"type": "object"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "infer_input_schema",
        "description": "Infer a JSON Schema object describing required and optional template input variables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "defaults": {"type": "object"},
                "descriptions": {"type": "object"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "render_safe",
        "description": "Safely render {{var}} and {var} slots using supplied values and defaults without dynamic code execution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "values": {"type": "object"},
                "defaults": {"type": "object"},
                "strict": {"type": "boolean", "default": True},
            },
            "required": ["template", "values"],
        },
    },
    {
        "name": "extract_template_inventory",
        "description": "Inventory placeholders, counts, and syntax styles across multiple prompt templates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "templates": {"type": "object", "description": "Mapping of {template_name: template_text}."},
            },
            "required": ["templates"],
        },
    },
]


def _scan_placeholders(template: str) -> dict[str, Any]:
    double_vars = re.findall(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}", template)
    single_vars = re.findall(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}(?!\})", template)
    empty_braces = len(re.findall(r"\{\s*\}|\{\{\s*\}\}", template))
    invalid_tokens = re.findall(r"\{\{?\s*([^}\s][^}]*)\s*\}\}", template)
    bad_names = [tok.strip() for tok in invalid_tokens if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", tok.strip())]
    return {
        "double": double_vars,
        "single": single_vars,
        "all_used": sorted(set(double_vars + single_vars)),
        "counts": Counter(double_vars + single_vars),
        "empty_braces": empty_braces,
        "bad_names": bad_names,
    }


def _check_brace_balance(template: str) -> tuple[bool, int]:
    depth = 0
    for ch in template:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False, depth
    return depth == 0, depth


def lint_template(
    template: str,
    declared_vars: list[str] | None = None,
    defaults: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Lint a prompt template for variable contract and brace defects."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError("template must be a non-empty string")
    scan = _scan_placeholders(template)
    used_set = set(scan["all_used"])
    default_keys = set(str(k) for k in (defaults or {}).keys())
    issues: list[dict[str, str]] = []

    balanced, final_depth = _check_brace_balance(template)
    if not balanced:
        issues.append({"severity": "error", "code": "UNBALANCED_BRACES", "message": f"Template braces are unbalanced (delta={final_depth})."})

    if scan["double"] and scan["single"]:
        issues.append({"severity": "warning", "code": "MIXED_BRACE_STYLES", "message": "Template mixes double '{{var}}' and single '{var}' placeholder styles."})

    if scan["empty_braces"] > 0:
        issues.append({"severity": "error", "code": "EMPTY_PLACEHOLDER", "message": f"Found {scan['empty_braces']} empty placeholder(s)."})

    for bad in scan["bad_names"]:
        issues.append({"severity": "warning", "code": "NON_IDENTIFIER_SLOT", "message": f"Placeholder '{bad}' contains spaces or unsupported expression syntax."})

    undeclared: list[str] = []
    unused: list[str] = []
    if declared_vars is not None:
        decl_set = set(str(v) for v in declared_vars)
        undeclared = sorted(used_set - decl_set)
        unused = sorted(decl_set - used_set)
        for v in undeclared:
            issues.append({"severity": "error", "code": "UNDECLARED_VARIABLE", "message": f"Variable '{v}' used in template but missing from declared_vars."})
        for v in unused:
            issues.append({"severity": "warning", "code": "UNUSED_VARIABLE", "message": f"Declared variable '{v}' is never referenced in template."})

    missing_defaults = sorted(used_set - default_keys)
    error_count = sum(1 for i in issues if i["severity"] == "error")
    warn_count = sum(1 for i in issues if i["severity"] == "warning")

    return {
        "plugin_id": PLUGIN_ID,
        "valid": error_count == 0,
        "style": "mixed" if (scan["double"] and scan["single"]) else ("double" if scan["double"] else ("single" if scan["single"] else "none")),
        "variables_used": scan["all_used"],
        "variable_counts": dict(scan["counts"]),
        "undeclared_vars": undeclared,
        "unused_vars": unused,
        "required_without_default": missing_defaults,
        "error_count": error_count,
        "warning_count": warn_count,
        "issues": issues,
    }


def _infer_type(val: Any) -> str:
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, float):
        return "number"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return "string"


def infer_input_schema(
    template: str,
    defaults: dict[str, Any] | None = None,
    descriptions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Infer a JSON Schema describing required and optional template inputs."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError("template must be a non-empty string")
    scan = _scan_placeholders(template)
    def_map = defaults or {}
    desc_map = descriptions or {}
    properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []

    for var in scan["all_used"]:
        prop: dict[str, Any] = {
            "type": _infer_type(def_map[var]) if var in def_map else "string",
            "description": str(desc_map.get(var, f"Value for template slot '{var}'.")),
        }
        if var in def_map:
            prop["default"] = def_map[var]
        else:
            required.append(var)
        properties[var] = prop

    return {
        "plugin_id": PLUGIN_ID,
        "variable_count": len(scan["all_used"]),
        "schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


def render_safe(
    template: str,
    values: dict[str, Any],
    defaults: dict[str, Any] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Safely substitute declared template placeholders with no code execution."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    if not isinstance(values, dict):
        raise ValueError("values must be an object")
    merged: dict[str, Any] = {}
    if isinstance(defaults, dict):
        merged.update(defaults)
    merged.update(values)

    scan = _scan_placeholders(template)
    missing: list[str] = []
    defaults_used: list[str] = []

    def replace_slot(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        if key in merged and merged[key] is not None:
            if key not in values and defaults and key in defaults:
                defaults_used.append(key)
            val = merged[key]
            return json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
        missing.append(key)
        return match.group(0)

    rendered = re.sub(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}", replace_slot, template)
    rendered = re.sub(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}(?!\})", replace_slot, rendered)
    missing_unique = sorted(set(missing))
    if strict and missing_unique:
        raise ValueError(f"missing template variable(s): {missing_unique}")

    return {
        "plugin_id": PLUGIN_ID,
        "success": len(missing_unique) == 0,
        "missing_vars": missing_unique,
        "defaults_used": sorted(set(defaults_used)),
        "variables_in_template": scan["all_used"],
        "rendered": rendered,
    }


def extract_template_inventory(templates: dict[str, str]) -> dict[str, Any]:
    """Inventory placeholder variables, styles, and reuse across templates."""
    if not isinstance(templates, dict) or not templates:
        raise ValueError("templates must be a non-empty object")
    global_counts: Counter[str] = Counter()
    by_template: dict[str, dict[str, Any]] = {}
    var_to_templates: dict[str, list[str]] = {}
    styles_seen: set[str] = set()

    for name, body in sorted(templates.items()):
        linted = lint_template(str(body))
        styles_seen.add(linted["style"])
        by_template[str(name)] = {"style": linted["style"], "variables": linted["variables_used"], "valid": linted["valid"]}
        for v, c in linted["variable_counts"].items():
            global_counts[v] += c
            var_to_templates.setdefault(v, []).append(str(name))

    shared_vars = sorted(v for v, tlist in var_to_templates.items() if len(tlist) > 1)
    return {
        "plugin_id": PLUGIN_ID,
        "template_count": len(templates),
        "unique_variable_count": len(global_counts),
        "styles_seen": sorted(styles_seen),
        "style_consistent": len({s for s in styles_seen if s != "none"}) <= 1,
        "shared_variables": shared_vars,
        "variable_frequency": dict(global_counts.most_common()),
        "templates": by_template,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "lint_template":
        return lint_template(template=args["template"], declared_vars=args.get("declared_vars"), defaults=args.get("defaults"))
    if name == "infer_input_schema":
        return infer_input_schema(template=args["template"], defaults=args.get("defaults"), descriptions=args.get("descriptions"))
    if name == "render_safe":
        return render_safe(
            template=args["template"],
            values=args["values"],
            defaults=args.get("defaults"),
            strict=bool(args.get("strict", True)),
        )
    if name == "extract_template_inventory":
        return extract_template_inventory(templates=args["templates"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Template Variable & Schema Linter CLI")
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
