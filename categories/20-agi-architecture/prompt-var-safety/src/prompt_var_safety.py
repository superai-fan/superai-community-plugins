"""Typed prompt template slot validator and delimiter-boundary sanitizer preventing structural breakouts."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-var-safety"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_template_slots",
        "description": "Extract unique placeholder slot names and occurrence counts from a prompt template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "validate_slot_bindings",
        "description": "Validate runtime template variable bindings against slot schemas (type, length, enum, pattern).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "values": {"type": "object"},
                "schema": {"type": "object"},
                "forbid_extra": {"type": "boolean", "default": True},
            },
            "required": ["template", "values"],
        },
    },
    {
        "name": "sanitize_slot_value",
        "description": "Escape delimiter breakouts (closing XML tags, code fences, triple quotes) and control characters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "max_chars": {"type": "integer", "default": 2000},
                "wrap_tag": {"type": "string"},
                "strip_control_chars": {"type": "boolean", "default": True},
            },
            "required": ["value"],
        },
    },
    {
        "name": "render_safe_prompt",
        "description": "Validate bindings, sanitize values against boundary breakouts, and render the final prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "values": {"type": "object"},
                "schema": {"type": "object"},
                "strict": {"type": "boolean", "default": True},
            },
            "required": ["template", "values"],
        },
    },
]


def _find_slots(template: str) -> list[str]:
    found: list[str] = []
    for pat in (r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}", r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_.-]*)\}(?!\})"):
        for match in re.findall(pat, template):
            found.append(match)
    return found


def extract_template_slots(template: str) -> dict[str, Any]:
    """Extract slot placeholders and frequency counts from a prompt template."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    raw = _find_slots(template)
    counts = Counter(raw)
    return {
        "plugin_id": PLUGIN_ID,
        "slot_count": len(counts),
        "total_occurrences": len(raw),
        "slots": sorted(counts.keys()),
        "occurrences": dict(sorted(counts.items())),
    }


