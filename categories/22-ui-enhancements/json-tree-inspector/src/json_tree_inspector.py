"""Pure-stdlib JSON/YAML schema tree inspector, JSONPath evaluator, differ, and HTML/SVG explorer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-tree-inspector"

_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
_DATETIME_PATTERN = r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$"

_TYPE_COLORS = {
    "object": "#2563eb",
    "array": "#7c3aed",
    "string": "#059669",
    "integer": "#d97706",
    "number": "#ea580c",
    "boolean": "#0891b2",
    "null": "#64748b",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "infer_json_schema",
        "description": "Infer a JSON Schema and cardinality statistics from JSON or simple YAML input.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Structured JSON value or JSON/YAML string."},
                "sample_limit": {"type": "integer", "minimum": 0, "maximum": 10, "default": 3},
            },
            "required": ["data"],
        },
    },
    {
        "name": "query_jsonpath",
        "description": "Query a JSON/YAML structure with JSONPath selectors and safe comparison filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Structured JSON value or JSON/YAML string."},
                "expression": {"type": "string", "description": "JSONPath expression starting with '$'."},
            },
            "required": ["data", "expression"],
        },
    },
    {
        "name": "diff_json_trees",
        "description": "Compute structural differences between two JSON/YAML trees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left": {"description": "Baseline JSON value or JSON/YAML string."},
                "right": {"description": "Updated JSON value or JSON/YAML string."},
                "ignore_list_order": {"type": "boolean", "default": False},
                "ignore_paths": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["left", "right"],
        },
    },
    {
        "name": "render_tree_html",
        "description": "Render a self-contained zero-CDN HTML5 and inline SVG tree explorer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "Structured JSON value or JSON/YAML string."},
                "title": {"type": "string", "default": "JSON Tree Explorer"},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
            },
            "required": ["data"],
        },
    },
]


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _parse_yaml_scalar(raw: str) -> Any:
    text = raw.strip()
    if text == "" or text.lower() in {"null", "~"}:
        return None
    if text.lower() == "true":
        return True
    if text.lower() == "false":
        return False
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        if text.startswith('"'):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text[1:-1]
        return text[1:-1].replace("''", "'")
    if text.startswith("[") and text.endswith("]"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            inner = text[1:-1].strip()
            if not inner:
                return []
            return [_parse_yaml_scalar(part) for part in inner.split(",")]
    if text.startswith("{") and text.endswith("}"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+([eE][+-]?\d+)?", text):
        return float(text)
    return text


def _split_yaml_kv(content: str) -> tuple[str, str] | None:
    in_single = False
    in_double = False
    for idx, ch in enumerate(content):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == ":" and not in_single and not in_double:
            if idx + 1 == len(content) or content[idx + 1].isspace():
                return content[:idx].strip().strip('"').strip("'"), content[idx + 1 :].strip()
    return None


def _parse_simple_yaml(text: str) -> Any:
    tokens: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        cleaned = _strip_yaml_comment(raw_line)
        if not cleaned.strip():
            continue
        stripped_leading = cleaned.lstrip(" ")
        if stripped_leading.startswith("\t"):
            raise ValueError("Tabs are not supported for YAML indentation")
        indent = len(cleaned) - len(stripped_leading)
        content = stripped_leading.strip()
        if content in {"---", "..."}:
            continue
        tokens.append((indent, content))
    if not tokens:
        return None

    def parse_block(index: int, expected_indent: int) -> tuple[Any, int]:
        indent, content = tokens[index]
        if content.startswith("- ") or content == "-":
            items: list[Any] = []
            while index < len(tokens):
                cur_indent, cur_content = tokens[index]
                if cur_indent < expected_indent or not (cur_content.startswith("- ") or cur_content == "-"):
                    break
                if cur_indent != indent:
                    raise ValueError(f"Inconsistent sequence indentation near '{cur_content}'")
                after_dash = cur_content[1:].strip()
                index += 1
                if not after_dash:
                    if index < len(tokens) and tokens[index][0] > cur_indent:
                        nested_val, index = parse_block(index, tokens[index][0])
                        items.append(nested_val)
                    else:
                        items.append(None)
                else:
                    kv = _split_yaml_kv(after_dash)
                    if kv is not None:
                        key, val_str = kv
                        entry: dict[str, Any] = {}
                        if val_str:
                            entry[key] = _parse_yaml_scalar(val_str)
                        elif index < len(tokens) and tokens[index][0] > cur_indent:
                            nested_val, index = parse_block(index, tokens[index][0])
                            entry[key] = nested_val
                        else:
                            entry[key] = None
                        if index < len(tokens) and tokens[index][0] > cur_indent:
                            extra, index = parse_block(index, tokens[index][0])
                            if isinstance(extra, dict):
                                entry.update(extra)
                        items.append(entry)
                    else:
                        items.append(_parse_yaml_scalar(after_dash))
            return items, index

        kv_first = _split_yaml_kv(content)
        if kv_first is None:
            return _parse_yaml_scalar(content), index + 1

        mapping: dict[str, Any] = {}
        while index < len(tokens):
            cur_indent, cur_content = tokens[index]
            if cur_indent < expected_indent:
                break
            if cur_indent != indent:
                raise ValueError(f"Inconsistent mapping indentation near '{cur_content}'")
            kv = _split_yaml_kv(cur_content)
            if kv is None:
                raise ValueError(f"Expected key: value mapping entry, got '{cur_content}'")
            key, val_str = kv
            index += 1
            if val_str:
                mapping[key] = _parse_yaml_scalar(val_str)
            elif index < len(tokens) and tokens[index][0] > cur_indent:
                nested_val, index = parse_block(index, tokens[index][0])
                mapping[key] = nested_val
            else:
                mapping[key] = None
        return mapping, index

    parsed, next_idx = parse_block(0, tokens[0][0])
    if next_idx < len(tokens):
        raise ValueError(f"Unexpected trailing YAML content near '{tokens[next_idx][1]}'")
    return parsed


def parse_structured_input(data: Any) -> Any:
    """Accept an already-parsed value, a JSON string, or a simple YAML string."""
    if not isinstance(data, str):
        return data
    text = data.strip()
    if not text:
        raise ValueError("Input string must not be empty")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return _parse_simple_yaml(text)


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _detect_format(value: str) -> str | None:
    if re.fullmatch(_UUID_PATTERN, value):
        return "uuid"
    if re.fullmatch(_DATE_PATTERN, value):
        return "date"
    if re.fullmatch(_DATETIME_PATTERN, value):
        return "date-time"
    if re.fullmatch(_EMAIL_PATTERN, value):
        return "email"
    return None


def _merge_schemas(schemas: list[dict[str, Any]]) -> dict[str, Any]:
    if not schemas:
        return {}
    if len(schemas) == 1:
        return schemas[0]
    type_set: list[str] = []
    for sch in schemas:
        t = sch.get("type")
        if isinstance(t, list):
            for item in t:
                if item not in type_set:
                    type_set.append(item)
        elif isinstance(t, str) and t not in type_set:
            type_set.append(t)

    if len(type_set) == 1 and type_set[0] == "object":
        all_keys: list[str] = []
        key_counts: dict[str, int] = {}
        key_schemas: dict[str, list[dict[str, Any]]] = {}
        for sch in schemas:
            props = sch.get("properties", {})
            for key, sub in props.items():
                if key not in all_keys:
                    all_keys.append(key)
                key_counts[key] = key_counts.get(key, 0) + 1
                key_schemas.setdefault(key, []).append(sub)
        merged_props = {key: _merge_schemas(key_schemas[key]) for key in all_keys}
        required = [key for key in all_keys if key_counts[key] == len(schemas)]
        out: dict[str, Any] = {"type": "object", "properties": merged_props}
        if required:
            out["required"] = required
        return out

    if set(type_set) == {"integer", "number"}:
        merged_num: dict[str, Any] = {"type": "number"}
        mins = [s["minimum"] for s in schemas if "minimum" in s]
        maxs = [s["maximum"] for s in schemas if "maximum" in s]
        if mins:
            merged_num["minimum"] = min(mins)
        if maxs:
            merged_num["maximum"] = max(maxs)
        return merged_num

    if len(type_set) == 1:
        merged_single: dict[str, Any] = {"type": type_set[0]}
        if type_set[0] == "string":
            formats = {s.get("format") for s in schemas if s.get("format")}
            if len(formats) == 1:
                merged_single["format"] = next(iter(formats))
            merged_single["minLength"] = min(s.get("minLength", 0) for s in schemas)
            merged_single["maxLength"] = max(s.get("maxLength", 0) for s in schemas)
        elif type_set[0] in {"integer", "number"}:
            merged_single["minimum"] = min(s["minimum"] for s in schemas if "minimum" in s)
            merged_single["maximum"] = max(s["maximum"] for s in schemas if "maximum" in s)
        elif type_set[0] == "array":
            item_schemas = [s["items"] for s in schemas if "items" in s and s["items"]]
            merged_single["minItems"] = min(s.get("minItems", 0) for s in schemas)
            merged_single["maxItems"] = max(s.get("maxItems", 0) for s in schemas)
            if item_schemas:
                merged_single["items"] = _merge_schemas(item_schemas)
        return merged_single

    return {"type": sorted(type_set)}


def infer_json_schema(data: Any, sample_limit: int = 3) -> dict[str, Any]:
    """Infer JSON Schema and cardinality stats for a JSON/YAML payload."""
    root = parse_structured_input(data)
    type_counts: dict[str, int] = {}
    samples: dict[str, list[Any]] = {}
    total_nodes = 0
    leaf_nodes = 0
    max_depth = 0
    max_array_len = 0

    def walk(value: Any, path: str, depth: int) -> dict[str, Any]:
        nonlocal total_nodes, leaf_nodes, max_depth, max_array_len
        total_nodes += 1
        if depth > max_depth:
            max_depth = depth
        tname = _json_type_name(value)
        type_counts[tname] = type_counts.get(tname, 0) + 1

        if tname == "object":
            props: dict[str, Any] = {}
            for key, sub in value.items():
                child_path = f"{path}.{key}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(key)) else f"{path}[{json.dumps(str(key))}]"
                props[str(key)] = walk(sub, child_path, depth + 1)
            schema: dict[str, Any] = {"type": "object", "properties": props}
            if props:
                schema["required"] = list(props.keys())
            return schema

        if tname == "array":
            max_array_len = max(max_array_len, len(value))
            elem_schemas = [walk(elem, f"{path}[{idx}]", depth + 1) for idx, elem in enumerate(value)]
            schema = {
                "type": "array",
                "minItems": len(value),
                "maxItems": len(value),
            }
            if elem_schemas:
                schema["items"] = _merge_schemas(elem_schemas)
            return schema

        leaf_nodes += 1
        if sample_limit > 0:
            bucket = samples.setdefault(path, [])
            if len(bucket) < sample_limit and value not in bucket:
                bucket.append(value)

        if tname == "string":
            sch: dict[str, Any] = {"type": "string", "minLength": len(value), "maxLength": len(value)}
            fmt = _detect_format(value)
            if fmt:
                sch["format"] = fmt
            return sch
        if tname in {"integer", "number"}:
            return {"type": tname, "minimum": value, "maximum": value}
        return {"type": tname}

    schema = walk(root, "$", 0)
    return {
        "schema": schema,
        "stats": {
            "total_nodes": total_nodes,
            "leaf_nodes": leaf_nodes,
            "max_depth": max_depth,
            "max_array_length": max_array_len,
            "type_counts": type_counts,
        },
        "samples": samples,
    }


def _tokenize_jsonpath(expression: str) -> list[tuple[str, Any]]:
    expr = expression.strip()
    if not expr.startswith("$"):
        raise ValueError("JSONPath expression must start with '$'")
    tokens: list[tuple[str, Any]] = []
    idx = 1
    length = len(expr)

    while idx < length:
        if expr.startswith("..", idx):
            idx += 2
            if idx < length and expr[idx] == "*":
                tokens.append(("desc_wildcard", None))
                idx += 1
            else:
                match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)", expr[idx:])
                if not match:
                    raise ValueError(f"Invalid recursive descent token at position {idx}")
                tokens.append(("desc_key", match.group(1)))
                idx += len(match.group(1))
        elif expr[idx] == ".":
            idx += 1
            if idx < length and expr[idx] == "*":
                tokens.append(("wildcard", None))
                idx += 1
            else:
                match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)", expr[idx:])
                if not match:
                    raise ValueError(f"Invalid dot property token at position {idx}")
                tokens.append(("key", match.group(1)))
                idx += len(match.group(1))
        elif expr[idx] == "[":
            end = expr.find("]", idx + 1)
            if end == -1:
                raise ValueError(f"Unclosed '[' in JSONPath expression at position {idx}")
            body = expr[idx + 1 : end].strip()
            idx = end + 1
            if body == "*":
                tokens.append(("wildcard", None))
            elif body.startswith("?(") and body.endswith(")"):
                tokens.append(("filter", body[2:-1].strip()))
            elif (body.startswith("'") and body.endswith("'")) or (body.startswith('"') and body.endswith('"')):
                tokens.append(("key", body[1:-1]))
            elif ":" in body:
                parts = body.split(":")
                if len(parts) not in (2, 3):
                    raise ValueError(f"Invalid slice syntax '[{body}]'")
                start = int(parts[0]) if parts[0].strip() else None
                stop = int(parts[1]) if parts[1].strip() else None
                step = int(parts[2]) if len(parts) == 3 and parts[2].strip() else None
                tokens.append(("slice", (start, stop, step)))
            elif "," in body:
                raw_items = [part.strip() for part in body.split(",") if part.strip()]
                parsed_union: list[int | str] = []
                for item in raw_items:
                    if re.fullmatch(r"-?\d+", item):
                        parsed_union.append(int(item))
                    elif (item.startswith("'") and item.endswith("'")) or (item.startswith('"') and item.endswith('"')):
                        parsed_union.append(item[1:-1])
                    else:
                        raise ValueError(f"Unsupported union token '{item}'")
                tokens.append(("union", parsed_union))
            elif re.fullmatch(r"-?\d+", body):
                tokens.append(("index", int(body)))
            else:
                raise ValueError(f"Unsupported bracket token '[{body}]'")
        else:
            raise ValueError(f"Unexpected character '{expr[idx]}' at position {idx}")
    return tokens


def _match_filter(item: Any, filter_expr: str) -> bool:
    expr = filter_expr.strip()
    cmp_match = re.fullmatch(
        r"@\.([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|<=|>=|<|>|contains)\s*(.+)",
        expr,
    )
    if cmp_match:
        field, op, raw_rhs = cmp_match.groups()
        if not isinstance(item, dict) or field not in item:
            return False
        lhs = item[field]
        rhs = _parse_yaml_scalar(raw_rhs)
        if op == "==":
            return lhs == rhs
        if op == "!=":
            return lhs != rhs
        if op == "contains":
            return isinstance(lhs, (str, list, dict)) and rhs in lhs
        if isinstance(lhs, bool) or isinstance(rhs, bool):
            return False
        if not isinstance(lhs, (int, float)) or not isinstance(rhs, (int, float)):
            if not (isinstance(lhs, str) and isinstance(rhs, str)):
                return False
        if op == "<":
            return lhs < rhs
        if op == "<=":
            return lhs <= rhs
        if op == ">":
            return lhs > rhs
        if op == ">=":
            return lhs >= rhs
    exists_match = re.fullmatch(r"@\.([A-Za-z_][A-Za-z0-9_]*)", expr)
    if exists_match:
        return isinstance(item, dict) and exists_match.group(1) in item
    raise ValueError(f"Unsupported filter expression: '{filter_expr}'")


def _descend_collect(node: Any, path: str, target_key: str | None) -> list[tuple[str, Any]]:
    hits: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        for k, v in node.items():
            child_path = f"{path}.{k}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)) else f"{path}[{json.dumps(str(k))}]"
            if target_key is None or str(k) == target_key:
                hits.append((child_path, v))
            hits.extend(_descend_collect(v, child_path, target_key))
    elif isinstance(node, list):
        for idx, elem in enumerate(node):
            child_path = f"{path}[{idx}]"
            if target_key is None:
                hits.append((child_path, elem))
            hits.extend(_descend_collect(elem, child_path, target_key))
    return hits


def query_jsonpath(data: Any, expression: str) -> dict[str, Any]:
    """Evaluate a JSONPath expression against JSON/YAML data."""
    root = parse_structured_input(data)
    tokens = _tokenize_jsonpath(expression)
    current: list[tuple[str, Any]] = [("$", root)]

    for kind, arg in tokens:
        nxt: list[tuple[str, Any]] = []
        for path, node in current:
            if kind == "key":
                if isinstance(node, dict) and arg in node:
                    child_path = f"{path}.{arg}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", arg) else f"{path}[{json.dumps(arg)}]"
                    nxt.append((child_path, node[arg]))
            elif kind == "index":
                if isinstance(node, list) and -len(node) <= arg < len(node):
                    norm_idx = arg if arg >= 0 else len(node) + arg
                    nxt.append((f"{path}[{norm_idx}]", node[norm_idx]))
            elif kind == "slice":
                if isinstance(node, list):
                    start, stop, step = arg
                    indices = range(*slice(start, stop, step).indices(len(node)))
                    for idx in indices:
                        nxt.append((f"{path}[{idx}]", node[idx]))
            elif kind == "union":
                for sel in arg:
                    if isinstance(sel, int) and isinstance(node, list) and -len(node) <= sel < len(node):
                        norm_idx = sel if sel >= 0 else len(node) + sel
                        nxt.append((f"{path}[{norm_idx}]", node[norm_idx]))
                    elif isinstance(sel, str) and isinstance(node, dict) and sel in node:
                        nxt.append((f"{path}[{json.dumps(sel)}]", node[sel]))
            elif kind == "wildcard":
                if isinstance(node, dict):
                    for k, v in node.items():
                        child_path = f"{path}.{k}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)) else f"{path}[{json.dumps(str(k))}]"
                        nxt.append((child_path, v))
                elif isinstance(node, list):
                    for idx, elem in enumerate(node):
                        nxt.append((f"{path}[{idx}]", elem))
            elif kind == "desc_key":
                nxt.extend(_descend_collect(node, path, arg))
            elif kind == "desc_wildcard":
                nxt.extend(_descend_collect(node, path, None))
            elif kind == "filter":
                if isinstance(node, list):
                    for idx, elem in enumerate(node):
                        if _match_filter(elem, arg):
                            nxt.append((f"{path}[{idx}]", elem))
                elif isinstance(node, dict):
                    for k, v in node.items():
                        if _match_filter(v, arg):
                            nxt.append((f"{path}.{k}", v))
        current = nxt

    return {
        "expression": expression,
        "count": len(current),
        "matches": [{"path": p, "value": v} for p, v in current],
        "values": [v for _, v in current],
    }


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def diff_json_trees(
    left: Any,
    right: Any,
    ignore_list_order: bool = False,
    ignore_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Compute structural differences between two JSON/YAML payloads."""
    left_obj = parse_structured_input(left)
    right_obj = parse_structured_input(right)
    ignored = set(ignore_paths or [])
    changes: list[dict[str, Any]] = []

    def compare(a: Any, b: Any, path: str) -> None:
        if path in ignored:
            return
        ta = _json_type_name(a)
        tb = _json_type_name(b)
        if ta != tb:
            changes.append({"kind": "type_changed", "path": path, "left_type": ta, "right_type": tb, "left": a, "right": b})
            return
        if ta == "object":
            keys = sorted(set(a.keys()) | set(b.keys()), key=str)
            for key in keys:
                child_path = f"{path}.{key}" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(key)) else f"{path}[{json.dumps(str(key))}]"
                if child_path in ignored:
                    continue
                if key not in a:
                    changes.append({"kind": "added", "path": child_path, "right": b[key]})
                elif key not in b:
                    changes.append({"kind": "removed", "path": child_path, "left": a[key]})
                else:
                    compare(a[key], b[key], child_path)
            return
        if ta == "array":
            if ignore_list_order:
                left_sorted = sorted(a, key=_canonical_json)
                right_sorted = sorted(b, key=_canonical_json)
                if [_canonical_json(x) for x in left_sorted] != [_canonical_json(x) for x in right_sorted]:
                    changes.append({"kind": "modified", "path": path, "left": a, "right": b})
                return
            common = min(len(a), len(b))
            for idx in range(common):
                compare(a[idx], b[idx], f"{path}[{idx}]")
            for idx in range(common, len(b)):
                changes.append({"kind": "added", "path": f"{path}[{idx}]", "right": b[idx]})
            for idx in range(common, len(a)):
                changes.append({"kind": "removed", "path": f"{path}[{idx}]", "left": a[idx]})
            return
        if a != b:
            changes.append({"kind": "modified", "path": path, "left": a, "right": b})

    compare(left_obj, right_obj, "$")
    counts = {"added": 0, "removed": 0, "modified": 0, "type_changed": 0}
    for change in changes:
        counts[change["kind"]] += 1
    return {
        "identical": len(changes) == 0,
        "summary": counts,
        "total_changes": len(changes),
        "changes": changes,
    }


