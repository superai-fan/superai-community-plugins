"""Markdown Slide Deck Compiler (Markdown 演示文稿编译器).

Pure Python 3.12 standard-library plugin providing:
- Markdown deck parsing (frontmatter, --- separators, speaker notes, two-column splits)
- Zero-CDN self-contained HTML5 presentation rendering with themes & keyboard navigation
- Slide density, readability, and structure linting with 0-100 quality score
- Bilingual (CJK + English) talk-time estimation with target comparison
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-slide-deck-compiler"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f8fafc",
        "slide_bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#2563eb",
        "code_bg": "#f1f5f9",
        "border": "#cbd5e1",
    },
    "dark": {
        "bg": "#0b1120",
        "slide_bg": "#111827",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "accent": "#38bdf8",
        "code_bg": "#1e293b",
        "border": "#334155",
    },
    "corporate": {
        "bg": "#e9eef5",
        "slide_bg": "#ffffff",
        "text": "#162436",
        "muted": "#4a5d75",
        "accent": "#163a5f",
        "code_bg": "#f4f7fb",
        "border": "#c5d1df",
    },
    "ocean": {
        "bg": "#06202b",
        "slide_bg": "#0b2e3c",
        "text": "#ecfeff",
        "muted": "#99d5df",
        "accent": "#2dd4bf",
        "code_bg": "#07212b",
        "border": "#155e75",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_deck",
        "description": "Parse a Markdown slide deck with frontmatter, notes, and two-column splits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown deck content."},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_html_deck",
        "description": "Render a zero-CDN self-contained HTML5 slide deck from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown deck content."},
                "theme": {
                    "type": "string",
                    "enum": ["light", "dark", "corporate", "ocean"],
                    "description": "Optional theme override.",
                },
                "include_notes": {"type": "boolean", "default": True},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "lint_deck_density",
        "description": "Check slide density, bullet length, titles, speaker notes, and column balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown deck content."},
                "max_words": {"type": "integer", "default": 120},
                "max_bullets": {"type": "integer", "default": 6},
                "max_bullet_chars": {"type": "integer", "default": 110},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "estimate_talk_time",
        "description": "Estimate per-slide and total talk time for bilingual CJK + English decks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown deck content."},
                "en_wpm": {"type": "number", "default": 140},
                "zh_cpm": {"type": "number", "default": 220},
                "target_minutes": {"type": "number"},
                "prefer_notes": {"type": "boolean", "default": True},
            },
            "required": ["markdown"],
        },
    },
]


def _safe_url(raw_url: str) -> str:
    candidate = raw_url.strip()
    lower = candidate.lower()
    if lower.startswith(("http://", "https://", "#", "/", "./", "../")):
        return candidate
    if ":" in candidate.split("/", 1)[0]:
        return "#"
    return candidate


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    normalized = text.replace("\r\n", "\n").lstrip("\ufeff")
    if not normalized.startswith("---\n"):
        return {}, normalized
    end_idx = normalized.find("\n---", 4)
    if end_idx == -1:
        return {}, normalized
    after = normalized[end_idx + 4 :]
    if after and not after.startswith("\n"):
        return {}, normalized

    meta_block = normalized[4:end_idx]
    body = after.lstrip("\n")
    meta: dict[str, Any] = {}
    for line in meta_block.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, val = stripped.split(":", 1)
        k = key.strip().lower()
        v = val.strip().strip('"').strip("'")
        if v.lower() in ("true", "false"):
            meta[k] = v.lower() == "true"
        elif re.fullmatch(r"\d+", v):
            meta[k] = int(v)
        elif re.fullmatch(r"\d+\.\d+", v):
            meta[k] = float(v)
        else:
            meta[k] = v
    return meta, body


def _split_raw_slides(body: str) -> list[str]:
    slides: list[str] = []
    buffer: list[str] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            buffer.append(line)
            continue
        if not in_fence and re.fullmatch(r"-{3,}", stripped):
            slides.append("\n".join(buffer).strip())
            buffer = []
            continue
        buffer.append(line)
    slides.append("\n".join(buffer).strip())
    return [s for s in slides if s] if len(slides) > 1 else slides


def _extract_notes_and_content(raw_slide: str) -> tuple[str, str]:
    lines = raw_slide.splitlines()
    content_lines: list[str] = []
    notes_lines: list[str] = []
    in_note_block = False
    in_fence = False

    for line in lines:
        stripped = line.strip()
        if not in_note_block and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = not in_fence
            content_lines.append(line)
            continue
        if not in_fence and stripped.lower() == ":::notes":
            in_note_block = True
            continue
        if in_note_block and stripped == ":::":
            in_note_block = False
            continue
        if in_note_block:
            notes_lines.append(line)
            continue
        if not in_fence and re.match(r"^(?:Note|Notes|备注)\s*[:：]\s*", stripped, re.IGNORECASE):
            cleaned = re.sub(r"^(?:Note|Notes|备注)\s*[:：]\s*", "", stripped, flags=re.IGNORECASE)
            notes_lines.append(cleaned)
            continue
        content_lines.append(line)

    return "\n".join(content_lines).strip(), "\n".join(notes_lines).strip()


def _split_columns(content: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_fence = False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            buf.append(line)
            continue
        if not in_fence and stripped == "|||":
            parts.append("\n".join(buf).strip())
            buf = []
            continue
        buf.append(line)
    parts.append("\n".join(buf).strip())
    return parts if len(parts) > 1 else []


def _extract_slide_metrics(content: str) -> dict[str, Any]:
    headings: list[tuple[int, str]] = []
    bullets: list[str] = []
    code_blocks = 0
    table_rows = 0
    in_fence = False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if not in_fence:
                code_blocks += 1
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*$", stripped)
        if m_h:
            headings.append((len(m_h.group(1)), m_h.group(2).strip()))
            continue
        m_b = re.match(r"^(?:[-*+]|\d+\.)\s+(.+)$", stripped)
        if m_b:
            bullets.append(m_b.group(1).strip())
            continue
        if stripped.startswith("|") and stripped.endswith("|") and not re.fullmatch(r"[|:\s-]+", stripped):
            table_rows += 1
    return {
        "headings": headings,
        "bullets": bullets,
        "code_blocks": code_blocks,
        "table_rows": table_rows,
    }


def _count_text_units(text: str) -> tuple[int, int]:
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    cleaned = re.sub(r"`[^`]+`", " token ", cleaned)
    cleaned = re.sub(r"[#*_>|`~\[\]()]", " ", cleaned)
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", cleaned))
    en_text = re.sub(r"[\u4e00-\u9fff]", " ", cleaned)
    en_words = len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", en_text))
    return zh_chars, en_words


def parse_deck(markdown: str) -> dict[str, Any]:
    """Parse Markdown presentation into metadata and structured slides."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    meta, body = _parse_frontmatter(markdown)
    raw_slides = _split_raw_slides(body)
    slides: list[dict[str, Any]] = []

    for idx, raw in enumerate(raw_slides, start=1):
        content, notes = _extract_notes_and_content(raw)
        columns = _split_columns(content)
        metrics = _extract_slide_metrics(content)
        headings = metrics["headings"]
        title = headings[0][1] if headings else ""
        zh_chars, en_words = _count_text_units(content)

        if columns:
            layout = "two-column"
        elif idx == 1 and headings and headings[0][0] == 1 and len(metrics["bullets"]) <= 1 and not metrics["code_blocks"]:
            layout = "title"
        elif metrics["code_blocks"] > 0:
            layout = "code"
        elif len(headings) == 1 and len(metrics["bullets"]) == 0 and (zh_chars + en_words) <= 18:
            layout = "section"
        else:
            layout = "content"

        slides.append(
            {
                "index": idx,
                "title": title,
                "layout": layout,
                "content": content,
                "columns": columns,
                "notes": notes,
                "headings": [{"level": lv, "text": tx} for lv, tx in headings],
                "bullet_count": len(metrics["bullets"]),
                "bullets": metrics["bullets"],
                "code_blocks": metrics["code_blocks"],
                "table_rows": metrics["table_rows"],
                "zh_chars": zh_chars,
                "en_words": en_words,
            }
        )

    return {
        "metadata": {
            "title": str(meta.get("title", slides[0]["title"] if slides and slides[0]["title"] else "Untitled Deck")),
            "author": str(meta.get("author", "")),
            "date": str(meta.get("date", "")),
            "theme": str(meta.get("theme", "corporate")),
            "aspect_ratio": str(meta.get("aspect_ratio", "16:9")),
            "target_minutes": meta.get("target_minutes"),
        },
        "slide_count": len(slides),
        "slides": slides,
    }


