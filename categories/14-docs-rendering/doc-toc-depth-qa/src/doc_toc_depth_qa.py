"""Long-form Markdown structure balance, depth variance, and wall-of-text auditor."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-toc-depth-qa"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^(#{1,6})\s+(.+?)\s*$"
_CJK_PAT = r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]"
_EN_WORD_PAT = r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_doc_balance",
        "description": "Compute section word counts, depth variance, balance score, and structural warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_depth": {"type": "integer"},
                "max_section_units": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "detect_wall_of_text",
        "description": "Find prose paragraphs exceeding a word/CJK-unit threshold (skipping code and tables).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_paragraph_units": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_balance_svg",
        "description": "Render a zero-CDN SVG horizontal bar chart of Markdown section lengths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_structure_report",
        "description": "Render a Markdown structure-balance report with section metrics and recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}, "title": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _count_units(text: str) -> int:
    return len(re.findall(_EN_WORD_PAT, text)) + len(re.findall(_CJK_PAT, text))


def _split_sections(markdown: str) -> list[dict[str, Any]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    sections: list[dict[str, Any]] = []
    cur_title = "Preamble"
    cur_level = 0
    cur_line = 1
    cur_lines: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def _flush() -> None:
        raw_body = "\n".join(cur_lines).strip()
        # Exclude fenced code lines from prose unit counts.
        prose_lines: list[str] = []
        f_on = False
        f_ch = ""
        f_ln = 0
        for ln in cur_lines:
            fm = re.match(_FENCE_PAT, ln)
            if fm:
                mk = fm.group(1)
                if not f_on:
                    f_on, f_ch, f_ln = True, mk[0], len(mk)
                elif mk[0] == f_ch and len(mk) >= f_ln:
                    f_on = False
                continue
            if not f_on:
                prose_lines.append(ln)
        units = _count_units("\n".join(prose_lines))
        if cur_level > 0 or raw_body:
            sections.append(
                {
                    "title": cur_title,
                    "level": cur_level,
                    "line": cur_line,
                    "units": units,
                    "body_lines": len([x for x in cur_lines if x.strip()]),
                }
            )

    for idx, line in enumerate(markdown.splitlines(), start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            cur_lines.append(line)
            continue
        if not in_fence:
            hm = re.match(_HEADING_PAT, line)
            if hm:
                _flush()
                cur_level = len(hm.group(1))
                cur_title = hm.group(2).strip()
                cur_line = idx
                cur_lines = []
                continue
        cur_lines.append(line)
    _flush()
    return sections


def detect_wall_of_text(markdown: str, max_paragraph_units: int = 120) -> dict[str, Any]:
    """Identify overly long prose paragraphs skipping code fences, lists, and tables."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    if max_paragraph_units <= 0:
        raise ValueError("max_paragraph_units must be positive")

    lines = markdown.splitlines()
    findings: list[dict[str, Any]] = []
    para_lines: list[str] = []
    para_start = 1
    in_fence = False
    fence_char = ""
    fence_len = 0

    def _flush() -> None:
        if not para_lines:
            return
        text = " ".join(para_lines).strip()
        units = _count_units(text)
        if units > max_paragraph_units:
            findings.append(
                {
                    "line_start": para_start,
                    "units": units,
                    "preview": text[:80] + ("..." if len(text) > 80 else ""),
                }
            )

    for idx, line in enumerate(lines, start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            _flush()
            para_lines = []
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "|", "-", "*", ">")) or re.match(r"^\d+\.\s", stripped):
            _flush()
            para_lines = []
            continue
        if not para_lines:
            para_start = idx
        para_lines.append(stripped)
    _flush()

    return {
        "threshold_units": max_paragraph_units,
        "wall_count": len(findings),
        "paragraphs": findings,
    }


def analyze_doc_balance(
    markdown: str,
    max_depth: int = 4,
    max_section_units: int = 600,
) -> dict[str, Any]:
    """Compute section length variance, nesting depth metrics, and balance score."""
    if max_depth < 1 or max_depth > 6:
        raise ValueError("max_depth must be between 1 and 6")
    if max_section_units <= 0:
        raise ValueError("max_section_units must be positive")
    sections = _split_sections(markdown)
    if not sections:
        return {
            "section_count": 0,
            "total_units": 0,
            "max_level": 0,
            "depth_variance": 0.0,
            "length_cv": 0.0,
            "balance_score": 100.0,
            "warnings": [],
            "sections": [],
        }

    total_units = sum(s["units"] for s in sections)
    levels = [s["level"] for s in sections if s["level"] > 0]
    max_lvl = max(levels, default=0)
    if levels:
        mean_lvl = sum(levels) / len(levels)
        depth_var = round(sum((lv - mean_lvl) ** 2 for lv in levels) / len(levels), 3)
    else:
        depth_var = 0.0

    # Compute CV across non-H1 content sections when available.
    content_secs = [s for s in sections if s["level"] >= 2] or sections
    counts = [s["units"] for s in content_secs]
    mean_u = sum(counts) / len(counts) if counts else 0.0
    if mean_u > 0 and len(counts) > 1:
        std_u = math.sqrt(sum((c - mean_u) ** 2 for c in counts) / len(counts))
        length_cv = round(std_u / mean_u, 3)
    else:
        length_cv = 0.0

    warnings: list[str] = []
    penalty = 0.0
    if max_lvl > max_depth:
        warnings.append(f"Document nesting reaches H{max_lvl} (recommended <= H{max_depth})")
        penalty += 12.0

    h1_secs = [s for s in sections if s["level"] == 1]
    if h1_secs and h1_secs[0]["units"] == 0:
        warnings.append("Missing executive summary / intro text under H1")
        penalty += 8.0

    for s in content_secs:
        if s["units"] == 0:
            warnings.append(f"Empty section '{s['title']}' (line {s['line']})")
            penalty += 6.0
        elif s["units"] > max_section_units:
            warnings.append(f"Oversized section '{s['title']}' ({s['units']} units > {max_section_units})")
            penalty += 10.0

    if length_cv > 1.0:
        warnings.append(f"High section-length imbalance (CV={length_cv:.2f})")
        penalty += min(25.0, (length_cv - 0.8) * 15.0)

    walls = detect_wall_of_text(markdown, max_paragraph_units=120)
    if walls["wall_count"] > 0:
        warnings.append(f"Found {walls['wall_count']} wall-of-text paragraph(s)")
        penalty += min(15.0, walls["wall_count"] * 5.0)

    score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
    return {
        "section_count": len(sections),
        "total_units": total_units,
        "max_level": max_lvl,
        "depth_variance": depth_var,
        "length_cv": length_cv,
        "wall_of_text_count": walls["wall_count"],
        "balance_score": score,
        "warnings": warnings,
        "sections": sections,
    }


