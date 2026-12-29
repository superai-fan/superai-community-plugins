"""Webhook Event Catalog & Sample Doc Generator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-event-cat"

VALID_STATUSES = ("ga", "beta", "deprecated")
DEFAULT_RETRY_HEADERS = [
    {"name": "X-Webhook-Id", "description": "Unique delivery UUID for idempotency"},
    {"name": "X-Webhook-Timestamp", "description": "UTC epoch seconds of delivery attempt"},
    {"name": "X-Webhook-Attempt", "description": "1-based delivery attempt counter"},
    {"name": "X-Webhook-Signature-256", "description": "HMAC-SHA256 digest of timestamp.body"},
]
EVENT_NAME_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"


def _normalize_event(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Event entry {idx} must be an object.")
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ValueError(f"Event entry {idx} missing name.")
    category = str(raw.get("category", "general")).strip().lower() or "general"
    version = str(raw.get("version", "v1")).strip() or "v1"
    status = str(raw.get("status", "ga")).strip().lower()
    summary_en = str(raw.get("summary_en", "")).strip()
    summary_zh = str(raw.get("summary_zh", "")).strip()
    sample = raw.get("sample_payload", {})
    headers = raw.get("retry_headers", DEFAULT_RETRY_HEADERS)
    return {
        "name": name,
        "category": category,
        "version": version,
        "status": status,
        "summary_en": summary_en,
        "summary_zh": summary_zh,
        "sample_payload": sample if isinstance(sample, dict) else {"value": sample},
        "retry_headers": headers if isinstance(headers, list) else DEFAULT_RETRY_HEADERS,
        "replacement": str(raw.get("replacement", "")).strip(),
    }


def validate_event_registry(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative webhook event definitions for consistency and completeness."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list.")
    seen: set[str] = set()
    issues: list[dict[str, str]] = []
    valid_events: list[dict[str, Any]] = []

    for idx, raw in enumerate(events):
        ev = _normalize_event(raw, idx)
        if ev["name"] in seen:
            issues.append(
                {
                    "severity": "error",
                    "event": ev["name"],
                    "detail": "Duplicate event name detected.",
                }
            )
            continue
        seen.add(ev["name"])
        if not re.match(EVENT_NAME_PATTERN, ev["name"]):
            issues.append(
                {
                    "severity": "error",
                    "event": ev["name"],
                    "detail": "Event name must use dot-separated lowercase tokens (e.g. order.paid).",
                }
            )
        if ev["status"] not in VALID_STATUSES:
            issues.append(
                {
                    "severity": "error",
                    "event": ev["name"],
                    "detail": f"Invalid status '{ev['status']}'; expected one of {VALID_STATUSES}.",
                }
            )
        if not ev["summary_en"] or not ev["summary_zh"]:
            issues.append(
                {
                    "severity": "warning",
                    "event": ev["name"],
                    "detail": "Both summary_en and summary_zh are recommended for bilingual catalogs.",
                }
            )
        if not ev["sample_payload"]:
            issues.append(
                {
                    "severity": "warning",
                    "event": ev["name"],
                    "detail": "Missing sample_payload object.",
                }
            )
        if ev["status"] == "deprecated" and not ev["replacement"]:
            issues.append(
                {
                    "severity": "warning",
                    "event": ev["name"],
                    "detail": "Deprecated event should specify a replacement event name.",
                }
            )
        valid_events.append(ev)

    error_count = sum(1 for i in issues if i["severity"] == "error")
    warning_count = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "valid": error_count == 0,
        "event_count": len(valid_events),
        "error_count": error_count,
        "warning_count": warning_count,
        "issues": issues,
        "events": valid_events,
    }


def _group_by_category(events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for ev in sorted(events, key=lambda item: (item["category"], item["name"])):
        grouped.setdefault(ev["category"], []).append(ev)
    return grouped


def render_catalog_markdown(
    events: list[dict[str, Any]],
    title: str = "Webhook Event Catalog / Webhook 事件目录",
    endpoint_example: str = "https://hooks.example.org/webhooks",
) -> dict[str, Any]:
    """Compile webhook events into grouped bilingual Markdown documentation."""
    checked = validate_event_registry(events)
    grouped = _group_by_category(checked["events"])
    lines = [
        f"# {title}",
        "",
        f"- **Sample Endpoint**: `{endpoint_example}`",
        f"- **Total Events**: {checked['event_count']}",
        "",
        "## Standard Retry & Verification Headers / 标准重试与验签头",
        "",
        "| Header | Description |",
        "| --- | --- |",
    ]
    for hdr in DEFAULT_RETRY_HEADERS:
        lines.append(f"| `{hdr['name']}` | {hdr['description']} |")

    for category, items in grouped.items():
        lines.extend(["", f"## Category: `{category}`", ""])
        for ev in items:
            badge = f"[{ev['version']} | {ev['status'].upper()}]"
            lines.append(f"### `{ev['name']}` {badge}")
            lines.append("")
            if ev["summary_en"]:
                lines.append(f"- **EN**: {ev['summary_en']}")
            if ev["summary_zh"]:
                lines.append(f"- **ZH**: {ev['summary_zh']}")
            if ev["replacement"]:
                lines.append(f"- **Replaced By**: `{ev['replacement']}`")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(ev["sample_payload"], ensure_ascii=False, indent=2))
            lines.append("```")
            lines.append("")

    return {
        "title": title,
        "event_count": checked["event_count"],
        "category_count": len(grouped),
        "valid": checked["valid"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def render_catalog_html(
    events: list[dict[str, Any]],
    title: str = "Webhook Event Catalog",
    endpoint_example: str = "https://hooks.example.org/webhooks",
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML catalog with live keyword filtering."""
    checked = validate_event_registry(events)
    safe_title = html.escape(title)
    safe_endpoint = html.escape(endpoint_example)

    cards: list[str] = []
    for ev in sorted(checked["events"], key=lambda item: (item["category"], item["name"])):
        name_esc = html.escape(ev["name"])
        cat_esc = html.escape(ev["category"])
        ver_esc = html.escape(ev["version"])
        status_esc = html.escape(ev["status"])
        en_esc = html.escape(ev["summary_en"])
        zh_esc = html.escape(ev["summary_zh"])
        payload_esc = html.escape(
            json.dumps(ev["sample_payload"], ensure_ascii=False, indent=2)
        )
        search_blob = html.escape(
            f"{ev['name']} {ev['category']} {ev['summary_en']} {ev['summary_zh']} {ev['status']}".lower()
        )
        cards.append(
            f'<article class="card" data-search="{search_blob}">'
            f'<div class="card-head"><h3><code>{name_esc}</code></h3>'
            f'<span class="badges"><span class="tag">{cat_esc}</span>'
            f'<span class="tag">{ver_esc}</span>'
            f'<span class="tag status-{status_esc}">{status_esc.upper()}</span></span></div>'
            f'<p class="en">{en_esc}</p><p class="zh">{zh_esc}</p>'
            f'<pre><code>{payload_esc}</code></pre></article>'
        )

    doc = (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;background:#f8fafc;color:#0f172a}"
        "input{width:100%;padding:.6rem .8rem;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:1rem;font-size:1rem}"
        ".card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:1rem;margin-bottom:1rem}"
        ".card-head{display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap}"
        ".tag{font-size:.75rem;padding:.15rem .45rem;border-radius:999px;background:#e2e8f0;margin-left:.25rem}"
        ".status-deprecated{background:#fee2e2;color:#991b1b}"
        ".status-beta{background:#fef3c7;color:#92400e}"
        ".status-ga{background:#dcfce7;color:#166534}"
        "pre{background:#0f172a;color:#e2e8f0;padding:.75rem;border-radius:8px;overflow:auto}"
        "</style></head><body>"
        f"<h1>{safe_title}</h1>"
        f"<p>Sample endpoint: <code>{safe_endpoint}</code> ({checked['event_count']} events)</p>"
        '<input id="q" type="search" placeholder="Filter events by name, category, or summary...">'
        f"<section id=\"list\">{''.join(cards)}</section>"
        "<script>"
        "document.getElementById('q').addEventListener('input',function(e){"
        "var v=e.target.value.toLowerCase().trim();"
        "document.querySelectorAll('.card').forEach(function(c){"
        "c.style.display=c.dataset.search.indexOf(v)>=0?'block':'none';});});"
        "</script></body></html>"
    )
    return {
        "title": title,
        "event_count": checked["event_count"],
        "html": doc,
    }


