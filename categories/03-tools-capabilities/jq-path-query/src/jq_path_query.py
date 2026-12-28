"""Pure-stdlib JSON path and jq-lite query, pipeline, and patch engine."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-jq-path-query"

_SENTINEL = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "query_json",
        "description": "Query JSON data using a dot/bracket path or jq-lite pipeline expression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Parsed JSON value."},
                "json_text": {"type": "string", "description": "Raw JSON string alternative to data."},
                "expression": {"type": "string", "description": "Path or jq-lite pipeline expression."},
                "unwrap_single": {"type": "boolean", "description": "Return single result directly when true."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "run_pipeline",
        "description": "Run an explicit sequence of jq-lite pipeline stages with optional trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Parsed JSON value."},
                "json_text": {"type": "string"},
                "stages": {"type": "array", "items": {"type": "string"}},
                "trace": {"type": "boolean"},
            },
            "required": ["stages"],
        },
    },
    {
        "name": "patch_json_path",
        "description": "Immutably apply set, append, or delete operations at JSON paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Parsed JSON value."},
                "json_text": {"type": "string"},
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "op": {"type": "string", "enum": ["set", "delete", "append"]},
                            "path": {"type": "string"},
                            "value": {},
                        },
                        "required": ["op", "path"],
                    },
                },
                "create_missing": {"type": "boolean"},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "inspect_paths",
        "description": "Enumerate all leaf paths, value types, max depth, and summary counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Parsed JSON value."},
                "json_text": {"type": "string"},
                "max_paths": {"type": "integer"},
            },
        },
    },
    {
        "name": "validate_expression",
        "description": "Parse and validate a jq-lite expression into structured stages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
            },
            "required": ["expression"],
        },
    },
]


class QuerySyntaxError(ValueError):
    """Raised when a jq-lite expression or path has invalid syntax."""


def _load_data(data: Any = _SENTINEL, json_text: str | None = None) -> Any:
    if data is not _SENTINEL:
        return data
    if json_text is not None:
        if not isinstance(json_text, str):
            raise ValueError("json_text must be a string")
        try:
            return json.loads(json_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON input: {exc}") from exc
    raise ValueError("Provide either 'data' or 'json_text'")


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split text on single-character separator outside quotes, parens, and brackets."""
    parts: list[str] = []
    buf: list[str] = []
    depth_paren = 0
    depth_bracket = 0
    quote: str | None = None
    escaped = False
    for ch in text:
        if quote is not None:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            continue
        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren -= 1
            if depth_paren < 0:
                raise QuerySyntaxError("Unmatched closing parenthesis ')'")
        elif ch == "[":
            depth_bracket += 1
        elif ch == "]":
            depth_bracket -= 1
            if depth_bracket < 0:
                raise QuerySyntaxError("Unmatched closing bracket ']'")
        if ch == sep and depth_paren == 0 and depth_bracket == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if quote is not None:
        raise QuerySyntaxError(f"Unterminated string literal ({quote})")
    if depth_paren != 0:
        raise QuerySyntaxError("Unmatched opening parenthesis '('")
    if depth_bracket != 0:
        raise QuerySyntaxError("Unmatched opening bracket '['")
    tail = "".join(buf).strip()
    if tail or parts:
        parts.append(tail)
    return parts


def _read_quoted_string(text: str, pos: int) -> tuple[str, int]:
    quote = text[pos]
    pos += 1
    out: list[str] = []
    while pos < len(text):
        ch = text[pos]
        if ch == "\\":
            if pos + 1 >= len(text):
                raise QuerySyntaxError("Incomplete escape sequence in string literal")
            nxt = text[pos + 1]
            escape_map = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'"}
            out.append(escape_map.get(nxt, nxt))
            pos += 2
            continue
        if ch == quote:
            return "".join(out), pos + 1
        out.append(ch)
        pos += 1
    raise QuerySyntaxError("Unterminated string literal")


