"""Pure-stdlib config converter, flattener, validator, and differ for TOML/YAML/INI/JSON."""

from __future__ import annotations

import argparse
import configparser
import io
import json
import re
import sys
import tomllib
from typing import Any

PLUGIN_ID = "superai-toml-yaml-ini-kit"
_SUPPORTED_FORMATS = ("json", "toml", "yaml", "ini")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_config",
        "description": "Convert config text between json, toml, yaml (subset), and ini formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "from_format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
                "to_format": {"type": "string", "enum": ["json", "toml", "yaml", "ini"]},
                "sort_keys": {"type": "boolean"},
                "indent": {"type": "integer"},
            },
            "required": ["content", "to_format"],
        },
    },
    {
        "name": "flatten_config",
        "description": "Flatten a nested config to dotted keys or unflatten dotted keys into a tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
                "mode": {"type": "string", "enum": ["flatten", "unflatten"]},
                "separator": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_config_schema",
        "description": "Validate configuration content against a declarative schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
                "schema": {"type": "object"},
            },
            "required": ["content", "schema"],
        },
    },
    {
        "name": "diff_configs",
        "description": "Compute semantic diff between two configs across possibly different formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_content": {"type": "string"},
                "new_content": {"type": "string"},
                "old_format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
                "new_format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
            },
            "required": ["old_content", "new_content"],
        },
    },
    {
        "name": "normalize_config",
        "description": "Normalize config formatting and report structural statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "format": {"type": "string", "enum": ["auto", "json", "toml", "yaml", "ini"]},
                "sort_keys": {"type": "boolean"},
            },
            "required": ["content"],
        },
    },
]


def _detect_format(content: str) -> str:
    stripped = content.strip()
    if not stripped:
        raise ValueError("Empty configuration content")
    if stripped[0] in "{[":
        return "json"
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip() and not ln.strip().startswith(("#", ";"))]
    if not lines:
        return "yaml"
    if any(ln.startswith(";") for ln in stripped.splitlines()):
        return "ini"
    has_section = any(re.match(r"^\[[^\]]+\]$", ln) for ln in lines)
    if has_section:
        if any(re.search(r"=\s*(true|false|\[|\{)", ln, re.IGNORECASE) for ln in lines):
            return "toml"
        try:
            tomllib.loads(stripped)
            return "toml"
        except tomllib.TOMLDecodeError:
            return "ini"
    if any("=" in ln and ":" not in ln.split("=", 1)[0] for ln in lines):
        try:
            tomllib.loads(stripped)
            return "toml"
        except tomllib.TOMLDecodeError:
            return "ini"
    return "yaml"


def _strip_yaml_comment(line: str) -> str:
    quote: str | None = None
    escaped = False
    for idx, ch in enumerate(line):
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
        elif ch == "#" and (idx == 0 or line[idx - 1].isspace()):
            return line[:idx].rstrip()
    return line.rstrip()


def _parse_yaml_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val or val in ("null", "Null", "NULL", "~"):
        return None
    if val in ("true", "True", "TRUE"):
        return True
    if val in ("false", "False", "FALSE"):
        return False
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        if val[0] == '"':
            try:
                return json.loads(val)
            except json.JSONDecodeError:
                return val[1:-1]
        return val[1:-1].replace("''", "'")
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_yaml_scalar(item) for item in _split_inline_csv(inner)]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        out: dict[str, Any] = {}
        for pair in _split_inline_csv(inner):
            if ":" not in pair:
                raise ValueError(f"Invalid inline YAML mapping entry: {pair!r}")
            k, v = pair.split(":", 1)
            out[k.strip().strip("'\"")] = _parse_yaml_scalar(v)
        return out
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    if re.fullmatch(r"-?\d+\.\d+(?:[eE][+-]?\d+)?", val):
        return float(val)
    return val


