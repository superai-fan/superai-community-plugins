"""Monorepo Changelog Aggregator & Linter (多仓变更日志汇总与格式化器).

Pure Python 3.12 standard-library plugin providing:
- Keep-a-Changelog Markdown parsing
- SemVer, ISO date, ordering, duplicate-version, and category linting
- Multi-package changelog merging with scope tags and deduplication
- Zero-CDN self-contained HTML release notes portal rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-changelog-md-merge"

_CANONICAL_CATS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
_CAT_LOOKUP = {c.lower(): c for c in _CANONICAL_CATS}
_CAT_COLORS = {
    "Added": "#15803d",
    "Changed": "#1d4ed8",
    "Deprecated": "#b45309",
    "Removed": "#b91c1c",
    "Fixed": "#0f766e",
    "Security": "#7c3aed",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_changelog",
        "description": "Parse Keep-a-Changelog Markdown into structured releases and categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "lint_changelog",
        "description": "Lint a changelog for SemVer tags, ISO dates, order, duplicates, and categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "merge_package_changelogs",
        "description": "Merge Keep-a-Changelog fragments across sub-packages with deduplication.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {
                    "type": "array",
                    "description": "List of {package, markdown} dicts.",
                    "items": {"type": "object"},
                },
                "title": {"type": "string", "default": "Changelog"},
                "include_scope": {"type": "boolean", "default": True},
            },
            "required": ["packages"],
        },
    },
    {
        "name": "render_release_portal_html",
        "description": "Render a zero-CDN self-contained HTML release notes portal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string", "default": "Release Notes"},
            },
            "required": ["markdown"],
        },
    },
]


def _parse_semver(version: str) -> tuple[int, int, int, int, str] | None:
    cleaned = version.strip().lstrip("vV")
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", cleaned)
    if not m:
        return None
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    pre = m.group(4) or ""
    # Stable release ranks higher than pre-release
    return (major, minor, patch, 0 if pre else 1, pre)


def _version_sort_key(version: str) -> tuple[int, int, int, int, int, str]:
    if version.lower() == "unreleased":
        return (1, 999999, 999999, 999999, 1, "")
    sv = _parse_semver(version)
    if sv is None:
        return (0, 0, 0, 0, 0, version)
    return (0, sv[0], sv[1], sv[2], sv[3], sv[4])


def parse_changelog(markdown: str) -> dict[str, Any]:
    """Parse Keep-a-Changelog Markdown into structured releases."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    releases: list[dict[str, Any]] = []
    cur_rel: dict[str, Any] | None = None
    cur_cat: str | None = None

    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        m_rel = re.match(r"^##\s+\[?([^\]\s]+)\]?(?:\s*[-–—]\s*(\S+))?", s)
        if m_rel:
            cur_rel = {
                "version": m_rel.group(1).strip(),
                "date": (m_rel.group(2) or "").strip(),
                "categories": {},
            }
            releases.append(cur_rel)
            cur_cat = None
            continue
        m_cat = re.match(r"^###\s+(.+?)\s*$", s)
        if m_cat and cur_rel is not None:
            raw_cat = m_cat.group(1).strip()
            cur_cat = _CAT_LOOKUP.get(raw_cat.lower(), raw_cat)
            cur_rel["categories"].setdefault(cur_cat, [])
            continue
        m_item = re.match(r"^[-*+]\s+(.+)$", s)
        if m_item and cur_rel is not None:
            cat_key = cur_cat or "Changed"
            cur_rel["categories"].setdefault(cat_key, []).append(m_item.group(1).strip())

    total_entries = sum(len(items) for rel in releases for items in rel["categories"].values())
    return {
        "release_count": len(releases),
        "entry_count": total_entries,
        "releases": releases,
    }


