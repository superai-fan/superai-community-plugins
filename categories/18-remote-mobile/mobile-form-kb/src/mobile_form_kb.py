"""Mobile Input Keyboard & Autofill Spec QA - stdlib only.

Audits HTML <input> tags and JSON form field specs for inputmode, enterkeyhint,
autocomplete, autocapitalize, and autocorrect ergonomics, and emits mobile-ready
HTML snippets.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-mobile-form-kb"

FIELD_PRESETS: dict[str, dict[str, str]] = {
    "email": {"type": "email", "inputmode": "email", "autocomplete": "email", "autocapitalize": "none", "autocorrect": "off"},
    "phone": {"type": "tel", "inputmode": "tel", "autocomplete": "tel", "autocapitalize": "none", "autocorrect": "off"},
    "otp": {"type": "text", "inputmode": "numeric", "autocomplete": "one-time-code", "autocapitalize": "none", "autocorrect": "off"},
    "amount": {"type": "text", "inputmode": "decimal", "autocomplete": "off", "autocapitalize": "none", "autocorrect": "off"},
    "integer": {"type": "text", "inputmode": "numeric", "autocomplete": "off", "autocapitalize": "none", "autocorrect": "off"},
    "search": {"type": "search", "inputmode": "search", "autocomplete": "off", "autocapitalize": "none", "autocorrect": "off"},
    "url": {"type": "url", "inputmode": "url", "autocomplete": "url", "autocapitalize": "none", "autocorrect": "off"},
    "username": {"type": "text", "inputmode": "text", "autocomplete": "username", "autocapitalize": "none", "autocorrect": "off"},
    "password": {"type": "password", "inputmode": "text", "autocomplete": "current-password", "autocapitalize": "none", "autocorrect": "off"},
    "new_password": {"type": "password", "inputmode": "text", "autocomplete": "new-password", "autocapitalize": "none", "autocorrect": "off"},
    "postal_code": {"type": "text", "inputmode": "numeric", "autocomplete": "postal-code", "autocapitalize": "none", "autocorrect": "off"},
    "name": {"type": "text", "inputmode": "text", "autocomplete": "name", "autocapitalize": "words", "autocorrect": "off"},
}

_NAME_HINTS: tuple[tuple[str, str], ...] = (
    ("otp", "otp"),
    ("verify_code", "otp"),
    ("passcode", "otp"),
    ("mfa", "otp"),
    ("email", "email"),
    ("mail", "email"),
    ("phone", "phone"),
    ("mobile", "phone"),
    ("tel", "phone"),
    ("amount", "amount"),
    ("price", "amount"),
    ("postal", "postal_code"),
    ("zip", "postal_code"),
    ("search", "search"),
    ("query", "search"),
    ("website", "url"),
    ("url", "url"),
    ("username", "username"),
    ("new_password", "new_password"),
    ("password", "password"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_form_fields",
        "description": "Audit declarative JSON form fields for mobile inputmode, autocomplete, autocapitalize, and enterkeyhint hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "description": "List of {name, type, intent, inputmode, autocomplete, autocapitalize, autocorrect, enterkeyhint} dicts."},
            },
            "required": ["fields"],
        },
    },
    {
        "name": "audit_html_inputs",
        "description": "Parse raw HTML <input> elements and report mobile soft-keyboard and autofill improvements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_text": {"type": "string", "description": "HTML snippet containing <input> elements."},
            },
            "required": ["html_text"],
        },
    },
    {
        "name": "suggest_field_attributes",
        "description": "Recommend optimal mobile keyboard and autofill attributes for a semantic field intent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intent": {"type": "string", "enum": list(FIELD_PRESETS.keys()), "description": "Semantic field purpose."},
                "is_last": {"type": "boolean", "description": "Whether this is the final input in the form (default false)."},
            },
            "required": ["intent"],
        },
    },
    {
        "name": "render_mobile_form_html",
        "description": "Generate escaped mobile-ergonomic HTML <form> markup with proper keyboard and autofill hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "description": "List of {name, label, intent, required} field descriptors."},
                "submit_label": {"type": "string", "description": "Submit button text (default Continue)."},
            },
            "required": ["fields"],
        },
    },
]


def _infer_intent(field: dict[str, Any]) -> str:
    explicit = str(field.get("intent") or "").strip().lower()
    if explicit in FIELD_PRESETS:
        return explicit
    name_low = str(field.get("name") or "").strip().lower()
    for token, preset_key in _NAME_HINTS:
        if token in name_low:
            return preset_key
    ftype = str(field.get("type") or "").strip().lower()
    if ftype in ("email", "tel", "url", "search", "password"):
        return ftype if ftype != "tel" else "phone"
    return ""


def suggest_field_attributes(intent: str, is_last: bool = False) -> dict[str, Any]:
    """Recommend mobile soft-keyboard and autofill attributes for a field intent."""
    key = str(intent or "").strip().lower()
    if key not in FIELD_PRESETS:
        raise ValueError(f"Unsupported intent '{key}' (expected one of {', '.join(FIELD_PRESETS)})")
    attrs = dict(FIELD_PRESETS[key])
    if key == "search":
        attrs["enterkeyhint"] = "search"
    elif is_last:
        attrs["enterkeyhint"] = "done"
    else:
        attrs["enterkeyhint"] = "next"
    return {
        "intent": key,
        "attributes": attrs,
    }


def audit_form_fields(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit declarative form fields for mobile keyboard and autofill ergonomics."""
    if not isinstance(fields, list) or not fields:
        return {"passed": False, "score": 0, "field_count": 0, "findings": [{"rule_id": "MFK-000", "severity": "HIGH", "field": "", "message": "fields must be a non-empty list."}]}

    findings: list[dict[str, str]] = []
    score = 100

    def _add(rule_id: str, severity: str, points: int, fname: str, message: str) -> None:
        nonlocal score
        score = max(0, score - points)
        findings.append({"rule_id": rule_id, "severity": severity, "field": fname, "message": message})

    total = len(fields)
    for idx, field in enumerate(fields):
        if not isinstance(field, dict):
            continue
        fname = str(field.get("name") or f"field-{idx + 1}").strip()
        intent = _infer_intent(field)
        is_last = idx == total - 1

        if not field.get("enterkeyhint"):
            expected_hint = "search" if intent == "search" else ("done" if is_last else "next")
            _add("MFK-001", "LOW", 3, fname, f"Missing enterkeyhint (recommended '{expected_hint}').")

        if not intent:
            continue
        preset = FIELD_PRESETS[intent]
        actual_mode = str(field.get("inputmode") or "").strip().lower()
        actual_auto = str(field.get("autocomplete") or "").strip().lower()
        actual_cap = str(field.get("autocapitalize") or "").strip().lower()
        actual_type = str(field.get("type") or "text").strip().lower()

        if preset["inputmode"] != "text" and actual_mode != preset["inputmode"]:
            _add("MFK-002", "MEDIUM", 8, fname, f"Field '{fname}' ({intent}) should set inputmode='{preset['inputmode']}' (got '{actual_mode or 'unset'}').")
        if preset["autocomplete"] != "off" and actual_auto != preset["autocomplete"]:
            sev = "HIGH" if intent == "otp" else "MEDIUM"
            _add("MFK-003", sev, 10 if intent == "otp" else 6, fname, f"Field '{fname}' ({intent}) should set autocomplete='{preset['autocomplete']}'.")
        if preset["autocapitalize"] == "none" and actual_cap != "none":
            _add("MFK-004", "LOW", 4, fname, f"Field '{fname}' ({intent}) should set autocapitalize='none' to prevent OS auto-caps.")
        if intent == "email" and actual_type != "email":
            _add("MFK-005", "LOW", 3, fname, f"Email field '{fname}' uses type='{actual_type}' instead of type='email'.")
        if intent == "phone" and actual_type != "tel":
            _add("MFK-006", "LOW", 3, fname, f"Phone field '{fname}' uses type='{actual_type}' instead of type='tel'.")

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "score": score,
        "field_count": total,
        "high_count": high_count,
        "findings": findings,
    }