def _find_matching(text: str, open_pos: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    quote: str | None = None
    escaped = False
    for idx in range(open_pos, len(text)):
        ch = text[idx]
        if quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return idx
    raise QuerySyntaxError(f"Unmatched '{open_ch}'")


def _parse_path_tokens(expr: str) -> list[dict[str, Any]]:
    """Parse a single path expression into traversal tokens."""
    src = expr.strip()
    if not src:
        raise QuerySyntaxError("Empty path expression")
    tokens: list[dict[str, Any]] = []
    pos = 0
    if src[0] == "$":
        pos = 1
    if pos == len(src) or src == ".":
        return [{"kind": "identity"}]

    while pos < len(src):
        ch = src[pos]
        if ch.isspace():
            pos += 1
            continue
        if ch == ".":
            if pos + 1 < len(src) and src[pos + 1] == ".":
                tokens.append({"kind": "recurse"})
                pos += 2
                if pos < len(src) and (src[pos].isalpha() or src[pos] == "_"):
                    start = pos
                    while pos < len(src) and (src[pos].isalnum() or src[pos] in "_-"):
                        pos += 1
                    tokens.append({"kind": "key", "name": src[start:pos]})
                continue
            pos += 1
            if pos >= len(src):
                if not tokens:
                    tokens.append({"kind": "identity"})
                break
            if src[pos] == "*":
                tokens.append({"kind": "wildcard"})
                pos += 1
                continue
            if src[pos] in ('"', "'"):
                key, pos = _read_quoted_string(src, pos)
                tokens.append({"kind": "key", "name": key})
                continue
            if src[pos] == "[":
                continue
            start = pos
            while pos < len(src) and (src[pos].isalnum() or src[pos] in "_-"):
                pos += 1
            if start == pos:
                raise QuerySyntaxError(f"Expected key name at position {pos} in '{src}'")
            tokens.append({"kind": "key", "name": src[start:pos]})
            continue
        if ch == "[":
            end = _find_matching(src, pos, "[", "]")
            inner = src[pos + 1 : end].strip()
            pos = end + 1
            if not inner or inner == "*":
                tokens.append({"kind": "wildcard"})
            elif inner.startswith("?(") and inner.endswith(")"):
                pred_text = inner[2:-1].strip()
                tokens.append({"kind": "filter", "predicate": pred_text})
            elif inner[0] in ('"', "'"):
                key, next_idx = _read_quoted_string(inner, 0)
                if inner[next_idx:].strip():
                    raise QuerySyntaxError(f"Unexpected trailing characters in bracket key: [{inner}]")
                tokens.append({"kind": "key", "name": key})
            elif ":" in inner:
                parts = inner.split(":")
                if len(parts) > 3:
                    raise QuerySyntaxError(f"Invalid slice syntax: [{inner}]")
                slice_vals: list[int | None] = []
                for p in parts:
                    p_str = p.strip()
                    if not p_str:
                        slice_vals.append(None)
                    elif re.fullmatch(r"-?\d+", p_str):
                        slice_vals.append(int(p_str))
                    else:
                        raise QuerySyntaxError(f"Invalid slice bound '{p_str}' in [{inner}]")
                while len(slice_vals) < 3:
                    slice_vals.append(None)
                if slice_vals[2] == 0:
                    raise QuerySyntaxError("Slice step cannot be zero")
                tokens.append({"kind": "slice", "start": slice_vals[0], "stop": slice_vals[1], "step": slice_vals[2]})
            elif re.fullmatch(r"-?\d+", inner):
                tokens.append({"kind": "index", "index": int(inner)})
            else:
                raise QuerySyntaxError(f"Unsupported bracket token: [{inner}]")
            continue
        if not tokens and (ch.isalpha() or ch == "_"):
            start = pos
            while pos < len(src) and (src[pos].isalnum() or src[pos] in "_-"):
                pos += 1
            tokens.append({"kind": "key", "name": src[start:pos]})
            continue
        raise QuerySyntaxError(f"Unexpected character '{ch}' at position {pos} in '{src}'")
    return tokens


def _parse_call(stage: str) -> tuple[str, str | None]:
    stripped = stage.strip()
    m = re.match(r"^([a-z_][a-z0-9_]*)\s*\(", stripped)
    if m and stripped.endswith(")"):
        open_idx = m.end() - 1
        close_idx = _find_matching(stripped, open_idx, "(", ")")
        if close_idx == len(stripped) - 1:
            return m.group(1), stripped[open_idx + 1 : close_idx].strip()
    return stripped, None


_NO_ARG_FUNCS = frozenset({"sort", "unique", "keys", "values", "length", "reverse", "first", "last", "type", "min", "max", "add"})
_ONE_ARG_FUNCS = frozenset({"map", "select", "sort_by", "group_by", "unique_by", "has", "flatten"})


def parse_expression(expression: str) -> list[dict[str, Any]]:
    """Parse a jq-lite pipeline expression into structured AST stages."""
    if not isinstance(expression, str) or not expression.strip():
        raise QuerySyntaxError("expression must be a non-empty string")
    raw_stages = _split_top_level(expression, "|")
    stages: list[dict[str, Any]] = []
    for raw in raw_stages:
        if not raw:
            raise QuerySyntaxError("Empty pipeline stage")
        name, arg = _parse_call(raw)
        if arg is None and name in _NO_ARG_FUNCS:
            stages.append({"kind": "func", "name": name, "arg": None})
        elif arg is None and name == "flatten":
            stages.append({"kind": "func", "name": "flatten", "arg": "1"})
        elif arg is not None and name in _ONE_ARG_FUNCS:
            if name in ("map", "sort_by", "group_by", "unique_by") and not arg:
                raise QuerySyntaxError(f"{name}() requires an argument")
            if name == "select" and not arg:
                raise QuerySyntaxError("select() requires a predicate")
            if name == "flatten" and arg and not re.fullmatch(r"\d+", arg):
                raise QuerySyntaxError("flatten(depth) requires a non-negative integer")
            stages.append({"kind": "func", "name": name, "arg": arg})
        else:
            tokens = _parse_path_tokens(raw)
            stages.append({"kind": "path", "raw": raw, "tokens": tokens})
    return stages


def _recurse_values(value: Any) -> list[Any]:
    out = [value]
    if isinstance(value, dict):
        for child in value.values():
            out.extend(_recurse_values(child))
    elif isinstance(value, list):
        for child in value:
            out.extend(_recurse_values(child))
    return out


def _apply_path_tokens(value: Any, tokens: list[dict[str, Any]]) -> list[Any]:
    current = [value]
    for tok in tokens:
        kind = tok["kind"]
        nxt: list[Any] = []
        if kind == "identity":
            nxt = current
        elif kind == "key":
            key = tok["name"]
            for item in current:
                if isinstance(item, dict) and key in item:
                    nxt.append(item[key])
        elif kind == "index":
            idx = tok["index"]
            for item in current:
                if isinstance(item, list) and -len(item) <= idx < len(item):
                    nxt.append(item[idx])
        elif kind == "slice":
            sl = slice(tok["start"], tok["stop"], tok["step"])
            for item in current:
                if isinstance(item, (list, str)):
                    nxt.append(item[sl])
        elif kind == "wildcard":
            for item in current:
                if isinstance(item, list):
                    nxt.extend(item)
                elif isinstance(item, dict):
                    nxt.extend(item.values())
        elif kind == "recurse":
            for item in current:
                nxt.extend(_recurse_values(item))
        elif kind == "filter":
            pred = tok["predicate"]
            for item in current:
                if isinstance(item, list):
                    nxt.extend(el for el in item if _check_predicate(el, pred))
                elif _check_predicate(item, pred):
                    nxt.append(item)
        current = nxt
    return current


def _parse_literal_or_ref(text: str, item: Any) -> Any:
    s = text.strip()
    if not s:
        return None
    if s[0] in ('"', "'"):
        val, end = _read_quoted_string(s, 0)
        if not s[end:].strip():
            return val
    if s == "true":
        return True
    if s == "false":
        return False
    if s == "null":
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    clean_ref = s[1:].strip() if s.startswith("@") else s
    hits = _apply_path_tokens(item, _parse_path_tokens(clean_ref))
    if not hits:
        return _SENTINEL
    return hits[0]


def _check_atomic_predicate(item: Any, expr: str) -> bool:
    s = expr.strip()
    if s.startswith("(") and s.endswith(")"):
        if _find_matching(s, 0, "(", ")") == len(s) - 1:
            return _check_predicate(item, s[1:-1])
    if s.startswith("not "):
        return not _check_atomic_predicate(item, s[4:])
    if s.startswith("exists(") and s.endswith(")"):
        inner = s[7:-1].strip()
        clean_ref = inner[1:].strip() if inner.startswith("@") else inner
        return len(_apply_path_tokens(item, _parse_path_tokens(clean_ref))) > 0
    for op in ("==", "!=", "<=", ">=", "<", ">"):
        parts = _split_by_operator(s, op)
        if parts is not None:
            left = _parse_literal_or_ref(parts[0], item)
            right = _parse_literal_or_ref(parts[1], item)
            if left is _SENTINEL or right is _SENTINEL:
                return op == "!=" and left is not right
            if op == "==":
                return left == right
            if op == "!=":
                return left != right
            if type(left) is bool or type(right) is bool:
                return False
            try:
                if op == "<":
                    return left < right
                if op == "<=":
                    return left <= right
                if op == ">":
                    return left > right
                if op == ">=":
                    return left >= right
            except TypeError:
                return False
    for kw in ("contains", "startswith", "endswith"):
        parts = _split_by_keyword(s, kw)
        if parts is not None:
            left = _parse_literal_or_ref(parts[0], item)
            right = _parse_literal_or_ref(parts[1], item)
            if left is _SENTINEL or right is _SENTINEL:
                return False
            if kw == "contains":
                if isinstance(left, str) and isinstance(right, str):
                    return right in left
                if isinstance(left, list):
                    return right in left
                if isinstance(left, dict) and isinstance(right, str):
                    return right in left
                return False
            if isinstance(left, str) and isinstance(right, str):
                return left.startswith(right) if kw == "startswith" else left.endswith(right)
            return False
    val = _parse_literal_or_ref(s, item)
    return bool(val) if val is not _SENTINEL else False


def _split_by_operator(text: str, op: str) -> tuple[str, str] | None:
    depth_p = 0
    depth_b = 0
    quote: str | None = None
    escaped = False
    i = 0
    while i <= len(text) - len(op):
        ch = text[i]
        if quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == "(":
            depth_p += 1
        elif ch == ")":
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            depth_b -= 1
        elif depth_p == 0 and depth_b == 0 and text.startswith(op, i):
            if op in ("<", ">") and i + 1 < len(text) and text[i + 1] == "=":
                i += 2
                continue
            return text[:i].strip(), text[i + len(op) :].strip()
        i += 1
    return None


def _split_by_keyword(text: str, keyword: str) -> tuple[str, str] | None:
    pattern = re.compile(rf"\s+{re.escape(keyword)}\s+")
    depth_p = 0
    depth_b = 0
    quote: str | None = None
    escaped = False
    for i, ch in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == "(":
            depth_p += 1
        elif ch == ")":
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            depth_b -= 1
        elif depth_p == 0 and depth_b == 0:
            m = pattern.match(text, i)
            if m:
                return text[: m.start()].strip(), text[m.end() :].strip()
    return None


def _split_logical(text: str, keyword: str) -> list[str]:
    parts: list[str] = []
    start = 0
    pos = 0
    while pos < len(text):
        rest = text[pos:]
        split_hit = _split_by_keyword(rest, keyword)
        if split_hit is None:
            parts.append(text[start:].strip())
            return parts
        left, right = split_hit
        parts.append(left)
        start = len(text) - len(right)
        pos = start
    return parts


def _check_predicate(item: Any, predicate: str) -> bool:
    or_terms = _split_logical(predicate, "or")
    for or_term in or_terms:
        and_terms = _split_logical(or_term, "and")
        if all(_check_atomic_predicate(item, term) for term in and_terms):
            return True
    return False


def _flatten_list(items: list[Any], depth: int) -> list[Any]:
    if depth <= 0:
        return list(items)
    out: list[Any] = []
    for el in items:
        if isinstance(el, list):
            out.extend(_flatten_list(el, depth - 1))
        else:
            out.append(el)
    return out


def _json_type_name(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, (int, float)):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return type(val).__name__


def _canonical_key(val: Any) -> str:
    return json.dumps(val, sort_keys=True, ensure_ascii=False)


def _sort_key_safe(val: Any) -> tuple[int, Any]:
    if val is None:
        return (0, "")
    if isinstance(val, bool):
        return (1, int(val))
    if isinstance(val, (int, float)):
        return (2, val)
    if isinstance(val, str):
        return (3, val)
    return (4, _canonical_key(val))


def _apply_func_stage(values: list[Any], name: str, arg: str | None) -> list[Any]:
    out: list[Any] = []
    if name == "select":
        assert arg is not None
        for v in values:
            if isinstance(v, list):
                out.extend(el for el in v if _check_predicate(el, arg))
            elif _check_predicate(v, arg):
                out.append(v)
        return out
    if name == "map":
        assert arg is not None
        inner_stages = parse_expression(arg)
        for v in values:
            if isinstance(v, list):
                mapped: list[Any] = []
                for el in v:
                    mapped.extend(_run_stages([el], inner_stages))
                out.append(mapped)
            else:
                out.extend(_run_stages([v], inner_stages))
        return out
    if name == "keys":
        for v in values:
            if isinstance(v, dict):
                out.append(sorted(v.keys()))
            elif isinstance(v, list):
                out.append(list(range(len(v))))
        return out
    if name == "values":
        for v in values:
            if isinstance(v, dict):
                out.append(list(v.values()))
            elif isinstance(v, list):
                out.append(list(v))
        return out
    if name == "length":
        for v in values:
            out.append(len(v) if isinstance(v, (dict, list, str)) else 0 if v is None else 1)
        return out
    if name == "type":
        return [_json_type_name(v) for v in values]
    if name == "reverse":
        for v in values:
            if isinstance(v, (list, str)):
                out.append(v[::-1])
        return out
    if name == "first":
        return [values[0]] if values and not isinstance(values[0], list) else (
            [values[0][0]] if values and values[0] else []
        )
    if name == "last":
        return [values[-1]] if values and not isinstance(values[-1], list) else (
            [values[-1][-1]] if values and values[-1] else []
        )
    if name == "sort":
        for v in values:
            if isinstance(v, list):
                out.append(sorted(v, key=_sort_key_safe))
            else:
                out.append(v)
        return out
    if name == "sort_by":
        assert arg is not None
        sub = parse_expression(arg)
        for v in values:
            if isinstance(v, list):
                out.append(sorted(v, key=lambda el: _sort_key_safe((_run_stages([el], sub) or [None])[0])))
        return out
    if name == "group_by":
        assert arg is not None
        sub = parse_expression(arg)
        for v in values:
            if isinstance(v, list):
                groups: dict[str, list[Any]] = {}
                for el in v:
                    k_val = (_run_stages([el], sub) or [None])[0]
                    k_str = k_val if isinstance(k_val, str) else _canonical_key(k_val)
                    groups.setdefault(k_str, []).append(el)
                out.append(groups)
        return out
    if name == "unique":
        for v in values:
            if isinstance(v, list):
                seen: set[str] = set()
                uniq: list[Any] = []
                for el in v:
                    ck = _canonical_key(el)
                    if ck not in seen:
                        seen.add(ck)
                        uniq.append(el)
                out.append(uniq)
        return out
    if name == "unique_by":
        assert arg is not None
        sub = parse_expression(arg)
        for v in values:
            if isinstance(v, list):
                seen = set()
                uniq = []
                for el in v:
                    k_val = (_run_stages([el], sub) or [None])[0]
                    ck = _canonical_key(k_val)
                    if ck not in seen:
                        seen.add(ck)
                        uniq.append(el)
                out.append(uniq)
        return out
    if name == "flatten":
        depth = int(arg or "1")
        for v in values:
            if isinstance(v, list):
                out.append(_flatten_list(v, depth))
        return out
    if name == "has":
        assert arg is not None
        target = _parse_literal_or_ref(arg, None)
        for v in values:
            if isinstance(v, dict):
                out.append(target in v)
            elif isinstance(v, list) and isinstance(target, int):
                out.append(0 <= target < len(v))
            else:
                out.append(False)
        return out
    if name in ("min", "max", "add"):
        if values and not any(isinstance(v, list) for v in values):
            if name == "min":
                return [min(values, key=_sort_key_safe)]
            if name == "max":
                return [max(values, key=_sort_key_safe)]
            if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in values):
                return [sum(values)]
            if all(isinstance(x, str) for x in values):
                return ["".join(values)]
            raise ValueError("add requires all numbers, all strings, or all arrays")
        for v in values:
            if not isinstance(v, list) or not v:
                out.append(None)
                continue
            if name == "min":
                out.append(min(v, key=_sort_key_safe))
            elif name == "max":
                out.append(max(v, key=_sort_key_safe))
            else:
                if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
                    out.append(sum(v))
                elif all(isinstance(x, str) for x in v):
                    out.append("".join(v))
                elif all(isinstance(x, list) for x in v):
                    merged: list[Any] = []
                    for x in v:
                        merged.extend(x)
                    out.append(merged)
                else:
                    raise ValueError("add requires all numbers, all strings, or all arrays")
        return out
    raise QuerySyntaxError(f"Unsupported function: {name}")


