"""Changelog to Bilingual Release Blog Studio (变更日志转双语发版博客工坊).

Pure Python 3.12 standard-library plugin providing:
- Bilingual EN/ZH release blog Markdown compilation from structured notes
- Character-budgeted social announcement thread generation
- Zero-CDN self-contained HTML release post rendering with highlight cards
- Release draft completeness scoring and migration-callout checks
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-release-blog-draft"
_DEFAULT_DOCS_URL = "https://docs.example.com/releases"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_release_blog",
        "description": "Compile structured release notes into a bilingual EN/ZH blog draft in Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release": {"type": "object"},
                "language": {"type": "string", "enum": ["bilingual", "en", "zh"], "default": "bilingual"},
            },
            "required": ["release"],
        },
    },
    {
        "name": "build_social_thread",
        "description": "Generate character-capped social announcement thread posts from a release.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release": {"type": "object"},
                "max_chars": {"type": "integer", "default": 280},
                "language": {"type": "string", "enum": ["en", "zh"], "default": "en"},
            },
            "required": ["release"],
        },
    },
    {
        "name": "render_release_blog_html",
        "description": "Render a zero-CDN self-contained HTML release blog article.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release": {"type": "object"},
            },
            "required": ["release"],
        },
    },
    {
        "name": "score_release_draft",
        "description": "Score release draft completeness, highlights, and breaking-change migration notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release": {"type": "object"},
            },
            "required": ["release"],
        },
    },
]


def _str_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(x).strip() for x in raw if str(x).strip()]


def _safe_url(raw: str | None) -> str:
    cand = (raw or "").strip()
    if cand.startswith(("https://", "http://")):
        return cand
    return _DEFAULT_DOCS_URL


def build_release_blog(release: dict[str, Any], language: str = "bilingual") -> dict[str, Any]:
    """Compile structured release metadata into a polished Markdown blog draft."""
    if not isinstance(release, dict):
        raise ValueError("release must be a dict")
    if language not in ("bilingual", "en", "zh"):
        raise ValueError(f"Unsupported language: {language}")

    product = str(release.get("product", "Product")).strip() or "Product"
    version = str(release.get("version", "1.0.0")).strip() or "1.0.0"
    rel_date = str(release.get("date", "2026-12-26")).strip()
    docs_url = _safe_url(release.get("docs_url"))
    highlights = _str_list(release.get("highlights"))
    added = _str_list(release.get("added"))
    changed = _str_list(release.get("changed"))
    fixed = _str_list(release.get("fixed"))
    breaking = _str_list(release.get("breaking"))
    migration = str(release.get("migration_note", "")).strip()

    if language == "en":
        title = f"{product} {version} Release Notes"
    elif language == "zh":
        title = f"{product} {version} 版本发布说明"
    else:
        title = f"{product} {version} Release Notes / 版本发布说明"

    lines = [f"# {title}", "", f"> Released on `{rel_date}` · Docs: {docs_url}", ""]

    if highlights:
        hdr = "Highlights" if language == "en" else ("核心亮点" if language == "zh" else "Highlights / 核心亮点")
        lines.extend([f"## {hdr}", ""])
        for h in highlights:
            lines.append(f"- **{h}**")
        lines.append("")

    if breaking:
        hdr = "Breaking Changes & Migration" if language == "en" else ("破坏性变更与迁移" if language == "zh" else "Breaking Changes / 破坏性变更与迁移")
        lines.extend([f"## {hdr}", ""])
        if migration:
            lines.extend([f"> {migration}", ""])
        for b in breaking:
            lines.append(f"- {b}")
        lines.append("")

    for key, items, en_lbl, zh_lbl in (
        ("added", added, "New Features", "新增功能"),
        ("changed", changed, "Improvements", "优化改进"),
        ("fixed", fixed, "Bug Fixes", "问题修复"),
    ):
        del key
        if not items:
            continue
        hdr = en_lbl if language == "en" else (zh_lbl if language == "zh" else f"{en_lbl} / {zh_lbl}")
        lines.extend([f"## {hdr}", ""])
        for it in items:
            lines.append(f"- {it}")
        lines.append("")

    cta = (
        f"Upgrade today and explore the full changelog at {docs_url}."
        if language == "en"
        else (f"立即升级并在 {docs_url} 查看完整文档。" if language == "zh" else f"Upgrade today / 立即升级：{docs_url}")
    )
    lines.append(cta)

    return {
        "product": product,
        "version": version,
        "language": language,
        "has_breaking": bool(breaking),
        "markdown": "\n".join(lines).strip(),
    }


def build_social_thread(
    release: dict[str, Any],
    max_chars: int = 280,
    language: str = "en",
) -> dict[str, Any]:
    """Generate character-budgeted social announcement thread posts."""
    if max_chars < 60:
        raise ValueError("max_chars must be at least 60")
    if language not in ("en", "zh"):
        raise ValueError(f"Unsupported language: {language}")

    product = str(release.get("product", "Product")).strip()
    version = str(release.get("version", "1.0.0")).strip()
    docs_url = _safe_url(release.get("docs_url"))
    highlights = _str_list(release.get("highlights")) or _str_list(release.get("added"))[:3]
    breaking = _str_list(release.get("breaking"))

    raw_posts: list[str] = []
    if language == "en":
        raw_posts.append(f"{product} {version} is live! Here is what is new in this release:")
        for idx, h in enumerate(highlights, start=1):
            raw_posts.append(f"Highlight {idx}: {h}")
        if breaking:
            raw_posts.append(f"Heads-up: {len(breaking)} breaking change(s). Review migration steps before upgrading.")
        raw_posts.append(f"Read the full notes: {docs_url}")
    else:
        raw_posts.append(f"{product} {version} 正式发布！本次核心更新如下：")
        for idx, h in enumerate(highlights, start=1):
            raw_posts.append(f"亮点 {idx}：{h}")
        if breaking:
            raw_posts.append(f"升级提醒：包含 {len(breaking)} 项破坏性变更，请先核对迁移说明。")
        raw_posts.append(f"完整发布说明：{docs_url}")

    posts: list[str] = []
    total = len(raw_posts)
    for idx, body in enumerate(raw_posts, start=1):
        prefix = f"[{idx}/{total}] "
        limit = max_chars - len(prefix)
        trimmed = body if len(body) <= limit else (body[: max(0, limit - 3)].rstrip() + "...")
        posts.append(prefix + trimmed)

    return {
        "language": language,
        "max_chars": max_chars,
        "post_count": len(posts),
        "posts": posts,
    }


def render_release_blog_html(release: dict[str, Any]) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML release blog article."""
    product = str(release.get("product", "Product")).strip()
    version = str(release.get("version", "1.0.0")).strip()
    rel_date = str(release.get("date", "2026-12-26")).strip()
    docs_url = _safe_url(release.get("docs_url"))
    highlights = _str_list(release.get("highlights"))
    added = _str_list(release.get("added"))
    changed = _str_list(release.get("changed"))
    fixed = _str_list(release.get("fixed"))
    breaking = _str_list(release.get("breaking"))
    migration = str(release.get("migration_note", "")).strip()

    title = f"{product} {version} Release"
    safe_title = html.escape(title)
    cards_html = "".join(f'<div class="card">{html.escape(h)}</div>' for h in highlights)
    highlights_sec = f'<section><h2>Highlights / 核心亮点</h2><div class="cards">{cards_html}</div></section>' if highlights else ""

    breaking_sec = ""
    if breaking:
        b_li = "".join(f"<li>{html.escape(b)}</li>" for b in breaking)
        mig_p = f'<p class="mig">{html.escape(migration)}</p>' if migration else ""
        breaking_sec = f'<section class="alert"><h2>Breaking Changes / 破坏性变更</h2>{mig_p}<ul>{b_li}</ul></section>'

    sections = []
    for lbl, items in (("New Features / 新增功能", added), ("Improvements / 优化改进", changed), ("Bug Fixes / 问题修复", fixed)):
        if items:
            li = "".join(f"<li>{html.escape(it)}</li>" for it in items)
            sections.append(f"<section><h2>{html.escape(lbl)}</h2><ul>{li}</ul></section>")

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 32px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; line-height: 1.65; }
    article { max-width: 820px; margin: 0 auto; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 34px 40px; }
    h1 { margin: 0 0 6px 0; font-size: 1.9rem; color: #163a5f; }
    .meta { color: #64748b; font-size: 0.9rem; margin-bottom: 22px; }
    h2 { margin: 22px 0 10px 0; font-size: 1.2rem; color: #1e293b; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
    .card { background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 12px 14px; font-weight: 600; color: #1e3a8a; }
    .alert { background: #fef2f2; border: 1px solid #fca5a5; border-radius: 8px; padding: 12px 18px; margin-top: 18px; }
    .mig { font-weight: 600; color: #991b1b; }
    footer { margin-top: 24px; padding-top: 12px; border-top: 1px solid #e2e8f0; font-size: 0.88rem; color: #475569; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><article>"
        f"<h1>{safe_title}</h1>"
        f'<div class="meta">Released {html.escape(rel_date)}</div>'
        f"{highlights_sec}{breaking_sec}{''.join(sections)}"
        f'<footer>Full documentation: <a href="{html.escape(docs_url, quote=True)}">{html.escape(docs_url)}</a></footer>'
        "</article></body></html>"
    )
    return {"title": title, "html_bytes": len(doc.encode("utf-8")), "html": doc}


def score_release_draft(release: dict[str, Any]) -> dict[str, Any]:
    """Audit completeness of a release announcement draft."""
    if not isinstance(release, dict):
        raise ValueError("release must be a dict")
    score = 0
    gaps: list[str] = []

    if str(release.get("product", "")).strip() and str(release.get("version", "")).strip():
        score += 20
    else:
        gaps.append("Specify both 'product' and 'version'.")

    if str(release.get("date", "")).strip():
        score += 10
    else:
        gaps.append("Include a release 'date'.")

    highlights = _str_list(release.get("highlights"))
    if highlights:
        score += 25
    else:
        gaps.append("Add at least one customer-facing highlight.")

    if _str_list(release.get("added")) or _str_list(release.get("changed")) or _str_list(release.get("fixed")):
        score += 20
    else:
        gaps.append("List added, changed, or fixed items.")

    breaking = _str_list(release.get("breaking"))
    if breaking and not str(release.get("migration_note", "")).strip():
        gaps.append("Breaking changes present without a 'migration_note'.")
    else:
        score += 15

    if str(release.get("docs_url", "")).startswith(("https://", "http://")):
        score += 10
    else:
        gaps.append("Add a valid 'docs_url' link.")

    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {"score": score, "grade": grade, "gap_count": len(gaps), "gaps": gaps}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "build_release_blog":
        return build_release_blog(release=args.get("release", {}), language=args.get("language", "bilingual"))
    if name == "build_social_thread":
        return build_social_thread(
            release=args.get("release", {}),
            max_chars=int(args.get("max_chars", 280)),
            language=args.get("language", "en"),
        )
    if name == "render_release_blog_html":
        return render_release_blog_html(release=args.get("release", {}))
    if name == "score_release_draft":
        return score_release_draft(release=args.get("release", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Changelog to Bilingual Release Blog Studio CLI")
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
