"""Deterministic repairer, extractor, and schema-coercion validator for malformed LLM JSON outputs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-repair-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "repair_json",
        "description": "Deterministically repair malformed LLM JSON text and return the parsed value plus repair audit log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string", "description": "Raw malformed JSON text."},
                "strict_parse_first": {"type": "boolean", "default": True},
            },
            "required": ["raw"],
        },
    },
    {
        "name": "repair_and_validate",
        "description": "Repair malformed JSON, optionally coerce scalar types, and validate against a JSON Schema subset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "schema": {"type": "object"},
                "coerce_types": {"type": "boolean", "default": True},
            },
            "required": ["raw", "schema"],
        },
    },
    {
        "name": "extract_json_blocks",
        "description": "Extract and repair all JSON object/array blocks embedded inside prose or Markdown output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "diagnose_json_errors",
        "description": "Diagnose likely structural defects in malformed JSON text without returning repaired output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
            },
            "required": ["raw"],
        },
    },
]


def _strip_fences_and_wrapper(text: str, log: list[str]) -> str:
    work = text.strip()
    fence = re.search(r"```(?:json|JSON)?\s*\n(.*?)```", work, re.DOTALL)
    if fence:
        work = fence.group(1).strip()
        log.append("stripped_markdown_fence")
    elif work.startswith("```"):
        work = re.sub(r"^```(?:json|JSON)?\s*", "", work)
        work = re.sub(r"\s*```$", "", work)
        log.append("stripped_unclosed_fence")

    first_obj = work.find("{")
    first_arr = work.find("[")
    starts = [i for i in (first_obj, first_arr) if i != -1]
    if starts:
        start_idx = min(starts)
        if start_idx > 0:
            work = work[start_idx:]
            log.append("trimmed_leading_prose")
    last_obj = work.rfind("}")
    last_arr = work.rfind("]")
    end_idx = max(last_obj, last_arr)
    if end_idx != -1 and end_idx < len(work) - 1:
        work = work[: end_idx + 1]
        log.append("trimmed_trailing_prose")
    return work


def _strip_comments(text: str, log: list[str]) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    quote_ch = ""
    removed = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote_ch:
                in_str = False
            i += 1
            continue
        if ch in {'"', "'"}:
            in_str = True
            quote_ch = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            removed = True
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            removed = True
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    if removed:
        log.append("removed_comments")
    return "".join(out)


def _normalize_quotes_and_literals(text: str, log: list[str]) -> str:
    work = text
    smart_map = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}
    if any(k in work for k in smart_map):
        for bad, good in smart_map.items():
            work = work.replace(bad, good)
        log.append("normalized_smart_quotes")

    # Convert single-quoted strings outside double-quoted strings into double-quoted strings.
    out: list[str] = []
    i = 0
    n = len(work)
    converted_sq = False
    while i < n:
        ch = work[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                c2 = work[i]
                out.append(c2)
                if c2 == "\\" and i + 1 < n:
                    out.append(work[i + 1])
                    i += 2
                    continue
                if c2 == '"':
                    i += 1
                    break
                i += 1
            continue
        if ch == "'":
            converted_sq = True
            out.append('"')
            i += 1
            while i < n:
                c2 = work[i]
                if c2 == "\\" and i + 1 < n:
                    nxt = work[i + 1]
                    out.append("'" if nxt == "'" else "\\" + nxt)
                    i += 2
                    continue
                if c2 == '"':
                    out.append('\\"')
                    i += 1
                    continue
                if c2 == "'":
                    out.append('"')
                    i += 1
                    break
                out.append(c2)
                i += 1
            continue
        out.append(ch)
        i += 1
    work = "".join(out)
    if converted_sq:
        log.append("converted_single_quotes")

    # Convert Python literals outside strings.
    parts = re.split(r'("(?:\\.|[^"\\])*")', work)
    lit_changed = False
    for idx in range(0, len(parts), 2):
        orig = parts[idx]
        upd = re.sub(r"\bTrue\b", "true", orig)
        upd = re.sub(r"\bFalse\b", "false", upd)
        upd = re.sub(r"\bNone\b", "null", upd)
        if upd != orig:
            lit_changed = True
            parts[idx] = upd
    if lit_changed:
        log.append("converted_python_literals")
    work = "".join(parts)

    # Quote bare identifier object keys.
    quoted = re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_-]*)(\s*:)', r'\1"\2"\3', work)
    if quoted != work:
        work = quoted
        log.append("quoted_bare_keys")
    return work


def _remove_trailing_commas_and_close(text: str, log: list[str]) -> str:
    work = text
    cleaned = re.sub(r",(\s*[}\]])", r"\1", work)
    if cleaned != work:
        work = cleaned
        log.append("removed_trailing_commas")

    # Close unclosed string literals and unbalanced braces/brackets.
    stack: list[str] = []
    in_str = False
    i = 0
    while i < len(work):
        ch = work[i]
        if in_str:
            if ch == "\\" and i + 1 < len(work):
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                stack.append("}")
            elif ch == "[":
                stack.append("]")
            elif ch in {"}", "]"} and stack and stack[-1] == ch:
                stack.pop()
        i += 1

    if in_str:
        work += '"'
        log.append("closed_unterminated_string")

    work = re.sub(r",\s*$", "", work)
    if stack:
        work = work.rstrip() + "".join(reversed(stack))
        log.append(f"closed_{len(stack)}_unbalanced_delimiters")
    return work


def repair_json(raw: str, strict_parse_first: bool = True) -> dict[str, Any]:
    """Deterministically repair malformed JSON and record all actions taken."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("raw must be a non-empty string")

    if strict_parse_first:
        try:
            parsed = json.loads(raw)
            return {
                "plugin_id": PLUGIN_ID,
                "repaired": False,
                "success": True,
                "actions": [],
                "value": parsed,
                "normalized_json": json.dumps(parsed, ensure_ascii=False),
            }
        except json.JSONDecodeError:
            pass

    log: list[str] = []
    work = _strip_fences_and_wrapper(raw, log)
    work = _strip_comments(work, log)
    work = _normalize_quotes_and_literals(work, log)
    work = _remove_trailing_commas_and_close(work, log)

    try:
        parsed = json.loads(work)
        return {
            "plugin_id": PLUGIN_ID,
            "repaired": len(log) > 0,
            "success": True,
            "actions": log,
            "value": parsed,
            "normalized_json": json.dumps(parsed, ensure_ascii=False),
        }
    except json.JSONDecodeError as exc:
        return {
            "plugin_id": PLUGIN_ID,
            "repaired": False,
            "success": False,
            "actions": log,
            "error": f"{exc.msg} at line {exc.lineno} col {exc.colno}",
            "attempted_text": work,
        }


