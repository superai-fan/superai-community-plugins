"""Offline HTML <form> extractor to JSON-Schema and OpenAPI 3.1 requestBody specs."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-form-schema"

_SKIP_INPUT_TYPES = {"submit", "button", "reset", "image"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_html_forms",
        "description": "Extract HTML <form> metadata and field definitions via html.parser.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "form_to_json_schema",
        "description": "Convert an HTML <form> to a JSON-Schema Draft 2020-12 object schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "form_index": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "form_to_openapi_body",
        "description": "Convert an HTML <form> to an OpenAPI 3.1 requestBody specification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "form_index": {"type": "integer"},
                "content_type": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "validate_form_payload",
        "description": "Validate a sample JSON payload against constraints extracted from an HTML <form>.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "payload": {"type": "object"},
                "form_index": {"type": "integer"},
            },
            "required": ["html", "payload"],
        },
    },
    {
        "name": "form_schema_summary",
        "description": "Generate combined form metadata, JSON-Schema, and OpenAPI requestBody output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "form_index": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
]


class _FormParser(HTMLParser):
    """Parse HTML <form> controls, labels, options, and validation attributes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, Any]] = []
        self._current_form: dict[str, Any] | None = None
        self._current_select: dict[str, Any] | None = None
        self._in_option = False
        self._option_val: str | None = None
        self._option_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        if t == "form":
            self._current_form = {
                "index": len(self.forms),
                "id": attr_map.get("id", "").strip() or None,
                "name": attr_map.get("name", "").strip() or None,
                "action": attr_map.get("action", "").strip() or "",
                "method": attr_map.get("method", "GET").strip().upper() or "GET",
                "enctype": attr_map.get("enctype", "application/x-www-form-urlencoded").strip().lower(),
                "controls": [],
            }
            self.forms.append(self._current_form)
            return

        if self._current_form is None:
            return

        if t == "input":
            in_type = attr_map.get("type", "text").strip().lower() or "text"
            name = attr_map.get("name", "").strip()
            if in_type in _SKIP_INPUT_TYPES or not name:
                return
            self._current_form["controls"].append(
                {
                    "tag": "input",
                    "type": in_type,
                    "name": name,
                    "value": attr_map.get("value"),
                    "required": "required" in attr_map,
                    "multiple": "multiple" in attr_map,
                    "pattern": attr_map.get("pattern") or None,
                    "min": attr_map.get("min") or None,
                    "max": attr_map.get("max") or None,
                    "step": attr_map.get("step") or None,
                    "minlength": attr_map.get("minlength") or None,
                    "maxlength": attr_map.get("maxlength") or None,
                    "placeholder": attr_map.get("placeholder") or None,
                }
            )
        elif t == "textarea":
            name = attr_map.get("name", "").strip()
            if not name:
                return
            self._current_form["controls"].append(
                {
                    "tag": "textarea",
                    "type": "textarea",
                    "name": name,
                    "value": None,
                    "required": "required" in attr_map,
                    "multiple": False,
                    "pattern": None,
                    "min": None,
                    "max": None,
                    "step": None,
                    "minlength": attr_map.get("minlength") or None,
                    "maxlength": attr_map.get("maxlength") or None,
                    "placeholder": attr_map.get("placeholder") or None,
                }
            )
        elif t == "select":
            name = attr_map.get("name", "").strip()
            if not name:
                return
            self._current_select = {
                "tag": "select",
                "type": "select",
                "name": name,
                "required": "required" in attr_map,
                "multiple": "multiple" in attr_map,
                "options": [],
            }
            self._current_form["controls"].append(self._current_select)
        elif t == "option" and self._current_select is not None:
            self._in_option = True
            self._option_val = attr_map.get("value")
            self._option_buf = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() in {"option", "select", "form"}:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._in_option:
            self._option_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "option" and self._in_option and self._current_select is not None:
            text = " ".join("".join(self._option_buf).split())
            val = self._option_val if self._option_val is not None else text
            self._current_select["options"].append(val)
            self._in_option = False
            self._option_val = None
            self._option_buf = []
        elif t == "select":
            self._current_select = None
        elif t == "form":
            self._current_form = None
            self._current_select = None


