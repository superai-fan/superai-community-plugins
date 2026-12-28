"""Support FAQ & Knowledge-Base Auditor (帮助中心 FAQ 与知识库结构审计器).

Pure Python 3.12 standard-library plugin providing:
- Markdown Q&A parsing with category tracking and anchor slugging
- Near-duplicate question clustering via Jaccard token/bigram similarity
- Dead internal cross-reference and thin-answer auditing
- Schema.org FAQPage JSON-LD synthesis and zero-CDN HTML <details> accordion rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-faq-kb-structurer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_faq_markdown",
        "description": "Parse Markdown FAQ/KB documents into structured Q&A entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_faq_kb",
        "description": "Cluster duplicate/near-duplicate questions, check thin answers, and audit #refs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "similarity_threshold": {"type": "number", "default": 0.55},
                "min_answer_units": {"type": "integer", "default": 5},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_faq_json_ld",
        "description": "Generate a Schema.org FAQPage JSON-LD payload from FAQ Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_faq_accordion_html",
        "description": "Render a zero-CDN script-free HTML <details> FAQ accordion page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string", "default": "Frequently Asked Questions"},
            },
            "required": ["markdown"],
        },
    },
]


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-") or "faq-item"


def _tokenize_for_sim(text: str) -> set[str]:
    low = text.lower()
    stops = {
        "the", "and", "for", "how", "can", "what", "are", "you", "your", "with",
        "does", "do", "is", "to", "my", "in", "on", "of", "it", "if", "or", "by", "at", "an", "as",
    }
    words = {w for w in re.findall(r"[a-z0-9]+", low) if len(w) >= 2 and w not in stops}
    zh_chars = re.findall(r"[\u4e00-\u9fff]", low)
    zh_bigrams = {"".join(zh_chars[i : i + 2]) for i in range(max(0, len(zh_chars) - 1))}
    return words | zh_bigrams


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _count_units(text: str) -> int:
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z0-9]+", re.sub(r"[\u4e00-\u9fff]", " ", text)))
    return zh + en


def parse_faq_markdown(markdown: str) -> dict[str, Any]:
    """Parse Markdown FAQ documents into categories, questions, answers, and anchors."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    category = "General"
    entries: list[dict[str, Any]] = []
    cur_q: str | None = None
    cur_ans: list[str] = []
    used_slugs: set[str] = set()
    category_slugs: set[str] = set()

    def _flush() -> None:
        nonlocal cur_q, cur_ans
        if cur_q is not None:
            ans_text = "\n".join(cur_ans).strip()
            base_slug = _slugify(cur_q)
            slug = base_slug
            suffix = 2
            while slug in used_slugs:
                slug = f"{base_slug}-{suffix}"
                suffix += 1
            used_slugs.add(slug)
            entries.append(
                {
                    "id": f"FAQ-{len(entries) + 1:03d}",
                    "category": category,
                    "question": cur_q,
                    "answer": ans_text,
                    "anchor": slug,
                    "answer_units": _count_units(ans_text),
                }
            )
            cur_q = None
            cur_ans = []

    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        m_h2 = re.match(r"^##\s+(.+?)\s*$", s)
        if m_h2:
            heading = m_h2.group(1).strip()
            if heading.lower().startswith(("q:", "q：", "question:")):
                _flush()
                cur_q = re.sub(r"^(?:q|question)[:：][ \t]*", "", heading, flags=re.IGNORECASE).strip()
            else:
                _flush()
                category = heading
                category_slugs.add(_slugify(heading))
            continue

        m_h3 = re.match(r"^###\s+(.+?)\s*$", s)
        if m_h3:
            _flush()
            qtext = m_h3.group(1).strip()
            cur_q = re.sub(r"^(?:q|question)[:：][ \t]*", "", qtext, flags=re.IGNORECASE).strip()
            continue

        m_q = re.match(r"^(?:\*\*|)?(?:Q|Question)[:：](?:\*\*|)?[ \t]*(.+)$", s, re.IGNORECASE)
        if m_q:
            _flush()
            cur_q = m_q.group(1).strip().strip("*")
            continue

        m_a = re.match(r"^(?:\*\*|)?(?:A|Answer)[:：](?:\*\*|)?[ \t]*(.+)$", s, re.IGNORECASE)
        if m_a and cur_q is not None:
            cur_ans.append(m_a.group(1).strip())
            continue

        if cur_q is not None:
            cur_ans.append(line)

    _flush()
    categories = list(dict.fromkeys(e["category"] for e in entries))
    return {
        "entry_count": len(entries),
        "category_count": len(categories),
        "categories": categories,
        "category_slugs": sorted(category_slugs),
        "entries": entries,
    }


