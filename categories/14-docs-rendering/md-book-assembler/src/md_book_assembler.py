"""Multi-Chapter Markdown Book Assembler (多章 Markdown 电子书组装器).

Pure Python 3.12 standard-library plugin providing:
- Chapter manifest assembly with numbering, anchor extraction, and bilingual reading time
- Cross-chapter link, anchor, duplicate-slug, and unsafe-scheme checking
- Code-safe glossary auto-linking and glossary appendix generation
- Zero-CDN single-file HTML5 book rendering with sidebar TOC and print styles
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-book-assembler"

_THEMES: dict[str, dict[str, str]] = {
    "light": {"bg": "#ffffff", "sidebar": "#f8fafc", "text": "#0f172a", "muted": "#64748b", "accent": "#1d4ed8", "border": "#cbd5e1", "code_bg": "#f1f5f9"},
    "sepia": {"bg": "#fbf5e6", "sidebar": "#f2e8cf", "text": "#3c2f23", "muted": "#6c584c", "accent": "#8d4925", "border": "#d6c7ae", "code_bg": "#efe4ca"},
    "dark": {"bg": "#0f172a", "sidebar": "#111827", "text": "#e2e8f0", "muted": "#94a3b8", "accent": "#38bdf8", "border": "#334155", "code_bg": "#1e293b"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assemble_book_manifest",
        "description": "Assemble chapters with numbering, anchor index, and reading-time estimates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Untitled Book"},
                "author": {"type": "string", "default": ""},
                "chapters": {"type": "array", "items": {"type": "object"}},
                "en_wpm": {"type": "number", "default": 220},
                "zh_cpm": {"type": "number", "default": 380},
            },
            "required": ["chapters"],
        },
    },
    {
        "name": "check_cross_chapter_links",
        "description": "Validate internal anchors, cross-chapter links, and URL safety across chapters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {"type": "array", "items": {"type": "object"}},
                "glossary_terms": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["chapters"],
        },
    },
    {
        "name": "apply_glossary_links",
        "description": "Auto-link first occurrence of glossary terms per chapter (skipping code and links).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {"type": "array", "items": {"type": "object"}},
                "glossary": {"type": "array", "items": {"type": "object"}},
                "once_per_chapter": {"type": "boolean", "default": True},
            },
            "required": ["chapters", "glossary"],
        },
    },
    {
        "name": "render_single_file_html_book",
        "description": "Render a zero-CDN single-file HTML5 book with sidebar TOC and print rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Untitled Book"},
                "author": {"type": "string", "default": ""},
                "chapters": {"type": "array", "items": {"type": "object"}},
                "glossary": {"type": "array", "items": {"type": "object"}},
                "theme": {"type": "string", "enum": ["light", "sepia", "dark"], "default": "light"},
                "auto_link_glossary": {"type": "boolean", "default": True},
            },
            "required": ["chapters"],
        },
    },
]


def _slugify(text: str, fallback: str = "section") -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-")
    return slug or fallback


def _safe_url(raw: str) -> str:
    cand = raw.strip()
    low = cand.lower()
    if low.startswith(("https://", "http://", "#", "/", "./", "../")):
        return cand
    if ":" in cand.split("/", 1)[0]:
        return "#"
    return cand


def _count_units(markdown: str) -> tuple[int, int]:
    cleaned = re.sub(r"```.*?```", " ", markdown, flags=re.DOTALL)
    cleaned = re.sub(r"`[^`]+`", " ", cleaned)
    zh = len(re.findall(r"[\u4e00-\u9fff]", cleaned))
    en = len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", re.sub(r"[\u4e00-\u9fff]", " ", cleaned)))
    return zh, en


def _extract_anchors(markdown: str) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    in_fence = False
    for line in markdown.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if m:
            title = m.group(2).strip()
            anchors.append({"level": len(m.group(1)), "title": title, "slug": _slugify(title)})
    return anchors


def assemble_book_manifest(
    chapters: list[dict[str, Any]],
    title: str = "Untitled Book",
    author: str = "",
    en_wpm: float = 220.0,
    zh_cpm: float = 380.0,
) -> dict[str, Any]:
    """Assemble ordered chapters with numbering, anchors, and reading-time metrics."""
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("chapters must be a non-empty list")
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be positive")

    seen_ids: set[str] = set()
    assembled: list[dict[str, Any]] = []
    total_zh = 0
    total_en = 0
    total_minutes = 0.0

    for idx, ch in enumerate(chapters, start=1):
        cid = str(ch.get("id") or f"ch-{idx:02d}").strip()
        if cid in seen_ids:
            raise ValueError(f"Duplicate chapter id: {cid}")
        seen_ids.add(cid)

        ctitle = str(ch.get("title") or f"Chapter {idx}").strip()
        md = str(ch.get("markdown", ""))
        part = str(ch.get("part", "")).strip()
        filename = str(ch.get("filename") or f"{cid}.md").strip()
        zh, en = _count_units(md)
        minutes = max(0.5, (zh / zh_cpm) + (en / en_wpm))
        anchors = _extract_anchors(md)

        total_zh += zh
        total_en += en
        total_minutes += minutes
        assembled.append(
            {
                "number": idx,
                "id": cid,
                "filename": filename,
                "part": part,
                "title": ctitle,
                "anchor": _slugify(f"{cid}-{ctitle}", cid),
                "zh_chars": zh,
                "en_words": en,
                "reading_minutes": round(minutes, 1),
                "headings": anchors,
                "markdown": md,
            }
        )

    return {
        "title": title,
        "author": author,
        "chapter_count": len(assembled),
        "total_zh_chars": total_zh,
        "total_en_words": total_en,
        "total_reading_minutes": math.ceil(total_minutes),
        "chapters": assembled,
    }


def check_cross_chapter_links(
    chapters: list[dict[str, Any]],
    glossary_terms: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audit internal anchor links, cross-chapter references, and unsafe URLs."""
    if not isinstance(chapters, list):
        raise ValueError("chapters must be a list")

    chapter_anchors: dict[str, set[str]] = {}
    file_to_id: dict[str, str] = {}
    global_anchors: set[str] = set()
    duplicate_anchors: list[str] = []

    for idx, ch in enumerate(chapters, start=1):
        cid = str(ch.get("id") or f"ch-{idx:02d}").strip()
        fname = str(ch.get("filename") or f"{cid}.md").strip().lower()
        file_to_id[fname] = cid
        file_to_id[cid.lower()] = cid
        file_to_id[f"{cid.lower()}.md"] = cid

        local: set[str] = {_slugify(str(ch.get("title", cid)))}
        for a in _extract_anchors(str(ch.get("markdown", ""))):
            slug = a["slug"]
            if slug in local:
                duplicate_anchors.append(f"{cid}#{slug}")
            local.add(slug)
        chapter_anchors[cid] = local
        global_anchors.update(local)

    glossary_anchors = {f"glossary-{_slugify(str(g.get('term', '')))}" for g in (glossary_terms or []) if g.get("term")}
    global_anchors.update(glossary_anchors)

    broken: list[dict[str, str]] = []
    unsafe: list[dict[str, str]] = []
    checked = 0

    for idx, ch in enumerate(chapters, start=1):
        cid = str(ch.get("id") or f"ch-{idx:02d}").strip()
        md = str(ch.get("markdown", ""))
        in_fence = False
        for line in md.splitlines():
            s = line.strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            line_no_code = re.sub(r"`[^`]+`", "", line)
            for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", line_no_code):
                target = m.group(1).strip()
                checked += 1
                low = target.lower()
                if low.startswith(("javascript:", "data:", "vbscript:")):
                    unsafe.append({"source": cid, "target": target, "reason": "Unsafe URL scheme"})
                    continue
                if low.startswith(("http://", "https://")):
                    continue
                if target.startswith("#"):
                    frag = target[1:].lower()
                    if frag not in chapter_anchors[cid] and frag not in global_anchors:
                        broken.append({"source": cid, "target": target, "reason": "Anchor not found"})
                    continue
                path_part, _, frag = target.partition("#")
                key = path_part.lstrip("./").lower()
                target_cid = file_to_id.get(key)
                if not target_cid:
                    broken.append({"source": cid, "target": target, "reason": "Target chapter not found"})
                elif frag and frag.lower() not in chapter_anchors[target_cid] and frag.lower() not in glossary_anchors:
                    broken.append({"source": cid, "target": target, "reason": f"Anchor '#{frag}' missing in {target_cid}"})

    return {
        "valid": len(broken) == 0 and len(unsafe) == 0,
        "links_checked": checked,
        "broken_links": broken,
        "unsafe_links": unsafe,
        "duplicate_anchors": sorted(set(duplicate_anchors)),
    }