class _InputCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "input":
            return
        d = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if d.get("type", "text").lower() in ("hidden", "submit", "button", "checkbox", "radio"):
            return
        self.inputs.append(d)


def audit_html_inputs(html_text: str) -> dict[str, Any]:
    """Parse raw HTML <input> elements and audit mobile keyboard ergonomics."""
    if not isinstance(html_text, str):
        raise ValueError("html_text must be a string")
    collector = _InputCollector()
    collector.feed(html_text)
    if not collector.inputs:
        return {"passed": True, "score": 100, "field_count": 0, "high_count": 0, "findings": []}
    return audit_form_fields(collector.inputs)


def render_mobile_form_html(
    fields: list[dict[str, Any]],
    submit_label: str = "Continue",
) -> dict[str, Any]:
    """Render mobile-ergonomic escaped HTML <form> markup."""
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be a non-empty list")

    lines = ['<form class="mfk-form" novalidate>']
    for idx, f in enumerate(fields):
        if not isinstance(f, dict):
            continue
        fname = str(f.get("name") or f"field_{idx + 1}").strip()
        label = str(f.get("label") or fname.replace("_", " ").title()).strip()
        intent = _infer_intent(f) or "username"
        if intent not in FIELD_PRESETS:
            intent = "username"
        is_last = idx == len(fields) - 1
        attrs = suggest_field_attributes(intent, is_last=is_last)["attributes"]
        req = " required" if f.get("required", False) else ""
        attr_str = " ".join(f'{k}="{html.escape(v)}"' for k, v in attrs.items())
        fid = html.escape(f"field-{fname}")
        lines.append(
            f'  <label for="{fid}">{html.escape(label)}</label>\n'
            f'  <input id="{fid}" name="{html.escape(fname)}" {attr_str}{req}>'
        )
    lines.append(f'  <button type="submit">{html.escape(str(submit_label or "Continue"))}</button>')
    lines.append("</form>")
    return {
        "field_count": len(fields),
        "html": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_form_fields":
        return audit_form_fields(fields=args["fields"])
    if name == "audit_html_inputs":
        return audit_html_inputs(html_text=args["html_text"])
    if name == "suggest_field_attributes":
        return suggest_field_attributes(intent=args["intent"], is_last=args.get("is_last", False))
    if name == "render_mobile_form_html":
        return render_mobile_form_html(
            fields=args["fields"],
            submit_label=args.get("submit_label", "Continue"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Input Keyboard & Autofill Spec QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
