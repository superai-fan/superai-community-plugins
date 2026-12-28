"""Pure-stdlib JSON Schema to WCAG accessible HTML5 form builder and bilingual validator."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import ipaddress
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-form-schema-ui"

_EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_UUID_RE = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
_DATE_RE = r"^\d{4}-\d{2}-\d{2}$"
_URI_RE = r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^\s]+$"

_AUTOCOMPLETE_HINTS = {
    "email": "email",
    "name": "name",
    "full_name": "name",
    "given_name": "given-name",
    "family_name": "family-name",
    "username": "username",
    "password": "new-password",
    "phone": "tel",
    "tel": "tel",
    "organization": "organization",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_accessible_form",
        "description": "Render a JSON Schema object as semantic WCAG-accessible HTML5 form markup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object", "description": "JSON Schema definition."},
                "form_id": {"type": "string", "default": "schema-form"},
                "locale": {"type": "string", "enum": ["en", "zh"], "default": "en"},
                "standalone": {"type": "boolean", "default": True},
                "initial_values": {"type": "object", "default": {}},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "validate_form_payload",
        "description": "Strictly validate a payload against a JSON Schema with bilingual EN/ZH field errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object", "description": "JSON Schema definition."},
                "payload": {"description": "Submitted form payload."},
            },
            "required": ["schema", "payload"],
        },
    },
    {
        "name": "audit_form_accessibility",
        "description": "Audit HTML form markup for common WCAG accessibility issues and return a score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML form markup to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "extract_default_payload",
        "description": "Extract an initial payload object populated from schema defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object", "description": "JSON Schema definition."},
                "include_empty_defaults": {"type": "boolean", "default": False},
            },
            "required": ["schema"],
        },
    },
]


def _slug_id(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-")
    return cleaned or "field"


def _humanize(key: str) -> str:
    return key.replace("_", " ").replace("-", " ").strip().title() or key


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def _check_format(value: str, fmt: str) -> bool:
    if fmt == "email":
        return bool(re.fullmatch(_EMAIL_RE, value))
    if fmt == "uuid":
        return bool(re.fullmatch(_UUID_RE, value))
    if fmt == "date":
        return bool(re.fullmatch(_DATE_RE, value))
    if fmt == "uri":
        return bool(re.fullmatch(_URI_RE, value))
    if fmt == "ipv4":
        try:
            ipaddress.IPv4Address(value)
            return True
        except ValueError:
            return False
    return True


def _add_error(
    errors: list[dict[str, Any]],
    path: str,
    code: str,
    msg_en: str,
    msg_zh: str,
) -> None:
    errors.append(
        {
            "path": path,
            "code": code,
            "message_en": msg_en,
            "message_zh": msg_zh,
        }
    )


def validate_form_payload(schema: dict[str, Any], payload: Any) -> dict[str, Any]:
    """Validate payload against JSON Schema with bilingual EN/ZH field-level errors."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    errors: list[dict[str, Any]] = []

    def walk(node_schema: dict[str, Any], value: Any, path: str) -> None:
        if "const" in node_schema and value != node_schema["const"]:
            const_val = node_schema["const"]
            _add_error(
                errors,
                path,
                "const",
                f"Must equal {const_val!r}.",
                f"必须等于 {const_val!r}。",
            )
        if "enum" in node_schema and isinstance(node_schema["enum"], list):
            if value not in node_schema["enum"]:
                opts = ", ".join(repr(o) for o in node_schema["enum"])
                _add_error(
                    errors,
                    path,
                    "enum",
                    f"Must be one of: {opts}.",
                    f"必须是以下允许值之一：{opts}。",
                )
        expected_type = node_schema.get("type")
        if expected_type is not None:
            allowed = expected_type if isinstance(expected_type, list) else [expected_type]
            if not any(_type_matches(value, t) for t in allowed):
                joined = " | ".join(str(t) for t in allowed)
                _add_error(
                    errors,
                    path,
                    "type",
                    f"Expected type {joined}.",
                    f"字段类型应为 {joined}。",
                )
                return

        if isinstance(value, str):
            min_len = node_schema.get("minLength")
            max_len = node_schema.get("maxLength")
            if isinstance(min_len, int) and len(value) < min_len:
                _add_error(
                    errors,
                    path,
                    "minLength",
                    f"Length must be at least {min_len} characters.",
                    f"字符长度不能少于 {min_len} 个字符。",
                )
            if isinstance(max_len, int) and len(value) > max_len:
                _add_error(
                    errors,
                    path,
                    "maxLength",
                    f"Length must be at most {max_len} characters.",
                    f"字符长度不能超过 {max_len} 个字符。",
                )
            pattern = node_schema.get("pattern")
            if isinstance(pattern, str):
                try:
                    if not re.search(pattern, value):
                        _add_error(
                            errors,
                            path,
                            "pattern",
                            f"Value does not match required pattern '{pattern}'.",
                            f"取值不符合格式规则 '{pattern}'。",
                        )
                except re.error:
                    _add_error(
                        errors,
                        path,
                        "invalid_pattern",
                        f"Schema defines an invalid regex pattern '{pattern}'.",
                        f"Schema 中的正则规则无效：'{pattern}'。",
                    )
            fmt = node_schema.get("format")
            if isinstance(fmt, str) and not _check_format(value, fmt):
                _add_error(
                    errors,
                    path,
                    "format",
                    f"Invalid '{fmt}' format.",
                    f"无效的 '{fmt}' 格式。",
                )

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            minimum = node_schema.get("minimum")
            maximum = node_schema.get("maximum")
            ex_min = node_schema.get("exclusiveMinimum")
            ex_max = node_schema.get("exclusiveMaximum")
            mult = node_schema.get("multipleOf")
            if isinstance(minimum, (int, float)) and value < minimum:
                _add_error(
                    errors,
                    path,
                    "minimum",
                    f"Must be >= {minimum}.",
                    f"数值必须大于或等于 {minimum}。",
                )
            if isinstance(maximum, (int, float)) and value > maximum:
                _add_error(
                    errors,
                    path,
                    "maximum",
                    f"Must be <= {maximum}.",
                    f"数值必须小于或等于 {maximum}。",
                )
            if isinstance(ex_min, (int, float)) and value <= ex_min:
                _add_error(
                    errors,
                    path,
                    "exclusiveMinimum",
                    f"Must be > {ex_min}.",
                    f"数值必须严格大于 {ex_min}。",
                )
            if isinstance(ex_max, (int, float)) and value >= ex_max:
                _add_error(
                    errors,
                    path,
                    "exclusiveMaximum",
                    f"Must be < {ex_max}.",
                    f"数值必须严格小于 {ex_max}。",
                )
            if isinstance(mult, (int, float)) and mult > 0:
                quotient = value / mult
                if abs(quotient - round(quotient)) > 1e-9:
                    _add_error(
                        errors,
                        path,
                        "multipleOf",
                        f"Must be a multiple of {mult}.",
                        f"数值必须是 {mult} 的倍数。",
                    )

        if isinstance(value, list):
            min_items = node_schema.get("minItems")
            max_items = node_schema.get("maxItems")
            if isinstance(min_items, int) and len(value) < min_items:
                _add_error(
                    errors,
                    path,
                    "minItems",
                    f"Must contain at least {min_items} items.",
                    f"至少需要包含 {min_items} 项。",
                )
            if isinstance(max_items, int) and len(value) > max_items:
                _add_error(
                    errors,
                    path,
                    "maxItems",
                    f"Must contain at most {max_items} items.",
                    f"最多允许包含 {max_items} 项。",
                )
            if node_schema.get("uniqueItems"):
                seen: list[str] = []
                for idx, elem in enumerate(value):
                    marker = json.dumps(elem, sort_keys=True, ensure_ascii=False)
                    if marker in seen:
                        _add_error(
                            errors,
                            f"{path}[{idx}]",
                            "uniqueItems",
                            "Array items must be unique.",
                            "数组元素不能重复。",
                        )
                    else:
                        seen.append(marker)
            item_schema = node_schema.get("items")
            if isinstance(item_schema, dict):
                for idx, elem in enumerate(value):
                    walk(item_schema, elem, f"{path}[{idx}]")

        if isinstance(value, dict):
            props = node_schema.get("properties", {})
            required = node_schema.get("required", [])
            if isinstance(required, list):
                for req_key in required:
                    if req_key not in value or value[req_key] is None or value[req_key] == "":
                        child_path = f"{path}.{req_key}"
                        _add_error(
                            errors,
                            child_path,
                            "required",
                            f"Field '{req_key}' is required.",
                            f"字段 '{req_key}' 为必填项。",
                        )
            if isinstance(props, dict):
                for key, sub_val in value.items():
                    if key in props and isinstance(props[key], dict):
                        walk(props[key], sub_val, f"{path}.{key}")
                    elif node_schema.get("additionalProperties") is False:
                        _add_error(
                            errors,
                            f"{path}.{key}",
                            "additionalProperties",
                            f"Unexpected field '{key}'.",
                            f"不允许的额外字段 '{key}'。",
                        )

    walk(schema, payload, "$")
    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
    }