def apply_glossary_links(
    chapters: list[dict[str, Any]],
    glossary: list[dict[str, Any]],
    once_per_chapter: bool = True,
) -> dict[str, Any]:
    """Auto-link glossary terms in prose (skipping code, headings, and existing links)."""
    if not isinstance(chapters, list) or not isinstance(glossary, list):
        raise ValueError("chapters and glossary must be lists")

    terms = sorted(
        [
            {
                "term": str(g.get("term", "")).strip(),
                "definition": str(g.get("definition", "")).strip(),
                "anchor": f"glossary-{_slugify(str(g.get('term', '')).strip())}",
            }
            for g in glossary
            if str(g.get("term", "")).strip()
        ],
        key=lambda x: len(x["term"]),
        reverse=True,
    )

    updated_chapters: list[dict[str, Any]] = []
    total_links = 0

    for ch in chapters:
        md = str(ch.get("markdown", ""))
        linked_in_chapter: set[str] = set()
        out_lines: list[str] = []
        in_fence = False
        chapter_links = 0

        for line in md.splitlines():
            s = line.strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                out_lines.append(line)
                continue
            if in_fence or s.startswith("#"):
                out_lines.append(line)
                continue

            # Split line into protected segments (inline code / existing md links) and prose.
            segments = re.split(r"(`[^`]+`|\[[^\]]+\]\([^)]+\))", line)
            new_segments: list[str] = []
            for seg in segments:
                if not seg or seg.startswith("`") or (seg.startswith("[") and "](" in seg):
                    new_segments.append(seg)
                    continue
                prose = seg
                for t in terms:
                    term_txt = t["term"]
                    if once_per_chapter and term_txt in linked_in_chapter:
                        continue
                    is_ascii = all(ord(c) < 128 for c in term_txt)
                    pat = (r"\b" + re.escape(term_txt) + r"\b") if is_ascii else re.escape(term_txt)
                    count = 1 if once_per_chapter else 0
                    new_prose, n = re.subn(
                        pat,
                        lambda m, anc=t["anchor"]: f"[{m.group(0)}](#{anc})",
                        prose,
                        count=count,
                        flags=re.IGNORECASE if is_ascii else 0,
                    )
                    if n > 0:
                        prose = new_prose
                        linked_in_chapter.add(term_txt)
                        chapter_links += n
                new_segments.append(prose)
            out_lines.append("".join(new_segments))

        total_links += chapter_links
        new_ch = dict(ch)
        new_ch["markdown"] = "\n".join(out_lines)
        new_ch["glossary_links_added"] = chapter_links
        updated_chapters.append(new_ch)

    appendix_lines = ["# Glossary", ""]
    for t in sorted(terms, key=lambda x: x["term"].lower()):
        appendix_lines.append(f"## {t['term']}")
        appendix_lines.append(t["definition"] or "No definition provided.")
        appendix_lines.append("")

    return {
        "total_links_added": total_links,
        "term_count": len(terms),
        "chapters": updated_chapters,
        "glossary_markdown": "\n".join(appendix_lines).strip(),
    }


