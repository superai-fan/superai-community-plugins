"""GFM Table-of-Contents Generator & Checker (GFM 文档目录自动生成与一致性校验器).

Pure Python 3.12 standard-library plugin providing:
- Code-fence-safe Markdown heading extraction with CJK-friendly GFM slugs
- Deterministic TOC block generation with depth filtering and numbering
- Existing <!-- TOC --> marker block drift and duplicate-anchor checking
- Clean TOC insertion and in-place replacement
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-toc-injector"
_START_MARKER = "<!-- TOC -->"
_END_MARKER = "<!-- /TOC -->"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_headings",
        "description": "Extract Markdown headings with levels, line numbers, and GFM slugs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "generate_toc",
        "description": "Generate a deterministic GFM Markdown TOC block for a heading level range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_level": {"type": "integer", "default": 2},
                "max_level": {"type": "integer", "default": 4},
                "ordered": {"type": "boolean", "default": False},
                "title": {"type": "string", "default": ""},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_toc_drift",
        "description": "Check whether an existing <!-- TOC --> block matches current document headings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_level": {"type": "integer", "default": 2},
                "max_level": {"type": "integer", "default": 4},
                "ordered": {"type": "boolean", "default": False},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "inject_toc",
        "description": "Insert or update a <!-- TOC --> block cleanly inside Markdown text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_level": {"type": "integer", "default": 2},
                "max_level": {"type": "integer", "default": 4},
                "ordered": {"type": "boolean", "default": False},
                "title": {"type": "string", "default": ""},
            },
            "required": ["markdown"],
        },
    },
]


def _gfm_slug(heading: str) -> str:
    txt = re.sub(r"`([^`]+)`", r"\1", heading)
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = txt.strip().lower()
    txt = re.sub(r"[^\w\s\u4e00-\u9fff-]", "", txt)
    txt = re.sub(r"\s+", "-", txt)
    return txt.strip("-") or "section"


def _strip_frontmatter_lines(lines: list[str]) -> tuple[int, list[str]]:
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return idx + 1, lines[idx + 1 :]
    return 0, lines


def extract_headings(markdown: str) -> dict[str, Any]:
    """Extract headings ignoring YAML frontmatter and fenced code blocks."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    all_lines = markdown.replace("\r\n", "\n").splitlines()
    offset, body_lines = _strip_frontmatter_lines(all_lines)
    headings: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    duplicates: list[str] = []
    in_fence = False
    in_toc = False

    for i, line in enumerate(body_lines, start=offset + 1):
        s = line.strip()
        if s == _START_MARKER:
            in_toc = True
            continue
        if s == _END_MARKER:
            in_toc = False
            continue
        if in_toc:
            continue
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            base = _gfm_slug(title)
            seen_idx = counts[base]
            counts[base] += 1
            slug = base if seen_idx == 0 else f"{base}-{seen_idx}"
            if seen_idx > 0:
                duplicates.append(base)
            headings.append({"line": i, "level": level, "title": title, "slug": slug})

    return {
        "heading_count": len(headings),
        "duplicate_slugs": sorted(set(duplicates)),
        "headings": headings,
    }


def generate_toc(
    markdown: str,
    min_level: int = 2,
    max_level: int = 4,
    ordered: bool = False,
    title: str = "",
) -> dict[str, Any]:
    """Generate a deterministic GFM Markdown Table of Contents block."""
    if min_level < 1 or max_level > 6 or min_level > max_level:
        raise ValueError("Invalid min_level/max_level range")

    extracted = extract_headings(markdown)
    selected = [h for h in extracted["headings"] if min_level <= h["level"] <= max_level]
    if not selected:
        return {"item_count": 0, "toc_markdown": "", "duplicate_slugs": extracted["duplicate_slugs"]}

    base_lv = min(h["level"] for h in selected)
    lines: list[str] = []
    if title.strip():
        lines.extend([title.strip(), ""])

    counters: dict[int, int] = defaultdict(int)
    for h in selected:
        depth = h["level"] - base_lv
        indent = "  " * depth
        if ordered:
            counters[depth] += 1
            for k in list(counters.keys()):
                if k > depth:
                    counters[k] = 0
            bullet = f"{counters[depth]}."
        else:
            bullet = "-"
        lines.append(f"{indent}{bullet} [{h['title']}](#{h['slug']})")

    return {
        "item_count": len(selected),
        "duplicate_slugs": extracted["duplicate_slugs"],
        "toc_markdown": "\n".join(lines),
    }