def render_balance_svg(
    markdown: str,
    title: str = "Section Length Distribution",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN SVG bar chart of section word/CJK counts."""
    if theme not in ("light", "dark"):
        raise ValueError(f"Unsupported theme: {theme}")
    stats = analyze_doc_balance(markdown)
    secs = stats["sections"] or [{"title": "(empty)", "level": 1, "units": 0}]
    max_u = max((s["units"] for s in secs), default=1) or 1
    esc = html.escape

    bg = "#0f172a" if theme == "dark" else "#ffffff"
    fg = "#f8fafc" if theme == "dark" else "#0f172a"
    muted = "#94a3b8" if theme == "dark" else "#475569"
    track = "#1e293b" if theme == "dark" else "#e2e8f0"
    bar = "#60a5fa" if theme == "dark" else "#2563eb"

    width = 680
    row_h = 34
    top_y = 64
    height = top_y + len(secs) * row_h + 24
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{bg}"/>',
        f'<text x="20" y="32" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{fg}">{esc(title)}</text>',
        f'<text x="20" y="50" font-family="system-ui, sans-serif" font-size="11" fill="{muted}">'
        f'Score: {stats["balance_score"]:.1f}/100 · Total: {stats["total_units"]} units · CV: {stats["length_cv"]:.2f}</text>',
    ]
    for idx, s in enumerate(secs):
        y = top_y + idx * row_h
        label = ("  " * max(0, s["level"] - 1)) + s["title"]
        bw = (s["units"] / max_u) * 340.0
        parts.append(
            f'<text x="20" y="{y + 18}" font-family="system-ui, sans-serif" font-size="11" fill="{fg}">{esc(label[:26])}</text>'
        )
        parts.append(f'<rect x="230" y="{y + 4}" width="340" height="20" rx="4" fill="{track}"/>')
        if bw > 0:
            parts.append(f'<rect x="230" y="{y + 4}" width="{bw:.1f}" height="20" rx="4" fill="{bar}"/>')
        parts.append(
            f'<text x="580" y="{y + 18}" font-family="monospace" font-size="11" fill="{muted}">{s["units"]}</text>'
        )
    parts.append("</svg>")
    return {"balance_score": stats["balance_score"], "svg": "\n".join(parts)}


def render_structure_report(markdown: str, title: str = "Document Structure QA") -> dict[str, Any]:
    """Emit a Markdown report summarizing section lengths and balance warnings."""
    stats = analyze_doc_balance(markdown)
    lines = [
        f"# {title}",
        "",
        f"- **Balance Score:** {stats['balance_score']:.1f}/100 | **Sections:** {stats['section_count']} | **Total Units:** {stats['total_units']} | **Max Depth:** H{stats['max_level']} | **CV:** {stats['length_cv']:.2f}",
        "",
        "| Section | Level | Line | Units |",
        "| --- | :---: | ---: | ---: |",
    ]
    for s in stats["sections"]:
        lv = f"H{s['level']}" if s["level"] else "pre"
        lines.append(f"| {s['title']} | {lv} | {s['line']} | {s['units']} |")
    if stats["warnings"]:
        lines.extend(["", "## Warnings", ""])
        for w in stats["warnings"]:
            lines.append(f"- {w}")
    return {"balance_score": stats["balance_score"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "analyze_doc_balance":
        return analyze_doc_balance(
            args.get("markdown", ""),
            max_depth=int(args.get("max_depth", 4)),
            max_section_units=int(args.get("max_section_units", 600)),
        )
    if name == "detect_wall_of_text":
        return detect_wall_of_text(
            args.get("markdown", ""),
            max_paragraph_units=int(args.get("max_paragraph_units", 120)),
        )
    if name == "render_balance_svg":
        return render_balance_svg(
            args.get("markdown", ""),
            title=str(args.get("title", "Section Length Distribution")),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_structure_report":
        return render_structure_report(args.get("markdown", ""), title=str(args.get("title", "Document Structure QA")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Long-form Markdown structure QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