def _check_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _coerce_and_validate(value: Any, schema: dict[str, Any], path: str, coerce: bool, coercions: list[str], errors: list[str]) -> Any:
    stype = schema.get("type")
    if coerce and isinstance(stype, str) and not _check_type(value, stype):
        if stype == "integer" and isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
            coercions.append(f"{path}: str->int")
            value = int(value.strip())
        elif stype == "number" and isinstance(value, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", value.strip()):
            coercions.append(f"{path}: str->float")
            value = float(value.strip())
        elif stype == "boolean" and isinstance(value, str) and value.strip().lower() in {"true", "false"}:
            coercions.append(f"{path}: str->bool")
            value = value.strip().lower() == "true"

    if stype is not None:
        allowed = stype if isinstance(stype, list) else [stype]
        if not any(_check_type(value, t) for t in allowed):
            errors.append(f"{path}: expected {allowed}, got {type(value).__name__}")
            return value

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']}")

    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required field '{req}'")
        props = schema.get("properties", {})
        for k, v in list(value.items()):
            if k in props and isinstance(props[k], dict):
                value[k] = _coerce_and_validate(v, props[k], f"{path}.{k}", coerce, coercions, errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected field '{k}'")

    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        value = [_coerce_and_validate(item, schema["items"], f"{path}[{i}]", coerce, coercions, errors) for i, item in enumerate(value)]

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < float(schema["minimum"]):
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > float(schema["maximum"]):
            errors.append(f"{path}: {value} > maximum {schema['maximum']}")

    return value


def repair_and_validate(raw: str, schema: dict[str, Any], coerce_types: bool = True) -> dict[str, Any]:
    """Repair JSON text, optionally coerce scalar types, and validate against schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    repaired = repair_json(raw)
    if not repaired["success"]:
        return {
            "plugin_id": PLUGIN_ID,
            "success": False,
            "valid": False,
            "repair_actions": repaired["actions"],
            "coercions": [],
            "errors": [repaired["error"]],
        }
    coercions: list[str] = []
    errors: list[str] = []
    final_val = _coerce_and_validate(repaired["value"], schema, "$", coerce_types, coercions, errors)
    return {
        "plugin_id": PLUGIN_ID,
        "success": True,
        "valid": len(errors) == 0,
        "repaired": repaired["repaired"],
        "repair_actions": repaired["actions"],
        "coercions": coercions,
        "errors": errors,
        "value": final_val,
    }


def extract_json_blocks(text: str) -> dict[str, Any]:
    """Extract and repair all fenced or bracketed JSON blocks from mixed text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    blocks: list[dict[str, Any]] = []
    fenced_matches = re.findall(r"```(?:json|JSON)?\s*\n(.*?)```", text, re.DOTALL)
    for idx, chunk in enumerate(fenced_matches, start=1):
        res = repair_json(chunk)
        if res["success"]:
            blocks.append({"index": idx, "source": "fenced_block", "repaired": res["repaired"], "value": res["value"], "actions": res["actions"]})

    if not blocks:
        i = 0
        n = len(text)
        idx = 1
        while i < n:
            if text[i] in "{[":
                start = i
                opener = text[i]
                closer = "}" if opener == "{" else "]"
                depth = 0
                in_str = False
                while i < n:
                    ch = text[i]
                    if in_str:
                        if ch == "\\" and i + 1 < n:
                            i += 2
                            continue
                        if ch == '"':
                            in_str = False
                    else:
                        if ch == '"':
                            in_str = True
                        elif ch == opener:
                            depth += 1
                        elif ch == closer:
                            depth -= 1
                            if depth == 0:
                                snippet = text[start : i + 1]
                                res = repair_json(snippet)
                                if res["success"]:
                                    blocks.append({"index": idx, "source": "inline_block", "repaired": res["repaired"], "value": res["value"], "actions": res["actions"]})
                                    idx += 1
                                break
                    i += 1
            i += 1

    return {"plugin_id": PLUGIN_ID, "block_count": len(blocks), "blocks": blocks}


def diagnose_json_errors(raw: str) -> dict[str, Any]:
    """Diagnose likely structural defects in malformed JSON text."""
    if not isinstance(raw, str):
        raise ValueError("raw must be a string")
    try:
        json.loads(raw)
        return {"plugin_id": PLUGIN_ID, "valid": True, "defects": []}
    except json.JSONDecodeError as exc:
        parse_error = f"{exc.msg} at line {exc.lineno} col {exc.colno}"

    defects: list[str] = []
    if "```" in raw:
        defects.append("markdown_code_fence")
    if re.search(r"//|/\*", raw):
        defects.append("comments_present")
    if re.search(r",\s*[}\]]", raw):
        defects.append("trailing_comma")
    if any(q in raw for q in "\u201c\u201d\u2018\u2019"):
        defects.append("smart_quotes")
    if "'" in raw:
        defects.append("single_quotes")
    if re.search(r"\b(?:True|False|None)\b", raw):
        defects.append("python_literals")
    if re.search(r"[{,]\s*[A-Za-z_][A-Za-z0-9_-]*\s*:", raw):
        defects.append("unquoted_object_keys")
    if raw.count("{") != raw.count("}") or raw.count("[") != raw.count("]"):
        defects.append("unbalanced_delimiters")
    return {"plugin_id": PLUGIN_ID, "valid": False, "parse_error": parse_error, "defects": defects}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "repair_json":
        return repair_json(raw=args["raw"], strict_parse_first=bool(args.get("strict_parse_first", True)))
    if name == "repair_and_validate":
        return repair_and_validate(
            raw=args["raw"],
            schema=args["schema"],
            coerce_types=bool(args.get("coerce_types", True)),
        )
    if name == "extract_json_blocks":
        return extract_json_blocks(text=args["text"])
    if name == "diagnose_json_errors":
        return diagnose_json_errors(raw=args["raw"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Malformed LLM JSON Repair & Validator CLI")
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
