"""Pure-stdlib typed prompt-template registry and variable-binding validator."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-var-binder"

_MUSTACHE_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_BRACE_RE = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
_VALID_TYPES = frozenset({"str", "int", "float", "bool", "list"})
_ESCAPE_MODES = frozenset({"none", "xml", "markdown_fence", "json_string"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "bind_template",
        "description": "Validate typed variable bindings against slot specs and render a prompt template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "slots": {"type": "object"},
                "values": {"type": "object"},
                "default_escape": {"type": "string", "enum": ["none", "xml", "markdown_fence", "json_string"]},
                "strict_unused": {"type": "boolean"},
            },
            "required": ["template", "slots", "values"],
        },
    },
    {
        "name": "inspect_slots",
        "description": "Extract template placeholders and check parity with declared slot specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "slots": {"type": "object"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "validate_registry",
        "description": "Validate a dictionary of named prompt templates and their typed slot specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "registry": {"type": "object"},
            },
            "required": ["registry"],
        },
    },
    {
        "name": "escape_value",
        "description": "Deterministically escape a string value for xml, markdown_fence, or json_string embedding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "mode": {"type": "string", "enum": ["none", "xml", "markdown_fence", "json_string"]},
            },
            "required": ["value"],
        },
    },
]


def _extract_placeholders(template: str) -> list[str]:
    found = set(_MUSTACHE_RE.findall(template))
    found.update(_BRACE_RE.findall(template))
    return sorted(found)


def escape_value(value: str, mode: str = "xml") -> dict[str, Any]:
    """Deterministically escape untrusted text for prompt embedding."""
    if not isinstance(value, str):
        raise ValueError("value must be a string")
    if mode not in _ESCAPE_MODES:
        raise ValueError(f"mode must be one of {sorted(_ESCAPE_MODES)}")
    if mode == "xml":
        escaped = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    elif mode == "markdown_fence":
        escaped = "```\n" + value.replace("```", "` ` `") + "\n```"
    elif mode == "json_string":
        escaped = json.dumps(value, ensure_ascii=False)
    else:
        escaped = value
    return {"mode": mode, "escaped": escaped, "changed": escaped != value}


def inspect_slots(template: str, slots: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract placeholders and compare against declared slot specs."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    placeholders = _extract_placeholders(template)
    p_set = set(placeholders)
    declared = slots if isinstance(slots, dict) else {}
    d_set = set(declared.keys())
    invalid_specs: list[str] = []

    for name, spec in declared.items():
        if not isinstance(spec, dict):
            invalid_specs.append(f"slot '{name}' must be an object")
            continue
        stype = str(spec.get("type", "str"))
        if stype not in _VALID_TYPES:
            invalid_specs.append(f"slot '{name}' has unsupported type '{stype}'")
        esc = str(spec.get("escape", "none"))
        if esc not in _ESCAPE_MODES:
            invalid_specs.append(f"slot '{name}' has invalid escape mode '{esc}'")

    undeclared = sorted(p_set - d_set)
    unused_declared = sorted(d_set - p_set)
    return {
        "placeholders": placeholders,
        "declared_slots": sorted(d_set),
        "undeclared_placeholders": undeclared,
        "unused_declared_slots": unused_declared,
        "invalid_specs": invalid_specs,
        "aligned": not undeclared and not unused_declared and not invalid_specs,
    }


def _check_slot_value(name: str, val: Any, spec: dict[str, Any]) -> tuple[bool, str | None]:
    stype = str(spec.get("type", "str"))
    if stype == "str" and not isinstance(val, str):
        return False, f"slot '{name}' expected str, got {type(val).__name__}"
    if stype == "int" and (not isinstance(val, int) or isinstance(val, bool)):
        return False, f"slot '{name}' expected int, got {type(val).__name__}"
    if stype == "float" and (not isinstance(val, (int, float)) or isinstance(val, bool)):
        return False, f"slot '{name}' expected float, got {type(val).__name__}"
    if stype == "bool" and not isinstance(val, bool):
        return False, f"slot '{name}' expected bool, got {type(val).__name__}"
    if stype == "list" and not isinstance(val, list):
        return False, f"slot '{name}' expected list, got {type(val).__name__}"

    if "enum" in spec and isinstance(spec["enum"], list) and val not in spec["enum"]:
        return False, f"slot '{name}' value {val!r} not in enum {spec['enum']!r}"

    if isinstance(val, str):
        if "min_len" in spec and len(val) < int(spec["min_len"]):
            return False, f"slot '{name}' length {len(val)} < min_len {spec['min_len']}"
        if "max_len" in spec and len(val) > int(spec["max_len"]):
            return False, f"slot '{name}' length {len(val)} > max_len {spec['max_len']}"

    if isinstance(val, list):
        if "max_len" in spec and len(val) > int(spec["max_len"]):
            return False, f"slot '{name}' list length {len(val)} > max_len {spec['max_len']}"
    return True, None


def _format_slot_value(val: Any, spec: dict[str, Any], default_escape: str) -> str:
    if isinstance(val, list):
        sep = str(spec.get("joiner", ", "))
        text = sep.join(str(x) for x in val)
    elif isinstance(val, bool):
        text = "true" if val else "false"
    else:
        text = str(val)
    esc_mode = str(spec.get("escape", default_escape))
    return escape_value(text, mode=esc_mode)["escaped"]


def bind_template(
    template: str,
    slots: dict[str, Any],
    values: dict[str, Any],
    default_escape: str = "none",
    strict_unused: bool = False,
) -> dict[str, Any]:
    """Validate typed values against slot specs and render a template deterministically."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    if not isinstance(slots, dict) or not isinstance(values, dict):
        raise ValueError("slots and values must be objects")
    if default_escape not in _ESCAPE_MODES:
        raise ValueError(f"default_escape must be one of {sorted(_ESCAPE_MODES)}")

    inspection = inspect_slots(template, slots)
    errors: list[str] = list(inspection["invalid_specs"])
    errors.extend(f"undeclared placeholder '{p}'" for p in inspection["undeclared_placeholders"])

    extra_values = sorted(set(values.keys()) - set(slots.keys()))
    if strict_unused and extra_values:
        errors.extend(f"unexpected binding '{k}'" for k in extra_values)

    resolved: dict[str, str] = {}
    defaults_applied: list[str] = []
    for name, spec in slots.items():
        if not isinstance(spec, dict):
            continue
        if name in values and values[name] is not None:
            val = values[name]
        elif "default" in spec:
            val = copy.deepcopy(spec["default"])
            defaults_applied.append(name)
        elif spec.get("required", True):
            errors.append(f"missing required slot '{name}'")
            continue
        else:
            resolved[name] = ""
            continue
        ok, err_msg = _check_slot_value(name, val, spec)
        if not ok:
            errors.append(err_msg or f"invalid slot '{name}'")
            continue
        resolved[name] = _format_slot_value(val, spec, default_escape=default_escape)

    if errors:
        return {
            "valid": False,
            "rendered": None,
            "errors": errors,
            "defaults_applied": defaults_applied,
            "unused_bindings": extra_values,
            "unused_declared_slots": inspection["unused_declared_slots"],
        }

    def _sub(match: re.Match[str]) -> str:
        key = match.group(1)
        return resolved.get(key, match.group(0))

    rendered = _MUSTACHE_RE.sub(_sub, template)
    rendered = _BRACE_RE.sub(_sub, rendered)
    return {
        "valid": True,
        "rendered": rendered,
        "errors": [],
        "defaults_applied": defaults_applied,
        "unused_bindings": extra_values,
        "unused_declared_slots": inspection["unused_declared_slots"],
    }


