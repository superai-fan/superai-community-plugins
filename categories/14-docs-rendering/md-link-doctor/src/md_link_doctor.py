"""Markdown Internal Link & Anchor Doctor (Markdown 站内链接与锚点体检医生).

Pure Python 3.12 standard-library plugin providing:
- GFM-style heading slug extraction with duplicate disambiguation
- Relative path, #anchor, unsafe URL scheme, and image alt-text auditing
- Reachability graph analysis for orphan document detection
- Fuzzy fix suggestions for broken links and anchors
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import difflib
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-link-doctor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_doc_anchors",
        "description": "Extract GFM heading slugs, duplicate headings, and explicit HTML IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_doc_links",
        "description": "Audit relative links, #anchors, image alt text, and unsafe URL schemes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "find_orphan_docs",
        "description": "Detect orphan Markdown pages unreachable from specified entry documents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "entry_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "suggest_link_fixes",
        "description": "Suggest nearest valid file paths or heading anchors for broken links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "cutoff": {"type": "number", "default": 0.5},
            },
            "required": ["docs"],
        },
    },
]


def _normalize_doc_path(raw: str) -> str:
    cleaned = raw.replace("\\", "/").strip()
    norm = posixpath.normpath(cleaned)
    return norm.lstrip("./") if norm.startswith("./") else norm


def _gfm_slug(heading: str) -> str:
    text = re.sub(r"`([^`]+)`", r"\1", heading)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\s\u4e00-\u9fff-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return text.strip("-") or "section"


def extract_doc_anchors(markdown: str) -> dict[str, Any]:
    """Extract GFM heading anchors, duplicate counts, and explicit HTML IDs."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    counts: dict[str, int] = defaultdict(int)
    anchors: list[str] = []
    headings: list[dict[str, Any]] = []
    duplicates: list[str] = []
    explicit_ids: list[str] = []
    in_fence = False

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        if m_h:
            raw_title = m_h.group(2).strip()
            base = _gfm_slug(raw_title)
            idx = counts[base]
            counts[base] += 1
            slug = base if idx == 0 else f"{base}-{idx}"
            if idx > 0:
                duplicates.append(base)
            anchors.append(slug)
            headings.append({"line": line_no, "level": len(m_h.group(1)), "title": raw_title, "slug": slug})
        for m_id in re.finditer(r'\bid\s*=\s*["\']([^"\']+)["\']', line):
            eid = m_id.group(1).strip()
            if eid:
                explicit_ids.append(eid)
                if eid not in anchors:
                    anchors.append(eid)

    return {
        "heading_count": len(headings),
        "anchor_count": len(anchors),
        "duplicate_headings": sorted(set(duplicates)),
        "explicit_ids": sorted(set(explicit_ids)),
        "anchors": anchors,
        "headings": headings,
    }


def _resolve_relative(source_path: str, target_file: str) -> str:
    base_dir = posixpath.dirname(source_path)
    joined = posixpath.join(base_dir, target_file) if base_dir else target_file
    norm = posixpath.normpath(joined)
    return norm.lstrip("./") if norm.startswith("./") else norm