def _format_inline(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)

    def _link_repl(match: re.Match[str]) -> str:
        label = match.group(1)
        href = _safe_url(html.unescape(match.group(2)))
        return f'<a href="{html.escape(href, quote=True)}">{label}</a>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, escaped)
    return escaped


def _render_md_fragment(fragment: str) -> str:
    out: list[str] = []
    lines = fragment.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence = stripped[:3]
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                code_lines.append(lines[i])
                i += 1
            i += 1
            cls = f' class="lang-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*$", stripped)
        if m_h:
            lv = len(m_h.group(1))
            out.append(f"<h{lv}>{_format_inline(m_h.group(2))}</h{lv}>")
            i += 1
            continue
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote>{_format_inline(' '.join(q_lines))}</blockquote>")
            continue
        if stripped.startswith("|") and stripped.endswith("|") and i + 1 < len(lines):
            table_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = [[c.strip() for c in r.strip("|").split("|")] for r in table_lines if not re.fullmatch(r"[|:\s-]+", r)]
            if rows:
                head = "".join(f"<th>{_format_inline(c)}</th>" for c in rows[0])
                body = "".join(
                    "<tr>" + "".join(f"<td>{_format_inline(c)}</td>" for c in row) + "</tr>" for row in rows[1:]
                )
                out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
            continue
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < len(lines) and re.match(r"^[-*+]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*+]\s+", "", lines[i].strip()))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_format_inline(it)}</li>" for it in items) + "</ul>")
            continue
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_format_inline(it)}</li>" for it in items) + "</ol>")
            continue
        out.append(f"<p>{_format_inline(stripped)}</p>")
        i += 1
    return "\n".join(out)