def _check_slot_type(val: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(val, str)
    if expected == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if expected == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if expected == "boolean":
        return isinstance(val, bool)
    if expected == "array":
        return isinstance(val, list)
    return True


def _detect_breakout_tokens(text: str) -> list[str]:
    hits: list[str] = []
    if "```" in text:
        hits.append("triple_backtick_fence")
    if '"""' in text or "'''" in text:
        hits.append("triple_quote_delimiter")
    if re.search(r"</\s*[A-Za-z_][A-Za-z0-9_-]*\s*>", text):
        hits.append("closing_xml_tag")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
        hits.append("control_characters")
    if re.search(r"\{\{[^{}]+\}\}", text):
        hits.append("nested_placeholder")
    return hits


def validate_slot_bindings(
    template: str,
    values: dict[str, Any],
    schema: dict[str, dict[str, Any]] | None = None,
    forbid_extra: bool = True,
) -> dict[str, Any]:
    """Validate slot completeness, types, bounds, enums, and breakout markers."""
    if not isinstance(template, str) or not isinstance(values, dict):
        raise ValueError("template must be a string and values must be an object")
    slots = set(_find_slots(template))
    spec_map = schema or {}
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for req in sorted(slots):
        if req not in values or values[req] is None:
            errors.append({"slot": req, "code": "missing_value", "detail": f"slot '{req}' not provided"})
    if forbid_extra:
        for extra in sorted(set(values.keys()) - slots):
            errors.append({"slot": extra, "code": "unexpected_extra_slot", "detail": f"unused binding '{extra}'"})

    for key in sorted(slots & set(values.keys())):
        val = values[key]
        if val is None:
            continue
        spec = spec_map.get(key, {}) if isinstance(spec_map.get(key), dict) else {}
        exp_type = spec.get("type")
        if isinstance(exp_type, str) and not _check_slot_type(val, exp_type):
            errors.append({"slot": key, "code": "type_mismatch", "detail": f"expected {exp_type}, got {type(val).__name__}"})
        if isinstance(spec.get("enum"), list) and val not in spec["enum"]:
            errors.append({"slot": key, "code": "enum_violation", "detail": f"value {val!r} not in allowed enum"})
        if isinstance(val, str):
            max_len = spec.get("max_chars")
            if max_len is not None and len(val) > int(max_len):
                errors.append({"slot": key, "code": "max_chars_exceeded", "detail": f"{len(val)} > {int(max_len)}"})
            pat = spec.get("pattern")
            if isinstance(pat, str) and not re.search(pat, val):
                errors.append({"slot": key, "code": "pattern_mismatch", "detail": f"does not match {pat}"})
            for marker in _detect_breakout_tokens(val):
                warnings.append({"slot": key, "code": marker, "detail": f"delimiter risk: {marker}"})
        elif isinstance(val, (int, float)) and not isinstance(val, bool):
            if "min" in spec and val < float(spec["min"]):
                errors.append({"slot": key, "code": "below_min", "detail": f"{val} < {spec['min']}"})
            if "max" in spec and val > float(spec["max"]):
                errors.append({"slot": key, "code": "above_max", "detail": f"{val} > {spec['max']}"})

    return {
        "plugin_id": PLUGIN_ID,
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def sanitize_slot_value(
    value: str,
    max_chars: int = 2000,
    wrap_tag: str | None = None,
    strip_control_chars: bool = True,
) -> dict[str, Any]:
    """Escape delimiter breakouts, strip control chars, and enforce length cap."""
    text = str(value)
    applied: list[str] = []

    if strip_control_chars:
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
        if cleaned != text:
            applied.append("stripped_control_chars")
            text = cleaned

    if "```" in text:
        text = text.replace("```", "` ` `")
        applied.append("escaped_code_fence")
    if '"""' in text:
        text = text.replace('"""', '" " "')
        applied.append("escaped_triple_double_quote")
    if "'''" in text:
        text = text.replace("'''", "' ' '")
        applied.append("escaped_triple_single_quote")
    if re.search(r"</\s*[A-Za-z_][A-Za-z0-9_-]*\s*>", text):
        text = re.sub(r"</(\s*[A-Za-z_][A-Za-z0-9_-]*\s*)>", r"&lt;/\1&gt;", text)
        applied.append("escaped_closing_xml_tag")
    if "{{" in text:
        text = text.replace("{{", "{ {").replace("}}", "} }")
        applied.append("escaped_nested_braces")

    cap = max(1, int(max_chars))
    truncated = len(text) > cap
    if truncated:
        text = text[:cap]
        applied.append("truncated_max_chars")

    if wrap_tag:
        tag = re.sub(r"[^A-Za-z0-9_-]", "", str(wrap_tag))
        if tag:
            text = f"<{tag}>\n{text}\n</{tag}>"
            applied.append(f"wrapped_tag:{tag}")

    return {
        "plugin_id": PLUGIN_ID,
        "truncated": truncated,
        "actions_applied": applied,
        "char_length": len(text),
        "sanitized": text,
    }


def render_safe_prompt(
    template: str,
    values: dict[str, Any],
    schema: dict[str, dict[str, Any]] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Validate slot bindings, sanitize string values, and render template safely."""
    report = validate_slot_bindings(template, values, schema=schema, forbid_extra=bool(strict))
    if strict and not report["valid"]:
        return {
            "plugin_id": PLUGIN_ID,
            "rendered_ok": False,
            "rendered_prompt": None,
            "validation": report,
        }

    spec_map = schema or {}
    sanitized_map: dict[str, str] = {}
    sanitization_log: dict[str, list[str]] = {}
    for key in sorted(set(_find_slots(template))):
        raw_val = values.get(key, "")
        spec = spec_map.get(key, {}) if isinstance(spec_map.get(key), dict) else {}
        cap = int(spec.get("max_chars", 2000))
        if isinstance(raw_val, list):
            txt = json.dumps(raw_val, ensure_ascii=False)
        else:
            txt = str(raw_val)
        san = sanitize_slot_value(txt, max_chars=cap, wrap_tag=spec.get("wrap_tag"))
        sanitized_map[key] = san["sanitized"]
        if san["actions_applied"]:
            sanitization_log[key] = san["actions_applied"]

    rendered = template
    for key, safe_txt in sanitized_map.items():
        rendered = re.sub(r"\{\{\s*" + re.escape(key) + r"\s*\}\}", lambda _m, s=safe_txt: s, rendered)
        rendered = re.sub(r"(?<!\{)\{" + re.escape(key) + r"\}(?!\})", lambda _m, s=safe_txt: s, rendered)

    return {
        "plugin_id": PLUGIN_ID,
        "rendered_ok": True,
        "sanitization_log": sanitization_log,
        "validation": report,
        "rendered_prompt": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "extract_template_slots":
        return extract_template_slots(template=args["template"])
    if name == "validate_slot_bindings":
        return validate_slot_bindings(
            template=args["template"],
            values=args["values"],
            schema=args.get("schema"),
            forbid_extra=bool(args.get("forbid_extra", True)),
        )
    if name == "sanitize_slot_value":
        return sanitize_slot_value(
            value=args["value"],
            max_chars=int(args.get("max_chars", 2000)),
            wrap_tag=args.get("wrap_tag"),
            strip_control_chars=bool(args.get("strip_control_chars", True)),
        )
    if name == "render_safe_prompt":
        return render_safe_prompt(
            template=args["template"],
            values=args["values"],
            schema=args.get("schema"),
            strict=bool(args.get("strict", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Template Slot Typing & Boundary Sanitizer CLI")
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
