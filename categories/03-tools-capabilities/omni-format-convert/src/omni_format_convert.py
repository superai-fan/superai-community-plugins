"""Bidirectional converter for JSON, CSV, TSV, INI, XML, simple YAML, TOML, and Markdown tables."""

from __future__ import annotations

import argparse
import configparser
import csv
import io
import json
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-omni-format-convert"
SUPPORTED_FORMATS = ("json", "csv", "tsv", "ini", "xml", "yaml", "toml", "markdown")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_format",
        "description": "Convert structured text between JSON, CSV, TSV, INI, XML, simple YAML, TOML, and Markdown tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Input text to convert."},
                "source_format": {
                    "type": "string",
                    "enum": list(SUPPORTED_FORMATS),
                    "description": "Format of the input text.",
                },
                "target_format": {
                    "type": "string",
                    "enum": list(SUPPORTED_FORMATS),
                    "description": "Desired output format.",
                },
                "pretty": {"type": "boolean", "default": True, "description": "Pretty-print structured output."},
            },
            "required": ["content", "source_format", "target_format"],
        },
    },
    {
        "name": "detect_format",
        "description": "Heuristically detect the format of a structured text snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Input text to inspect."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_format",
        "description": "Validate that input text parses cleanly in the specified format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Input text to validate."},
                "format": {"type": "string", "enum": list(SUPPORTED_FORMATS), "description": "Expected format."},
            },
            "required": ["content", "format"],
        },
    },
]


def _normalize_format(fmt: str) -> str:
    value = fmt.strip().lower()
    aliases = {"md": "markdown", "yml": "yaml"}
    value = aliases.get(value, value)
    if value not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format: {fmt!r}. Supported: {', '.join(SUPPORTED_FORMATS)}")
    return value


def _coerce_scalar(raw: str) -> Any:
    text = raw.strip()
    if text == "":
        return ""
    low = text.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        return text[1:-1]
    if re.fullmatch(r"-?\d+", text):
        try:
            return int(text)
        except ValueError:
            return text
    if re.fullmatch(r"-?\d+\.\d+", text):
        try:
            return float(text)
        except ValueError:
            return text
    return text


def _parse_delimited(content: str, delimiter: str) -> list[dict[str, str]]:
    text = content.strip("\r\n")
    if not text:
        return []
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValueError("Missing header row.")
    rows: list[dict[str, str]] = []
    for row in reader:
        cleaned = {str(k): ("" if v is None else str(v)) for k, v in row.items() if k is not None}
        rows.append(cleaned)
    return rows


def _parse_ini(content: str) -> dict[str, dict[str, str]]:
    parser = configparser.ConfigParser()
    parser.optionxform = str  # type: ignore[assignment]
    parser.read_string(content)
    data: dict[str, dict[str, str]] = {}
    if parser.defaults():
        data["DEFAULT"] = dict(parser.defaults())
    for section in parser.sections():
        data[section] = dict(parser[section])
    return data


def _xml_elem_to_obj(elem: ET.Element) -> Any:
    children = list(elem)
    if not children and not elem.attrib:
        return (elem.text or "").strip()
    result: dict[str, Any] = {}
    for k, v in elem.attrib.items():
        result[f"@{k}"] = v
    for child in children:
        child_val = _xml_elem_to_obj(child)
        if child.tag in result:
            if not isinstance(result[child.tag], list):
                result[child.tag] = [result[child.tag]]
            result[child.tag].append(child_val)
        else:
            result[child.tag] = child_val
    text = (elem.text or "").strip()
    if text and (children or elem.attrib):
        result["#text"] = text
    return result


def _parse_xml(content: str) -> dict[str, Any]:
    upper = content.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("XML DTD and ENTITY declarations are disallowed for safety.")
    root = ET.fromstring(content.strip())
    return {root.tag: _xml_elem_to_obj(root)}