def diff_event_catalogs(
    before_events: list[dict[str, Any]],
    after_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two webhook event registries to detect schema and lifecycle drift."""
    before = {e["name"]: e for e in validate_event_registry(before_events)["events"]}
    after = {e["name"]: e for e in validate_event_registry(after_events)["events"]}

    added = sorted(name for name in after if name not in before)
    removed = sorted(name for name in before if name not in after)
    newly_deprecated = sorted(
        name
        for name in after
        if name in before and before[name]["status"] != "deprecated" and after[name]["status"] == "deprecated"
    )
    version_bumped = sorted(
        name
        for name in after
        if name in before and before[name]["version"] != after[name]["version"]
    )
    return {
        "breaking_changes": len(removed) > 0 or len(version_bumped) > 0,
        "added": added,
        "removed": removed,
        "newly_deprecated": newly_deprecated,
        "version_bumped": version_bumped,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_event_registry",
        "description": "Validate webhook event naming, status lifecycle, duplicates, bilingual summaries, and payload samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_catalog_markdown",
        "description": "Render grouped bilingual Markdown webhook subscription docs with retry headers and JSON samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "endpoint_example": {"type": "string", "default": "https://hooks.example.org/webhooks"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_catalog_html",
        "description": "Compile webhook events into a standalone zero-CDN HTML page with live client-side search.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "endpoint_example": {"type": "string", "default": "https://hooks.example.org/webhooks"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "diff_event_catalogs",
        "description": "Diff two webhook event catalog versions to flag added, removed, deprecated, and version-bumped events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before_events": {"type": "array", "items": {"type": "object"}},
                "after_events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["before_events", "after_events"],
        },
    },
]

TOOL_HANDLERS = {
    "validate_event_registry": validate_event_registry,
    "render_catalog_markdown": render_catalog_markdown,
    "render_catalog_html": render_catalog_html,
    "diff_event_catalogs": diff_event_catalogs,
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
    parser = argparse.ArgumentParser(description="Webhook Event Catalog & Sample Doc Gen CLI")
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