def build_html_deck(
    markdown: str,
    theme: str | None = None,
    include_notes: bool = True,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML5 slide deck from Markdown."""
    deck = parse_deck(markdown)
    chosen_theme = (theme or deck["metadata"]["theme"] or "corporate").lower()
    if chosen_theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {chosen_theme}")
    pal = _THEMES[chosen_theme]

    slide_htmls: list[str] = []
    for slide in deck["slides"]:
        if slide["columns"]:
            cols = "".join(f'<div class="col">{_render_md_fragment(c)}</div>' for c in slide["columns"])
            inner = f'<div class="columns">{cols}</div>'
        else:
            inner = _render_md_fragment(slide["content"])
        notes_html = (
            f'<aside class="notes">{html.escape(slide["notes"])}</aside>'
            if include_notes and slide["notes"]
            else ""
        )
        active = " active" if slide["index"] == 1 else ""
        slide_htmls.append(
            f'<section class="slide layout-{slide["layout"]}{active}" data-index="{slide["index"]}">'
            f'<div class="slide-body">{inner}</div>{notes_html}</section>'
        )

    title = html.escape(deck["metadata"]["title"])
    author = html.escape(deck["metadata"]["author"])
    date = html.escape(deck["metadata"]["date"])
    css = f"""
    :root {{ --bg: {pal['bg']}; --slide-bg: {pal['slide_bg']}; --text: {pal['text']}; --muted: {pal['muted']}; --accent: {pal['accent']}; --code-bg: {pal['code_bg']}; --border: {pal['border']}; }}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; height: 100%; background: var(--bg); color: var(--text); font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; }}
    .deck {{ width: 100vw; height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px; }}
    .slide {{ display: none; width: min(1120px, 96vw); aspect-ratio: 16 / 9; background: var(--slide-bg); border: 1px solid var(--border); border-radius: 12px; padding: 48px 56px; overflow: auto; box-shadow: 0 18px 45px rgba(0,0,0,0.12); flex-direction: column; justify-content: center; }}
    .slide.active {{ display: flex; }}
    .slide.layout-title {{ text-align: center; border-top: 8px solid var(--accent); }}
    .slide.layout-section {{ text-align: center; }}
    h1 {{ font-size: 2.6rem; color: var(--accent); margin: 0 0 0.6rem 0; }}
    h2 {{ font-size: 1.9rem; color: var(--accent); margin: 0 0 0.8rem 0; border-bottom: 2px solid var(--border); padding-bottom: 0.3rem; }}
    h3 {{ font-size: 1.35rem; margin: 0.8rem 0 0.4rem 0; }}
    p, li {{ font-size: 1.2rem; line-height: 1.6; }}
    ul, ol {{ margin: 0.4rem 0 0.8rem 1.4rem; }}
    pre {{ background: var(--code-bg); border: 1px solid var(--border); padding: 14px 18px; border-radius: 8px; overflow-x: auto; font-size: 0.95rem; }}
    code {{ background: var(--code-bg); padding: 2px 5px; border-radius: 4px; font-family: Consolas, Menlo, monospace; }}
    pre code {{ padding: 0; background: transparent; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 1rem; margin: 0.6rem 0; }}
    th, td {{ border: 1px solid var(--border); padding: 8px 12px; text-align: left; }}
    th {{ background: var(--accent); color: #ffffff; }}
    blockquote {{ border-left: 4px solid var(--accent); margin: 0.8rem 0; padding: 0.4rem 1rem; color: var(--muted); }}
    .columns {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 28px; align-items: start; }}
    .notes {{ display: none; margin-top: auto; padding-top: 12px; border-top: 1px dashed var(--border); color: var(--muted); font-size: 0.95rem; }}
    body.show-notes .notes {{ display: block; }}
    .hud {{ position: fixed; bottom: 14px; right: 20px; color: var(--muted); font-size: 0.9rem; }}
    .progress {{ position: fixed; bottom: 0; left: 0; height: 4px; background: var(--accent); transition: width 0.2s ease; }}
    @media print {{
      .deck {{ display: block; height: auto; padding: 0; }}
      .slide {{ display: flex !important; width: 100%; page-break-after: always; box-shadow: none; margin: 0; border-radius: 0; }}
      .hud, .progress {{ display: none; }}
    }}
    """
    nav_js = """
    (function(){
      var slides = Array.prototype.slice.call(document.querySelectorAll('.slide'));
      var idx = 0;
      var counter = document.getElementById('counter');
      var bar = document.getElementById('progress');
      function show(n){
        if (!slides.length) return;
        idx = Math.max(0, Math.min(slides.length - 1, n));
        slides.forEach(function(s, i){ s.classList.toggle('active', i === idx); });
        counter.textContent = (idx + 1) + ' / ' + slides.length;
        bar.style.width = (((idx + 1) / slides.length) * 100) + '%';
      }
      document.addEventListener('keydown', function(e){
        if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') show(idx + 1);
        else if (e.key === 'ArrowLeft' || e.key === 'PageUp') show(idx - 1);
        else if (e.key === 'Home') show(0);
        else if (e.key === 'End') show(slides.length - 1);
        else if (e.key === 'n' || e.key === 'N') document.body.classList.toggle('show-notes');
      });
      show(0);
    })();
    """
    meta_comment = f"<!-- Author: {author} | Date: {date} -->"
    doc_html = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
        f"<title>{title}</title><style>{css}</style></head><body>{meta_comment}"
        f'<main class="deck">{"".join(slide_htmls)}</main>'
        f'<div class="hud" id="counter">1 / {deck["slide_count"]}</div>'
        f'<div class="progress" id="progress"></div>'
        f"<script>{nav_js}</script></body></html>"
    )
    return {
        "title": deck["metadata"]["title"],
        "theme": chosen_theme,
        "slide_count": deck["slide_count"],
        "html_bytes": len(doc_html.encode("utf-8")),
        "html": doc_html,
    }


def lint_deck_density(
    markdown: str,
    max_words: int = 120,
    max_bullets: int = 6,
    max_bullet_chars: int = 110,
) -> dict[str, Any]:
    """Audit slide deck for density, readability, missing titles, and structure issues."""
    deck = parse_deck(markdown)
    issues: list[dict[str, Any]] = []
    penalty = 0

    for slide in deck["slides"]:
        idx = slide["index"]
        text_units = slide["en_words"] + slide["zh_chars"]
        if not slide["content"].strip():
            issues.append({"slide": idx, "severity": "error", "code": "EMPTY_SLIDE", "message": "Slide has no content."})
            penalty += 15
            continue
        if not slide["title"]:
            issues.append({"slide": idx, "severity": "warning", "code": "MISSING_TITLE", "message": "Slide is missing a heading title."})
            penalty += 6
        if text_units > max_words:
            issues.append(
                {
                    "slide": idx,
                    "severity": "warning",
                    "code": "HIGH_DENSITY",
                    "message": f"Slide has {text_units} words/CJK chars (limit {max_words}).",
                }
            )
            penalty += 8
        if slide["bullet_count"] > max_bullets:
            issues.append(
                {
                    "slide": idx,
                    "severity": "warning",
                    "code": "TOO_MANY_BULLETS",
                    "message": f"Slide has {slide['bullet_count']} bullets (limit {max_bullets}).",
                }
            )
            penalty += 6
        for b in slide["bullets"]:
            if len(b) > max_bullet_chars:
                issues.append(
                    {
                        "slide": idx,
                        "severity": "info",
                        "code": "LONG_BULLET",
                        "message": f"Bullet length {len(b)} exceeds {max_bullet_chars} chars.",
                    }
                )
                penalty += 2
        if slide["layout"] == "content" and not slide["notes"]:
            issues.append(
                {
                    "slide": idx,
                    "severity": "info",
                    "code": "MISSING_NOTES",
                    "message": "Content slide has no speaker notes.",
                }
            )
            penalty += 1
        if len(slide["columns"]) >= 2:
            left_zh, left_en = _count_text_units(slide["columns"][0])
            right_zh, right_en = _count_text_units(slide["columns"][1])
            left_total, right_total = left_zh + left_en, right_zh + right_en
            if max(left_total, right_total) >= 20 and min(left_total, right_total) * 3 < max(left_total, right_total):
                issues.append(
                    {
                        "slide": idx,
                        "severity": "warning",
                        "code": "UNBALANCED_COLUMNS",
                        "message": f"Two-column density is unbalanced ({left_total} vs {right_total}).",
                    }
                )
                penalty += 4
        prev_lv = 0
        for h in slide["headings"]:
            lv = int(h["level"])
            if prev_lv and lv > prev_lv + 1:
                issues.append(
                    {
                        "slide": idx,
                        "severity": "info",
                        "code": "HEADING_JUMP",
                        "message": f"Heading jumps from H{prev_lv} to H{lv}.",
                    }
                )
                penalty += 2
            prev_lv = lv

    score = max(0, 100 - penalty)
    return {
        "slide_count": deck["slide_count"],
        "score": score,
        "issue_count": len(issues),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def estimate_talk_time(
    markdown: str,
    en_wpm: float = 140.0,
    zh_cpm: float = 220.0,
    target_minutes: float | None = None,
    prefer_notes: bool = True,
) -> dict[str, Any]:
    """Estimate speaking duration per slide and total for bilingual slide decks."""
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be positive")

    deck = parse_deck(markdown)
    per_slide: list[dict[str, Any]] = []
    total_sec = 0.0

    for slide in deck["slides"]:
        source = slide["notes"] if (prefer_notes and slide["notes"].strip()) else slide["content"]
        zh_chars, en_words = _count_text_units(source)
        speech_sec = (zh_chars / zh_cpm) * 60.0 + (en_words / en_wpm) * 60.0
        visual_pause_sec = slide["code_blocks"] * 12.0 + (8.0 if slide["table_rows"] > 0 else 0.0)
        slide_sec = max(8.0, speech_sec + visual_pause_sec)
        total_sec += slide_sec
        per_slide.append(
            {
                "slide": slide["index"],
                "title": slide["title"],
                "source": "notes" if (prefer_notes and slide["notes"].strip()) else "content",
                "zh_chars": zh_chars,
                "en_words": en_words,
                "seconds": round(slide_sec, 1),
            }
        )

    total_minutes = round(total_sec / 60.0, 2)
    eff_target = target_minutes if target_minutes is not None else deck["metadata"].get("target_minutes")
    pace_status = "unspecified"
    delta_minutes: float | None = None
    if isinstance(eff_target, (int, float)) and eff_target > 0:
        delta_minutes = round(total_minutes - float(eff_target), 2)
        if abs(delta_minutes) <= float(eff_target) * 0.15:
            pace_status = "on_target"
        elif delta_minutes > 0:
            pace_status = "over_budget"
        else:
            pace_status = "under_budget"

    return {
        "slide_count": deck["slide_count"],
        "total_seconds": round(total_sec, 1),
        "total_minutes": total_minutes,
        "target_minutes": eff_target,
        "delta_minutes": delta_minutes,
        "pace_status": pace_status,
        "slides": per_slide,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_deck":
        return parse_deck(markdown=args.get("markdown", ""))
    if name == "build_html_deck":
        return build_html_deck(
            markdown=args.get("markdown", ""),
            theme=args.get("theme"),
            include_notes=bool(args.get("include_notes", True)),
        )
    if name == "lint_deck_density":
        return lint_deck_density(
            markdown=args.get("markdown", ""),
            max_words=int(args.get("max_words", 120)),
            max_bullets=int(args.get("max_bullets", 6)),
            max_bullet_chars=int(args.get("max_bullet_chars", 110)),
        )
    if name == "estimate_talk_time":
        return estimate_talk_time(
            markdown=args.get("markdown", ""),
            en_wpm=float(args.get("en_wpm", 140.0)),
            zh_cpm=float(args.get("zh_cpm", 220.0)),
            target_minutes=args.get("target_minutes"),
            prefer_notes=bool(args.get("prefer_notes", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Slide Deck Compiler CLI")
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
