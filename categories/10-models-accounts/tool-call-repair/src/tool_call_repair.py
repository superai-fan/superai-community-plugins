"""Pure-stdlib malformed LLM JSON and tool-call argument repair engine."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-call-repair"

_FENCE_RE = re.compile(r"```(?:json|JSON|javascript|js|python|py)?\s*\n?(.*?)\s*```", re.DOTALL)
_UNQUOTED_KEY_RE = re.compile(r'([{\[,]\s*)([A-Za-z_][A-Za-z0-9_$-]*)(\s*:)')
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_PY_BOOL_NULL_RE = re.compile(r'(?<![A-Za-z0-9_"\'])\b(True|False|None|NaN|Infinity|-Infinity)\b(?![A-Za-z0-9_"\'])')
_INT_STR_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_STR_RE = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?$")

_PY_LITERAL_MAP: dict[str, str] = {
    "True": "true",
    "False": "false",
    "None": "null",
    "NaN": "null",
    "Infinity": "null",
    "-Infinity": "null",
}

_BOOL_TRUE_SET = frozenset({"true", "yes", "y", "on", "1"})
_BOOL_FALSE_SET = frozenset({"false", "no", "n", "off", "0"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "repair_json",
        "description": "Repair malformed JSON text from LLM outputs and emit a detailed repair log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string", "description": "Raw malformed JSON text."},
                "schema": {"type": "object", "description": "Optional JSON Schema for coercion and validation."},
            },
            "required": ["raw"],
        },
    },
    {
        "name": "repair_tool_call",
        "description": "Repair a tool-call payload with optional schema coercion and validation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Tool name."},
                "arguments": {"description": "Raw arguments string or already-parsed object."},
                "schema": {"type": "object", "description": "Optional JSON Schema for arguments."},
            },
            "required": ["name", "arguments"],
        },
    },
    {
        "name": "coerce_to_schema",
        "description": "Coerce parsed JSON values toward a target JSON Schema subset and report changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"description": "Parsed value to coerce."},
                "schema": {"type": "object", "description": "Target JSON Schema."},
            },
            "required": ["value", "schema"],
        },
    },
    {
        "name": "validate_tool_args",
        "description": "Validate tool arguments against a JSON Schema subset without mutating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arguments": {"description": "Parsed arguments object to validate."},
                "schema": {"type": "object", "description": "Target JSON Schema."},
            },
            "required": ["arguments", "schema"],
        },
    },
    {
        "name": "batch_repair_calls",
        "description": "Repair multiple tool calls in one batch and return aggregate fix statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of tool call dicts with name, arguments, and optional id/schema.",
                },
            },
            "required": ["calls"],
        },
    },
]


def _log_step(log: list[dict[str, str]], rule: str, detail: str) -> None:
    log.append({"rule": rule, "detail": detail})


def _strip_markdown_fences(text: str, log: list[dict[str, str]]) -> str:
    stripped = text.strip()
    match = _FENCE_RE.search(stripped)
    if match:
        _log_step(log, "strip_markdown_fence", "Extracted content from fenced code block.")
        return match.group(1).strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        body = lines[1:]
        if body and body[-1].strip() == "```":
            body = body[:-1]
        _log_step(log, "strip_unclosed_fence", "Removed leading/trailing markdown code fence lines.")
        return "\n".join(body).strip()
    return stripped


def _extract_json_span(text: str, log: list[dict[str, str]]) -> str:
    first_obj = text.find("{")
    first_arr = text.find("[")
    candidates = [idx for idx in (first_obj, first_arr) if idx != -1]
    if not candidates:
        return text
    start = min(candidates)
    if start > 0:
        _log_step(log, "strip_leading_prose", f"Removed {start} leading non-JSON character(s).")
        text = text[start:]
    last_obj = text.rfind("}")
    last_arr = text.rfind("]")
    end = max(last_obj, last_arr)
    if end != -1 and end < len(text) - 1:
        trailing = text[end + 1 :].strip()
        if trailing and not trailing.startswith("}") and not trailing.startswith("]"):
            _log_step(log, "strip_trailing_prose", f"Removed {len(trailing)} trailing non-JSON character(s).")
            text = text[: end + 1]
    return text.strip()


def _strip_comments_and_control_chars(text: str, log: list[dict[str, str]]) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    in_quote: str | None = None
    removed_comments = 0
    escaped_controls = 0

    while i < n:
        ch = text[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < n:
                out.append(ch)
                out.append(text[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
                out.append(ch)
                i += 1
                continue
            if ch == "\n":
                out.append("\\n")
                escaped_controls += 1
                i += 1
                continue
            if ch == "\r":
                out.append("\\r")
                escaped_controls += 1
                i += 1
                continue
            if ch == "\t":
                out.append("\\t")
                escaped_controls += 1
                i += 1
                continue
            out.append(ch)
            i += 1
            continue

        if ch in ('"', "'"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            removed_comments += 1
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            removed_comments += 1
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1

    if removed_comments:
        _log_step(log, "strip_comments", f"Removed {removed_comments} JS-style comment(s).")
    if escaped_controls:
        _log_step(log, "escape_control_chars", f"Escaped {escaped_controls} raw control character(s) inside strings.")
    return "".join(out)


def _normalize_single_quotes(text: str, log: list[dict[str, str]]) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    in_double = False
    converted = 0

    while i < n:
        ch = text[i]
        if in_double:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue

        if ch == '"':
            in_double = True
            out.append(ch)
            i += 1
            continue

        if ch == "'":
            converted += 1
            out.append('"')
            i += 1
            while i < n:
                inner = text[i]
                if inner == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "'":
                        out.append("'")
                    else:
                        out.append("\\")
                        out.append(nxt)
                    i += 2
                    continue
                if inner == "'":
                    out.append('"')
                    i += 1
                    break
                if inner == '"':
                    out.append('\\"')
                    i += 1
                    continue
                out.append(inner)
                i += 1
            continue

        out.append(ch)
        i += 1

    if converted:
        _log_step(log, "single_to_double_quotes", f"Converted {converted} single-quoted string(s) to double quotes.")
    return "".join(out)


def _replace_outside_strings(text: str, pattern: re.Pattern[str], repl_fn: Any) -> str:
    parts: list[str] = []
    buf: list[str] = []
    in_str = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                parts.append("".join(buf))
                buf = []
                in_str = False
            i += 1
        else:
            if ch == '"':
                if buf:
                    parts.append(pattern.sub(repl_fn, "".join(buf)))
                    buf = []
                buf.append(ch)
                in_str = True
                i += 1
            else:
                buf.append(ch)
                i += 1
    if buf:
        chunk = "".join(buf)
        parts.append(chunk if in_str else pattern.sub(repl_fn, chunk))
    return "".join(parts)


def _quote_unquoted_keys(text: str, log: list[dict[str, str]]) -> str:
    count = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal count
        key = match.group(2)
        if key in ("true", "false", "null"):
            return match.group(0)
        count += 1
        return f'{match.group(1)}"{key}"{match.group(3)}'

    updated = _replace_outside_strings(text, _UNQUOTED_KEY_RE, _repl)
    if count:
        _log_step(log, "quote_unquoted_keys", f"Quoted {count} unquoted object key(s).")
    return updated


def _normalize_python_literals(text: str, log: list[dict[str, str]]) -> str:
    count = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal count
        token = match.group(1)
        count += 1
        return _PY_LITERAL_MAP[token]

    updated = _replace_outside_strings(text, _PY_BOOL_NULL_RE, _repl)
    if count:
        _log_step(log, "normalize_literals", f"Converted {count} non-JSON literal(s) to JSON equivalents.")
    return updated


def _remove_trailing_commas(text: str, log: list[dict[str, str]]) -> str:
    count = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return match.group(1)

    updated = text
    while True:
        candidate = _replace_outside_strings(updated, _TRAILING_COMMA_RE, _repl)
        if candidate == updated:
            break
        updated = candidate
    if count:
        _log_step(log, "remove_trailing_commas", f"Removed {count} trailing comma(s).")
    return updated


def _balance_delimiters(text: str, log: list[dict[str, str]]) -> str:
    stack: list[str] = []
    out: list[str] = []
    in_str = False
    i = 0
    n = len(text)
    pairs = {"{": "}", "[": "]"}
    closers = {"}", "]"}
    dropped = 0

    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out.append(ch)
        elif ch in pairs:
            stack.append(pairs[ch])
            out.append(ch)
        elif ch in closers:
            if stack and stack[-1] == ch:
                stack.pop()
                out.append(ch)
            else:
                dropped += 1
        else:
            out.append(ch)
        i += 1

    if in_str:
        out.append('"')
        _log_step(log, "close_unterminated_string", "Closed an unterminated double-quoted string.")
    if dropped:
        _log_step(log, "drop_extra_closers", f"Dropped {dropped} unmatched closing delimiter(s).")
    if stack:
        closing = "".join(reversed(stack))
        # Trim any trailing comma before appending closers
        candidate = "".join(out).rstrip()
        if candidate.endswith(","):
            candidate = candidate[:-1]
            out = list(candidate)
            _log_step(log, "remove_trailing_comma_eof", "Removed trailing comma before closing delimiters.")
        out.append(closing)
        _log_step(log, "balance_delimiters", f"Appended missing closing delimiter(s): {closing}")
    return "".join(out)


def _python_type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _coerce_value(value: Any, schema: dict[str, Any], path: str, changes: list[dict[str, Any]]) -> Any:
    target = schema.get("type")
    if isinstance(target, list):
        if any(_python_type_matches(value, t) for t in target):
            return value
        target = next((t for t in target if t != "null"), target[0] if target else None)

    if target == "integer" and not _python_type_matches(value, "integer"):
        if isinstance(value, str):
            s = value.strip()
            if _INT_STR_RE.match(s):
                coerced = int(s)
                changes.append({"path": path, "from": value, "to": coerced, "reason": "string_to_integer"})
                return coerced
            if _FLOAT_STR_RE.match(s):
                fval = float(s)
                if fval.is_integer():
                    coerced = int(fval)
                    changes.append({"path": path, "from": value, "to": coerced, "reason": "float_string_to_integer"})
                    return coerced
        elif isinstance(value, float) and value.is_integer():
            coerced = int(value)
            changes.append({"path": path, "from": value, "to": coerced, "reason": "float_to_integer"})
            return coerced

    elif target == "number" and not _python_type_matches(value, "number"):
        if isinstance(value, str) and _FLOAT_STR_RE.match(value.strip()):
            s = value.strip()
            coerced = float(s) if ("." in s or "e" in s.lower()) else int(s)
            changes.append({"path": path, "from": value, "to": coerced, "reason": "string_to_number"})
            return coerced

    elif target == "boolean" and not _python_type_matches(value, "boolean"):
        if isinstance(value, str):
            low = value.strip().lower()
            if low in _BOOL_TRUE_SET:
                changes.append({"path": path, "from": value, "to": True, "reason": "string_to_boolean"})
                return True
            if low in _BOOL_FALSE_SET:
                changes.append({"path": path, "from": value, "to": False, "reason": "string_to_boolean"})
                return False
        elif isinstance(value, int) and value in (0, 1):
            coerced = bool(value)
            changes.append({"path": path, "from": value, "to": coerced, "reason": "int_to_boolean"})
            return coerced

    elif target == "string" and value is not None and not isinstance(value, str):
        if isinstance(value, (int, float, bool)):
            coerced = str(value).lower() if isinstance(value, bool) else str(value)
            changes.append({"path": path, "from": value, "to": coerced, "reason": "scalar_to_string"})
            return coerced

    elif target in ("object", "array") and isinstance(value, str):
        try:
            nested = json.loads(value)
        except json.JSONDecodeError:
            nested = None
        if nested is not None and _python_type_matches(nested, target):
            changes.append({"path": path, "from": value, "to": nested, "reason": f"json_string_to_{target}"})
            value = nested

    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        result = copy.deepcopy(value)
        props: dict[str, Any] = schema["properties"]
        for key, prop_schema in props.items():
            if not isinstance(prop_schema, dict):
                continue
            child_path = f"{path}.{key}"
            if key not in result and "default" in prop_schema:
                result[key] = copy.deepcopy(prop_schema["default"])
                changes.append({"path": child_path, "from": None, "to": result[key], "reason": "applied_default"})
            elif key in result:
                result[key] = _coerce_value(result[key], prop_schema, child_path, changes)
        return result

    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        item_schema = schema["items"]
        return [_coerce_value(item, item_schema, f"{path}[{idx}]", changes) for idx, item in enumerate(value)]

    return value


def _validate_value(value: Any, schema: dict[str, Any], path: str, errors: list[dict[str, Any]]) -> None:
    expected = schema.get("type")
    if isinstance(expected, str):
        if not _python_type_matches(value, expected):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected {expected}, got {type(value).__name__}."})
            return
    elif isinstance(expected, list):
        if not any(_python_type_matches(value, t) for t in expected):
            errors.append({"path": path, "code": "type_mismatch", "message": f"Expected one of {expected}, got {type(value).__name__}."})
            return

    if "enum" in schema and isinstance(schema["enum"], list):
        if value not in schema["enum"]:
            errors.append({"path": path, "code": "enum_violation", "message": f"Value {value!r} not in allowed enum {schema['enum']!r}."})

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append({"path": path, "code": "range_violation", "message": f"Value {value} < minimum {schema['minimum']}."})
        if "maximum" in schema and value > schema["maximum"]:
            errors.append({"path": path, "code": "range_violation", "message": f"Value {value} > maximum {schema['maximum']}."})

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append({"path": path, "code": "length_violation", "message": f"Length {len(value)} < minLength {schema['minLength']}."})
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append({"path": path, "code": "length_violation", "message": f"Length {len(value)} > maxLength {schema['maxLength']}."})
        if "pattern" in schema and isinstance(schema["pattern"], str):
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append({"path": path, "code": "pattern_mismatch", "message": f"String does not match pattern {schema['pattern']!r}."})
            except re.error as exc:
                errors.append({"path": path, "code": "invalid_pattern", "message": str(exc)})

    if isinstance(value, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        for req in schema.get("required", []):
            if req not in value:
                errors.append({"path": f"{path}.{req}", "code": "missing_required", "message": f"Missing required property '{req}'."})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    errors.append({"path": f"{path}.{key}", "code": "unexpected_property", "message": f"Unexpected property '{key}'."})
        for key, prop_schema in props.items():
            if key in value and isinstance(prop_schema, dict):
                _validate_value(value[key], prop_schema, f"{path}.{key}", errors)

    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        item_schema = schema["items"]
        for idx, item in enumerate(value):
            _validate_value(item, item_schema, f"{path}[{idx}]", errors)


def repair_json(raw: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Repair malformed JSON text and optionally coerce/validate against a schema."""
    if not isinstance(raw, str):
        raise ValueError("raw must be a string")
    log: list[dict[str, str]] = []
    candidate = raw

    # Fast path: already valid JSON.
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        candidate = _strip_markdown_fences(candidate, log)
        candidate = _extract_json_span(candidate, log)
        candidate = _strip_comments_and_control_chars(candidate, log)
        candidate = _normalize_single_quotes(candidate, log)
        candidate = _quote_unquoted_keys(candidate, log)
        candidate = _normalize_python_literals(candidate, log)
        candidate = _remove_trailing_commas(candidate, log)
        candidate = _balance_delimiters(candidate, log)
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            return {
                "valid": False,
                "repaired_text": candidate,
                "parsed": None,
                "error": f"Unable to parse after repair: {exc}",
                "repair_log": log,
                "coercions": [],
                "validation_errors": [],
                "diff_summary": {"changed": candidate != raw, "fix_count": len(log), "original_len": len(raw), "repaired_len": len(candidate)},
            }

    coercions: list[dict[str, Any]] = []
    validation_errors: list[dict[str, Any]] = []
    if schema is not None:
        if not isinstance(schema, dict):
            raise ValueError("schema must be an object")
        parsed = _coerce_value(parsed, schema, "$", coercions)
        _validate_value(parsed, schema, "$", validation_errors)

    repaired_text = json.dumps(parsed, ensure_ascii=False, sort_keys=True)
    return {
        "valid": len(validation_errors) == 0,
        "repaired_text": repaired_text,
        "parsed": parsed,
        "repair_log": log,
        "coercions": coercions,
        "validation_errors": validation_errors,
        "diff_summary": {
            "changed": raw.strip() != repaired_text or bool(coercions),
            "fix_count": len(log),
            "coercion_count": len(coercions),
            "original_len": len(raw),
            "repaired_len": len(repaired_text),
        },
    }


