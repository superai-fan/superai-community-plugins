"""Offline JSON-Schema / OpenAPI to static HTML documentation table snippet generator."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-print-meta"

_SLUG_RE = re.compile(r"[^a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_schema_table",
        "description": "Convert a JSON-Schema object into an escaped, accessible static HTML table snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "anchor_prefix": {"type": "string"},
                "max_depth": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "render_openapi_endpoints",
        "description": "Render an OpenAPI paths object into a static HTML endpoint reference table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "object"},
                "caption": {"type": "string"},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "render_enum_glossary",
        "description": "Render a dict or list of enum values/descriptions into an accessible HTML <dl> list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "items": {"type": ["object", "array"]},
            },
            "required": ["items"],
        },
    },
    {
        "name": "wrap_static_page",
        "description": "Wrap HTML snippets in a standalone, print-friendly HTML5 document with zero JS or external assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body_html": {"type": "string"},
                "lang": {"type": "string"},
            },
            "required": ["title", "body_html"],
        },
    },
    {
        "name": "schema_doc_summary",
        "description": "Produce rendered HTML table, field counts, required counts, and anchor IDs for a JSON-Schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "anchor_prefix": {"type": "string"},
            },
            "required": ["schema"],
        },
    },
]


def _esc(val: Any) -> str:
    return html_lib.escape("" if val is None else str(val), quote=True)


def _slug(text: str) -> str:
    cleaned = _SLUG_RE.sub("-", text.strip().lower()).strip("-")
    return cleaned or "field"


def _format_constraints(spec: dict[str, Any]) -> str:
    parts: list[str] = []
    if "enum" in spec and isinstance(spec["enum"], list):
        parts.append("enum: " + ", ".join(str(x) for x in spec["enum"]))
    if "format" in spec:
        parts.append(f"format: {spec['format']}")
    if "minimum" in spec:
        parts.append(f"min: {spec['minimum']}")
    if "maximum" in spec:
        parts.append(f"max: {spec['maximum']}")
    if "minLength" in spec:
        parts.append(f"minLength: {spec['minLength']}")
    if "maxLength" in spec:
        parts.append(f"maxLength: {spec['maxLength']}")
    if "pattern" in spec:
        parts.append(f"pattern: {spec['pattern']}")
    if "default" in spec:
        parts.append(f"default: {spec['default']}")
    return "; ".join(parts)


def _flatten_schema_rows(
    schema: dict[str, Any],
    prefix: str = "",
    depth: int = 0,
    max_depth: int = 4,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    props = schema.get("properties")
    if not isinstance(props, dict) or depth > max_depth:
        return rows
    req_set = set(schema.get("required") or []) if isinstance(schema.get("required"), list) else set()
    for name, spec in props.items():
        if not isinstance(spec, dict):
            continue
        full_name = f"{prefix}.{name}" if prefix else str(name)
        raw_type = spec.get("type", "any")
        if isinstance(raw_type, list):
            type_label = " | ".join(str(t) for t in raw_type)
        else:
            type_label = str(raw_type)
        if type_label == "array" and isinstance(spec.get("items"), dict):
            item_t = spec["items"].get("type", "any")
            type_label = f"array<{item_t}>"
        rows.append(
            {
                "name": full_name,
                "type": type_label,
                "required": name in req_set,
                "constraints": _format_constraints(spec),
                "description": str(spec.get("description", "")),
                "depth": depth,
            }
        )
        if spec.get("type") == "object" and isinstance(spec.get("properties"), dict):
            rows.extend(_flatten_schema_rows(spec, full_name, depth + 1, max_depth))
        elif spec.get("type") == "array" and isinstance(spec.get("items"), dict) and isinstance(spec["items"].get("properties"), dict):
            rows.extend(_flatten_schema_rows(spec["items"], f"{full_name}[]", depth + 1, max_depth))
    return rows


def _render_schema_table(args: dict[str, Any]) -> dict[str, Any]:
    schema = args.get("schema")
    if not isinstance(schema, dict):
        raise ValueError("schema must be a JSON object")
    anchor_prefix = _slug(str(args.get("anchor_prefix", schema.get("title", "schema"))))
    max_depth = args.get("max_depth", 4)
    if not isinstance(max_depth, int) or max_depth < 0:
        raise ValueError("max_depth must be a non-negative integer")

    caption = str(schema.get("title", "Schema Properties"))
    rows = _flatten_schema_rows(schema, "", 0, max_depth)
    anchors: list[str] = []
    lines = [
        '<table class="schema-table">',
        f"  <caption>{_esc(caption)}</caption>",
        "  <thead>",
        '    <tr><th scope="col">Field</th><th scope="col">Type</th><th scope="col">Required</th><th scope="col">Constraints</th><th scope="col">Description</th></tr>',
        "  </thead>",
        "  <tbody>",
    ]
    for r in rows:
        anchor_id = f"{anchor_prefix}-{_slug(r['name'])}"
        anchors.append(anchor_id)
        req_txt = "Yes" if r["required"] else "No"
        lines.append(
            f'    <tr id="{_esc(anchor_id)}">'
            f'<td><code>{_esc(r["name"])}</code></td>'
            f'<td>{_esc(r["type"])}</td>'
            f'<td>{_esc(req_txt)}</td>'
            f'<td>{_esc(r["constraints"])}</td>'
            f'<td>{_esc(r["description"])}</td>'
            "</tr>"
        )
    lines.extend(["  </tbody>", "</table>"])
    return {
        "row_count": len(rows),
        "required_count": sum(1 for r in rows if r["required"]),
        "anchors": anchors,
        "html": "\n".join(lines),
    }


def _render_openapi_endpoints(args: dict[str, Any]) -> dict[str, Any]:
    paths = args.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("paths must be a JSON object")
    caption = str(args.get("caption", "API Endpoints"))
    methods_order = ("get", "post", "put", "patch", "delete", "head", "options")

    lines = [
        '<table class="api-table">',
        f"  <caption>{_esc(caption)}</caption>",
        "  <thead>",
        '    <tr><th scope="col">Method</th><th scope="col">Path</th><th scope="col">Summary</th><th scope="col">Responses</th></tr>',
        "  </thead>",
        "  <tbody>",
    ]
    ep_count = 0
    for path_key, path_item in sorted(paths.items()):
        if not isinstance(path_item, dict):
            continue
        for method in methods_order:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            ep_count += 1
            anchor_id = f"ep-{method}-{_slug(path_key)}"
            summary = str(op.get("summary") or op.get("operationId") or "")
            resps = ", ".join(sorted(str(k) for k in (op.get("responses") or {}).keys())) if isinstance(op.get("responses"), dict) else ""
            lines.append(
                f'    <tr id="{_esc(anchor_id)}">'
                f'<td><strong>{_esc(method.upper())}</strong></td>'
                f'<td><code>{_esc(path_key)}</code></td>'
                f'<td>{_esc(summary)}</td>'
                f'<td>{_esc(resps)}</td>'
                "</tr>"
            )
    lines.extend(["  </tbody>", "</table>"])
    return {
        "endpoint_count": ep_count,
        "html": "\n".join(lines),
    }


def _render_enum_glossary(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    title = str(args.get("title", "Glossary"))
    lines = ["<section>", f"  <h2>{_esc(title)}</h2>", '  <dl class="enum-glossary">']
    count = 0
    if isinstance(items, dict):
        for k, v in items.items():
            count += 1
            lines.append(f'    <dt id="term-{_esc(_slug(str(k)))}"><code>{_esc(k)}</code></dt>')
            lines.append(f"    <dd>{_esc(v)}</dd>")
    elif isinstance(items, list):
        for entry in items:
            count += 1
            if isinstance(entry, dict):
                term = entry.get("value", entry.get("name", ""))
                desc = entry.get("description", "")
            else:
                term, desc = entry, ""
            lines.append(f'    <dt id="term-{_esc(_slug(str(term)))}"><code>{_esc(term)}</code></dt>')
            lines.append(f"    <dd>{_esc(desc)}</dd>")
    else:
        raise ValueError("items must be a JSON object or list")
    lines.extend(["  </dl>", "</section>"])
    return {"item_count": count, "html": "\n".join(lines)}


def _wrap_static_page(args: dict[str, Any]) -> dict[str, Any]:
    title = args.get("title")
    body_html = args.get("body_html")
    if not isinstance(title, str) or not isinstance(body_html, str):
        raise ValueError("title and body_html must be strings")
    lang = str(args.get("lang", "en")).strip() or "en"
    style = (
        "body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#0f172a;}"
        "table{border-collapse:collapse;width:100%;margin:1rem 0;}"
        "th,td{border:1px solid #cbd5e1;padding:0.5rem;text-align:left;vertical-align:top;}"
        "th{background:#f1f5f9;}caption{font-weight:600;text-align:left;margin-bottom:0.5rem;}"
        "@media print{body{margin:0;max-width:none;}tr{break-inside:avoid;}}"
    )
    doc = "\n".join(
        [
            "<!DOCTYPE html>",
            f'<html lang="{_esc(lang)}">',
            "<head>",
            '  <meta charset="utf-8">',
            '  <meta name="viewport" content="width=device-width, initial-scale=1">',
            f"  <title>{_esc(title)}</title>",
            f"  <style>{style}</style>",
            "</head>",
            "<body>",
            f"  <h1>{_esc(title)}</h1>",
            body_html,
            "</body>",
            "</html>",
        ]
    )
    return {"byte_size": len(doc.encode("utf-8")), "html": doc}


def _schema_doc_summary(args: dict[str, Any]) -> dict[str, Any]:
    table = _render_schema_table(args)
    return {
        "row_count": table["row_count"],
        "required_count": table["required_count"],
        "anchor_count": len(table["anchors"]),
        "anchors": table["anchors"],
        "html": table["html"],
    }


_HANDLERS = {
    "render_schema_table": _render_schema_table,
    "render_openapi_endpoints": _render_openapi_endpoints,
    "render_enum_glossary": _render_enum_glossary,
    "wrap_static_page": _wrap_static_page,
    "schema_doc_summary": _schema_doc_summary,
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
    parser = argparse.ArgumentParser(description="Offline Schema-to-HTML doc table generator.")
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
