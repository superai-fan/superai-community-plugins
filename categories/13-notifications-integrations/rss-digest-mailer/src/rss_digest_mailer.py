#!/usr/bin/env python3
"""RSS Digest Mailer - aggregator, scorer, dedup, self-contained HTML/text draft renderer."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rss-digest-mailer"

TOKEN_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "deduplicate_items",
        "description": "Deduplicate feed/update items by title similarity and canonical fingerprint.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "minimum": 0.1, "maximum": 1.0},
            },
        },
    },
    {
        "name": "build_digest",
        "description": "Deduplicate, score relevance, and group feed items by topic.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "maximum": 50},
                "similarity_threshold": {"type": "number", "minimum": 0.1, "maximum": 1.0},
                "reference_time": {"type": "string"},
            },
        },
    },
    {
        "name": "render_digest_draft",
        "description": "Render a bilingual self-contained HTML (no external links or scripts) and plain-text email digest draft.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "items": {"type": "array", "items": {"type": "object"}},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "max_per_topic": {"type": "integer", "minimum": 1, "maximum": 50},
                "reference_time": {"type": "string"},
            },
        },
    },
]


def _tokenize(text: str) -> set[str]:
    return {tok for tok in TOKEN_RE.findall(text.lower()) if len(tok) >= 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union)


def _norm_title(text: str) -> str:
    return " ".join(TOKEN_RE.findall(text.lower()))


def _parse_iso(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def _score_item(
    item: dict[str, Any],
    keywords: list[str],
    ref_time: dt.datetime,
) -> float:
    title = str(item.get("title", ""))
    summary = str(item.get("summary", ""))
    topic = str(item.get("topic", ""))
    haystack = f"{title} {summary} {topic}".lower()

    score = 1.0
    if item.get("priority") == "high":
        score += 3.0
    elif item.get("priority") == "medium":
        score += 1.0

    for kw in keywords:
        kw_clean = kw.strip().lower()
        if not kw_clean:
            continue
        if kw_clean in title.lower():
            score += 2.5
        elif kw_clean in haystack:
            score += 1.0

    pub = _parse_iso(str(item.get("published_at", ""))) if item.get("published_at") else None
    if pub is not None:
        age_hours = max(0.0, (ref_time - pub).total_seconds() / 3600.0)
        if age_hours <= 24:
            score += 2.0
        elif age_hours <= 72:
            score += 1.2
        elif age_hours <= 168:
            score += 0.5

    return round(score, 2)


def deduplicate_items(arguments: dict[str, Any]) -> dict[str, Any]:
    items = arguments.get("items")
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    threshold = float(arguments.get("similarity_threshold", 0.72))
    if not (0.1 <= threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    kept: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    kept_tokens: list[set[str]] = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        explicit_id = str(item.get("id", "")).strip()
        fp_src = explicit_id or _norm_title(title)
        fp = hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:16]
        tokens = _tokenize(title)

        dup_reason = ""
        if fp in seen_ids:
            dup_reason = "exact_fingerprint"
        else:
            for prev_tok in kept_tokens:
                if _jaccard(tokens, prev_tok) >= threshold:
                    dup_reason = "title_similarity"
                    break

        if dup_reason:
            removed.append({"index": idx, "title": title, "reason": dup_reason})
            continue

        seen_ids.add(fp)
        kept_tokens.append(tokens)
        kept.append({**item, "fingerprint": fp})

    return {
        "input_count": len(items),
        "kept_count": len(kept),
        "removed_count": len(removed),
        "items": kept,
        "duplicates": removed,
    }


def build_digest(arguments: dict[str, Any]) -> dict[str, Any]:
    dedup = deduplicate_items(arguments)
    keywords = [str(k) for k in (arguments.get("keywords") or [])]
    max_per_topic = int(arguments.get("max_per_topic", 10))
    if max_per_topic < 1:
        raise ValueError("max_per_topic must be >= 1")
    ref_time = _parse_iso(str(arguments.get("reference_time", ""))) or dt.datetime(
        2026, 12, 26, 12, 0, tzinfo=dt.timezone.utc
    )

    groups: dict[str, list[dict[str, Any]]] = {}
    for item in dedup["items"]:
        topic = str(item.get("topic") or "general").strip() or "general"
        scored = {
            "fingerprint": item["fingerprint"],
            "title": str(item.get("title", "")).strip(),
            "summary": str(item.get("summary", "")).strip(),
            "source": str(item.get("source", "feed")).strip(),
            "published_at": str(item.get("published_at", "")).strip(),
            "topic": topic,
            "score": _score_item(item, keywords, ref_time),
        }
        groups.setdefault(topic, []).append(scored)

    topic_sections: list[dict[str, Any]] = []
    for topic in sorted(groups.keys()):
        entries = sorted(groups[topic], key=lambda x: (-x["score"], x["title"]))[:max_per_topic]
        topic_sections.append({
            "topic": topic,
            "item_count": len(entries),
            "avg_score": round(sum(e["score"] for e in entries) / len(entries), 2),
            "items": entries,
        })

    return {
        "input_count": dedup["input_count"],
        "kept_count": dedup["kept_count"],
        "removed_count": dedup["removed_count"],
        "topic_count": len(topic_sections),
        "topics": topic_sections,
    }


def _slug_anchor(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "topic"


def render_digest_draft(arguments: dict[str, Any]) -> dict[str, Any]:
    digest = build_digest(arguments)
    title = str(arguments.get("title") or "SuperAI Feed Digest / 订阅摘要").strip()
    subtitle = str(
        arguments.get("subtitle")
        or f"Topics: {digest['topic_count']} | Items: {digest['kept_count']} (deduplicated {digest['removed_count']})"
    ).strip()

    esc_title = html.escape(title)
    esc_subtitle = html.escape(subtitle)

    toc_parts: list[str] = []
    section_parts: list[str] = []
    plain_lines: list[str] = [title, subtitle, "=" * 56, ""]

    for idx, sec in enumerate(digest["topics"], start=1):
        anchor = f"topic-{idx}-{_slug_anchor(sec['topic'])}"
        esc_topic = html.escape(sec["topic"])
        toc_parts.append(f'<li><a href="#{anchor}">{esc_topic} ({sec["item_count"]})</a></li>')
        plain_lines.append(f"[{sec['topic']}] ({sec['item_count']} items / 条)")

        item_html: list[str] = []
        for item in sec["items"]:
            e_title = html.escape(item["title"])
            e_sum = html.escape(item["summary"])
            e_src = html.escape(item["source"])
            e_pub = html.escape(item["published_at"])
            meta = f"Source / 来源: {e_src}" + (f" | {e_pub}" if e_pub else "") + f" | Score / 评分: {item['score']}"
            item_html.append(
                "<article style=\"padding:10px 12px;margin:8px 0;border-left:3px solid #2563eb;background:#f8fafc;\">"
                f"<div style=\"font-weight:600;color:#0f172a;\">{e_title}</div>"
                f"<div style=\"font-size:12px;color:#475569;margin:4px 0;\">{meta}</div>"
                f"<p style=\"margin:4px 0 0;color:#1e293b;font-size:14px;\">{e_sum}</p>"
                "</article>"
            )
            plain_lines.append(f"  - {item['title']} [score={item['score']}, source={item['source']}]")
            if item["summary"]:
                plain_lines.append(f"    {item['summary']}")

        section_parts.append(
            f"<section id=\"{anchor}\" style=\"margin-top:18px;\">"
            f"<h2 style=\"font-size:16px;color:#0f172a;border-bottom:1px solid #cbd5e1;padding-bottom:4px;\">{esc_topic}</h2>"
            + "".join(item_html)
            + "</section>"
        )
        plain_lines.append("")

    html_doc = (
        "<!DOCTYPE html>"
        "<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{esc_title}</title></head>"
        "<body style=\"font-family:system-ui,-apple-system,sans-serif;max-width:680px;margin:0 auto;padding:20px;color:#0f172a;background:#ffffff;\">"
        "<header style=\"border-bottom:2px solid #2563eb;padding-bottom:10px;\">"
        f"<h1 style=\"font-size:20px;margin:0 0 6px;\">{esc_title}</h1>"
        f"<p style=\"font-size:13px;color:#475569;margin:0;\">{esc_subtitle}</p>"
        "</header>"
        f"<nav style=\"margin:14px 0;\"><strong>Contents / 目录</strong><ul style=\"margin:6px 0;padding-left:18px;\">{''.join(toc_parts)}</ul></nav>"
        + "".join(section_parts)
        + "<footer style=\"margin-top:24px;padding-top:10px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;\">"
        "Generated offline by SuperAI RSS Digest Mailer (no external links or scripts)."
        "</footer></body></html>"
    )

    plain_lines.append("Generated offline by SuperAI RSS Digest Mailer.")
    return {
        "subject": title,
        "topic_count": digest["topic_count"],
        "item_count": digest["kept_count"],
        "removed_duplicates": digest["removed_count"],
        "html": html_doc,
        "plain_text": "\n".join(plain_lines),
        "self_contained": True,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "deduplicate_items":
            return {"ok": True, "result": deduplicate_items(arguments)}
        if tool_name == "build_digest":
            return {"ok": True, "result": build_digest(arguments)}
        if tool_name == "render_digest_draft":
            return {"ok": True, "result": render_digest_draft(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI RSS Digest Mailer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    result = handle_tool(args.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