def validate_registry(registry: dict[str, Any]) -> dict[str, Any]:
    """Validate a registry mapping template names to {template, slots} definitions."""
    if not isinstance(registry, dict) or not registry:
        raise ValueError("registry must be a non-empty object")
    reports: dict[str, Any] = {}
    invalid_templates: list[str] = []
    for tname, entry in registry.items():
        if not isinstance(entry, dict) or "template" not in entry:
            reports[tname] = {"aligned": False, "error": "entry must be an object containing 'template'"}
            invalid_templates.append(tname)
            continue
        rep = inspect_slots(str(entry["template"]), entry.get("slots", {}))
        reports[tname] = rep
        if not rep["aligned"]:
            invalid_templates.append(tname)
    return {
        "template_count": len(registry),
        "all_valid": len(invalid_templates) == 0,
        "invalid_templates": sorted(invalid_templates),
        "reports": reports,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "bind_template":
            result = bind_template(
                template=args["template"],
                slots=args["slots"],
                values=args["values"],
                default_escape=str(args.get("default_escape", "none")),
                strict_unused=bool(args.get("strict_unused", False)),
            )
        elif tool_name == "inspect_slots":
            result = inspect_slots(args["template"], slots=args.get("slots"))
        elif tool_name == "validate_registry":
            result = validate_registry(args["registry"])
        elif tool_name == "escape_value":
            result = escape_value(args["value"], mode=str(args.get("mode", "xml")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Typed prompt-template variable binder")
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