def _scan_links_and_images(markdown: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    links: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []
    in_fence = False

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = re.sub(r"`[^`]+`", "", line)
        for m_img in re.finditer(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)", cleaned):
            images.append({"line": line_no, "alt": m_img.group(1).strip(), "src": m_img.group(2).strip()})
        for m_lnk in re.finditer(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)", cleaned):
            links.append({"line": line_no, "label": m_lnk.group(1).strip(), "target": m_lnk.group(2).strip()})
    return links, images


def audit_doc_links(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit relative file links, #anchors, unsafe schemes, and image alt text."""
    if not isinstance(docs, list):
        raise ValueError("docs must be a list")

    anchor_map: dict[str, set[str]] = {}
    doc_paths: dict[str, str] = {}
    dup_heading_reports: list[dict[str, Any]] = []

    for doc in docs:
        p = _normalize_doc_path(str(doc.get("path", "")))
        if not p:
            continue
        md = str(doc.get("markdown", ""))
        extracted = extract_doc_anchors(md)
        anchor_map[p] = set(extracted["anchors"])
        doc_paths[p.lower()] = p
        if extracted["duplicate_headings"]:
            dup_heading_reports.append({"path": p, "duplicates": extracted["duplicate_headings"]})

    broken_links: list[dict[str, Any]] = []
    unsafe_links: list[dict[str, Any]] = []
    missing_alt_images: list[dict[str, Any]] = []
    empty_label_links: list[dict[str, Any]] = []
    external_links = 0
    internal_checked = 0

    for doc in docs:
        src = _normalize_doc_path(str(doc.get("path", "")))
        if not src:
            continue
        links, images = _scan_links_and_images(str(doc.get("markdown", "")))

        for img in images:
            if not img["alt"]:
                missing_alt_images.append({"path": src, "line": img["line"], "src": img["src"]})
            if img["src"].lower().startswith(("javascript:", "vbscript:")):
                unsafe_links.append({"path": src, "line": img["line"], "target": img["src"], "reason": "unsafe_scheme"})

        for lnk in links:
            target = lnk["target"]
            low = target.lower()
            if not lnk["label"]:
                empty_label_links.append({"path": src, "line": lnk["line"], "target": target})
            if low.startswith(("javascript:", "vbscript:", "data:")):
                unsafe_links.append({"path": src, "line": lnk["line"], "target": target, "reason": "unsafe_scheme"})
                continue
            if low.startswith(("https://", "http://", "mailto:")):
                external_links += 1
                continue

            internal_checked += 1
            if target.startswith("#"):
                frag = target[1:].lower()
                if frag not in {a.lower() for a in anchor_map.get(src, set())}:
                    broken_links.append({"path": src, "line": lnk["line"], "target": target, "kind": "anchor", "resolved_path": src, "fragment": frag})
                continue

            file_part, _, frag = target.partition("#")
            resolved = _resolve_relative(src, file_part)
            actual_path = doc_paths.get(resolved.lower())
            if actual_path is None:
                broken_links.append({"path": src, "line": lnk["line"], "target": target, "kind": "missing_file", "resolved_path": resolved, "fragment": frag})
            elif frag and frag.lower() not in {a.lower() for a in anchor_map.get(actual_path, set())}:
                broken_links.append({"path": src, "line": lnk["line"], "target": target, "kind": "anchor", "resolved_path": actual_path, "fragment": frag})

    valid = len(broken_links) == 0 and len(unsafe_links) == 0
    return {
        "valid": valid,
        "doc_count": len(anchor_map),
        "internal_links_checked": internal_checked,
        "external_links_skipped": external_links,
        "broken_count": len(broken_links),
        "unsafe_count": len(unsafe_links),
        "missing_alt_count": len(missing_alt_images),
        "broken_links": broken_links,
        "unsafe_links": unsafe_links,
        "missing_alt_images": missing_alt_images,
        "empty_label_links": empty_label_links,
        "duplicate_headings": dup_heading_reports,
    }


def find_orphan_docs(
    docs: list[dict[str, Any]],
    entry_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Identify Markdown documents unreachable from entry pages."""
    if not isinstance(docs, list):
        raise ValueError("docs must be a list")

    all_paths = [_normalize_doc_path(str(d.get("path", ""))) for d in docs if str(d.get("path", "")).strip()]
    path_lookup = {p.lower(): p for p in all_paths}

    if entry_paths:
        roots = [path_lookup[_normalize_doc_path(ep).lower()] for ep in entry_paths if _normalize_doc_path(ep).lower() in path_lookup]
    else:
        defaults = [p for p in all_paths if posixpath.basename(p).lower() in ("index.md", "readme.md")]
        roots = defaults if defaults else (all_paths[:1] if all_paths else [])

    graph: dict[str, set[str]] = defaultdict(set)
    for doc in docs:
        src = _normalize_doc_path(str(doc.get("path", "")))
        if not src:
            continue
        links, _ = _scan_links_and_images(str(doc.get("markdown", "")))
        for lnk in links:
            t = lnk["target"]
            if t.startswith("#") or t.lower().startswith(("https://", "http://", "mailto:", "javascript:", "data:")):
                continue
            file_part, _, _ = t.partition("#")
            resolved = _resolve_relative(src, file_part)
            actual = path_lookup.get(resolved.lower())
            if actual and actual != src:
                graph[src].add(actual)

    visited: set[str] = set(roots)
    q = deque(roots)
    while q:
        cur = q.popleft()
        for nxt in sorted(graph.get(cur, set())):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)

    orphans = sorted(p for p in all_paths if p not in visited)
    return {
        "total_docs": len(all_paths),
        "entry_paths": roots,
        "reachable_count": len(visited),
        "orphan_count": len(orphans),
        "orphans": orphans,
    }


def suggest_link_fixes(docs: list[dict[str, Any]], cutoff: float = 0.5) -> dict[str, Any]:
    """Recommend closest valid paths or heading anchors for broken internal links."""
    audit = audit_doc_links(docs)
    anchor_map: dict[str, list[str]] = {}
    all_paths: list[str] = []
    for doc in docs:
        p = _normalize_doc_path(str(doc.get("path", "")))
        if not p:
            continue
        all_paths.append(p)
        anchor_map[p] = extract_doc_anchors(str(doc.get("markdown", "")))["anchors"]

    suggestions: list[dict[str, Any]] = []
    for br in audit["broken_links"]:
        if br["kind"] == "missing_file":
            matches = difflib.get_close_matches(br["resolved_path"], all_paths, n=3, cutoff=cutoff)
            suggestions.append(
                {
                    "path": br["path"],
                    "line": br["line"],
                    "broken_target": br["target"],
                    "kind": "missing_file",
                    "candidates": matches,
                }
            )
        else:
            pool = anchor_map.get(br["resolved_path"], [])
            matches = difflib.get_close_matches(br["fragment"], pool, n=3, cutoff=cutoff)
            suggestions.append(
                {
                    "path": br["path"],
                    "line": br["line"],
                    "broken_target": br["target"],
                    "kind": "anchor",
                    "candidates": [f"#{m}" for m in matches],
                }
            )

    return {
        "broken_count": len(audit["broken_links"]),
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "extract_doc_anchors":
        return extract_doc_anchors(markdown=args.get("markdown", ""))
    if name == "audit_doc_links":
        return audit_doc_links(docs=args.get("docs", []))
    if name == "find_orphan_docs":
        return find_orphan_docs(docs=args.get("docs", []), entry_paths=args.get("entry_paths"))
    if name == "suggest_link_fixes":
        return suggest_link_fixes(docs=args.get("docs", []), cutoff=float(args.get("cutoff", 0.5)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Internal Link & Anchor Doctor CLI")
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
