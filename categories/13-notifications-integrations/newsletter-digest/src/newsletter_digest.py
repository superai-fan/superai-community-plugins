"""Multi-Topic Newsletter & Digest Assembler (superai-newsletter-digest).

Pure Python 3.12 standard-library module compiling curated multi-topic articles
into ranked bilingual digests with reading-time badges, inline-CSS zero-CDN
email HTML, Markdown, and plain-text fallbacks.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-newsletter-digest"
DEFAULT_UNSUBSCRIBE_URL = "https://status.example.test/newsletter/unsubscribe"
DEFAULT_WEB_URL = "https://docs.example.com/newsletter"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "curate_digest_topics",
        "description": "Deduplicate articles by URL/title, rank by priority/recency, cap per topic, and compute reading-time badges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "articles": {"type": "array", "items": {"type": "object"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "default": 5},
                "topic_order": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["articles"],
        },
    },
    {
        "name": "render_digest_html",
        "description": "Render an inline-CSS zero-CDN email HTML newsletter with dark-mode meta and unsubscribe footer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Weekly Digest"},
                "issue": {"type": "string", "default": "Issue #1"},
                "intro": {"type": "string", "default": ""},
                "articles": {"type": "array", "items": {"type": "object"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "default": 5},
                "unsubscribe_url": {"type": "string", "default": DEFAULT_UNSUBSCRIBE_URL},
                "web_url": {"type": "string", "default": DEFAULT_WEB_URL},
            },
            "required": ["articles"],
        },
    },
    {
        "name": "render_digest_text",
        "description": "Render Markdown and plain-text fallbacks for a curated multi-topic newsletter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Weekly Digest"},
                "issue": {"type": "string", "default": "Issue #1"},
                "intro": {"type": "string", "default": ""},
                "articles": {"type": "array", "items": {"type": "object"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "default": 5},
                "unsubscribe_url": {"type": "string", "default": DEFAULT_UNSUBSCRIBE_URL},
            },
            "required": ["articles"],
        },
    },
    {
        "name": "assemble_newsletter_bundle",
        "description": "Compile a complete newsletter bundle containing curated topics, inline-CSS HTML, Markdown, and plain text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Weekly Digest"},
                "issue": {"type": "string", "default": "Issue #1"},
                "intro": {"type": "string", "default": ""},
                "articles": {"type": "array", "items": {"type": "object"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "default": 5},
                "topic_order": {"type": "array", "items": {"type": "string"}, "default": []},
                "unsubscribe_url": {"type": "string", "default": DEFAULT_UNSUBSCRIBE_URL},
                "web_url": {"type": "string", "default": DEFAULT_WEB_URL},
            },
            "required": ["articles"],
        },
    },
]


def _validate_url(raw: str) -> str:
    url = str(raw or "").strip()
    low = url.lower()
    if not (low.startswith("https://") or low.startswith("http://")):
        raise ValueError(f"Unsupported URL scheme: {raw!r}; only https:// or http:// allowed")
    return url


def _estimate_read_minutes(summary: str, explicit_words: Any = None) -> int:
    if explicit_words is not None:
        words = max(0, int(explicit_words))
        return max(1, math.ceil(words / 220.0)) if words > 0 else 1
    cjk_chars = sum(1 for ch in summary if "\u4e00" <= ch <= "\u9fff")
    latin_words = len([w for w in summary.split() if any(ch.isascii() and ch.isalpha() for ch in w)])
    mins = (cjk_chars / 350.0) + (latin_words / 220.0)
    return max(1, math.ceil(mins))


def curate_digest_topics(
    articles: list[dict[str, Any]],
    max_per_topic: int = 5,
    topic_order: list[str] | None = None,
) -> dict[str, Any]:
    """Deduplicate, rank, group by topic, and attach reading-time badges."""
    if not isinstance(articles, list):
        raise ValueError("articles must be a list")
    cap = int(max_per_topic)
    if cap < 1:
        raise ValueError("max_per_topic must be >= 1")

    seen_keys: set[str] = set()
    duplicates_removed = 0
    grouped: dict[str, list[dict[str, Any]]] = {}

    for idx, raw in enumerate(articles):
        if not isinstance(raw, dict):
            raise ValueError(f"articles[{idx}] must be an object")
        title = str(raw.get("title", "")).strip()
        if not title:
            raise ValueError(f"articles[{idx}].title must be non-empty")
        url = _validate_url(str(raw.get("url", "https://docs.example.com/item")))
        dedup_key = url.lower().rstrip("/")
        title_key = title.lower()
        if dedup_key in seen_keys or title_key in seen_keys:
            duplicates_removed += 1
            continue
        seen_keys.add(dedup_key)
        seen_keys.add(title_key)

        topic = str(raw.get("topic", "Highlights")).strip() or "Highlights"
        summary = str(raw.get("summary", "")).strip()
        priority = float(raw.get("priority", 1.0))
        read_min = int(raw["read_minutes"]) if raw.get("read_minutes") else _estimate_read_minutes(summary, raw.get("word_count"))
        grouped.setdefault(topic, []).append(
            {
                "title": title,
                "url": url,
                "topic": topic,
                "summary": summary,
                "author": str(raw.get("author", "")).strip(),
                "priority": priority,
                "read_minutes": read_min,
                "read_badge": f"{read_min} min read",
                "published_at": str(raw.get("published_at", "")).strip(),
            }
        )

    ordered_topics: list[str] = []
    for preferred in topic_order or []:
        t = str(preferred).strip()
        if t in grouped and t not in ordered_topics:
            ordered_topics.append(t)
    for t in sorted(grouped.keys()):
        if t not in ordered_topics:
            ordered_topics.append(t)

    sections: list[dict[str, Any]] = []
    total_selected = 0
    total_read_min = 0
    for topic in ordered_topics:
        items = sorted(grouped[topic], key=lambda a: (-a["priority"], a["published_at"], a["title"]))[:cap]
        total_selected += len(items)
        sec_read = sum(a["read_minutes"] for a in items)
        total_read_min += sec_read
        sections.append({"topic": topic, "item_count": len(items), "read_minutes": sec_read, "items": items})

    return {
        "input_article_count": len(articles),
        "selected_article_count": total_selected,
        "duplicates_removed": duplicates_removed,
        "topic_count": len(sections),
        "total_read_minutes": total_read_min,
        "sections": sections,
    }


def render_digest_html(
    articles: list[dict[str, Any]],
    title: str = "Weekly Digest",
    issue: str = "Issue #1",
    intro: str = "",
    max_per_topic: int = 5,
    topic_order: list[str] | None = None,
    unsubscribe_url: str = DEFAULT_UNSUBSCRIBE_URL,
    web_url: str = DEFAULT_WEB_URL,
) -> dict[str, Any]:
    """Render inline-CSS zero-CDN email HTML newsletter."""
    unsub = _validate_url(unsubscribe_url)
    web = _validate_url(web_url)
    curated = curate_digest_topics(articles, max_per_topic=max_per_topic, topic_order=topic_order)
    esc = html.escape

    body_parts: list[str] = []
    for sec in curated["sections"]:
        body_parts.append(
            f"<h2 style='margin:22px 0 10px;font-size:17px;color:#0f172a;border-bottom:2px solid #e2e8f0;padding-bottom:6px;'>"
            f"{esc(sec['topic'])}</h2>"
        )
        for item in sec["items"]:
            author_html = f" &middot; {esc(item['author'])}" if item["author"] else ""
            body_parts.append(
                f"<div style='margin:0 0 14px;padding:12px 14px;background:#ffffff;border:1px solid #e2e8f0;border-radius:8px;'>"
                f"<div style='margin-bottom:4px;'><a href='{esc(item['url'])}' style='color:#2563eb;font-weight:600;text-decoration:none;'>"
                f"{esc(item['title'])}</a></div>"
                f"<div style='font-size:12px;color:#64748b;margin-bottom:6px;'>"
                f"<span style='background:#e0f2fe;color:#0369a1;padding:1px 7px;border-radius:999px;'>{esc(item['read_badge'])}</span>"
                f"{author_html}</div>"
                f"<p style='margin:0;font-size:14px;color:#334155;line-height:1.5;'>{esc(item['summary'])}</p>"
                f"</div>"
            )

    intro_html = f"<p style='margin:0 0 16px;font-size:14px;color:#334155;line-height:1.6;'>{esc(intro)}</p>" if intro.strip() else ""
    doc = "\n".join(
        [
            "<!DOCTYPE html>",
            "<html lang='en'>",
            "<head>",
            "<meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            "<meta name='color-scheme' content='light dark'>",
            f"<title>{esc(title)} — {esc(issue)}</title>",
            "</head>",
            "<body style='margin:0;padding:24px;background:#f8fafc;font-family:system-ui,-apple-system,sans-serif;color:#0f172a;'>",
            "<table role='presentation' style='width:100%;max-width:640px;margin:0 auto;border-collapse:collapse;'>",
            "<tr><td>",
            f"<h1 style='margin:0 0 4px;font-size:22px;color:#0f172a;'>{esc(title)}</h1>",
            f"<div style='font-size:12px;color:#64748b;margin-bottom:16px;'>{esc(issue)} &middot; "
            f"{curated['selected_article_count']} stories &middot; ~{curated['total_read_minutes']} min total &middot; "
            f"<a href='{esc(web)}' style='color:#2563eb;text-decoration:none;'>View in browser</a></div>",
            intro_html,
            *body_parts,
            f"<div style='margin-top:24px;padding-top:12px;border-top:1px solid #cbd5e1;font-size:12px;color:#64748b;'>"
            f"You received this digest from {esc(title)}. "
            f"<a href='{esc(unsub)}' style='color:#2563eb;'>Unsubscribe</a></div>",
            "</td></tr></table>",
            "</body></html>",
        ]
    )
    return {
        "html_bytes": len(doc.encode("utf-8")),
        "zero_cdn": True,
        "selected_article_count": curated["selected_article_count"],
        "html": doc,
    }


def render_digest_text(
    articles: list[dict[str, Any]],
    title: str = "Weekly Digest",
    issue: str = "Issue #1",
    intro: str = "",
    max_per_topic: int = 5,
    topic_order: list[str] | None = None,
    unsubscribe_url: str = DEFAULT_UNSUBSCRIBE_URL,
) -> dict[str, Any]:
    """Render Markdown and plain-text digest fallbacks."""
    unsub = _validate_url(unsubscribe_url)
    curated = curate_digest_topics(articles, max_per_topic=max_per_topic, topic_order=topic_order)

    md_lines = [f"# {title} ({issue})", "", f"_{curated['selected_article_count']} stories · ~{curated['total_read_minutes']} min total_"]
    txt_lines = [f"{title} ({issue})", f"{curated['selected_article_count']} stories | ~{curated['total_read_minutes']} min total"]
    if intro.strip():
        md_lines.extend(["", intro.strip()])
        txt_lines.extend(["", intro.strip()])

    for sec in curated["sections"]:
        md_lines.extend(["", f"## {sec['topic']}"])
        txt_lines.extend(["", sec["topic"].upper()])
        for item in sec["items"]:
            md_lines.append(f"- [{item['title']}]({item['url']}) `{item['read_badge']}` — {item['summary']}")
            txt_lines.append(f"* {item['title']} [{item['read_badge']}]\n  {item['summary']}\n  {item['url']}")

    md_lines.extend(["", f"Unsubscribe: {unsub}"])
    txt_lines.extend(["", f"Unsubscribe: {unsub}"])

    return {
        "markdown": "\n".join(md_lines),
        "plain_text": "\n".join(txt_lines),
    }


def assemble_newsletter_bundle(
    articles: list[dict[str, Any]],
    title: str = "Weekly Digest",
    issue: str = "Issue #1",
    intro: str = "",
    max_per_topic: int = 5,
    topic_order: list[str] | None = None,
    unsubscribe_url: str = DEFAULT_UNSUBSCRIBE_URL,
    web_url: str = DEFAULT_WEB_URL,
) -> dict[str, Any]:
    """Compile curated topics, inline-CSS HTML, Markdown, and plain text."""
    curated = curate_digest_topics(articles, max_per_topic=max_per_topic, topic_order=topic_order)
    html_out = render_digest_html(
        articles=articles,
        title=title,
        issue=issue,
        intro=intro,
        max_per_topic=max_per_topic,
        topic_order=topic_order,
        unsubscribe_url=unsubscribe_url,
        web_url=web_url,
    )
    text_out = render_digest_text(
        articles=articles,
        title=title,
        issue=issue,
        intro=intro,
        max_per_topic=max_per_topic,
        topic_order=topic_order,
        unsubscribe_url=unsubscribe_url,
    )
    return {
        "title": title,
        "issue": issue,
        "curated": curated,
        "html_bytes": html_out["html_bytes"],
        "zero_cdn": True,
        "html": html_out["html"],
        "markdown": text_out["markdown"],
        "plain_text": text_out["plain_text"],
    }


TOOL_HANDLERS = {
    "curate_digest_topics": curate_digest_topics,
    "render_digest_html": render_digest_html,
    "render_digest_text": render_digest_text,
    "assemble_newsletter_bundle": assemble_newsletter_bundle,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Topic Newsletter & Digest Assembler CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