def _find_toc_span(text: str) -> tuple[int, int] | None:
    start = text.find(_START_MARKER)
    if start == -1:
        return None
    end = text.find(_END_MARKER, start + len(_START_MARKER))
    if end == -1:
        return None
    return start, end + len(_END_MARKER)


def check_toc_drift(
    markdown: str,
    min_level: int = 2,
    max_level: int = 4,
    ordered: bool = False,
) -> dict[str, Any]:
    """Compare existing <!-- TOC --> block against freshly generated TOC."""
    norm = markdown.replace("\r\n", "\n")
    span = _find_toc_span(norm)
    expected = generate_toc(norm, min_level=min_level, max_level=max_level, ordered=ordered)["toc_markdown"]
    if span is None:
        return {
            "has_toc_block": False,
            "in_sync": False,
            "reason": "Missing <!-- TOC --> ... <!-- /TOC --> markers.",
            "expected_toc": expected,
        }

    inner = norm[span[0] + len(_START_MARKER) : span[1] - len(_END_MARKER)].strip()
    in_sync = inner == expected.strip()
    return {
        "has_toc_block": True,
        "in_sync": in_sync,
        "reason": "TOC matches document headings." if in_sync else "TOC block is out of date.",
        "current_toc": inner,
        "expected_toc": expected,
    }


def inject_toc(
    markdown: str,
    min_level: int = 2,
    max_level: int = 4,
    ordered: bool = False,
    title: str = "",
) -> dict[str, Any]:
    """Insert or replace a <!-- TOC --> marker block cleanly inside Markdown."""
    norm = markdown.replace("\r\n", "\n")
    gen = generate_toc(norm, min_level=min_level, max_level=max_level, ordered=ordered, title=title)
    toc_block = f"{_START_MARKER}\n{gen['toc_markdown']}\n{_END_MARKER}" if gen["toc_markdown"] else f"{_START_MARKER}\n{_END_MARKER}"
    span = _find_toc_span(norm)

    if span is not None:
        updated = norm[: span[0]] + toc_block + norm[span[1] :]
        action = "replaced"
    else:
        lines = norm.splitlines()
        insert_at = 0
        offset, body = _strip_frontmatter_lines(lines)
        for idx, ln in enumerate(body):
            if ln.strip().startswith("# "):
                insert_at = offset + idx + 1
                break
        if insert_at > 0:
            before = "\n".join(lines[:insert_at])
            after = "\n".join(lines[insert_at:]).lstrip("\n")
            updated = f"{before}\n\n{toc_block}\n\n{after}".rstrip()
        else:
            updated = f"{toc_block}\n\n{norm.lstrip()}".rstrip()
        action = "inserted"

    return {
        "action": action,
        "item_count": gen["item_count"],
        "markdown": updated,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "extract_headings":
        return extract_headings(markdown=args.get("markdown", ""))
    if name == "generate_toc":
        return generate_toc(
            markdown=args.get("markdown", ""),
            min_level=int(args.get("min_level", 2)),
            max_level=int(args.get("max_level", 4)),
            ordered=bool(args.get("ordered", False)),
            title=args.get("title", ""),
        )
    if name == "check_toc_drift":
        return check_toc_drift(
            markdown=args.get("markdown", ""),
            min_level=int(args.get("min_level", 2)),
            max_level=int(args.get("max_level", 4)),
            ordered=bool(args.get("ordered", False)),
        )
    if name == "inject_toc":
        return inject_toc(
            markdown=args.get("markdown", ""),
            min_level=int(args.get("min_level", 2)),
            max_level=int(args.get("max_level", 4)),
            ordered=bool(args.get("ordered", False)),
            title=args.get("title", ""),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="GFM Table-of-Contents Generator & Checker CLI")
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
