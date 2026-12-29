"""Pure-stdlib safe XML parser, XPath-lite query engine, formatter, differ, and schema inferrer."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-xml-xpath-lite"

_UNSAFE_DECL_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_NS_DECL_RE = re.compile(r'xmlns(?::([A-Za-z_][\w.-]*))?\s*=\s*["\']([^"\']+)["\']')
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?\d+\.\d+(?:[eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_xml_summary",
        "description": "Safely parse XML (rejecting DTD/ENTITY declarations) and return root, namespaces, depth, and tag statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "query_xpath_lite",
        "description": "Query XML using ElementTree XPath-lite expressions, including /@attr and /text() extraction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
                "xpath": {"type": "string"},
                "namespaces": {"type": "object"},
                "limit": {"type": "integer"},
            },
            "required": ["xml", "xpath"],
        },
    },
    {
        "name": "format_xml",
        "description": "Pretty-print or minify XML deterministically with optional attribute sorting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
                "indent": {"type": "integer"},
                "minify": {"type": "boolean"},
                "sort_attrs": {"type": "boolean"},
                "xml_declaration": {"type": "boolean"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "diff_xml_trees",
        "description": "Compare two XML documents structurally for added, removed, and modified elements, attributes, and text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_xml": {"type": "string"},
                "candidate_xml": {"type": "string"},
            },
            "required": ["baseline_xml", "candidate_xml"],
        },
    },
    {
        "name": "infer_xml_schema",
        "description": "Infer a structural schema with element paths, cardinality ranges, attribute names, and value types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
]


def _safe_parse(xml_text: Any) -> ET.Element:
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise ValueError("xml must be a non-empty string")
    if _UNSAFE_DECL_RE.search(xml_text):
        raise ValueError("XML DOCTYPE/ENTITY declarations are rejected for safety")
    cleaned = xml_text.lstrip("\ufeff").strip()
    try:
        return ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed XML: {exc}") from exc


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _extract_namespaces(xml_text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for prefix, uri in _NS_DECL_RE.findall(xml_text):
        found[prefix or "default"] = uri
    return found


def _infer_value_type(text: str) -> str:
    s = text.strip()
    if not s:
        return "empty"
    if s.lower() in ("true", "false"):
        return "boolean"
    if _INT_RE.match(s):
        return "integer"
    if _FLOAT_RE.match(s):
        return "float"
    if _DATE_RE.match(s):
        return "datetime"
    return "string"


def parse_xml_summary(xml: str) -> dict[str, Any]:
    """Safely parse XML and return structural summary statistics."""
    root = _safe_parse(xml)
    namespaces = _extract_namespaces(xml)
    tag_counts: Counter[str] = Counter()
    attr_keys: set[str] = set()
    max_depth = 0
    element_count = 0

    def _walk(elem: ET.Element, depth: int) -> None:
        nonlocal max_depth, element_count
        element_count += 1
        if depth > max_depth:
            max_depth = depth
        tag_counts[_local_tag(elem.tag)] += 1
        for k in elem.attrib:
            attr_keys.add(_local_tag(k))
        for child in elem:
            _walk(child, depth + 1)

    _walk(root, 1)
    return {
        "root_tag": _local_tag(root.tag),
        "element_count": element_count,
        "max_depth": max_depth,
        "unique_tag_count": len(tag_counts),
        "tag_counts": dict(tag_counts.most_common(50)),
        "attribute_keys": sorted(attr_keys),
        "namespaces": namespaces,
    }


def _normalize_xpath(expr: str, root: ET.Element) -> tuple[str, str, str | None]:
    """Normalize an XPath-lite expression into (et_path, mode, attr_name)."""
    raw = expr.strip()
    if not raw:
        raise ValueError("xpath must be a non-empty string")
    mode = "element"
    attr_name: str | None = None

    if raw.endswith("/text()"):
        mode = "text"
        raw = raw[: -len("/text()")].strip()
    else:
        attr_match = re.match(r"^(.*)/@([A-Za-z_][\w.:-]*)$", raw)
        if attr_match:
            mode = "attr"
            raw = attr_match.group(1).strip()
            attr_name = attr_match.group(2)

    if not raw or raw == ".":
        return ".", mode, attr_name
    if raw.startswith("//"):
        return f".{raw}", mode, attr_name
    if raw.startswith("/"):
        stripped = raw.lstrip("/")
        root_local = _local_tag(root.tag)
        if stripped == root_local:
            return ".", mode, attr_name
        if stripped.startswith(f"{root_local}/"):
            return f"./{stripped[len(root_local) + 1 :]}", mode, attr_name
        return f".//{stripped}", mode, attr_name
    return raw, mode, attr_name


def query_xpath_lite(
    xml: str,
    xpath: str,
    namespaces: dict[str, str] | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Query XML using stdlib ElementTree XPath-lite expressions."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    root = _safe_parse(xml)
    et_path, mode, attr_name = _normalize_xpath(xpath, root)
    ns_map = {str(k): str(v) for k, v in namespaces.items()} if isinstance(namespaces, dict) else None
    try:
        matched = root.findall(et_path, namespaces=ns_map)
    except SyntaxError as exc:
        raise ValueError(f"Unsupported XPath expression '{xpath}': {exc}") from exc

    matched = matched[:limit]
    elements: list[dict[str, Any]] = []
    values: list[str] = []

    for el in matched:
        text_val = (el.text or "").strip()
        row = {
            "tag": _local_tag(el.tag),
            "attrs": {_local_tag(k): v for k, v in el.attrib.items()},
            "text": text_val,
            "child_count": len(el),
        }
        elements.append(row)
        if mode == "text":
            values.append(text_val)
        elif mode == "attr" and attr_name:
            if attr_name in el.attrib:
                values.append(el.attrib[attr_name])
            else:
                for k, v in el.attrib.items():
                    if _local_tag(k) == attr_name:
                        values.append(v)
                        break

    return {
        "xpath": xpath,
        "resolved_path": et_path,
        "mode": mode,
        "match_count": len(values) if mode in ("text", "attr") else len(elements),
        "values": values if mode in ("text", "attr") else None,
        "elements": elements,
    }


def _sort_attrs_recursive(elem: ET.Element) -> None:
    if elem.attrib:
        ordered = dict(sorted(elem.attrib.items()))
        elem.attrib.clear()
        elem.attrib.update(ordered)
    for child in elem:
        _sort_attrs_recursive(child)


def _minify_recursive(elem: ET.Element) -> None:
    if elem.text is not None and not elem.text.strip():
        elem.text = ""
    if elem.tail is not None and not elem.tail.strip():
        elem.tail = ""
    for child in elem:
        _minify_recursive(child)


def format_xml(
    xml: str,
    indent: int = 2,
    minify: bool = False,
    sort_attrs: bool = False,
    xml_declaration: bool = False,
) -> dict[str, Any]:
    """Pretty-print or minify XML deterministically."""
    root = _safe_parse(xml)
    if sort_attrs:
        _sort_attrs_recursive(root)
    if minify:
        _minify_recursive(root)
    else:
        ET.indent(root, space=" " * max(1, indent))
    rendered = ET.tostring(root, encoding="unicode", xml_declaration=xml_declaration)
    if not minify:
        rendered += "\n"
    return {
        "output": rendered,
        "byte_size": len(rendered.encode("utf-8")),
        "minified": minify,
    }


def _flatten_tree(elem: ET.Element, path: str, out: dict[str, dict[str, Any]]) -> None:
    out[path] = {
        "tag": _local_tag(elem.tag),
        "attrs": {_local_tag(k): v for k, v in sorted(elem.attrib.items())},
        "text": (elem.text or "").strip(),
    }
    child_counts: Counter[str] = Counter()
    for child in elem:
        ctag = _local_tag(child.tag)
        child_counts[ctag] += 1
        cpath = f"{path}/{ctag}[{child_counts[ctag]}]"
        _flatten_tree(child, cpath, out)


def diff_xml_trees(baseline_xml: str, candidate_xml: str) -> dict[str, Any]:
    """Compare two XML documents structurally for added, removed, and changed nodes."""
    base_root = _safe_parse(baseline_xml)
    cand_root = _safe_parse(candidate_xml)
    base_map: dict[str, dict[str, Any]] = {}
    cand_map: dict[str, dict[str, Any]] = {}
    _flatten_tree(base_root, f"/{_local_tag(base_root.tag)}[1]", base_map)
    _flatten_tree(cand_root, f"/{_local_tag(cand_root.tag)}[1]", cand_map)

    added = sorted(set(cand_map) - set(base_map))
    removed = sorted(set(base_map) - set(cand_map))
    changed_text: list[dict[str, str]] = []
    changed_attrs: list[dict[str, Any]] = []

    for path in sorted(set(base_map) & set(cand_map)):
        b = base_map[path]
        c = cand_map[path]
        if b["text"] != c["text"]:
            changed_text.append({"path": path, "baseline": b["text"], "candidate": c["text"]})
        if b["attrs"] != c["attrs"]:
            changed_attrs.append({"path": path, "baseline": b["attrs"], "candidate": c["attrs"]})

    equal = not (added or removed or changed_text or changed_attrs)
    return {
        "equal": equal,
        "added_paths": added,
        "removed_paths": removed,
        "changed_text": changed_text,
        "changed_attrs": changed_attrs,
    }


def infer_xml_schema(xml: str) -> dict[str, Any]:
    """Infer element paths, occurrence counts, attributes, and value types from XML."""
    root = _safe_parse(xml)
    info: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "occurrences": 0,
        "attributes": set(),
        "children": set(),
        "types": set(),
        "has_text": False,
    })

    def _walk(elem: ET.Element, path: str) -> None:
        entry = info[path]
        entry["occurrences"] += 1
        for k in elem.attrib:
            entry["attributes"].add(_local_tag(k))
        txt = (elem.text or "").strip()
        if txt:
            entry["has_text"] = True
            entry["types"].add(_infer_value_type(txt))
        for child in elem:
            ctag = _local_tag(child.tag)
            entry["children"].add(ctag)
            _walk(child, f"{path}/{ctag}")

    _walk(root, f"/{_local_tag(root.tag)}")
    elements = {
        path: {
            "occurrences": data["occurrences"],
            "attributes": sorted(data["attributes"]),
            "children": sorted(data["children"]),
            "has_text": data["has_text"],
            "value_types": sorted(data["types"]),
        }
        for path, data in sorted(info.items())
    }
    return {
        "root_tag": _local_tag(root.tag),
        "path_count": len(elements),
        "elements": elements,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_xml_summary":
            res = parse_xml_summary(args["xml"])
        elif tool_name == "query_xpath_lite":
            res = query_xpath_lite(
                args["xml"],
                args["xpath"],
                namespaces=args.get("namespaces"),
                limit=int(args.get("limit", 100)),
            )
        elif tool_name == "format_xml":
            res = format_xml(
                args["xml"],
                indent=int(args.get("indent", 2)),
                minify=bool(args.get("minify", False)),
                sort_attrs=bool(args.get("sort_attrs", False)),
                xml_declaration=bool(args.get("xml_declaration", False)),
            )
        elif tool_name == "diff_xml_trees":
            res = diff_xml_trees(args["baseline_xml"], args["candidate_xml"])
        elif tool_name == "infer_xml_schema":
            res = infer_xml_schema(args["xml"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pure-stdlib XML and XPath-lite workbench")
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
