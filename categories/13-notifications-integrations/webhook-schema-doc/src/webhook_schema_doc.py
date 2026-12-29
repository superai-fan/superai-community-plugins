"""JSON-Schema to Bilingual Event Payload Doc Generator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-schema-doc"


def _validate_schema(schema: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(schema, dict) or not schema:
        raise ValueError("schema must be a non-empty JSON Schema object.")
    return schema


def _format_type(prop: dict[str, Any]) -> str:
    raw_type = prop.get("type", "any")
    if isinstance(raw_type, list):
        base = " | ".join(str(t) for t in raw_type)
    else:
        base = str(raw_type)
    if base == "array" and isinstance(prop.get("items"), dict):
        return f"array<{_format_type(prop['items'])}>"
    if prop.get("format"):
        return f"{base}({prop['format']})"
    return base


def _constraints_summary(prop: dict[str, Any]) -> str:
    parts: list[str] = []
    if "enum" in prop and isinstance(prop["enum"], list):
        vals = ", ".join(str(v) for v in prop["enum"][:5])
        parts.append(f"enum=[{vals}]")
    if "minimum" in prop:
        parts.append(f"min={prop['minimum']}")
    if "maximum" in prop:
        parts.append(f"max={prop['maximum']}")
    if "minLength" in prop:
        parts.append(f"minLen={prop['minLength']}")
    if "maxLength" in prop:
        parts.append(f"maxLen={prop['maxLength']}")
    if "pattern" in prop:
        parts.append(f"pattern={prop['pattern']}")
    return "; ".join(parts)


def _walk_schema(
    node: dict[str, Any],
    prefix: str,
    required_flag: bool,
    rows: list[dict[str, Any]],
    depth: int,
    max_depth: int,
) -> None:
    if depth > max_depth:
        return
    if prefix:
        desc_en = str(node.get("description", "")).strip()
        desc_zh = str(node.get("x-description-zh", node.get("description_zh", ""))).strip()
        rows.append(
            {
                "path": prefix,
                "type": _format_type(node),
                "required": required_flag,
                "depth": depth,
                "description_en": desc_en,
                "description_zh": desc_zh,
                "constraints": _constraints_summary(node),
                "default": node.get("default"),
                "deprecated": bool(node.get("deprecated", False)),
            }
        )
    props = node.get("properties")
    req_set = set(node.get("required", [])) if isinstance(node.get("required"), list) else set()
    if isinstance(props, dict):
        for key in sorted(props):
            child = props[key]
            if not isinstance(child, dict):
                continue
            child_path = f"{prefix}.{key}" if prefix else str(key)
            _walk_schema(child, child_path, key in req_set, rows, depth + 1, max_depth)
    if node.get("type") == "array" and isinstance(node.get("items"), dict):
        items = node["items"]
        if isinstance(items.get("properties"), dict):
            arr_prefix = f"{prefix}[]" if prefix else "[]"
            item_reqs = set(items.get("required", [])) if isinstance(items.get("required"), list) else set()
            for key in sorted(items["properties"]):
                child = items["properties"][key]
                if not isinstance(child, dict):
                    continue
                _walk_schema(child, f"{arr_prefix}.{key}", key in item_reqs, rows, depth + 1, max_depth)


def flatten_schema_fields(
    schema: dict[str, Any],
    max_depth: int = 8,
) -> dict[str, Any]:
    """Flatten nested JSON Schema properties into structured field rows."""
    _validate_schema(schema)
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1.")
    rows: list[dict[str, Any]] = []
    _walk_schema(schema, "", False, rows, 0, max_depth)
    required_count = sum(1 for r in rows if r["required"])
    deprecated_count = sum(1 for r in rows if r["deprecated"])
    return {
        "field_count": len(rows),
        "required_count": required_count,
        "deprecated_count": deprecated_count,
        "fields": rows,
    }


def _synth_value(node: dict[str, Any], field_name: str, depth: int, max_depth: int) -> Any:
    if depth > max_depth:
        return None
    if "example" in node:
        return node["example"]
    if "examples" in node and isinstance(node["examples"], list) and node["examples"]:
        return node["examples"][0]
    if "const" in node:
        return node["const"]
    if "default" in node:
        return node["default"]
    if "enum" in node and isinstance(node["enum"], list) and node["enum"]:
        return node["enum"][0]

    raw_type = node.get("type", "string")
    if isinstance(raw_type, list):
        raw_type = next((t for t in raw_type if t != "null"), raw_type[0] if raw_type else "string")

    if raw_type == "object" or isinstance(node.get("properties"), dict):
        props = node.get("properties", {})
        if not isinstance(props, dict):
            return {}
        return {
            str(k): _synth_value(v, str(k), depth + 1, max_depth)
            for k, v in sorted(props.items())
            if isinstance(v, dict)
        }
    if raw_type == "array":
        items = node.get("items")
        if isinstance(items, dict):
            return [_synth_value(items, field_name, depth + 1, max_depth)]
        return []
    if raw_type == "integer":
        return int(node.get("minimum", 1))
    if raw_type == "number":
        return float(node.get("minimum", 1.0))
    if raw_type == "boolean":
        return True
    if raw_type == "null":
        return None

    fmt = str(node.get("format", "")).lower()
    if fmt == "date-time":
        return "2026-10-01T12:00:00Z"
    if fmt == "date":
        return "2026-10-01"
    if fmt == "uri":
        return "https://hooks.example.org/events"
    if fmt == "email":
        return "ops@example.test"
    if fmt == "uuid":
        return "00000000-0000-4000-8000-000000000001"
    return f"sample_{field_name}" if field_name else "sample_value"


def synthesize_sample_payload(
    schema: dict[str, Any],
    max_depth: int = 8,
) -> dict[str, Any]:
    """Synthesize a deterministic sample JSON payload from a webhook JSON Schema."""
    _validate_schema(schema)
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1.")
    payload = _synth_value(schema, "", 0, max_depth)
    return {
        "payload": payload,
        "json_text": json.dumps(payload, ensure_ascii=False, indent=2),
    }


def render_schema_markdown(
    event_name: str,
    schema: dict[str, Any],
    summary_en: str = "",
    summary_zh: str = "",
    version: str = "v1",
) -> dict[str, Any]:
    """Render a webhook JSON Schema into bilingual Markdown payload documentation."""
    if not str(event_name).strip():
        raise ValueError("event_name cannot be empty.")
    flat = flatten_schema_fields(schema)
    sample = synthesize_sample_payload(schema)

    lines = [
        f"# Webhook Event `{event_name}` ({version})",
        "",
    ]
    if summary_en:
        lines.append(f"- **Summary (EN)**: {summary_en}")
    if summary_zh:
        lines.append(f"- **摘要 (ZH)**: {summary_zh}")
    lines.extend(
        [
            f"- **Fields**: {flat['field_count']} ({flat['required_count']} required)",
            "",
            "## Payload Fields / 载荷字段表",
            "",
            "| Field Path | Type | Required | Description (EN / ZH) | Constraints |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for row in flat["fields"]:
        req_badge = "YES" if row["required"] else "optional"
        if row["deprecated"]:
            req_badge += " (deprecated)"
        desc_parts = [p for p in (row["description_en"], row["description_zh"]) if p]
        desc_txt = " / ".join(desc_parts) or "-"
        constraints = row["constraints"] or "-"
        lines.append(
            f"| `{row['path']}` | `{row['type']}` | {req_badge} | {desc_txt} | {constraints} |"
        )

    lines.extend(
        [
            "",
            "## Sample Payload / 示例载荷",
            "",
            "```json",
            sample["json_text"],
            "```",
            "",
        ]
    )
    return {
        "event_name": event_name,
        "version": version,
        "field_count": flat["field_count"],
        "required_count": flat["required_count"],
        "markdown": "\n".join(lines),
    }


def render_schema_html(
    event_name: str,
    schema: dict[str, Any],
    summary_en: str = "",
    summary_zh: str = "",
    version: str = "v1",
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML payload reference page."""
    if not str(event_name).strip():
        raise ValueError("event_name cannot be empty.")
    flat = flatten_schema_fields(schema)
    sample = synthesize_sample_payload(schema)
    rows_html: list[str] = []
    for row in flat["fields"]:
        badge_cls = "req" if row["required"] else "opt"
        badge_txt = "REQUIRED" if row["required"] else "optional"
        if row["deprecated"]:
            badge_txt += " · DEPRECATED"
        desc_txt = " / ".join(p for p in (row["description_en"], row["description_zh"]) if p) or "-"
        rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(row['path'])}</code></td>"
            f"<td><code>{html.escape(row['type'])}</code></td>"
            f"<td><span class=\"badge {badge_cls}\">{html.escape(badge_txt)}</span></td>"
            f"<td>{html.escape(desc_txt)}</td>"
            f"<td>{html.escape(row['constraints'] or '-')}</td>"
            "</tr>"
        )
    doc = (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(event_name)} ({html.escape(version)})</title>"
        "<style>"
        "body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#0f172a}"
        "table{width:100%;border-collapse:collapse;margin:1rem 0}"
        "th,td{border:1px solid #cbd5e1;padding:.5rem;text-align:left;font-size:.9rem}"
        "th{background:#f1f5f9}.badge{font-size:.75rem;padding:.1rem .4rem;border-radius:4px}"
        ".req{background:#fee2e2;color:#991b1b}.opt{background:#e2e8f0;color:#334155}"
        "pre{background:#0f172a;color:#e2e8f0;padding:1rem;border-radius:8px;overflow:auto}"
        "</style></head><body>"
        f"<h1>Webhook Event <code>{html.escape(event_name)}</code> ({html.escape(version)})</h1>"
        f"<p>{html.escape(summary_en)}</p><p>{html.escape(summary_zh)}</p>"
        "<table><thead><tr><th>Path</th><th>Type</th><th>Required</th><th>Description</th><th>Constraints</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table>"
        f"<h2>Sample Payload</h2><pre><code>{html.escape(sample['json_text'])}</code></pre>"
        "</body></html>"
    )
    return {
        "event_name": event_name,
        "version": version,
        "field_count": flat["field_count"],
        "html": doc,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "flatten_schema_fields",
        "description": "Flatten nested webhook JSON Schema properties into dot-path rows with types and required flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "max_depth": {"type": "integer", "default": 8},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "synthesize_sample_payload",
        "description": "Synthesize deterministic sample JSON payloads from a webhook JSON Schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "max_depth": {"type": "integer", "default": 8},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "render_schema_markdown",
        "description": "Render bilingual Markdown webhook event docs with field tables and sample JSON payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_name": {"type": "string"},
                "schema": {"type": "object"},
                "summary_en": {"type": "string", "default": ""},
                "summary_zh": {"type": "string", "default": ""},
                "version": {"type": "string", "default": "v1"},
            },
            "required": ["event_name", "schema"],
        },
    },
    {
        "name": "render_schema_html",
        "description": "Render a standalone zero-CDN HTML webhook JSON Schema reference page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_name": {"type": "string"},
                "schema": {"type": "object"},
                "summary_en": {"type": "string", "default": ""},
                "summary_zh": {"type": "string", "default": ""},
                "version": {"type": "string", "default": "v1"},
            },
            "required": ["event_name", "schema"],
        },
    },
]

TOOL_HANDLERS = {
    "flatten_schema_fields": flatten_schema_fields,
    "synthesize_sample_payload": synthesize_sample_payload,
    "render_schema_markdown": render_schema_markdown,
    "render_schema_html": render_schema_html,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JSON-Schema to Bilingual Event Payload Doc CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