def _split_inline_csv(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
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
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_yaml_subset(text: str) -> Any:
    raw_lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise ValueError("Tabs are not allowed for YAML indentation")
        cleaned = _strip_yaml_comment(raw)
        if not cleaned.strip() or cleaned.strip() in ("---", "..."):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        raw_lines.append((indent, cleaned.lstrip(" ")))
    if not raw_lines:
        return {}

    def parse_block(index: int, min_indent: int) -> tuple[Any, int]:
        indent, content = raw_lines[index]
        if indent < min_indent:
            return None, index
        if content.startswith("- ") or content == "-":
            items: list[Any] = []
            while index < len(raw_lines):
                cur_ind, cur_txt = raw_lines[index]
                if cur_ind < indent or not (cur_txt.startswith("- ") or cur_txt == "-"):
                    break
                if cur_ind > indent:
                    raise ValueError(f"Unexpected indentation in YAML list at: {cur_txt!r}")
                rest = cur_txt[2:].strip() if cur_txt.startswith("- ") else ""
                index += 1
                if not rest:
                    if index < len(raw_lines) and raw_lines[index][0] > indent:
                        child, index = parse_block(index, raw_lines[index][0])
                        items.append(child)
                    else:
                        items.append(None)
                elif ":" in rest and not rest.startswith(("{", "[", '"', "'")) and (
                    rest.endswith(":") or ": " in rest
                ):
                    key, val = rest.split(":", 1)
                    entry: dict[str, Any] = {key.strip().strip("'\""): _parse_yaml_scalar(val) if val.strip() else None}
                    if not val.strip() and index < len(raw_lines) and raw_lines[index][0] > indent + 2:
                        nested, index = parse_block(index, raw_lines[index][0])
                        entry[key.strip().strip("'\"")] = nested
                    if index < len(raw_lines) and raw_lines[index][0] > indent:
                        extra, index = parse_block(index, raw_lines[index][0])
                        if isinstance(extra, dict):
                            entry.update(extra)
                    items.append(entry)
                else:
                    items.append(_parse_yaml_scalar(rest))
            return items, index

        mapping: dict[str, Any] = {}
        while index < len(raw_lines):
            cur_ind, cur_txt = raw_lines[index]
            if cur_ind < indent:
                break
            if cur_ind > indent:
                raise ValueError(f"Unexpected indentation in YAML mapping at: {cur_txt!r}")
            if ":" not in cur_txt:
                raise ValueError(f"Expected 'key: value' in YAML line: {cur_txt!r}")
            key_raw, val_raw = cur_txt.split(":", 1)
            key = key_raw.strip().strip("'\"")
            val_str = val_raw.strip()
            index += 1
            if not val_str:
                if index < len(raw_lines) and raw_lines[index][0] > indent:
                    child, index = parse_block(index, raw_lines[index][0])
                    mapping[key] = child
                else:
                    mapping[key] = None
            elif val_str in ("|", ">"):
                block_lines: list[str] = []
                block_ind = raw_lines[index][0] if index < len(raw_lines) else indent + 2
                while index < len(raw_lines) and raw_lines[index][0] >= block_ind:
                    block_lines.append(raw_lines[index][1])
                    index += 1
                mapping[key] = ("\n" if val_str == "|" else " ").join(block_lines)
            else:
                mapping[key] = _parse_yaml_scalar(val_str)
        return mapping, index

    parsed, _ = parse_block(0, raw_lines[0][0])
    return parsed


def _parse_ini_value(raw: str) -> Any:
    s = raw.strip()
    if s.lower() in ("true", "yes", "on"):
        return True
    if s.lower() in ("false", "no", "off"):
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _parse_config(content: str, fmt: str = "auto") -> tuple[Any, str]:
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    chosen = _detect_format(content) if fmt == "auto" else fmt
    if chosen not in _SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format: {chosen!r}")
    if chosen == "json":
        try:
            return json.loads(content), chosen
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc
    if chosen == "toml":
        try:
            return tomllib.loads(content), chosen
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid TOML: {exc}") from exc
    if chosen == "ini":
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str  # preserve key case
        try:
            parser.read_string(content)
        except configparser.Error as exc:
            raise ValueError(f"Invalid INI: {exc}") from exc
        out: dict[str, Any] = {}
        if parser.defaults():
            out["DEFAULT"] = {k: _parse_ini_value(v) for k, v in parser.defaults().items()}
        for sec in parser.sections():
            out[sec] = {k: _parse_ini_value(v) for k, v in parser.items(sec) if k not in parser.defaults()}
        return out, chosen
    return _parse_yaml_subset(content), chosen


def _toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key, ensure_ascii=False)