def lint_changelog(markdown: str) -> dict[str, Any]:
    """Validate SemVer tags, ISO dates, descending order, duplicates, and category names."""
    parsed = parse_changelog(markdown)
    releases = parsed["releases"]
    issues: list[dict[str, str]] = []
    seen_versions: set[str] = set()
    prev_semver: tuple[int, int, int, int, str] | None = None
    prev_date: str | None = None

    if not releases:
        issues.append({"severity": "error", "code": "NO_RELEASES", "message": "No release headings found (expected '## [x.y.z] - YYYY-MM-DD')."})

    for rel in releases:
        ver = rel["version"]
        dt = rel["date"]
        vkey = ver.lower()
        if vkey in seen_versions:
            issues.append({"severity": "error", "code": "DUPLICATE_VERSION", "message": f"Duplicate release version: {ver}."})
        seen_versions.add(vkey)

        if vkey != "unreleased":
            sv = _parse_semver(ver)
            if sv is None:
                issues.append({"severity": "error", "code": "INVALID_SEMVER", "message": f"Invalid SemVer version '{ver}'."})
            else:
                if prev_semver is not None and sv > prev_semver:
                    issues.append({"severity": "warning", "code": "VERSION_ORDER", "message": f"Version '{ver}' is newer than previous release."})
                prev_semver = sv

            if not dt:
                issues.append({"severity": "warning", "code": "MISSING_DATE", "message": f"Release '{ver}' is missing a release date."})
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dt):
                issues.append({"severity": "error", "code": "INVALID_DATE", "message": f"Release '{ver}' date '{dt}' is not YYYY-MM-DD."})
            else:
                if prev_date is not None and dt > prev_date:
                    issues.append({"severity": "warning", "code": "DATE_ORDER", "message": f"Release '{ver}' date '{dt}' is newer than previous '{prev_date}'."})
                prev_date = dt

        if not rel["categories"] or all(not v for v in rel["categories"].values()):
            issues.append({"severity": "warning", "code": "EMPTY_RELEASE", "message": f"Release '{ver}' has no changelog entries."})
        for cat_name, entries in rel["categories"].items():
            if cat_name not in _CANONICAL_CATS:
                issues.append({"severity": "info", "code": "NON_STANDARD_CATEGORY", "message": f"Release '{ver}' uses non-standard category '{cat_name}'."})
            if not entries:
                issues.append({"severity": "warning", "code": "EMPTY_CATEGORY", "message": f"Release '{ver}' has empty category '{cat_name}'."})

    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "release_count": len(releases),
        "issue_count": len(issues),
        "issues": issues,
    }


def merge_package_changelogs(
    packages: list[dict[str, Any]],
    title: str = "Changelog",
    include_scope: bool = True,
) -> dict[str, Any]:
    """Merge multi-package Keep-a-Changelog Markdown files with deduplication."""
    if not isinstance(packages, list) or not packages:
        raise ValueError("packages must be a non-empty list")

    merged_map: dict[str, dict[str, Any]] = {}
    seen_entries: dict[tuple[str, str], set[str]] = defaultdict(set)
    dedup_count = 0

    for pkg in packages:
        pkg_name = str(pkg.get("package", "core")).strip() or "core"
        parsed = parse_changelog(str(pkg.get("markdown", "")))
        for rel in parsed["releases"]:
            ver = rel["version"]
            norm_ver = "Unreleased" if ver.lower() == "unreleased" else ver
            bucket = merged_map.setdefault(norm_ver, {"version": norm_ver, "date": rel["date"], "categories": defaultdict(list)})
            if rel["date"] and (not bucket["date"] or rel["date"] > bucket["date"]):
                bucket["date"] = rel["date"]
            for cat, items in rel["categories"].items():
                for item in items:
                    canon_item = re.sub(r"\s+", " ", item.strip().lower())
                    key = (norm_ver, cat)
                    if canon_item in seen_entries[key]:
                        dedup_count += 1
                        continue
                    seen_entries[key].add(canon_item)
                    rendered = f"**[{pkg_name}]** {item}" if include_scope else item
                    bucket["categories"][cat].append(rendered)

    ordered_versions = sorted(merged_map.keys(), key=_version_sort_key, reverse=True)
    md_lines = [f"# {title}", ""]
    releases_out: list[dict[str, Any]] = []

    for ver in ordered_versions:
        rel = merged_map[ver]
        header = f"## [{ver}]" + (f" - {rel['date']}" if rel["date"] and ver.lower() != "unreleased" else "")
        md_lines.append(header)
        md_lines.append("")
        cats_out: dict[str, list[str]] = {}
        ordered_cats = [c for c in _CANONICAL_CATS if c in rel["categories"]] + sorted(
            c for c in rel["categories"] if c not in _CANONICAL_CATS
        )
        for cat in ordered_cats:
            items = rel["categories"][cat]
            if not items:
                continue
            cats_out[cat] = items
            md_lines.append(f"### {cat}")
            for entry in items:
                md_lines.append(f"- {entry}")
            md_lines.append("")
        releases_out.append({"version": ver, "date": rel["date"], "categories": cats_out})

    return {
        "package_count": len(packages),
        "release_count": len(releases_out),
        "deduplicated_count": dedup_count,
        "releases": releases_out,
        "markdown": "\n".join(md_lines).strip(),
    }