def _parse_simple_yaml(content: str) -> Any:
    lines = [
        line.rstrip()
        for line in content.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return {}

    def _parse_block(index: int, base_indent: int) -> tuple[Any, int]:
        first_stripped = lines[index].lstrip()
        is_list = first_stripped.startswith("- ") or first_stripped == "-"
        if is_list:
            items: list[Any] = []
            while index < len(lines):
                line = lines[index]
                indent = len(line) - len(line.lstrip())
                if indent < base_indent:
                    break
                stripped = line.lstrip()
                if not (stripped.startswith("- ") or stripped == "-"):
                    break
                rest = stripped[2:].strip() if stripped.startswith("- ") else ""
                index += 1
                if not rest:
                    if index < len(lines) and (len(lines[index]) - len(lines[index].lstrip())) > indent:
                        nested, index = _parse_block(index, len(lines[index]) - len(lines[index].lstrip()))
                        items.append(nested)
                    else:
                        items.append(None)
                elif ":" in rest and not (rest.startswith('"') or rest.startswith("'")):
                    k, v = rest.split(":", 1)
                    entry: dict[str, Any] = {k.strip(): _coerce_scalar(v) if v.strip() else None}
                    while index < len(lines):
                        nxt_indent = len(lines[index]) - len(lines[index].lstrip())
                        if nxt_indent <= indent:
                            break
                        sub, index = _parse_block(index, nxt_indent)
                        if isinstance(sub, dict):
                            entry.update(sub)
                    items.append(entry)
                else:
                    items.append(_coerce_scalar(rest))
            return items, index

        mapping: dict[str, Any] = {}
        while index < len(lines):
            line = lines[index]
            indent = len(line) - len(line.lstrip())
            if indent < base_indent:
                break
            stripped = line.lstrip()
            if ":" not in stripped:
                raise ValueError(f"Invalid YAML line: {stripped!r}")
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()
            index += 1
            if val == "":
                if index < len(lines) and (len(lines[index]) - len(lines[index].lstrip())) > indent:
                    nested, index = _parse_block(index, len(lines[index]) - len(lines[index].lstrip()))
                    mapping[key] = nested
                else:
                    mapping[key] = None
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                mapping[key] = [_coerce_scalar(part) for part in inner.split(",")] if inner else []
            else:
                mapping[key] = _coerce_scalar(val)
        return mapping, index

    data, _ = _parse_block(0, len(lines[0]) - len(lines[0].lstrip()))
    return data


def _parse_markdown_table(content: str) -> list[dict[str, str]]:
    raw_lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if len(raw_lines) < 2:
        raise ValueError("Markdown table requires at least a header row and separator row.")

    def _split_row(line: str) -> list[str]:
        trimmed = line.strip()
        if trimmed.startswith("|"):
            trimmed = trimmed[1:]
        if trimmed.endswith("|"):
            trimmed = trimmed[:-1]
        return [cell.strip() for cell in trimmed.split("|")]

    headers = _split_row(raw_lines[0])
    sep_cells = _split_row(raw_lines[1])
    if not all(re.fullmatch(r":?-{1,}:?", cell) for cell in sep_cells):
        raise ValueError("Second line of Markdown table must be a separator row (e.g. | --- | --- |).")
    rows: list[dict[str, str]] = []
    for line in raw_lines[2:]:
        if "|" not in line:
            continue
        cells = _split_row(line)
        row = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers)}
        rows.append(row)
    return rows


def parse_content(content: str, fmt: str) -> Any:
    """Parse structured text according to the given format."""
    norm = _normalize_format(fmt)
    if norm == "json":
        return json.loads(content)
    if norm == "csv":
        return _parse_delimited(content, ",")
    if norm == "tsv":
        return _parse_delimited(content, "\t")
    if norm == "ini":
        return _parse_ini(content)
    if norm == "xml":
        return _parse_xml(content)
    if norm == "yaml":
        return _parse_simple_yaml(content)
    if norm == "toml":
        return tomllib.loads(content)
    if norm == "markdown":
        return _parse_markdown_table(content)
    raise ValueError(f"Unsupported format: {norm}")


def _to_rows(data: Any) -> tuple[list[str], list[dict[str, Any]]]:
    if isinstance(data, list):
        if not data:
            return ["value"], []
        if all(isinstance(item, dict) for item in data):
            headers: list[str] = []
            for item in data:
                for key in item.keys():
                    ks = str(key)
                    if ks not in headers:
                        headers.append(ks)
            return headers, data
        return ["value"], [{"value": item} for item in data]
    if isinstance(data, dict):
        if data and all(isinstance(v, dict) for v in data.values()):
            headers = ["section"]
            rows: list[dict[str, Any]] = []
            for sec, inner in data.items():
                row: dict[str, Any] = {"section": sec}
                for k, v in inner.items():
                    ks = str(k)
                    if ks not in headers:
                        headers.append(ks)
                    row[ks] = v
                rows.append(row)
            return headers, rows
        return ["key", "value"], [{"key": k, "value": v} for k, v in data.items()]
    return ["value"], [{"value": data}]


def _cell_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _dump_delimited(data: Any, delimiter: str) -> str:
    headers, rows = _to_rows(data)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({h: _cell_str(row.get(h, "")) for h in headers})
    return buf.getvalue().rstrip("\n")