def _dump_toml_scalar(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        if all(not isinstance(x, dict) for x in val):
            return "[" + ", ".join(_dump_toml_scalar(x) for x in val if x is not None) + "]"
        raise ValueError("Nested list of tables must be emitted as [[array]] section")
    if val is None:
        return '""'
    raise ValueError(f"Unsupported TOML scalar type: {type(val).__name__}")


def _dump_toml(data: Any, sort_keys: bool = False) -> str:
    if not isinstance(data, dict):
        raise ValueError("TOML root must be an object/mapping")
    lines: list[str] = []

    def emit_table(mapping: dict[str, Any], prefix: list[str]) -> None:
        keys = sorted(mapping.keys()) if sort_keys else list(mapping.keys())
        scalars = [(k, mapping[k]) for k in keys if not isinstance(mapping[k], dict) and not (
            isinstance(mapping[k], list) and mapping[k] and all(isinstance(x, dict) for x in mapping[k])
        )]
        tables = [(k, mapping[k]) for k in keys if isinstance(mapping[k], dict)]
        arrays_of_tables = [(k, mapping[k]) for k in keys if isinstance(mapping[k], list) and mapping[k] and all(
            isinstance(x, dict) for x in mapping[k]
        )]
        if prefix and (scalars or (not tables and not arrays_of_tables)):
            if lines:
                lines.append("")
            lines.append("[" + ".".join(_toml_key(p) for p in prefix) + "]")
        for k, v in scalars:
            if v is None:
                continue
            lines.append(f"{_toml_key(k)} = {_dump_toml_scalar(v)}")
        for k, tbl in tables:
            emit_table(tbl, prefix + [k])
        for k, arr in arrays_of_tables:
            for item in arr:
                if lines:
                    lines.append("")
                lines.append("[[" + ".".join(_toml_key(p) for p in prefix + [k]) + "]]")
                emit_table(item, [])

    emit_table(data, [])
    return "\n".join(lines) + ("\n" if lines else "")


def _dump_yaml_scalar(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    text = str(val)
    if text == "" or text.lower() in ("true", "false", "null", "yes", "no", "on", "off") or re.search(r"[:#{}\[\],&*!|>'\"]|^\s|\s$", text):
        return json.dumps(text, ensure_ascii=False)
    return text


def _dump_yaml(data: Any, indent: int = 2, sort_keys: bool = False, level: int = 0) -> str:
    pad = " " * (indent * level)
    if isinstance(data, dict):
        if not data:
            return "{}"
        keys = sorted(data.keys()) if sort_keys else list(data.keys())
        lines: list[str] = []
        for k in keys:
            v = data[k]
            k_str = str(k) if re.fullmatch(r"[A-Za-z0-9_.-]+", str(k)) else json.dumps(str(k), ensure_ascii=False)
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{k_str}:")
                lines.append(_dump_yaml(v, indent=indent, sort_keys=sort_keys, level=level + 1))
            else:
                lines.append(f"{pad}{k_str}: {_dump_yaml_scalar(v) if not isinstance(v, (dict, list)) else ('{}' if isinstance(v, dict) else '[]')}")
        return "\n".join(lines)
    if isinstance(data, list):
        if not data:
            return "[]"
        lines = []
        for item in data:
            if isinstance(item, dict) and item:
                nested = _dump_yaml(item, indent=indent, sort_keys=sort_keys, level=level + 1).splitlines()
                first = nested[0].lstrip(" ")
                lines.append(f"{pad}- {first}")
                for rest in nested[1:]:
                    lines.append(rest)
            elif isinstance(item, list) and item:
                lines.append(f"{pad}-")
                lines.append(_dump_yaml(item, indent=indent, sort_keys=sort_keys, level=level + 1))
            else:
                lines.append(f"{pad}- {_dump_yaml_scalar(item) if not isinstance(item, (dict, list)) else ('{}' if isinstance(item, dict) else '[]')}")
        return "\n".join(lines)
    return f"{pad}{_dump_yaml_scalar(data)}"


def _dump_ini(data: Any, sort_keys: bool = False) -> str:
    if not isinstance(data, dict):
        raise ValueError("INI root must be an object/mapping")
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    keys = sorted(data.keys()) if sort_keys else list(data.keys())
    root_scalars: dict[str, str] = {}
    for k in keys:
        v = data[k]
        if isinstance(v, dict):
            sec_keys = sorted(v.keys()) if sort_keys else list(v.keys())
            parser[k] = {sk: (json.dumps(v[sk], ensure_ascii=False) if isinstance(v[sk], (dict, list)) else str(v[sk])) for sk in sec_keys}
        else:
            root_scalars[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    if root_scalars:
        parser["DEFAULT"] = root_scalars
    buf = io.StringIO()
    parser.write(buf)
    return buf.getvalue()


def _serialize(data: Any, to_format: str, sort_keys: bool = False, indent: int = 2) -> str:
    if to_format == "json":
        return json.dumps(data, ensure_ascii=False, indent=indent, sort_keys=sort_keys) + "\n"
    if to_format == "toml":
        return _dump_toml(data, sort_keys=sort_keys)
    if to_format == "yaml":
        return _dump_yaml(data, indent=indent, sort_keys=sort_keys) + "\n"
    if to_format == "ini":
        return _dump_ini(data, sort_keys=sort_keys)
    raise ValueError(f"Unsupported output format: {to_format!r}")


def convert_config(
    content: str,
    to_format: str,
    from_format: str = "auto",
    sort_keys: bool = False,
    indent: int = 2,
) -> dict[str, Any]:
    """Convert configuration text between JSON, TOML, YAML-subset, and INI."""
    if to_format not in _SUPPORTED_FORMATS:
        raise ValueError(f"to_format must be one of {_SUPPORTED_FORMATS}")
    data, detected = _parse_config(content, from_format)
    output = _serialize(data, to_format, sort_keys=sort_keys, indent=indent)
    return {"from_format": detected, "to_format": to_format, "output": output, "data": data}


def _flatten_dict(obj: Any, sep: str, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}{sep}{k}" if prefix else str(k)
            if isinstance(v, (dict, list)) and v:
                out.update(_flatten_dict(v, sep, full))
            else:
                out[full] = v
    elif isinstance(obj, list):
        for idx, el in enumerate(obj):
            full = f"{prefix}{sep}{idx}" if prefix else str(idx)
            if isinstance(el, (dict, list)) and el:
                out.update(_flatten_dict(el, sep, full))
            else:
                out[full] = el
    else:
        out[prefix] = obj
    return out


def _unflatten_dict(flat: dict[str, Any], sep: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    for compound_key, val in flat.items():
        parts = compound_key.split(sep)
        cur = root
        for part in parts[:-1]:
            if part not in cur or not isinstance(cur[part], dict):
                cur[part] = {}
            cur = cur[part]
        cur[parts[-1]] = val
    return root


def flatten_config(content: str, fmt: str = "auto", mode: str = "flatten", separator: str = ".") -> dict[str, Any]:
    """Flatten nested config to dotted keys or unflatten dotted keys into a nested object."""
    if mode not in ("flatten", "unflatten"):
        raise ValueError("mode must be 'flatten' or 'unflatten'")
    if not separator:
        raise ValueError("separator must be non-empty")
    data, detected = _parse_config(content, fmt)
    if mode == "flatten":
        result = _flatten_dict(data, separator)
    else:
        if not isinstance(data, dict):
            raise ValueError("unflatten requires an object root")
        result = _unflatten_dict(data, separator)
    return {"format": detected, "mode": mode, "key_count": len(result), "data": result}


def _check_type(val: Any, expected: str) -> bool:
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
    if expected == "object":
        return isinstance(val, dict)
    if expected == "null":
        return val is None
    return False


def _validate_node(val: Any, schema: dict[str, Any], path: str, errors: list[dict[str, str]]) -> None:
    expected_type = schema.get("type")
    if isinstance(expected_type, str) and not _check_type(val, expected_type):
        errors.append({"path": path, "rule": "type", "message": f"Expected {expected_type}, got {type(val).__name__}"})
        return
    if "enum" in schema and val not in schema["enum"]:
        errors.append({"path": path, "rule": "enum", "message": f"Value {val!r} not in allowed enum"})
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if "minimum" in schema and val < schema["minimum"]:
            errors.append({"path": path, "rule": "minimum", "message": f"{val} < minimum {schema['minimum']}"})
        if "maximum" in schema and val > schema["maximum"]:
            errors.append({"path": path, "rule": "maximum", "message": f"{val} > maximum {schema['maximum']}"})
    if isinstance(val, str) and "pattern" in schema:
        if not re.search(str(schema["pattern"]), val):
            errors.append({"path": path, "rule": "pattern", "message": f"Value does not match pattern {schema['pattern']!r}"})
    if isinstance(val, dict):
        for req in schema.get("required", []):
            if req not in val:
                errors.append({"path": f"{path}.{req}" if path != "$" else f"$.{req}", "rule": "required", "message": f"Missing required key {req!r}"})
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for k, sub_schema in props.items():
                if k in val and isinstance(sub_schema, dict):
                    child_path = f"{path}.{k}"
                    _validate_node(val[k], sub_schema, child_path, errors)
    if isinstance(val, list) and isinstance(schema.get("items"), dict):
        for idx, el in enumerate(val):
            _validate_node(el, schema["items"], f"{path}[{idx}]", errors)


def validate_config_schema(content: str, schema: dict[str, Any], fmt: str = "auto") -> dict[str, Any]:
    """Validate configuration content against a lightweight JSON-Schema-like dict."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    data, detected = _parse_config(content, fmt)
    errors: list[dict[str, str]] = []
    _validate_node(data, schema, "$", errors)
    return {"format": detected, "valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def diff_configs(
    old_content: str,
    new_content: str,
    old_format: str = "auto",
    new_format: str = "auto",
) -> dict[str, Any]:
    """Semantically diff two configs, even when encoded in different formats."""
    old_data, old_fmt = _parse_config(old_content, old_format)
    new_data, new_fmt = _parse_config(new_content, new_format)
    old_flat = _flatten_dict(old_data, ".")
    new_flat = _flatten_dict(new_data, ".")
    added: dict[str, Any] = {}
    removed: dict[str, Any] = {}
    changed: list[dict[str, Any]] = []
    for k in sorted(set(old_flat) | set(new_flat)):
        if k not in old_flat:
            added[k] = new_flat[k]
        elif k not in new_flat:
            removed[k] = old_flat[k]
        elif old_flat[k] != new_flat[k] or type(old_flat[k]) is not type(new_flat[k]):
            changed.append({
                "key": k,
                "old": old_flat[k],
                "new": new_flat[k],
                "type_changed": type(old_flat[k]) is not type(new_flat[k]),
            })
    equal = not added and not removed and not changed
    return {
        "old_format": old_fmt,
        "new_format": new_fmt,
        "equal": equal,
        "added": added,
        "removed": removed,
        "changed": changed,
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed)},
    }


def _config_depth(node: Any) -> int:
    if isinstance(node, dict) and node:
        return 1 + max(_config_depth(v) for v in node.values())
    if isinstance(node, list) and node:
        return 1 + max(_config_depth(v) for v in node)
    return 0


def normalize_config(content: str, fmt: str = "auto", sort_keys: bool = True) -> dict[str, Any]:
    """Parse and re-serialize a config in canonical form with stats."""
    data, detected = _parse_config(content, fmt)
    normalized = _serialize(data, detected, sort_keys=sort_keys)
    flat = _flatten_dict(data, ".")
    return {
        "format": detected,
        "normalized": normalized,
        "leaf_key_count": len(flat),
        "max_depth": _config_depth(data),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "convert_config":
            res = convert_config(
                content=args["content"],
                to_format=str(args["to_format"]),
                from_format=str(args.get("from_format", "auto")),
                sort_keys=bool(args.get("sort_keys", False)),
                indent=int(args.get("indent", 2)),
            )
        elif tool_name == "flatten_config":
            res = flatten_config(
                content=args["content"],
                fmt=str(args.get("format", "auto")),
                mode=str(args.get("mode", "flatten")),
                separator=str(args.get("separator", ".")),
            )
        elif tool_name == "validate_config_schema":
            res = validate_config_schema(
                content=args["content"],
                schema=args["schema"],
                fmt=str(args.get("format", "auto")),
            )
        elif tool_name == "diff_configs":
            res = diff_configs(
                old_content=args["old_content"],
                new_content=args["new_content"],
                old_format=str(args.get("old_format", "auto")),
                new_format=str(args.get("new_format", "auto")),
            )
        elif tool_name == "normalize_config":
            res = normalize_config(
                content=args["content"],
                fmt=str(args.get("format", "auto")),
                sort_keys=bool(args.get("sort_keys", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="TOML / YAML / INI / JSON config toolkit")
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