def _parse_forms(html: str) -> list[dict[str, Any]]:
    parser = _FormParser()
    parser.feed(html)
    parser.close()
    return parser.forms


def _to_number(val: str | None) -> int | float | None:
    if val is None or not val.strip():
        return None
    s = val.strip()
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return None


def _build_control_schema(ctrl: dict[str, Any]) -> dict[str, Any]:
    tag = ctrl["tag"]
    in_type = ctrl["type"]

    if tag == "select":
        opts = [o for o in ctrl["options"] if o != ""]
        item_schema: dict[str, Any] = {"type": "string"}
        if opts:
            item_schema["enum"] = opts
        if ctrl["multiple"]:
            return {"type": "array", "items": item_schema}
        return item_schema

    prop: dict[str, Any] = {"type": "string"}
    if in_type in {"number", "range"}:
        step = _to_number(ctrl.get("step"))
        prop["type"] = "integer" if (step is None or isinstance(step, int)) and in_type == "number" and ctrl.get("step") in {None, "1"} else "number"
        if in_type == "number" and step is None and ("." in (ctrl.get("min") or "") or "." in (ctrl.get("max") or "")):
            prop["type"] = "number"
        mn = _to_number(ctrl.get("min"))
        mx = _to_number(ctrl.get("max"))
        if mn is not None:
            prop["minimum"] = mn
        if mx is not None:
            prop["maximum"] = mx
    elif in_type == "checkbox":
        prop["type"] = "boolean"
    elif in_type == "email":
        prop["format"] = "email"
    elif in_type == "url":
        prop["format"] = "uri"
    elif in_type == "date":
        prop["format"] = "date"
    elif in_type == "time":
        prop["format"] = "time"
    elif in_type == "datetime-local":
        prop["format"] = "date-time"
    elif in_type == "file":
        prop["format"] = "binary"
        if ctrl.get("multiple"):
            return {"type": "array", "items": prop}

    if prop["type"] == "string":
        if ctrl.get("pattern"):
            prop["pattern"] = ctrl["pattern"]
        ml = _to_number(ctrl.get("minlength"))
        xl = _to_number(ctrl.get("maxlength"))
        if isinstance(ml, int) and ml >= 0:
            prop["minLength"] = ml
        if isinstance(xl, int) and xl >= 0:
            prop["maxLength"] = xl
    return prop


def _build_form_schema(form: dict[str, Any]) -> dict[str, Any]:
    properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []
    radio_enums: dict[str, list[str]] = {}

    for ctrl in form["controls"]:
        name = ctrl["name"]
        if ctrl["type"] == "radio":
            val = ctrl.get("value") or ""
            if val:
                radio_enums.setdefault(name, []).append(val)
            properties.setdefault(name, {"type": "string"})
        else:
            properties[name] = _build_control_schema(ctrl)
        if ctrl["required"] and name not in required:
            required.append(name)

    for rname, vals in radio_enums.items():
        properties[rname]["enum"] = vals

    schema: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": properties,
    }
    if required:
        schema["required"] = required
    if form.get("name"):
        schema["title"] = form["name"]
    elif form.get("id"):
        schema["title"] = form["id"]
    return schema