def _run_stages(values: list[Any], stages: list[dict[str, Any]]) -> list[Any]:
    current = list(values)
    for stage in stages:
        if stage["kind"] == "path":
            nxt: list[Any] = []
            for item in current:
                nxt.extend(_apply_path_tokens(item, stage["tokens"]))
            current = nxt
        else:
            current = _apply_func_stage(current, stage["name"], stage["arg"])
    return current


def query_json(
    expression: str,
    data: Any = _SENTINEL,
    json_text: str | None = None,
    unwrap_single: bool = False,
) -> dict[str, Any]:
    """Query JSON data with a jq-lite or JSON path expression."""
    doc = _load_data(data, json_text)
    stages = parse_expression(expression)
    results = _run_stages([doc], stages)
    return {
        "expression": expression,
        "count": len(results),
        "results": results[0] if unwrap_single and len(results) == 1 else results,
    }


def run_pipeline(
    stages: list[str],
    data: Any = _SENTINEL,
    json_text: str | None = None,
    trace: bool = False,
) -> dict[str, Any]:
    """Execute explicit pipeline stages against JSON data."""
    if not isinstance(stages, list) or not stages:
        raise ValueError("stages must be a non-empty list of strings")
    doc = _load_data(data, json_text)
    current = [doc]
    steps: list[dict[str, Any]] = []
    for raw_stage in stages:
        parsed = parse_expression(str(raw_stage))
        current = _run_stages(current, parsed)
        if trace:
            steps.append({"stage": raw_stage, "count": len(current), "snapshot": copy.deepcopy(current)})
    out: dict[str, Any] = {"stages": stages, "count": len(current), "results": current}
    if trace:
        out["trace"] = steps
    return out