def _inline_md_to_html(text: str) -> str:
    esc = html.escape(text)
    esc = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc)

    def _repl(match: re.Match[str]) -> str:
        lbl = match.group(1)
        href = _safe_url(html.unescape(match.group(2)))
        return f'<a href="{html.escape(href, quote=True)}">{lbl}</a>'

    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _repl, esc)


def _md_to_html_block(markdown: str) -> str:
    out: list[str] = []
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith("```") or s.startswith("~~~"):
            fence = s[:3]
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if m_h:
            lv = min(6, len(m_h.group(1)) + 1)
            text = m_h.group(2).strip()
            slug = _slugify(text)
            out.append(f'<h{lv} id="{html.escape(slug)}">{_inline_md_to_html(text)}</h{lv}>')
            i += 1
            continue
        if re.match(r"^[-*+]\s+", s):
            items: list[str] = []
            while i < len(lines) and re.match(r"^[-*+]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*+]\s+", "", lines[i].strip()))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline_md_to_html(it)}</li>" for it in items) + "</ul>")
            continue
        out.append(f"<p>{_inline_md_to_html(s)}</p>")
        i += 1
    return "\n".join(out)


def render_single_file_html_book(
    chapters: list[dict[str, Any]],
    title: str = "Untitled Book",
    author: str = "",
    glossary: list[dict[str, Any]] | None = None,
    theme: str = "light",
    auto_link_glossary: bool = True,
) -> dict[str, Any]:
    """Render a zero-CDN single-file HTML5 book with sidebar TOC and print styles."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]

    working_chapters = chapters
    if auto_link_glossary and glossary:
        working_chapters = apply_glossary_links(chapters, glossary)["chapters"]

    manifest = assemble_book_manifest(working_chapters, title=title, author=author)
    toc_links: list[str] = []
    body_sections: list[str] = []

    for ch in manifest["chapters"]:
        toc_links.append(
            f'<li><a href="#{html.escape(ch["anchor"])}">'
            f'<span class="ch-num">{ch["number"]}.</span> {html.escape(ch["title"])}</a> '
            f'<span class="rt">{ch["reading_minutes"]}m</span></li>'
        )
        body_sections.append(
            f'<article class="chapter" id="{html.escape(ch["anchor"])}">'
            f'<div class="ch-meta">Chapter {ch["number"]} &middot; ~{ch["reading_minutes"]} min read</div>'
            f'<h1>{ch["number"]}. {html.escape(ch["title"])}</h1>'
            f'{_md_to_html_block(ch["markdown"])}'
            "</article>"
        )

    if glossary:
        toc_links.append('<li><a href="#glossary"><span class="ch-num">A.</span> Glossary</a></li>')
        g_items = "".join(
            f'<dt id="glossary-{html.escape(_slugify(str(g.get("term", ""))))}">{html.escape(str(g.get("term", "")))}</dt>'
            f'<dd>{html.escape(str(g.get("definition", "")))}</dd>'
            for g in sorted(glossary, key=lambda x: str(x.get("term", "")).lower())
            if str(g.get("term", "")).strip()
        )
        body_sections.append(f'<article class="chapter" id="glossary"><h1>Glossary</h1><dl>{g_items}</dl></article>')

    css = f"""
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; display: flex; background: {pal['bg']}; color: {pal['text']}; font-family: "Georgia", "PingFang SC", "Microsoft YaHei", serif; line-height: 1.75; }}
    nav.sidebar {{ width: 280px; background: {pal['sidebar']}; border-right: 1px solid {pal['border']}; padding: 24px 18px; position: sticky; top: 0; height: 100vh; overflow-y: auto; font-family: "Segoe UI", "PingFang SC", sans-serif; }}
    nav h2 {{ font-size: 1.1rem; margin: 0 0 4px 0; color: {pal['accent']}; }}
    .book-sub {{ font-size: 0.85rem; color: {pal['muted']}; margin-bottom: 16px; }}
    nav ul {{ list-style: none; padding: 0; margin: 0; }}
    nav li {{ margin: 8px 0; display: flex; justify-content: space-between; gap: 6px; font-size: 0.9rem; }}
    nav a {{ color: {pal['text']}; text-decoration: none; }}
    .ch-num {{ color: {pal['accent']}; font-weight: 700; }}
    .rt {{ color: {pal['muted']}; font-size: 0.78rem; white-space: nowrap; }}
    main {{ flex: 1; max-width: 820px; padding: 36px 48px; margin: 0 auto; }}
    .chapter {{ margin-bottom: 56px; page-break-after: always; }}
    .ch-meta {{ font-family: "Segoe UI", sans-serif; font-size: 0.82rem; color: {pal['muted']}; text-transform: uppercase; letter-spacing: 0.05em; }}
    h1 {{ color: {pal['accent']}; border-bottom: 1px solid {pal['border']}; padding-bottom: 8px; }}
    pre {{ background: {pal['code_bg']}; border: 1px solid {pal['border']}; padding: 14px; border-radius: 6px; overflow-x: auto; font-size: 0.88rem; }}
    code {{ background: {pal['code_bg']}; padding: 1px 4px; border-radius: 3px; font-family: Consolas, Menlo, monospace; }}
    pre code {{ background: transparent; padding: 0; }}
    dt {{ font-weight: 700; color: {pal['accent']}; margin-top: 12px; }}
    dd {{ margin-left: 16px; }}
    @media print {{ nav.sidebar {{ display: none; }} main {{ max-width: none; padding: 0; }} }}
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        f"<style>{css}</style></head><body>"
        f'<nav class="sidebar"><h2>{html.escape(title)}</h2>'
        f'<div class="book-sub">{html.escape(author)} &middot; ~{manifest["total_reading_minutes"]} min</div>'
        f'<ul>{"".join(toc_links)}</ul></nav>'
        f'<main>{"".join(body_sections)}</main></body></html>'
    )
    return {
        "title": title,
        "theme": theme,
        "chapter_count": manifest["chapter_count"],
        "total_reading_minutes": manifest["total_reading_minutes"],
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "assemble_book_manifest":
        return assemble_book_manifest(
            chapters=args.get("chapters", []),
            title=args.get("title", "Untitled Book"),
            author=args.get("author", ""),
            en_wpm=float(args.get("en_wpm", 220.0)),
            zh_cpm=float(args.get("zh_cpm", 380.0)),
        )
    if name == "check_cross_chapter_links":
        return check_cross_chapter_links(
            chapters=args.get("chapters", []),
            glossary_terms=args.get("glossary_terms"),
        )
    if name == "apply_glossary_links":
        return apply_glossary_links(
            chapters=args.get("chapters", []),
            glossary=args.get("glossary", []),
            once_per_chapter=bool(args.get("once_per_chapter", True)),
        )
    if name == "render_single_file_html_book":
        return render_single_file_html_book(
            chapters=args.get("chapters", []),
            title=args.get("title", "Untitled Book"),
            author=args.get("author", ""),
            glossary=args.get("glossary"),
            theme=args.get("theme", "light"),
            auto_link_glossary=bool(args.get("auto_link_glossary", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Multi-Chapter Markdown Book Assembler CLI")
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