def _dump_markdown(data: Any) -> str:
    headers, rows = _to_rows(data)
    lines = [
        "| " + " | ".join(h.replace("|", "\\|") for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        vals = [_cell_str(row.get(h, "")).replace("|", "\\|").replace("\n", " ") for h in headers]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def _dump_ini(data: Any) -> str:
    parser = configparser.ConfigParser()
    parser.optionxform = str  # type: ignore[assignment]
    if isinstance(data, dict) and data and all(isinstance(v, dict) for v in data.values()):
        for sec, inner in data.items():
            parser[str(sec)] = {str(k): _cell_str(v) for k, v in inner.items()}
    elif isinstance(data, dict):
        parser["DEFAULT"] = {str(k): _cell_str(v) for k, v in data.items()}
    elif isinstance(data, list):
        for idx, item in enumerate(data, start=1):
            if isinstance(item, dict):
                parser[f"item_{idx}"] = {str(k): _cell_str(v) for k, v in item.items()}
            else:
                parser[f"item_{idx}"] = {"value": _cell_str(item)}
    else:
        parser["DEFAULT"] = {"value": _cell_str(data)}
    buf = io.StringIO()
    parser.write(buf)
    return buf.getvalue().strip()


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text == "" or any(ch in text for ch in (":", "#", "\n", "[", "]", "{", "}")):
        return json.dumps(text, ensure_ascii=False)
    return text


def _dump_yaml(data: Any, indent: int = 0) -> str:
    pad = " " * indent
    if isinstance(data, dict):
        if not data:
            return "{}"
        lines: list[str] = []
        for k, v in data.items():
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{k}:")
                lines.append(_dump_yaml(v, indent + 2))
            else:
                val = "{}" if isinstance(v, dict) else ("[]" if isinstance(v, list) else _yaml_scalar(v))
                lines.append(f"{pad}{k}: {val}")
        return "\n".join(lines)
    if isinstance(data, list):
        if not data:
            return "[]"
        lines = []
        for item in data:
            if isinstance(item, dict) and item:
                first_k, first_v = next(iter(item.items()))
                if isinstance(first_v, (dict, list)) and first_v:
                    lines.append(f"{pad}- {first_k}:")
                    lines.append(_dump_yaml(first_v, indent + 4))
                else:
                    lines.append(f"{pad}- {first_k}: {_yaml_scalar(first_v)}")
                for k, v in list(item.items())[1:]:
                    if isinstance(v, (dict, list)) and v:
                        lines.append(f"{pad}  {k}:")
                        lines.append(_dump_yaml(v, indent + 4))
                    else:
                        lines.append(f"{pad}  {k}: {_yaml_scalar(v)}")
            elif isinstance(item, list) and item:
                lines.append(f"{pad}-")
                lines.append(_dump_yaml(item, indent + 2))
            else:
                lines.append(f"{pad}- {_yaml_scalar(item)}")
        return "\n".join(lines)
    return f"{pad}{_yaml_scalar(data)}"


def _toml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if value is None:
        return '""'
    if isinstance(value, list):
        return "[" + ", ".join(_toml_scalar(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def _dump_toml(data: Any) -> str:
    if isinstance(data, list):
        lines: list[str] = []
        for item in data:
            lines.append("[[items]]")
            if isinstance(item, dict):
                for k, v in item.items():
                    lines.append(f"{k} = {_toml_scalar(v)}")
            else:
                lines.append(f"value = {_toml_scalar(item)}")
            lines.append("")
        return "\n".join(lines).strip()
    if not isinstance(data, dict):
        return f"value = {_toml_scalar(data)}"
    scalars: list[str] = []
    tables: list[str] = []
    for k, v in data.items():
        if isinstance(v, dict):
            tables.append(f"[{k}]")
            for sk, sv in v.items():
                if isinstance(sv, dict):
                    tables.append(f"\n[{k}.{sk}]")
                    for ssk, ssv in sv.items():
                        tables.append(f"{ssk} = {_toml_scalar(ssv)}")
                else:
                    tables.append(f"{sk} = {_toml_scalar(sv)}")
            tables.append("")
        else:
            scalars.append(f"{k} = {_toml_scalar(v)}")
    return "\n".join(scalars + ([""] if scalars and tables else []) + tables).strip()


def _safe_xml_tag(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"item_{cleaned}"
    return cleaned


def _obj_to_xml(tag: str, value: Any) -> ET.Element:
    elem = ET.Element(_safe_xml_tag(tag))
    if isinstance(value, dict):
        for k, v in value.items():
            if k.startswith("@"):
                elem.set(_safe_xml_tag(k[1:]), _cell_str(v))
            elif k == "#text":
                elem.text = _cell_str(v)
            elif isinstance(v, list):
                for item in v:
                    elem.append(_obj_to_xml(k, item))
            else:
                elem.append(_obj_to_xml(k, v))
    elif isinstance(value, list):
        for item in value:
            elem.append(_obj_to_xml("item", item))
    else:
        elem.text = "" if value is None else str(value)
    return elem


def _dump_xml(data: Any, pretty: bool) -> str:
    if isinstance(data, dict) and len(data) == 1:
        root_tag, root_val = next(iter(data.items()))
        root = _obj_to_xml(str(root_tag), root_val)
    else:
        root = _obj_to_xml("root", data)
    if pretty:
        ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode")


def dump_content(data: Any, fmt: str, pretty: bool = True) -> str:
    """Serialize Python data into the requested output format."""
    norm = _normalize_format(fmt)
    if norm == "json":
        return json.dumps(data, ensure_ascii=False, indent=2 if pretty else None)
    if norm == "csv":
        return _dump_delimited(data, ",")
    if norm == "tsv":
        return _dump_delimited(data, "\t")
    if norm == "markdown":
        return _dump_markdown(data)
    if norm == "ini":
        return _dump_ini(data)
    if norm == "yaml":
        return _dump_yaml(data)
    if norm == "toml":
        return _dump_toml(data)
    if norm == "xml":
        return _dump_xml(data, pretty=pretty)
    raise ValueError(f"Unsupported format: {norm}")


def detect_format(content: str) -> dict[str, Any]:
    """Heuristically detect structured text format."""
    stripped = content.strip()
    if not stripped:
        return {"format": "unknown", "confidence": 0.0, "reason": "Empty input."}
    if (stripped.startswith("{") and stripped.endswith("}")) or (
        stripped.startswith("[") and stripped.endswith("]")
    ):
        try:
            json.loads(stripped)
            return {"format": "json", "confidence": 0.99, "reason": "Valid JSON container."}
        except json.JSONDecodeError:
            pass
    if stripped.startswith("<") and stripped.endswith(">"):
        try:
            _parse_xml(stripped)
            return {"format": "xml", "confidence": 0.96, "reason": "Well-formed XML document."}
        except (ET.ParseError, ValueError):
            pass
    lines = [ln for ln in stripped.splitlines() if ln.strip()]
    if len(lines) >= 2 and "|" in lines[0] and re.search(r"\|?\s*:?-{2,}:?\s*\|", lines[1]):
        return {"format": "markdown", "confidence": 0.95, "reason": "Markdown table header and separator."}
    if re.search(r"^\s*\[[A-Za-z0-9_.-]+\]\s*$", stripped, re.M):
        try:
            tomllib.loads(stripped)
            if "=" in stripped:
                return {"format": "toml", "confidence": 0.85, "reason": "Valid TOML sections and assignments."}
        except tomllib.TOMLDecodeError:
            pass
        return {"format": "ini", "confidence": 0.85, "reason": "INI section headers detected."}
    if "\t" in lines[0]:
        return {"format": "tsv", "confidence": 0.85, "reason": "Tab-delimited header line."}
    if re.search(r"^[A-Za-z0-9_-]+\s*=", lines[0]):
        try:
            tomllib.loads(stripped)
            return {"format": "toml", "confidence": 0.82, "reason": "Valid TOML key=value pairs."}
        except tomllib.TOMLDecodeError:
            pass
    if re.search(r"^[A-Za-z0-9_-]+\s*:\s*", lines[0]) or lines[0].lstrip().startswith("- "):
        return {"format": "yaml", "confidence": 0.78, "reason": "YAML mapping or sequence syntax."}
    if "," in lines[0]:
        return {"format": "csv", "confidence": 0.75, "reason": "Comma-delimited header line."}
    return {"format": "unknown", "confidence": 0.2, "reason": "No strong format signature matched."}


def _summarize(data: Any) -> dict[str, Any]:
    if isinstance(data, list):
        return {"kind": "list", "count": len(data)}
    if isinstance(data, dict):
        return {"kind": "dict", "count": len(data), "keys": list(data.keys())[:20]}
    return {"kind": type(data).__name__, "count": 1}


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "convert_format":
            content = arguments.get("content")
            if not isinstance(content, str):
                raise ValueError("'content' must be a string.")
            src = _normalize_format(str(arguments.get("source_format", "")))
            dst = _normalize_format(str(arguments.get("target_format", "")))
            pretty = bool(arguments.get("pretty", True))
            parsed = parse_content(content, src)
            output = dump_content(parsed, dst, pretty=pretty)
            return {
                "ok": True,
                "result": {
                    "source_format": src,
                    "target_format": dst,
                    "output": output,
                    "summary": _summarize(parsed),
                },
            }
        if tool_name == "detect_format":
            content = arguments.get("content")
            if not isinstance(content, str):
                raise ValueError("'content' must be a string.")
            return {"ok": True, "result": detect_format(content)}
        if tool_name == "validate_format":
            content = arguments.get("content")
            if not isinstance(content, str):
                raise ValueError("'content' must be a string.")
            fmt = _normalize_format(str(arguments.get("format", "")))
            parsed = parse_content(content, fmt)
            return {"ok": True, "result": {"valid": True, "format": fmt, "summary": _summarize(parsed)}}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Omni Format Convert CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