def render_release_portal_html(markdown: str, title: str = "Release Notes") -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML release notes portal."""
    parsed = parse_changelog(markdown)
    safe_title = html.escape(title)
    nav_links: list[str] = []
    cards: list[str] = []

    for rel in parsed["releases"]:
        ver = str(rel["version"])
        dt = str(rel["date"])
        anchor = html.escape(re.sub(r"[^a-zA-Z0-9._-]+", "-", ver).strip("-") or "rel")
        nav_links.append(f'<li><a href="#rel-{anchor}">{html.escape(ver)}</a><span class="dt">{html.escape(dt)}</span></li>')
        cat_blocks: list[str] = []
        for cat, items in rel["categories"].items():
            color = _CAT_COLORS.get(cat, "#475569")
            li_html = "".join(f"<li>{html.escape(it)}</li>" for it in items)
            cat_blocks.append(f'<div class="cat"><span class="badge" style="background:{color}">{html.escape(cat)}</span><ul>{li_html}</ul></div>')
        cards.append(
            f'<article class="release" id="rel-{anchor}">'
            f'<div class="rel-head"><h2>{html.escape(ver)}</h2><span class="rel-date">{html.escape(dt or "Upcoming")}</span></div>'
            f'{"".join(cat_blocks)}</article>'
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; display: flex; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    aside { width: 250px; background: #0f172a; color: #e2e8f0; min-height: 100vh; padding: 22px 18px; position: sticky; top: 0; max-height: 100vh; overflow-y: auto; }
    aside h1 { font-size: 1.1rem; margin: 0 0 16px 0; color: #ffffff; }
    aside ul { list-style: none; padding: 0; margin: 0; }
    aside li { display: flex; justify-content: space-between; margin: 8px 0; font-size: 0.9rem; }
    aside a { color: #93c5fd; text-decoration: none; font-weight: 600; }
    .dt { color: #94a3b8; font-size: 0.78rem; }
    main { flex: 1; padding: 30px 40px; max-width: 880px; }
    .release { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 20px 24px; margin-bottom: 20px; }
    .rel-head { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; margin-bottom: 12px; }
    .rel-head h2 { margin: 0; font-size: 1.35rem; color: #0f172a; }
    .rel-date { color: #64748b; font-size: 0.88rem; }
    .badge { display: inline-block; color: #ffffff; padding: 2px 8px; border-radius: 4px; font-size: 0.76rem; font-weight: 700; margin-top: 6px; }
    .cat ul { margin: 6px 0 12px 18px; padding: 0; line-height: 1.6; font-size: 0.94rem; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body>"
        f'<aside><h1>{safe_title}</h1><ul>{"".join(nav_links)}</ul></aside>'
        f'<main>{"".join(cards)}</main></body></html>'
    )
    return {
        "title": title,
        "release_count": parsed["release_count"],
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_changelog":
        return parse_changelog(markdown=args.get("markdown", ""))
    if name == "lint_changelog":
        return lint_changelog(markdown=args.get("markdown", ""))
    if name == "merge_package_changelogs":
        return merge_package_changelogs(
            packages=args.get("packages", []),
            title=args.get("title", "Changelog"),
            include_scope=bool(args.get("include_scope", True)),
        )
    if name == "render_release_portal_html":
        return render_release_portal_html(markdown=args.get("markdown", ""), title=args.get("title", "Release Notes"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Monorepo Changelog Aggregator & Linter CLI")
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