def _build_type_chart_svg(type_counts: dict[str, int]) -> str:
    if not type_counts:
        return ""
    items = sorted(type_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    max_val = max(val for _, val in items) or 1
    bar_height = 24
    gap = 10
    height = len(items) * (bar_height + gap) + 20
    rows: list[str] = []
    for idx, (tname, count) in enumerate(items):
        y = 10 + idx * (bar_height + gap)
        width = max(4, int((count / max_val) * 240))
        color = _TYPE_COLORS.get(tname, "#475569")
        label = html.escape(tname)
        rows.append(
            f'<text x="4" y="{y + 16}" font-size="12" fill="#1e293b" font-family="monospace">{label}</text>'
            f'<rect x="92" y="{y}" width="{width}" height="{bar_height - 2}" rx="4" fill="{color}" />'
            f'<text x="{98 + width}" y="{y + 16}" font-size="12" fill="#334155" font-family="monospace">{count}</text>'
        )
    return (
        f'<svg role="img" aria-label="Node type distribution" viewBox="0 0 380 {height}" '
        f'width="100%" style="max-width:440px;display:block;margin:8px 0">'
        + "".join(rows)
        + "</svg>"
    )


def render_tree_html(data: Any, title: str = "JSON Tree Explorer", max_depth: int = 10) -> dict[str, Any]:
    """Generate a self-contained, zero-CDN accessible HTML5 + inline SVG tree explorer."""
    root = parse_structured_input(data)
    inferred = infer_json_schema(root, sample_limit=1)
    stats = inferred["stats"]
    svg_chart = _build_type_chart_svg(stats["type_counts"])
    node_count = 0

    def render_node(key_label: str, value: Any, path: str, depth: int) -> str:
        nonlocal node_count
        node_count += 1
        tname = _json_type_name(value)
        color = _TYPE_COLORS.get(tname, "#475569")
        safe_key = html.escape(key_label)
        safe_path = html.escape(path, quote=True)
        badge = f'<span class="badge" style="background:{color}">{html.escape(tname)}</span>'

        if isinstance(value, dict):
            meta = f"{len(value)} keys"
            if depth >= max_depth:
                return f'<div class="leaf" data-path="{safe_path}"><span class="key">{safe_key}</span> {badge} <span class="meta">{meta} (depth limit)</span></div>'
            children = "".join(
                render_node(str(k), v, f"{path}.{k}", depth + 1) for k, v in value.items()
            )
            open_attr = " open" if depth < 2 else ""
            return (
                f'<details class="branch" data-path="{safe_path}"{open_attr}>'
                f'<summary><span class="key">{safe_key}</span> {badge} <span class="meta">{meta}</span> '
                f'<code class="path">{safe_path}</code></summary>'
                f'<div class="children">{children}</div></details>'
            )
        if isinstance(value, list):
            meta = f"{len(value)} items"
            if depth >= max_depth:
                return f'<div class="leaf" data-path="{safe_path}"><span class="key">{safe_key}</span> {badge} <span class="meta">{meta} (depth limit)</span></div>'
            children = "".join(
                render_node(f"[{idx}]", elem, f"{path}[{idx}]", depth + 1) for idx, elem in enumerate(value)
            )
            open_attr = " open" if depth < 2 else ""
            return (
                f'<details class="branch" data-path="{safe_path}"{open_attr}>'
                f'<summary><span class="key">{safe_key}</span> {badge} <span class="meta">{meta}</span> '
                f'<code class="path">{safe_path}</code></summary>'
                f'<div class="children">{children}</div></details>'
            )
        val_text = html.escape(json.dumps(value, ensure_ascii=False))
        return (
            f'<div class="leaf" data-path="{safe_path}">'
            f'<span class="key">{safe_key}</span> {badge} '
            f'<span class="val">{val_text}</span> <code class="path">{safe_path}</code></div>'
        )

    tree_markup = render_node("$", root, "$", 0)
    safe_title = html.escape(title)
    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;padding:24px;background:#f8fafc;color:#0f172a}"
        "main{max-width:960px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:20px}"
        ".stats{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:#475569;margin-bottom:12px}"
        "input[type=search]{width:100%;max-width:420px;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;margin:8px 0 16px}"
        ".branch{margin:4px 0}.children{margin-left:18px;border-left:1px dashed #cbd5e1;padding-left:12px}"
        "summary{cursor:pointer;padding:2px 0}.leaf{padding:2px 0;font-family:monospace;font-size:13px}"
        ".key{font-weight:600;color:#0f172a}.val{color:#0f766e}.meta{color:#64748b;font-size:12px}"
        ".path{color:#94a3b8;font-size:11px;margin-left:6px}"
        ".badge{display:inline-block;padding:1px 6px;border-radius:999px;color:#fff;font-size:11px;margin:0 4px}"
        ".hidden{display:none}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1>"
        f'<div class="stats"><span>Nodes: {stats["total_nodes"]}</span>'
        f'<span>Leaves: {stats["leaf_nodes"]}</span>'
        f'<span>Max depth: {stats["max_depth"]}</span>'
        f'<span>Max array len: {stats["max_array_length"]}</span></div>'
        f"{svg_chart}"
        '<label for="tree-filter">Filter paths or values: </label>'
        '<input id="tree-filter" type="search" placeholder="Search key, value, or path...">'
        f'<section id="tree-root" aria-label="Structured data tree">{tree_markup}</section>'
        "<script>"
        "const input=document.getElementById('tree-filter');"
        "input.addEventListener('input',()=>{"
        "const q=input.value.trim().toLowerCase();"
        "document.querySelectorAll('#tree-root .leaf').forEach(el=>{"
        "const txt=(el.textContent+' '+(el.dataset.path||'')).toLowerCase();"
        "el.classList.toggle('hidden',Boolean(q)&&!txt.includes(q));"
        "});"
        "});"
        "</script></main></body></html>"
    )
    return {
        "title": title,
        "rendered_nodes": node_count,
        "stats": stats,
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-json-tree-inspector."""
    args = arguments or {}
    if name == "infer_json_schema":
        if "data" not in args:
            raise ValueError("Missing required argument: data")
        return infer_json_schema(args["data"], sample_limit=int(args.get("sample_limit", 3)))
    if name == "query_jsonpath":
        if "data" not in args or "expression" not in args:
            raise ValueError("Missing required arguments: data, expression")
        return query_jsonpath(args["data"], str(args["expression"]))
    if name == "diff_json_trees":
        if "left" not in args or "right" not in args:
            raise ValueError("Missing required arguments: left, right")
        return diff_json_trees(
            args["left"],
            args["right"],
            ignore_list_order=bool(args.get("ignore_list_order", False)),
            ignore_paths=list(args.get("ignore_paths", [])),
        )
    if name == "render_tree_html":
        if "data" not in args:
            raise ValueError("Missing required argument: data")
        return render_tree_html(
            args["data"],
            title=str(args.get("title", "JSON Tree Explorer")),
            max_depth=int(args.get("max_depth", 10)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive JSON/YAML Schema Tree Inspector")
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