def coerce_to_schema(value: Any, schema: dict[str, Any]) -> dict[str, Any]:
    """Coerce parsed JSON values toward a target JSON Schema subset."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    changes: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    coerced = _coerce_value(value, schema, "$", changes)
    _validate_value(coerced, schema, "$", errors)
    return {"valid": len(errors) == 0, "coerced": coerced, "changes": changes, "validation_errors": errors}


def validate_tool_args(arguments: Any, schema: dict[str, Any]) -> dict[str, Any]:
    """Validate tool arguments against a JSON Schema subset without mutating."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    errors: list[dict[str, Any]] = []
    _validate_value(arguments, schema, "$", errors)
    return {"valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def repair_tool_call(name: str, arguments: Any, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Repair a tool-call payload with optional schema coercion and validation."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    if isinstance(arguments, str):
        repaired = repair_json(arguments, schema=schema)
        return {
            "tool_name": name.strip(),
            "valid": repaired["valid"],
            "repaired_arguments": repaired["parsed"],
            "repaired_text": repaired["repaired_text"],
            "repair_log": repaired["repair_log"],
            "coercions": repaired["coercions"],
            "validation_errors": repaired["validation_errors"],
            "error": repaired.get("error"),
        }
    if isinstance(arguments, (dict, list)):
        if schema is not None:
            coerced = coerce_to_schema(arguments, schema)
            return {
                "tool_name": name.strip(),
                "valid": coerced["valid"],
                "repaired_arguments": coerced["coerced"],
                "repaired_text": json.dumps(coerced["coerced"], ensure_ascii=False, sort_keys=True),
                "repair_log": [],
                "coercions": coerced["changes"],
                "validation_errors": coerced["validation_errors"],
                "error": None,
            }
        return {
            "tool_name": name.strip(),
            "valid": True,
            "repaired_arguments": arguments,
            "repaired_text": json.dumps(arguments, ensure_ascii=False, sort_keys=True),
            "repair_log": [],
            "coercions": [],
            "validation_errors": [],
            "error": None,
        }
    raise ValueError("arguments must be a string, object, or array")


def batch_repair_calls(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Repair multiple tool calls in a batch and compute summary statistics."""
    if not isinstance(calls, list):
        raise ValueError("calls must be a list of objects")
    results: list[dict[str, Any]] = []
    breakdown: dict[str, int] = {}
    repaired_ok = 0
    failed = 0
    total_fixes = 0

    for idx, call in enumerate(calls):
        if not isinstance(call, dict):
            results.append({"id": f"call-{idx}", "valid": False, "error": "Call entry must be an object."})
            failed += 1
            continue
        call_id = str(call.get("id", f"call-{idx}"))
        try:
            out = repair_tool_call(call["name"], call["arguments"], schema=call.get("schema"))
            out["id"] = call_id
            results.append(out)
            if out["valid"]:
                repaired_ok += 1
            else:
                failed += 1
            total_fixes += len(out["repair_log"])
            for entry in out["repair_log"]:
                rule = entry["rule"]
                breakdown[rule] = breakdown.get(rule, 0) + 1
        except (KeyError, ValueError, TypeError) as exc:
            results.append({"id": call_id, "valid": False, "error": str(exc)})
            failed += 1

    return {
        "total": len(calls),
        "repaired_ok": repaired_ok,
        "failed": failed,
        "total_fixes": total_fixes,
        "fix_breakdown": breakdown,
        "results": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "repair_json":
            result = repair_json(args["raw"], schema=args.get("schema"))
        elif tool_name == "repair_tool_call":
            result = repair_tool_call(args["name"], args["arguments"], schema=args.get("schema"))
        elif tool_name == "coerce_to_schema":
            result = coerce_to_schema(args["value"], args["schema"])
        elif tool_name == "validate_tool_args":
            result = validate_tool_args(args["arguments"], args["schema"])
        elif tool_name == "batch_repair_calls":
            result = batch_repair_calls(args["calls"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Malformed LLM JSON & tool-call repair engine")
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