def _apply_patch_op(root: Any, op: str, path: str, value: Any, create_missing: bool) -> Any:
    tokens = _parse_path_tokens(path)
    if any(t["kind"] not in ("key", "index", "identity") for t in tokens):
        raise ValueError(f"Patch path only supports concrete keys and indices: {path}")
    if len(tokens) == 1 and tokens[0]["kind"] == "identity":
        if op == "set":
            return copy.deepcopy(value)
        if op == "append" and isinstance(root, list):
            root.append(copy.deepcopy(value))
            return root
        raise ValueError(f"Unsupported root patch operation: {op}")

    cur = root
    for pos, tok in enumerate(tokens[:-1]):
        nxt_tok = tokens[pos + 1]
        if tok["kind"] == "key":
            if not isinstance(cur, dict):
                raise ValueError(f"Expected object at segment '{tok['name']}' in '{path}'")
            if tok["name"] not in cur:
                if not create_missing or op == "delete":
                    raise ValueError(f"Missing key '{tok['name']}' in '{path}'")
                cur[tok["name"]] = [] if nxt_tok["kind"] == "index" else {}
            cur = cur[tok["name"]]
        else:
            if not isinstance(cur, list) or not (-len(cur) <= tok["index"] < len(cur)):
                raise ValueError(f"Index out of range at [{tok['index']}] in '{path}'")
            cur = cur[tok["index"]]

    last = tokens[-1]
    if last["kind"] == "key":
        if not isinstance(cur, dict):
            raise ValueError(f"Parent is not an object for '{path}'")
        if op == "set":
            cur[last["name"]] = copy.deepcopy(value)
        elif op == "delete":
            if last["name"] not in cur:
                raise ValueError(f"Key '{last['name']}' not found for delete in '{path}'")
            del cur[last["name"]]
        elif op == "append":
            target = cur.setdefault(last["name"], []) if create_missing else cur.get(last["name"])
            if not isinstance(target, list):
                raise ValueError(f"Target at '{path}' is not an array for append")
            target.append(copy.deepcopy(value))
        else:
            raise ValueError(f"Unsupported op: {op}")
    else:
        if not isinstance(cur, list):
            raise ValueError(f"Parent is not an array for '{path}'")
        idx = last["index"]
        if not (-len(cur) <= idx < len(cur)):
            raise ValueError(f"Index out of range at [{idx}] in '{path}'")
        if op == "set":
            cur[idx] = copy.deepcopy(value)
        elif op == "delete":
            del cur[idx]
        elif op == "append":
            if not isinstance(cur[idx], list):
                raise ValueError(f"Target at '{path}' is not an array for append")
            cur[idx].append(copy.deepcopy(value))
        else:
            raise ValueError(f"Unsupported op: {op}")
    return root


