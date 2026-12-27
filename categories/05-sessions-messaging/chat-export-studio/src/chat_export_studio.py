"""Chat transcript exporter producing Markdown, self-contained HTML, and CSV."""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-chat-export-studio"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "export_markdown",
        "description": "Export a chat transcript as formatted Markdown with optional metadata and summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Chat Transcript"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "include_timestamps": {"type": "boolean", "default": True},
                "include_summary": {"type": "boolean", "default": True},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "export_html",
        "description": "Export a chat transcript as printable self-contained HTML with inline CSS and strict HTML escaping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Chat Transcript"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "include_timestamps": {"type": "boolean", "default": True},
                "lang": {"type": "string", "default": "en"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "export_csv",
        "description": "Export a chat transcript as structured CSV with optional spreadsheet formula protection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "include_header": {"type": "boolean", "default": True},
                "sanitize_formulas": {"type": "boolean", "default": True},
            },
            "required": ["messages"],
        },
    },
]

_ROLE_LABELS = {
    "system": "System",
    "user": "User",
    "assistant": "Assistant",
    "tool": "Tool",
}

_INLINE_CSS = """
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;max-width:860px;margin:2rem auto;padding:0 1.25rem;color:#1f2937;background:#ffffff;line-height:1.6}
header{border-bottom:2px solid #e5e7eb;padding-bottom:1rem;margin-bottom:1.5rem}
h1{font-size:1.5rem;margin:0 0 .5rem 0;color:#111827}
.meta{font-size:.875rem;color:#6b7280}
.tag{display:inline-block;background:#eff6ff;color:#1d4ed8;padding:.1rem .45rem;border-radius:4px;margin-right:.35rem;font-size:.8rem}
.msg{border:1px solid #e5e7eb;border-left:4px solid #6b7280;border-radius:6px;padding:.75rem 1rem;margin-bottom:.9rem;page-break-inside:avoid}
.msg.role-user{border-left-color:#2563eb;background:#f8fafc}
.msg.role-assistant{border-left-color:#059669;background:#f0fdf4}
.msg.role-system{border-left-color:#7c3aed;background:#f5f3ff}
.msg.role-tool{border-left-color:#d97706;background:#fffbeb}
.msg-head{display:flex;justify-content:space-between;font-size:.82rem;font-weight:600;color:#374151;margin-bottom:.35rem}
.msg-body{white-space:pre-wrap;word-break:break-word;font-size:.95rem}
footer{margin-top:2rem;padding-top:.75rem;border-top:1px solid #e5e7eb;font-size:.8rem;color:#6b7280}
@media print{body{margin:0;max-width:none}.msg{box-shadow:none}}
""".strip()


def _validate_messages(messages: Any) -> list[dict[str, str]]:
    if not isinstance(messages, list):
        raise ValueError("'messages' must be a list of objects")
    rows: list[dict[str, str]] = []
    for idx, item in enumerate(messages):
        if not isinstance(item, dict):
            raise ValueError(f"Message at index {idx} must be an object")
        role = str(item.get("role", "")).strip().lower()
        if not role:
            raise ValueError(f"Message at index {idx} missing non-empty 'role'")
        rows.append({
            "index": str(idx),
            "role": role,
            "name": str(item.get("name", "")).strip(),
            "timestamp": str(item.get("timestamp", "")).strip(),
            "channel": str(item.get("channel", "")).strip(),
            "content": str(item.get("content", "")),
        })
    return rows