def audit_faq_kb(
    markdown: str,
    similarity_threshold: float = 0.55,
    min_answer_units: int = 5,
) -> dict[str, Any]:
    """Cluster near-duplicate questions, flag thin answers, and check dead internal refs."""
    if not (0.1 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    parsed = parse_faq_markdown(markdown)
    entries = parsed["entries"]
    valid_anchors = {e["anchor"].lower() for e in entries} | set(parsed["category_slugs"])

    # Near-duplicate pairwise clustering
    token_sets = [_tokenize_for_sim(e["question"]) for e in entries]
    duplicate_pairs: list[dict[str, Any]] = []
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            sim = _jaccard(token_sets[i], token_sets[j])
            if sim >= similarity_threshold or entries[i]["question"].strip().lower() == entries[j]["question"].strip().lower():
                duplicate_pairs.append(
                    {
                        "left_id": entries[i]["id"],
                        "left_question": entries[i]["question"],
                        "right_id": entries[j]["id"],
                        "right_question": entries[j]["question"],
                        "similarity": round(sim, 3),
                    }
                )

    thin_answers = [
        {"id": e["id"], "question": e["question"], "answer_units": e["answer_units"]}
        for e in entries
        if e["answer_units"] < min_answer_units
    ]

    broken_refs: list[dict[str, str]] = []
    for e in entries:
        for m in re.finditer(r"\[[^\]]+\]\((#[^)]+)\)", e["answer"]):
            frag = m.group(1)[1:].strip().lower()
            if frag not in valid_anchors:
                broken_refs.append({"id": e["id"], "target": m.group(1)})

    healthy = not duplicate_pairs and not thin_answers and not broken_refs
    return {
        "healthy": healthy,
        "entry_count": len(entries),
        "duplicate_pair_count": len(duplicate_pairs),
        "thin_answer_count": len(thin_answers),
        "broken_ref_count": len(broken_refs),
        "duplicate_pairs": duplicate_pairs,
        "thin_answers": thin_answers,
        "broken_refs": broken_refs,
    }


def build_faq_json_ld(markdown: str) -> dict[str, Any]:
    """Generate a Schema.org FAQPage JSON-LD object from parsed FAQ entries."""
    parsed = parse_faq_markdown(markdown)
    main_entity = [
        {
            "@type": "Question",
            "name": e["question"],
            "acceptedAnswer": {
                "@type": "Answer",
                "text": e["answer"],
            },
        }
        for e in parsed["entries"]
    ]
    json_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": main_entity,
    }
    return {
        "entry_count": len(main_entity),
        "json_ld": json_ld,
        "json_ld_text": json.dumps(json_ld, ensure_ascii=False, indent=2),
    }


def render_faq_accordion_html(
    markdown: str,
    title: str = "Frequently Asked Questions",
) -> dict[str, Any]:
    """Render a zero-CDN, script-free HTML5 <details> accordion FAQ page."""
    parsed = parse_faq_markdown(markdown)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in parsed["entries"]:
        grouped[e["category"]].append(e)

    safe_title = html.escape(title)
    sections_html: list[str] = []
    for cat, items in grouped.items():
        details_html = "".join(
            f'<details class="faq-item" id="{html.escape(it["anchor"])}">'
            f'<summary>{html.escape(it["question"])}</summary>'
            f'<div class="ans">{html.escape(it["answer"])}</div>'
            "</details>"
            for it in items
        )
        sections_html.append(f'<section id="{html.escape(_slugify(cat))}"><h2>{html.escape(cat)}</h2>{details_html}</section>')

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 820px; margin: 0 auto; }
    h1 { margin: 0 0 8px 0; font-size: 1.7rem; color: #163a5f; }
    .meta { color: #64748b; font-size: 0.9rem; margin-bottom: 20px; }
    h2 { margin: 24px 0 10px 0; font-size: 1.2rem; color: #1e293b; border-bottom: 2px solid #cbd5e1; padding-bottom: 4px; }
    details.faq-item { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; margin-bottom: 10px; padding: 10px 14px; }
    details.faq-item summary { cursor: pointer; font-weight: 600; color: #0f172a; list-style: none; }
    details.faq-item[open] summary { color: #1d4ed8; margin-bottom: 8px; }
    .ans { color: #334155; line-height: 1.65; white-space: pre-wrap; font-size: 0.94rem; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        f'<div class="meta">{parsed["entry_count"]} Questions &middot; {parsed["category_count"]} Categories</div>'
        f"{''.join(sections_html)}</div></body></html>"
    )
    return {
        "entry_count": parsed["entry_count"],
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_faq_markdown":
        return parse_faq_markdown(markdown=args.get("markdown", ""))
    if name == "audit_faq_kb":
        return audit_faq_kb(
            markdown=args.get("markdown", ""),
            similarity_threshold=float(args.get("similarity_threshold", 0.55)),
            min_answer_units=int(args.get("min_answer_units", 5)),
        )
    if name == "build_faq_json_ld":
        return build_faq_json_ld(markdown=args.get("markdown", ""))
    if name == "render_faq_accordion_html":
        return render_faq_accordion_html(markdown=args.get("markdown", ""), title=args.get("title", "Frequently Asked Questions"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Support FAQ & Knowledge-Base Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