def patch_json_path(
    operations: list[dict[str, Any]],
    data: Any = _SENTINEL,
    json_text: str | None = None,
    create_missing: bool = True,
) -> dict[str, Any]:
    """Apply immutable set, append, or delete patch operations by path."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    doc = copy.deepcopy(_load_data(data, json_text))
    applied: list[dict[str, Any]] = []
    for entry in operations:
        if not isinstance(entry, dict) or "op" not in entry or "path" not in entry:
            raise ValueError("Each operation must include 'op' and 'path'")
        op = str(entry["op"])
        path = str(entry["path"])
        doc = _apply_patch_op(doc, op, path, entry.get("value"), create_missing=create_missing)
        applied.append({"op": op, "path": path})
    return {"applied_count": len(applied), "applied": applied, "data": doc}


def inspect_paths(
    data: Any = _SENTINEL,
    json_text: str | None = None,
    max_paths: int = 200,
) -> dict[str, Any]:
    """Enumerate leaf paths, types, depth, and node counts for a JSON document."""
    doc = _load_data(data, json_text)
    if max_paths < 1:
        raise ValueError("max_paths must be >= 1")
    leaves: list[dict[str, Any]] = []
    type_counts: dict[str, int] = {}
    max_depth = 0
    truncated = False

    def walk(node: Any, path: str, depth: int) -> None:
        nonlocal max_depth, truncated
        max_depth = max(max_depth, depth)
        tname = _json_type_name(node)
        type_counts[tname] = type_counts.get(tname, 0) + 1
        if isinstance(node, dict) and node:
            for k, v in node.items():
                seg = f".{k}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", k) else f'["{k}"]'
                walk(v, f"{path}{seg}" if path != "." else (seg if seg.startswith(".") else f".{seg}"), depth + 1)
        elif isinstance(node, list) and node:
            for idx, el in enumerate(node):
                walk(el, f"{path}[{idx}]", depth + 1)
        else:
            if len(leaves) < max_paths:
                leaves.append({"path": path, "type": tname, "value": node})
            else:
                truncated = True

    walk(doc, ".", 0)
    return {
        "root_type": _json_type_name(doc),
        "max_depth": max_depth,
        "type_counts": type_counts,
        "leaf_count": len(leaves),
        "truncated": truncated,
        "leaves": leaves,
    }


def validate_expression(expression: str) -> dict[str, Any]:
    """Validate and parse a jq-lite expression into structured AST stages."""
    stages = parse_expression(expression)
    return {"valid": True, "expression": expression, "stage_count": len(stages), "stages": stages}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        data = args["data"] if "data" in args else _SENTINEL
        json_text = args.get("json_text")
        if tool_name == "query_json":
            res = query_json(
                expression=args["expression"],
                data=data,
                json_text=json_text,
                unwrap_single=bool(args.get("unwrap_single", False)),
            )
        elif tool_name == "run_pipeline":
            res = run_pipeline(
                stages=args["stages"],
                data=data,
                json_text=json_text,
                trace=bool(args.get("trace", False)),
            )
        elif tool_name == "patch_json_path":
            res = patch_json_path(
                operations=args["operations"],
                data=data,
                json_text=json_text,
                create_missing=bool(args.get("create_missing", True)),
            )
        elif tool_name == "inspect_paths":
            res = inspect_paths(
                data=data,
                json_text=json_text,
                max_paths=int(args.get("max_paths", 200)),
            )
        elif tool_name == "validate_expression":
            res = validate_expression(args["expression"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pure-Python JSON path & jq-lite query engine")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