def _csv_safe(value: str, sanitize: bool) -> str:
    if sanitize and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _export_markdown(args: dict[str, Any]) -> dict[str, Any]:
    title = str(args.get("title", "Chat Transcript")).strip() or "Chat Transcript"
    messages = _validate_messages(args.get("messages"))
    tags = [str(t).strip() for t in args.get("tags", []) if str(t).strip()]
    include_ts = bool(args.get("include_timestamps", True))
    include_summary = bool(args.get("include_summary", True))

    lines: list[str] = [f"# {title}", ""]
    if tags:
        lines.append(f"**Tags:** {', '.join(tags)}")
    lines.append(f"**Messages:** {len(messages)}")
    if include_summary and messages:
        counts = Counter(m["role"] for m in messages)
        breakdown = ", ".join(f"{role}: {count}" for role, count in sorted(counts.items()))
        lines.append(f"**Roles:** {breakdown}")
    lines.extend(["", "---", ""])

    for msg in messages:
        role_title = _ROLE_LABELS.get(msg["role"], msg["role"].title())
        speaker = f"{role_title} ({msg['name']})" if msg["name"] else role_title
        ts_part = f" · `{msg['timestamp']}`" if (include_ts and msg["timestamp"]) else ""
        lines.append(f"### {speaker}{ts_part}")
        lines.append("")
        lines.append(msg["content"])
        lines.append("")

    content = "\n".join(lines).rstrip() + "\n"
    return {
        "format": "markdown",
        "filename": "transcript.md",
        "message_count": len(messages),
        "content": content,
    }


def _export_html(args: dict[str, Any]) -> dict[str, Any]:
    title = str(args.get("title", "Chat Transcript")).strip() or "Chat Transcript"
    messages = _validate_messages(args.get("messages"))
    tags = [str(t).strip() for t in args.get("tags", []) if str(t).strip()]
    include_ts = bool(args.get("include_timestamps", True))
    lang = html.escape(str(args.get("lang", "en")).strip() or "en", quote=True)

    safe_title = html.escape(title)
    tag_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)

    cards: list[str] = []
    for msg in messages:
        role_class = msg["role"] if msg["role"] in _ROLE_LABELS else "other"
        role_label = _ROLE_LABELS.get(msg["role"], msg["role"].title())
        speaker = f"{role_label} ({msg['name']})" if msg["name"] else role_label
        ts_html = (
            f'<span>{html.escape(msg["timestamp"])}</span>'
            if (include_ts and msg["timestamp"])
            else "<span></span>"
        )
        body = html.escape(msg["content"])
        cards.append(
            f'<section class="msg role-{role_class}">'
            f'<div class="msg-head"><span>{html.escape(speaker)}</span>{ts_html}</div>'
            f'<div class="msg-body">{body}</div>'
            f"</section>"
        )

    doc = (
        f'<!DOCTYPE html>\n<html lang="{lang}">\n<head>\n'
        f'<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{safe_title}</title>\n"
        f"<style>{_INLINE_CSS}</style>\n"
        f"</head>\n<body>\n"
        f"<header><h1>{safe_title}</h1>"
        f'<div class="meta">Messages: {len(messages)} {tag_html}</div></header>\n'
        f"<main>\n" + "\n".join(cards) + "\n</main>\n"
        f"<footer>Exported locally by SuperAI Chat Export Studio.</footer>\n"
        f"</body>\n</html>\n"
    )
    return {
        "format": "html",
        "filename": "transcript.html",
        "message_count": len(messages),
        "self_contained": True,
        "content": doc,
    }


def _export_csv(args: dict[str, Any]) -> dict[str, Any]:
    messages = _validate_messages(args.get("messages"))
    include_header = bool(args.get("include_header", True))
    sanitize = bool(args.get("sanitize_formulas", True))

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    fields = ["index", "role", "name", "timestamp", "channel", "content", "char_count"]
    if include_header:
        writer.writerow(fields)
    for msg in messages:
        writer.writerow([
            msg["index"],
            _csv_safe(msg["role"], sanitize),
            _csv_safe(msg["name"], sanitize),
            _csv_safe(msg["timestamp"], sanitize),
            _csv_safe(msg["channel"], sanitize),
            _csv_safe(msg["content"], sanitize),
            len(msg["content"]),
        ])
    return {
        "format": "csv",
        "filename": "transcript.csv",
        "message_count": len(messages),
        "sanitized_formulas": sanitize,
        "content": buf.getvalue(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "export_markdown":
            return {"ok": True, "result": _export_markdown(args)}
        if tool_name == "export_html":
            return {"ok": True, "result": _export_html(args)}
        if tool_name == "export_csv":
            return {"ok": True, "result": _export_csv(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Export Studio MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(parsed.tool, arguments)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
