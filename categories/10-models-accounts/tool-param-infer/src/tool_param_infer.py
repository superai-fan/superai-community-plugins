"""Offline deterministic utterance-to-MCP-argument slot filler."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-param-infer"

_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_URL_RE = re.compile(r"\b(https?://[^\s,;'\"<>]+)\b")
_KV_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*(\"[^\"]*\"|'[^']*'|[^\s,;]+)")
_QUOTE_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'')
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_.-])(-?\d+(?:\.\d+)?)(?![A-Za-z0-9_.-])")
_TRUE_CUE_RE = re.compile(r"\b(true|yes|enable|enabled|with|include)\b|开启|启用|包含", re.IGNORECASE)
_FALSE_CUE_RE = re.compile(r"\b(false|no|disable|disabled|without|exclude|skip)\b|关闭|禁用|不包含|跳过", re.IGNORECASE)

_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_slots",
        "description": "Extract typed entities (dates, emails, urls, numbers, kv pairs, quotes) from text.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {"text": {"type": "string"}},
        },
    },
    {
        "name": "infer_tool_args",
        "description": "Map a natural-language utterance onto an MCP tool inputSchema with confidence scores.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "input_schema"],
            "properties": {
                "text": {"type": "string"},
                "input_schema": {"type": "object"},
                "min_confidence": {"type": "number", "default": 0.6},
            },
        },
    },
    {
        "name": "validate_inferred_args",
        "description": "Validate inferred arguments against required keys, types, enums, and numeric bounds.",
        "inputSchema": {
            "type": "object",
            "required": ["args", "input_schema"],
            "properties": {
                "args": {"type": "object"},
                "input_schema": {"type": "object"},
            },
        },
    },
    {
        "name": "suggest_clarification",
        "description": "Generate bilingual follow-up prompts for missing or low-confidence tool parameters.",
        "inputSchema": {
            "type": "object",
            "required": ["text", "input_schema"],
            "properties": {
                "text": {"type": "string"},
                "input_schema": {"type": "object"},
                "min_confidence": {"type": "number", "default": 0.6},
            },
        },
    },
]


def _coerce_value(raw: str, prop_type: str) -> tuple[Any, bool]:
    cleaned = raw.strip().strip('"').strip("'")
    if prop_type == "integer":
        try:
            num = float(cleaned)
            return (int(num), num.is_integer())
        except ValueError:
            return raw, False
    if prop_type == "number":
        try:
            return float(cleaned), True
        except ValueError:
            return raw, False
    if prop_type == "boolean":
        low = cleaned.lower()
        if low in ("true", "yes", "1", "on"):
            return True, True
        if low in ("false", "no", "0", "off"):
            return False, True
        return raw, False
    if prop_type == "array":
        parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        return parts, True
    return cleaned, True


def _extract_entities(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("'text' must be a string.")
    dates = _DATE_RE.findall(text)
    emails = _EMAIL_RE.findall(text)
    urls = [u.rstrip(".,)") for u in _URL_RE.findall(text)]
    quoted = [m[0] or m[1] for m in _QUOTE_RE.findall(text)]
    kv_pairs: dict[str, str] = {}
    for key, val in _KV_RE.findall(text):
        # Skip URL schemes like https://
        if key.lower() in ("http", "https"):
            continue
        kv_pairs[key.lower()] = val.strip('"').strip("'")

    # Strip dates, urls, and kv tokens before standalone number scanning
    scrubbed = _DATE_RE.sub(" ", text)
    scrubbed = _URL_RE.sub(" ", scrubbed)
    numbers: list[float | int] = []
    for tok in _NUMBER_RE.findall(scrubbed):
        val = float(tok)
        numbers.append(int(val) if val.is_integer() and "." not in tok else val)

    return {
        "dates": dates,
        "emails": emails,
        "urls": urls,
        "quoted": quoted,
        "kv_pairs": kv_pairs,
        "numbers": numbers,
    }


def _match_property(
    prop_name: str,
    prop_spec: dict[str, Any],
    text: str,
    entities: dict[str, Any],
    used_numbers: set[int],
) -> tuple[Any, float, str] | None:
    low_text = text.lower()
    low_name = prop_name.lower()
    ptype = str(prop_spec.get("type", "string"))
    fmt = str(prop_spec.get("format", "")).lower()
    enum_vals = prop_spec.get("enum")

    # 1. Explicit key=value / key: value
    if low_name in entities["kv_pairs"]:
        coerced, ok = _coerce_value(entities["kv_pairs"][low_name], ptype)
        if ok:
            if isinstance(enum_vals, list) and coerced not in enum_vals:
                match = next((e for e in enum_vals if str(e).lower() == str(coerced).lower()), None)
                if match is not None:
                    return match, 0.94, "kv_enum"
            else:
                return coerced, 0.96, "kv_explicit"

    # 2. Enum literal matching
    if isinstance(enum_vals, list) and enum_vals:
        for val in enum_vals:
            sval = str(val).lower()
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(sval)}(?![A-Za-z0-9_])", low_text):
                return val, 0.88, "enum_match"

    # 3. Format/semantic name matching
    if (fmt == "date" or "date" in low_name or "since" in low_name) and entities["dates"]:
        return entities["dates"][0], 0.9, "date_regex"
    if (fmt == "email" or "email" in low_name or "mail" in low_name) and entities["emails"]:
        return entities["emails"][0], 0.92, "email_regex"
    if (fmt in ("uri", "url") or "url" in low_name or "link" in low_name) and entities["urls"]:
        return entities["urls"][0], 0.92, "url_regex"

    # 4. Boolean cues
    if ptype == "boolean":
        name_words = low_name.replace("_", " ")
        if f"no {name_words}" in low_text or f"without {name_words}" in low_text or f"disable {name_words}" in low_text:
            return False, 0.82, "boolean_negation"
        if f"with {name_words}" in low_text or f"enable {name_words}" in low_text or f"include {name_words}" in low_text:
            return True, 0.82, "boolean_cue"
        if _FALSE_CUE_RE.search(text) and not _TRUE_CUE_RE.search(text):
            return False, 0.55, "boolean_global_false"
        if _TRUE_CUE_RE.search(text) and not _FALSE_CUE_RE.search(text):
            return True, 0.55, "boolean_global_true"

    # 5. Numeric extraction
    if ptype in ("integer", "number") and entities["numbers"]:
        for idx, num in enumerate(entities["numbers"]):
            if idx in used_numbers:
                continue
            if ptype == "integer" and not isinstance(num, int):
                continue
            used_numbers.add(idx)
            return num, 0.68, "number_positional"

    # 6. Quoted string fallback for primary string slots
    if ptype == "string" and entities["quoted"] and any(k in low_name for k in ("query", "text", "title", "name", "message", "prompt")):
        return entities["quoted"][0], 0.72, "quoted_string"

    return None


def _infer_core(text: str, schema: dict[str, Any], min_conf: float) -> dict[str, Any]:
    if not isinstance(schema, dict):
        raise ValueError("'input_schema' must be a JSON object.")
    props = schema.get("properties", {})
    if not isinstance(props, dict):
        raise ValueError("'input_schema.properties' must be an object.")
    required = [str(r) for r in schema.get("required", [])]
    entities = _extract_entities(text)
    used_numbers: set[int] = set()

    inferred: dict[str, Any] = {}
    confidences: dict[str, float] = {}
    sources: dict[str, str] = {}
    low_confidence: list[str] = []

    for name, raw_spec in props.items():
        spec = raw_spec if isinstance(raw_spec, dict) else {}
        matched = _match_property(str(name), spec, text, entities, used_numbers)
        if matched is None:
            continue
        value, conf, source = matched
        inferred[str(name)] = value
        confidences[str(name)] = round(conf, 2)
        sources[str(name)] = source
        if conf < min_conf:
            low_confidence.append(str(name))

    missing_required = [r for r in required if r not in inferred]
    return {
        "args": inferred,
        "confidences": confidences,
        "sources": sources,
        "missing_required": missing_required,
        "low_confidence_fields": low_confidence,
        "ready_to_call": len(missing_required) == 0 and len(low_confidence) == 0,
    }


def _validate_args_core(args_obj: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args_obj, dict) or not isinstance(schema, dict):
        raise ValueError("'args' and 'input_schema' must be JSON objects.")
    required = [str(r) for r in schema.get("required", [])]
    props = schema.get("properties", {})
    errors: list[str] = []

    for req in required:
        if req not in args_obj or args_obj[req] is None or args_obj[req] == "":
            errors.append(f"Missing required parameter '{req}'.")

    for name, val in args_obj.items():
        spec = props.get(name) if isinstance(props, dict) else None
        if not isinstance(spec, dict):
            continue
        ptype = spec.get("type")
        checker = _TYPE_CHECKS.get(str(ptype))
        if checker is not None and not checker(val):
            errors.append(f"Parameter '{name}' must have type '{ptype}'.")
            continue
        enum_vals = spec.get("enum")
        if isinstance(enum_vals, list) and val not in enum_vals:
            errors.append(f"Parameter '{name}' must be one of {enum_vals}.")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"Parameter '{name}' must be >= {spec['minimum']}.")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"Parameter '{name}' must be <= {spec['maximum']}.")

    return {"valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def _tool_extract_slots(args: dict[str, Any]) -> dict[str, Any]:
    return _extract_entities(args.get("text"))


def _tool_infer_tool_args(args: dict[str, Any]) -> dict[str, Any]:
    min_conf = float(args.get("min_confidence", 0.6))
    if not 0.0 <= min_conf <= 1.0:
        raise ValueError("'min_confidence' must be within [0, 1].")
    return _infer_core(args.get("text"), args.get("input_schema"), min_conf)


def _tool_validate_inferred_args(args: dict[str, Any]) -> dict[str, Any]:
    return _validate_args_core(args.get("args"), args.get("input_schema"))


def _tool_suggest_clarification(args: dict[str, Any]) -> dict[str, Any]:
    min_conf = float(args.get("min_confidence", 0.6))
    schema = args.get("input_schema")
    inferred = _infer_core(args.get("text"), schema, min_conf)
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    prompts: list[dict[str, str]] = []

    for field in inferred["missing_required"]:
        spec = props.get(field, {}) if isinstance(props, dict) else {}
        hint = f" (options: {', '.join(str(x) for x in spec['enum'])})" if isinstance(spec.get("enum"), list) else ""
        prompts.append(
            {
                "field": field,
                "reason": "missing_required",
                "prompt_en": f"Please provide '{field}' ({spec.get('type', 'value')}){hint}.",
                "prompt_zh": f"请提供必填参数 '{field}'（类型：{spec.get('type', 'value')}）{hint}。",
            }
        )
    for field in inferred["low_confidence_fields"]:
        prompts.append(
            {
                "field": field,
                "reason": "low_confidence",
                "prompt_en": f"Confirm value '{inferred['args'][field]}' for '{field}' (confidence {inferred['confidences'][field]}).",
                "prompt_zh": f"请确认参数 '{field}' 的推断值 '{inferred['args'][field]}'（置信度 {inferred['confidences'][field]}）。",
            }
        )
    return {
        "needs_clarification": len(prompts) > 0,
        "question_count": len(prompts),
        "questions": prompts,
        "current_args": inferred["args"],
    }


_DISPATCH = {
    "extract_slots": _tool_extract_slots,
    "infer_tool_args": _tool_infer_tool_args,
    "validate_inferred_args": _tool_validate_inferred_args,
    "suggest_clarification": _tool_suggest_clarification,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Tool Parameter Inferrer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