def _select_form(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    forms = _parse_forms(html)
    if not forms:
        raise ValueError("No <form> element found in HTML")
    idx = args.get("form_index", 0)
    if not isinstance(idx, int) or idx < 0 or idx >= len(forms):
        raise ValueError(f"form_index {idx} out of range (found {len(forms)} form(s))")
    return forms[idx]


def _extract_html_forms(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    forms = _parse_forms(html)
    return {"form_count": len(forms), "forms": forms}


def _form_to_json_schema(args: dict[str, Any]) -> dict[str, Any]:
    form = _select_form(args)
    return {
        "form_index": form["index"],
        "method": form["method"],
        "action": form["action"],
        "schema": _build_form_schema(form),
    }


def _form_to_openapi_body(args: dict[str, Any]) -> dict[str, Any]:
    form = _select_form(args)
    schema = _build_form_schema(form)
    schema.pop("$schema", None)
    enctype = args.get("content_type") or form["enctype"] or "application/x-www-form-urlencoded"
    has_file = any(c["type"] == "file" for c in form["controls"])
    if has_file and "content_type" not in args:
        enctype = "multipart/form-data"
    return {
        "form_index": form["index"],
        "method": form["method"],
        "action": form["action"],
        "requestBody": {
            "required": bool(schema.get("required")),
            "content": {enctype: {"schema": schema}},
        },
    }


def _validate_form_payload(args: dict[str, Any]) -> dict[str, Any]:
    form = _select_form(args)
    payload = args.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    schema = _build_form_schema(form)
    errors: list[dict[str, str]] = []

    for req in schema.get("required", []):
        if req not in payload or payload[req] in (None, ""):
            errors.append({"field": req, "code": "required_missing", "message": f"Missing required field '{req}'."})

    for field, rule in schema["properties"].items():
        if field not in payload or payload[field] is None:
            continue
        val = payload[field]
        ftype = rule.get("type")
        if ftype in {"integer", "number"}:
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                errors.append({"field": field, "code": "type_mismatch", "message": f"Field '{field}' must be numeric."})
                continue
            if "minimum" in rule and val < rule["minimum"]:
                errors.append({"field": field, "code": "below_minimum", "message": f"Field '{field}' is below minimum {rule['minimum']}."})
            if "maximum" in rule and val > rule["maximum"]:
                errors.append({"field": field, "code": "above_maximum", "message": f"Field '{field}' exceeds maximum {rule['maximum']}."})
        elif ftype == "boolean":
            if not isinstance(val, bool):
                errors.append({"field": field, "code": "type_mismatch", "message": f"Field '{field}' must be boolean."})
        elif ftype == "string":
            if not isinstance(val, str):
                errors.append({"field": field, "code": "type_mismatch", "message": f"Field '{field}' must be a string."})
                continue
            if "minLength" in rule and len(val) < rule["minLength"]:
                errors.append({"field": field, "code": "below_min_length", "message": f"Field '{field}' length is below {rule['minLength']}."})
            if "maxLength" in rule and len(val) > rule["maxLength"]:
                errors.append({"field": field, "code": "above_max_length", "message": f"Field '{field}' length exceeds {rule['maxLength']}."})
            if "enum" in rule and val not in rule["enum"]:
                errors.append({"field": field, "code": "invalid_enum", "message": f"Field '{field}' must be one of {rule['enum']}."})
            if "pattern" in rule and not re.fullmatch(rule["pattern"], val):
                errors.append({"field": field, "code": "pattern_mismatch", "message": f"Field '{field}' does not match pattern {rule['pattern']}."})
            if rule.get("format") == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", val):
                errors.append({"field": field, "code": "invalid_email", "message": f"Field '{field}' is not a valid email."})

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
    }


def _form_schema_summary(args: dict[str, Any]) -> dict[str, Any]:
    form = _select_form(args)
    jschema = _form_to_json_schema(args)
    openapi = _form_to_openapi_body(args)
    return {
        "form_index": form["index"],
        "field_count": len(jschema["schema"]["properties"]),
        "required_count": len(jschema["schema"].get("required", [])),
        "json_schema": jschema["schema"],
        "openapi_request_body": openapi["requestBody"],
    }


_HANDLERS = {
    "extract_html_forms": _extract_html_forms,
    "form_to_json_schema": _form_to_json_schema,
    "form_to_openapi_body": _form_to_openapi_body,
    "validate_form_payload": _validate_form_payload,
    "form_schema_summary": _form_schema_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTML form to JSON-Schema extractor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
