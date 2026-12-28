"""Bilingual Notification Template & Slot QA (superai-notif-template-qa).

Pure Python 3.12 standard-library validator for EN/ZH notification templates
checking placeholder parity, fallback defaults, unsafe HTML tags, channel
length budgets, and safe escaped rendering.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-notif-template-qa"

CHANNEL_CAPS: dict[str, int] = {
    "push": 160,
    "sms": 140,
    "email_subject": 78,
    "chat_card": 1800,
    "in_app": 280,
}

UNSAFE_HTML_TAGS = ("<script", "<iframe", "<object", "<embed", "onerror=", "onload=", "javascript:")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bilingual_template",
        "description": "Audit an EN/ZH notification template pair for placeholder parity, missing defaults, unsafe HTML, and length risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template_id": {"type": "string", "default": "tpl-1"},
                "en": {"type": "string"},
                "zh": {"type": "string"},
                "channel": {"type": "string", "enum": list(CHANNEL_CAPS.keys()), "default": "in_app"},
                "defaults": {"type": "object", "default": {}},
            },
            "required": ["en", "zh"],
        },
    },
    {
        "name": "render_safe_template",
        "description": "Render a template safely with fallback defaults, optional HTML escaping, and unresolved-slot detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "values": {"type": "object", "default": {}},
                "defaults": {"type": "object", "default": {}},
                "escape_html": {"type": "boolean", "default": True},
            },
            "required": ["template"],
        },
    },
    {
        "name": "check_channel_length_budget",
        "description": "Simulate worst-case rendered lengths against push/sms/email_subject/chat_card character limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "en": {"type": "string"},
                "zh": {"type": "string"},
                "max_slot_values": {"type": "object", "default": {}},
                "channel": {"type": "string", "enum": list(CHANNEL_CAPS.keys()), "default": "push"},
            },
            "required": ["en", "zh"],
        },
    },
    {
        "name": "audit_template_catalog",
        "description": "Batch-audit a catalog of bilingual notification templates and summarize pass/fail counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "templates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["templates"],
        },
    },
]


def _extract_slots(text: str) -> set[str]:
    double_slots = re.findall(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", text)
    stripped_double = re.sub(r"\{\{\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\}\}", "", text)
    single_slots = re.findall(r"\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}", stripped_double)
    return set(double_slots) | set(single_slots)


def audit_bilingual_template(
    en: str,
    zh: str,
    template_id: str = "tpl-1",
    channel: str = "in_app",
    defaults: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit EN/ZH template pair for slot parity, defaults, HTML safety, and limits."""
    en_text = str(en or "").strip()
    zh_text = str(zh or "").strip()
    ch = str(channel).strip().lower()
    if ch not in CHANNEL_CAPS:
        raise ValueError(f"Unsupported channel: {channel!r}. Expected one of {sorted(CHANNEL_CAPS)}")

    errors: list[str] = []
    warnings: list[str] = []
    if not en_text:
        errors.append("missing EN template text")
    if not zh_text:
        errors.append("missing ZH template text")

    en_slots = _extract_slots(en_text)
    zh_slots = _extract_slots(zh_text)
    missing_in_zh = sorted(en_slots - zh_slots)
    missing_in_en = sorted(zh_slots - en_slots)
    if missing_in_zh:
        errors.append(f"placeholder(s) missing in ZH: {missing_in_zh}")
    if missing_in_en:
        errors.append(f"placeholder(s) missing in EN: {missing_in_en}")

    all_slots = sorted(en_slots | zh_slots)
    default_keys = set((defaults or {}).keys())
    without_default = [s for s in all_slots if s not in default_keys]
    if without_default:
        warnings.append(f"slot(s) without fallback defaults: {without_default}")

    combined_low = f"{en_text}\n{zh_text}".lower()
    for bad in UNSAFE_HTML_TAGS:
        if bad in combined_low:
            errors.append(f"unsafe HTML/script token detected: {bad!r}")

    cap = CHANNEL_CAPS[ch]
    if len(en_text) > cap:
        warnings.append(f"EN template raw length ({len(en_text)}) exceeds {ch} cap ({cap})")
    if len(zh_text) > cap:
        warnings.append(f"ZH template raw length ({len(zh_text)}) exceeds {ch} cap ({cap})")
    if en_text.count("!") >= 3 or zh_text.count("！") >= 3:
        warnings.append("excessive exclamation marks may degrade tone consistency")

    return {
        "template_id": template_id,
        "channel": ch,
        "valid": len(errors) == 0,
        "en_slots": sorted(en_slots),
        "zh_slots": sorted(zh_slots),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def render_safe_template(
    template: str,
    values: dict[str, Any] | None = None,
    defaults: dict[str, Any] | None = None,
    escape_html: bool = True,
) -> dict[str, Any]:
    """Safely render placeholders using values, defaults, and HTML escaping."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    val_map = values if isinstance(values, dict) else {}
    def_map = defaults if isinstance(defaults, dict) else {}
    unresolved: list[str] = []
    used_defaults: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in val_map and val_map[key] is not None:
            raw_v = str(val_map[key])
        elif key in def_map and def_map[key] is not None:
            raw_v = str(def_map[key])
            used_defaults.append(key)
        else:
            unresolved.append(key)
            return match.group(0)
        return html.escape(raw_v) if escape_html else raw_v

    rendered = re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", _replace, template)
    rendered = re.sub(r"\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}", _replace, rendered)
    return {
        "rendered": rendered,
        "length": len(rendered),
        "ok": len(unresolved) == 0,
        "unresolved_slots": sorted(set(unresolved)),
        "defaults_used": sorted(set(used_defaults)),
    }


def check_channel_length_budget(
    en: str,
    zh: str,
    max_slot_values: dict[str, Any] | None = None,
    channel: str = "push",
) -> dict[str, Any]:
    """Simulate worst-case rendered lengths against channel character caps."""
    ch = str(channel).strip().lower()
    if ch not in CHANNEL_CAPS:
        raise ValueError(f"Unsupported channel: {channel!r}")
    cap = CHANNEL_CAPS[ch]
    vals = max_slot_values or {}
    en_rend = render_safe_template(en, values=vals, escape_html=False)
    zh_rend = render_safe_template(zh, values=vals, escape_html=False)
    en_ok = en_rend["length"] <= cap
    zh_ok = zh_rend["length"] <= cap
    return {
        "channel": ch,
        "char_cap": cap,
        "en_length": en_rend["length"],
        "zh_length": zh_rend["length"],
        "en_within_budget": en_ok,
        "zh_within_budget": zh_ok,
        "passed": en_ok and zh_ok,
        "en_overflow": max(0, en_rend["length"] - cap),
        "zh_overflow": max(0, zh_rend["length"] - cap),
    }


def audit_template_catalog(templates: list[dict[str, Any]]) -> dict[str, Any]:
    """Batch-audit a catalog of bilingual notification templates."""
    if not isinstance(templates, list):
        raise ValueError("templates must be a list")

    passed = 0
    failed = 0
    results: list[dict[str, Any]] = []
    for idx, raw in enumerate(templates):
        if not isinstance(raw, dict):
            raise ValueError(f"templates[{idx}] must be an object")
        res = audit_bilingual_template(
            template_id=str(raw.get("template_id", f"tpl-{idx + 1}")),
            en=str(raw.get("en", "")),
            zh=str(raw.get("zh", "")),
            channel=str(raw.get("channel", "in_app")),
            defaults=raw.get("defaults"),
        )
        if res["valid"]:
            passed += 1
        else:
            failed += 1
        results.append(res)

    return {
        "total_templates": len(templates),
        "passed_count": passed,
        "failed_count": failed,
        "all_valid": failed == 0,
        "results": results,
    }


TOOL_HANDLERS = {
    "audit_bilingual_template": audit_bilingual_template,
    "render_safe_template": render_safe_template,
    "check_channel_length_budget": check_channel_length_budget,
    "audit_template_catalog": audit_template_catalog,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bilingual Notification Template & Slot QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
