"""Split monolithic Markdown guides into frontmatter chapters with nav and index."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-section-split"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^(#{1,6})\s+(.+?)\s*$"
_CJK_PAT = r"[\u4e00-\u9fff]"
_WORD_PAT = r"[A-Za-z0-9]+"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "split_markdown_sections",
        "description": "Split a Markdown document by heading level into chapter payloads with frontmatter and prev/next nav.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "split_level": {"type": "integer"},
                "include_frontmatter": {"type": "boolean"},
                "include_nav": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_sidebar_index",
        "description": "Build a structured sidebar JSON manifest and Markdown TOC from a monolithic guide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "split_level": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "estimate_split_plan",
        "description": "Preview chapter count, word/CJK counts, reading minutes, and size imbalance warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "split_level": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "merge_chapter_bundle",
        "description": "Reassemble split chapter dicts back into a single clean Markdown document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {"type": "array", "items": {"type": "object"}},
                "book_title": {"type": "string"},
            },
            "required": ["chapters"],
        },
    },
]


def _slugify(title: str, fallback: str) -> str:
    low = title.strip().lower()
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff\s-]+", "", low)
    slug = re.sub(r"[\s-]+", "-", cleaned).strip("-")
    return slug or fallback


def _count_units(text: str) -> int:
    return len(re.findall(_WORD_PAT, text)) + len(re.findall(_CJK_PAT, text))


def _raw_split(markdown: str, split_level: int = 2) -> list[dict[str, Any]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    if split_level < 1 or split_level > 6:
        raise ValueError("split_level must be between 1 and 6")

    chunks: list[dict[str, Any]] = []
    cur_title = "Overview"
    cur_level = 0
    cur_lines: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def _flush() -> None:
        body = "\n".join(cur_lines).strip()
        if cur_level > 0 or body:
            chunks.append({"title": cur_title, "level": cur_level, "body": body})

    for line in markdown.splitlines():
        fm = re.match(_FENCE_PAT, line)
        if fm:
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            cur_lines.append(line)
            continue
        if not in_fence:
            hm = re.match(_HEADING_PAT, line)
            if hm and len(hm.group(1)) == split_level:
                _flush()
                cur_level = split_level
                cur_title = hm.group(2).strip()
                cur_lines = []
                continue
        cur_lines.append(line)
    _flush()
    return chunks


def split_markdown_sections(
    markdown: str,
    split_level: int = 2,
    include_frontmatter: bool = True,
    include_nav: bool = True,
) -> dict[str, Any]:
    """Split Markdown into ordered chapter dicts with slugs, frontmatter, and nav."""
    raw = _raw_split(markdown, split_level=split_level)
    used_slugs: set[str] = set()
    meta_list: list[dict[str, Any]] = []

    for idx, ch in enumerate(raw, start=1):
        base = _slugify(ch["title"], f"section-{idx}")
        slug = base
        counter = 2
        while slug in used_slugs:
            slug = f"{base}-{counter}"
            counter += 1
        used_slugs.add(slug)
        filename = f"{idx:02d}-{slug}.md"
        meta_list.append(
            {
                "order": idx,
                "slug": slug,
                "filename": filename,
                "title": ch["title"],
                "body": ch["body"],
                "units": _count_units(ch["body"]),
            }
        )

    chapters: list[dict[str, Any]] = []
    for i, m in enumerate(meta_list):
        prev_item = meta_list[i - 1] if i > 0 else None
        next_item = meta_list[i + 1] if i + 1 < len(meta_list) else None
        parts: list[str] = []
        if include_frontmatter:
            safe_title = m["title"].replace('"', "'")
            fm_lines = [
                "---",
                f'title: "{safe_title}"',
                f"slug: {m['slug']}",
                f"order: {m['order']}",
            ]
            if prev_item:
                fm_lines.append(f"prev: {prev_item['filename']}")
            if next_item:
                fm_lines.append(f"next: {next_item['filename']}")
            fm_lines.append("---")
            parts.append("\n".join(fm_lines))
        parts.append(f"# {m['title']}")
        if m["body"]:
            parts.append(m["body"])
        if include_nav and (prev_item or next_item):
            nav_bits: list[str] = []
            if prev_item:
                nav_bits.append(f"[<- {prev_item['title']}](./{prev_item['filename']})")
            if next_item:
                nav_bits.append(f"[{next_item['title']} ->](./{next_item['filename']})")
            parts.append("---\n" + " | ".join(nav_bits))
        content = "\n\n".join(parts) + "\n"
        chapters.append(
            {
                "order": m["order"],
                "slug": m["slug"],
                "filename": m["filename"],
                "title": m["title"],
                "units": m["units"],
                "prev": prev_item["filename"] if prev_item else None,
                "next": next_item["filename"] if next_item else None,
                "content": content,
            }
        )

    return {
        "split_level": split_level,
        "chapter_count": len(chapters),
        "chapters": chapters,
    }


def build_sidebar_index(
    markdown: str,
    split_level: int = 2,
    title: str = "Documentation Index",
) -> dict[str, Any]:
    """Generate a sidebar JSON structure and Markdown table of contents."""
    split = split_markdown_sections(markdown, split_level=split_level, include_frontmatter=False, include_nav=False)
    sidebar = [
        {"order": c["order"], "title": c["title"], "slug": c["slug"], "path": f"./{c['filename']}"}
        for c in split["chapters"]
    ]
    md_lines = [f"# {title}", ""]
    for item in sidebar:
        md_lines.append(f"{item['order']}. [{item['title']}]({item['path']})")
    return {
        "title": title,
        "item_count": len(sidebar),
        "sidebar": sidebar,
        "index_markdown": "\n".join(md_lines) + "\n",
    }


def estimate_split_plan(markdown: str, split_level: int = 2) -> dict[str, Any]:
    """Preview chapter sizes, reading times, and size-balance warnings."""
    split = split_markdown_sections(markdown, split_level=split_level, include_frontmatter=False, include_nav=False)
    warnings: list[str] = []
    items = []
    total_units = 0
    for c in split["chapters"]:
        total_units += c["units"]
        mins = round(max(0.5, c["units"] / 200.0), 1)
        items.append({"order": c["order"], "filename": c["filename"], "title": c["title"], "units": c["units"], "est_minutes": mins})
        if c["units"] < 15:
            warnings.append(f"Tiny chapter '{c['title']}' ({c['units']} units)")
        elif c["units"] > 1500:
            warnings.append(f"Very long chapter '{c['title']}' ({c['units']} units); consider deeper split")
    return {
        "chapter_count": len(items),
        "total_units": total_units,
        "est_total_minutes": round(sum(i["est_minutes"] for i in items), 1),
        "warnings": warnings,
        "plan": items,
    }


def merge_chapter_bundle(chapters: list[dict[str, Any]], book_title: str | None = None) -> dict[str, Any]:
    """Reassemble chapter dicts into one clean Markdown document."""
    if not isinstance(chapters, list):
        raise ValueError("chapters must be a list")
    ordered = sorted(chapters, key=lambda c: int(c.get("order", 0)))
    blocks: list[str] = []
    if book_title:
        blocks.append(f"# {book_title.strip()}")
    for ch in ordered:
        title = str(ch.get("title") or "Untitled").strip()
        raw = str(ch.get("content") or ch.get("body") or "")
        # Strip leading YAML frontmatter if present.
        cleaned = re.sub(r"^---\n.*?\n---\n*", "", raw, count=1, flags=re.DOTALL).strip()
        # Drop trailing nav footer line if present.
        cleaned = re.sub(r"\n---\n\[.*$", "", cleaned, flags=re.DOTALL).strip()
        cleaned = re.sub(r"^#\s+.+\n*", "", cleaned, count=1).strip()
        blocks.append(f"## {title}\n\n{cleaned}" if cleaned else f"## {title}")
    return {"chapter_count": len(ordered), "markdown": "\n\n".join(blocks) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "split_markdown_sections":
        return split_markdown_sections(
            args.get("markdown", ""),
            split_level=int(args.get("split_level", 2)),
            include_frontmatter=bool(args.get("include_frontmatter", True)),
            include_nav=bool(args.get("include_nav", True)),
        )
    if name == "build_sidebar_index":
        return build_sidebar_index(
            args.get("markdown", ""),
            split_level=int(args.get("split_level", 2)),
            title=str(args.get("title", "Documentation Index")),
        )
    if name == "estimate_split_plan":
        return estimate_split_plan(args.get("markdown", ""), split_level=int(args.get("split_level", 2)))
    if name == "merge_chapter_bundle":
        return merge_chapter_bundle(args.get("chapters", []), book_title=args.get("book_title"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown section splitter CLI")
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