def extract_default_payload(schema: dict[str, Any], include_empty_defaults: bool = False) -> dict[str, Any]:
    """Walk a JSON Schema and return a default payload dictionary."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")

    def build(node: dict[str, Any]) -> Any:
        if "default" in node:
            return node["default"]
        if "const" in node:
            return node["const"]
        t = node.get("type")
        if t == "object" or "properties" in node:
            out: dict[str, Any] = {}
            for key, sub in node.get("properties", {}).items():
                if not isinstance(sub, dict):
                    continue
                if "default" in sub or "const" in sub or sub.get("type") == "object" or include_empty_defaults:
                    val = build(sub)
                    if val is not None or include_empty_defaults:
                        out[key] = val
            return out
        if not include_empty_defaults:
            return None
        if t == "string":
            return ""
        if t == "integer":
            return int(node.get("minimum", 0))
        if t == "number":
            return float(node.get("minimum", 0.0))
        if t == "boolean":
            return False
        if t == "array":
            return []
        return None

    result = build(schema)
    return {"defaults": result if isinstance(result, dict) else {"value": result}}


def render_accessible_form(
    schema: dict[str, Any],
    form_id: str = "schema-form",
    locale: str = "en",
    standalone: bool = True,
    initial_values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a JSON Schema object into semantic WCAG HTML5 form markup."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    values = initial_values or {}
    is_zh = locale == "zh"
    submit_text = "提交" if is_zh else "Submit"
    reset_text = "重置" if is_zh else "Reset"
    req_hint = "（必填）" if is_zh else "(required)"
    field_count = 0

    def render_control(key: str, prop: dict[str, Any], prefix: str, required: bool, cur_val: Any) -> str:
        nonlocal field_count
        field_count += 1
        fid = _slug_id(f"{form_id}-{prefix}-{key}")
        name = f"{prefix}.{key}" if prefix else key
        label_text = html.escape(str(prop.get("title") or _humanize(key)))
        desc = prop.get("description")
        desc_id = f"{fid}-desc"
        err_id = f"{fid}-error"
        described_by = [err_id]
        if desc:
            described_by.insert(0, desc_id)
        aria_desc = f' aria-describedby="{" ".join(described_by)}"'
        aria_req = ' required aria-required="true"' if required else ""
        req_badge = f' <span class="req" aria-hidden="true">*</span><span class="sr-only"> {req_hint}</span>' if required else ""
        help_html = f'<p class="help" id="{desc_id}">{html.escape(str(desc))}</p>' if desc else ""
        err_html = f'<p class="error" id="{err_id}" role="alert" aria-live="polite"></p>'

        if prop.get("type") == "object" and isinstance(prop.get("properties"), dict):
            nested_req = set(prop.get("required", []))
            nested_val = cur_val if isinstance(cur_val, dict) else {}
            children = "".join(
                render_control(ck, cv, name, ck in nested_req, nested_val.get(ck))
                for ck, cv in prop["properties"].items()
                if isinstance(cv, dict)
            )
            return f'<fieldset class="group"><legend>{label_text}{req_badge}</legend>{help_html}{children}</fieldset>'

        effective_val = cur_val if cur_val is not None else prop.get("default")
        if "enum" in prop and isinstance(prop["enum"], list):
            if len(prop["enum"]) <= 4 and prop.get("x-widget") == "radio":
                radios: list[str] = []
                for idx, opt in enumerate(prop["enum"]):
                    oid = f"{fid}-{idx}"
                    checked = " checked" if effective_val == opt else ""
                    opt_str = html.escape(str(opt))
                    radios.append(
                        f'<label class="choice" for="{oid}">'
                        f'<input type="radio" id="{oid}" name="{html.escape(name)}" value="{opt_str}"{checked}{aria_req}> '
                        f"{opt_str}</label>"
                    )
                return f'<fieldset class="field"><legend>{label_text}{req_badge}</legend>{help_html}{"".join(radios)}{err_html}</fieldset>'
            options = [f'<option value="">{"请选择..." if is_zh else "Select..."}</option>']
            for opt in prop["enum"]:
                selected = " selected" if effective_val == opt else ""
                opt_str = html.escape(str(opt))
                options.append(f'<option value="{opt_str}"{selected}>{opt_str}</option>')
            return (
                f'<div class="field"><label for="{fid}">{label_text}{req_badge}</label>'
                f'<select id="{fid}" name="{html.escape(name)}"{aria_req}{aria_desc}>{"".join(options)}</select>'
                f"{help_html}{err_html}</div>"
            )

        ptype = prop.get("type", "string")
        if ptype == "boolean":
            checked = " checked" if bool(effective_val) else ""
            return (
                f'<div class="field checkbox-field">'
                f'<input type="checkbox" id="{fid}" name="{html.escape(name)}"{checked}{aria_desc}>'
                f'<label for="{fid}">{label_text}{req_badge}</label>{help_html}{err_html}</div>'
            )

        if ptype in {"integer", "number"}:
            attrs = [f'type="number"', f'id="{fid}"', f'name="{html.escape(name)}"']
            if effective_val is not None:
                attrs.append(f'value="{html.escape(str(effective_val))}"')
            if "minimum" in prop:
                attrs.append(f'min="{prop["minimum"]}"')
            if "maximum" in prop:
                attrs.append(f'max="{prop["maximum"]}"')
            step = prop.get("multipleOf") or ("1" if ptype == "integer" else "any")
            attrs.append(f'step="{step}"')
            return (
                f'<div class="field"><label for="{fid}">{label_text}{req_badge}</label>'
                f'<input {" ".join(attrs)}{aria_req}{aria_desc}>{help_html}{err_html}</div>'
            )

        max_len = prop.get("maxLength")
        if prop.get("x-widget") == "textarea" or (isinstance(max_len, int) and max_len > 200):
            val_text = html.escape(str(effective_val)) if effective_val is not None else ""
            len_attrs = ""
            if isinstance(prop.get("minLength"), int):
                len_attrs += f' minlength="{prop["minLength"]}"'
            if isinstance(max_len, int):
                len_attrs += f' maxlength="{max_len}"'
            return (
                f'<div class="field"><label for="{fid}">{label_text}{req_badge}</label>'
                f'<textarea id="{fid}" name="{html.escape(name)}" rows="4"{len_attrs}{aria_req}{aria_desc}>{val_text}</textarea>'
                f"{help_html}{err_html}</div>"
            )

        fmt = str(prop.get("format", ""))
        input_type = {
            "email": "email",
            "uri": "url",
            "date": "date",
            "time": "time",
            "password": "password",
            "tel": "tel",
        }.get(fmt, "text")
        attrs = [f'type="{input_type}"', f'id="{fid}"', f'name="{html.escape(name)}"']
        if effective_val is not None:
            attrs.append(f'value="{html.escape(str(effective_val))}"')
        if isinstance(prop.get("minLength"), int):
            attrs.append(f'minlength="{prop["minLength"]}"')
        if isinstance(max_len, int):
            attrs.append(f'maxlength="{max_len}"')
        if isinstance(prop.get("pattern"), str):
            attrs.append(f'pattern="{html.escape(prop["pattern"], quote=True)}"')
        ac = _AUTOCOMPLETE_HINTS.get(key.lower()) or _AUTOCOMPLETE_HINTS.get(fmt)
        if ac:
            attrs.append(f'autocomplete="{ac}"')
        return (
            f'<div class="field"><label for="{fid}">{label_text}{req_badge}</label>'
            f'<input {" ".join(attrs)}{aria_req}{aria_desc}>{help_html}{err_html}</div>'
        )

    title = html.escape(str(schema.get("title") or ("表单" if is_zh else "Form")))
    required_set = set(schema.get("required", []))
    props = schema.get("properties", {})
    body_controls = "".join(
        render_control(key, prop, "", key in required_set, values.get(key))
        for key, prop in props.items()
        if isinstance(prop, dict)
    )
    form_markup = (
        f'<form id="{html.escape(_slug_id(form_id))}" novalidate aria-label="{title}">'
        f"<h2>{title}</h2>"
        f"{body_controls}"
        f'<div class="actions"><button type="submit">{submit_text}</button>'
        f'<button type="reset">{reset_text}</button></div></form>'
    )
    if not standalone:
        return {"form_id": form_id, "field_count": field_count, "locale": locale, "html": form_markup}

    lang = "zh-CN" if is_zh else "en"
    page = (
        f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;margin:0}"
        "form{max-width:640px;margin:0 auto;background:#fff;padding:24px;border-radius:10px;border:1px solid #cbd5e1}"
        ".field,.group{margin-bottom:16px}.group{border:1px solid #cbd5e1;border-radius:8px;padding:12px}"
        "label{display:block;font-weight:600;margin-bottom:6px}"
        ".checkbox-field label{display:inline;font-weight:500;margin-left:6px}"
        "input:not([type=checkbox]):not([type=radio]),select,textarea{width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #94a3b8;border-radius:6px;font-size:14px}"
        "input:focus,select:focus,textarea:focus{outline:3px solid #2563eb;outline-offset:1px}"
        ".req{color:#b91c1c}.help{font-size:12px;color:#475569;margin:4px 0 0}"
        ".error{font-size:12px;color:#b91c1c;margin:4px 0 0;min-height:1em}"
        ".actions{display:flex;gap:12px;margin-top:20px}"
        "button{padding:10px 18px;border-radius:6px;border:1px solid #1d4ed8;background:#1d4ed8;color:#fff;font-weight:600;cursor:pointer}"
        "button[type=reset]{background:#fff;color:#1e293b;border-color:#94a3b8}"
        ".sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}"
        "</style></head><body>"
        f"{form_markup}</body></html>"
    )
    return {"form_id": form_id, "field_count": field_count, "locale": locale, "html": page}


class _FormAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.label_fors: set[str] = set()
        self.ids: list[str] = []
        self.controls: list[dict[str, str]] = []
        self.positive_tabindex: list[str] = []
        self.in_fieldset = 0
        self.radios_outside_fieldset: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if "id" in attr_map and attr_map["id"]:
            self.ids.append(attr_map["id"])
        if tag == "label" and attr_map.get("for"):
            self.label_fors.add(attr_map["for"])
        if tag == "fieldset":
            self.in_fieldset += 1
        if "tabindex" in attr_map:
            try:
                if int(attr_map["tabindex"]) > 0:
                    self.positive_tabindex.append(attr_map.get("id") or tag)
            except ValueError:
                pass
        if tag in {"input", "select", "textarea"}:
            itype = attr_map.get("type", "").lower()
            if itype in {"hidden", "submit", "reset", "button"}:
                return
            info = dict(attr_map)
            info["_tag"] = tag
            self.controls.append(info)
            if itype == "radio" and self.in_fieldset == 0:
                self.radios_outside_fieldset.append(attr_map.get("id") or attr_map.get("name") or "radio")

    def handle_endtag(self, tag: str) -> None:
        if tag == "fieldset" and self.in_fieldset > 0:
            self.in_fieldset -= 1


def audit_form_accessibility(markup: str) -> dict[str, Any]:
    """Inspect HTML form markup and report WCAG accessibility findings and score."""
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _FormAuditParser()
    parser.feed(markup)
    issues: list[dict[str, str]] = []
    score = 100

    seen_ids: set[str] = set()
    dup_ids: set[str] = set()
    for elem_id in parser.ids:
        if elem_id in seen_ids:
            dup_ids.add(elem_id)
        seen_ids.add(elem_id)
    for dup in sorted(dup_ids):
        score -= 15
        issues.append(
            {
                "severity": "error",
                "rule": "duplicate-id",
                "target": dup,
                "message_en": f"Duplicate element id '{dup}' breaks label/ARIA references.",
                "message_zh": f"重复的元素 ID '{dup}' 会破坏标签与 ARIA 引用。",
            }
        )

    for ctrl in parser.controls:
        cid = ctrl.get("id", "")
        has_label = bool(cid and cid in parser.label_fors) or bool(ctrl.get("aria-label") or ctrl.get("aria-labelledby"))
        if not has_label:
            score -= 20
            issues.append(
                {
                    "severity": "error",
                    "rule": "missing-label",
                    "target": cid or ctrl.get("name") or ctrl["_tag"],
                    "message_en": "Form control lacks an associated <label for> or ARIA label.",
                    "message_zh": "表单控件缺少关联的 <label for> 或 ARIA 标签。",
                }
            )
        if not ctrl.get("aria-describedby"):
            score -= 5
            issues.append(
                {
                    "severity": "warning",
                    "rule": "missing-describedby",
                    "target": cid or ctrl.get("name") or ctrl["_tag"],
                    "message_en": "Consider linking help or error text via aria-describedby.",
                    "message_zh": "建议通过 aria-describedby 关联帮助文本或错误提示。",
                }
            )
        if ctrl.get("type", "").lower() == "email" and not ctrl.get("autocomplete"):
            score -= 5
            issues.append(
                {
                    "severity": "info",
                    "rule": "missing-autocomplete",
                    "target": cid or ctrl.get("name") or "email",
                    "message_en": "Email input should specify autocomplete=\"email\".",
                    "message_zh": "邮箱输入框建议设置 autocomplete=\"email\"。",
                }
            )

    for target in parser.radios_outside_fieldset:
        score -= 10
        issues.append(
            {
                "severity": "warning",
                "rule": "radio-fieldset",
                "target": target,
                "message_en": "Radio buttons should be grouped inside a <fieldset> with a <legend>.",
                "message_zh": "单选按钮应包裹在包含 <legend> 的 <fieldset> 中。",
            }
        )

    for target in parser.positive_tabindex:
        score -= 10
        issues.append(
            {
                "severity": "warning",
                "rule": "positive-tabindex",
                "target": target,
                "message_en": "Avoid positive tabindex values; rely on natural DOM order.",
                "message_zh": "避免使用大于 0 的 tabindex，应保持自然的 DOM 聚焦顺序。",
            }
        )

    score = max(0, score)
    return {
        "score": score,
        "passed": score >= 90 and not any(i["severity"] == "error" for i in issues),
        "control_count": len(parser.controls),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-form-schema-ui."""
    args = arguments or {}
    if name == "render_accessible_form":
        if "schema" not in args:
            raise ValueError("Missing required argument: schema")
        return render_accessible_form(
            args["schema"],
            form_id=str(args.get("form_id", "schema-form")),
            locale=str(args.get("locale", "en")),
            standalone=bool(args.get("standalone", True)),
            initial_values=args.get("initial_values"),
        )
    if name == "validate_form_payload":
        if "schema" not in args or "payload" not in args:
            raise ValueError("Missing required arguments: schema, payload")
        return validate_form_payload(args["schema"], args["payload"])
    if name == "audit_form_accessibility":
        if "html" not in args:
            raise ValueError("Missing required argument: html")
        return audit_form_accessibility(str(args["html"]))
    if name == "extract_default_payload":
        if "schema" not in args:
            raise ValueError("Missing required argument: schema")
        return extract_default_payload(
            args["schema"],
            include_empty_defaults=bool(args.get("include_empty_defaults", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JSON Schema to Accessible Form Builder")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
