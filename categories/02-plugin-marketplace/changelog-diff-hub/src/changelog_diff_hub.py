"""Pure-stdlib multi-plugin Keep-a-Changelog aggregator and release bulletin builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-changelog-diff-hub"

VALID_SECTIONS: tuple[str, ...] = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
_SECTION_MAP = {s.lower(): s for s in VALID_SECTIONS}

_RELEASE_RE = re.compile(r"^##\s+\[?([^\]\s]+)\]?(?:\s*[-–]\s*(\d{4}-\d{2}-\d{2}))?\s*$")
_SECTION_RE = re.compile(r"^###\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
_BREAKING_RE = re.compile(r"\b(breaking|breaking change|incompatible|removed api|drop support)\b|破坏性|不兼容", re.IGNORECASE)
_SECURITY_RE = re.compile(r"\b(security|cve-\d{4}-\d+|vuln|vulnerability|xss|csrf|injection|auth bypass)\b|安全修复|漏洞", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_keepachangelog",
        "description": "Parse Keep-a-Changelog Markdown into structured releases and categorized items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "plugin_name": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "filter_changelog_entries",
        "description": "Filter changelog entries across plugins by date window, section, or keyword.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelogs": {"type": "object", "description": "Mapping plugin_name -> changelog markdown."},
                "since": {"type": "string"},
                "until": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "string"}},
                "keyword": {"type": "string"},
            },
            "required": ["changelogs"],
        },
    },
    {
        "name": "extract_breaking_and_security",
        "description": "Extract breaking changes, deprecations, removals, and security fixes across plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelogs": {"type": "object"},
            },
            "required": ["changelogs"],
        },
    },
    {
        "name": "merge_release_bulletin",
        "description": "Merge multiple plugin changelogs into one bilingual EN/ZH Markdown release bulletin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelogs": {"type": "object"},
                "title": {"type": "string"},
                "since": {"type": "string"},
            },
            "required": ["changelogs"],
        },
    },
    {
        "name": "lint_changelog_format",
        "description": "Validate Keep-a-Changelog formatting rules, SemVer headers, and ISO dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def parse_keepachangelog(markdown: str, plugin_name: str = "plugin") -> dict[str, Any]:
    """Parse Keep-a-Changelog formatted Markdown text."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    releases: list[dict[str, Any]] = []
    cur_release: dict[str, Any] | None = None
    cur_section: str | None = None
    unknown_sections: list[str] = []

    for line in markdown.splitlines():
        rm = _RELEASE_RE.match(line.strip())
        if rm:
            version = rm.group(1).strip()
            date = rm.group(2) or ""
            cur_release = {"version": version, "date": date, "sections": {}}
            releases.append(cur_release)
            cur_section = None
            continue
        sm = _SECTION_RE.match(line.strip())
        if sm and cur_release is not None:
            raw_sec = sm.group(1).strip()
            canonical = _SECTION_MAP.get(raw_sec.lower())
            if canonical is None:
                unknown_sections.append(raw_sec)
                canonical = raw_sec
            cur_section = canonical
            cur_release["sections"].setdefault(cur_section, [])
            continue
        bm = _BULLET_RE.match(line)
        if bm and cur_release is not None and cur_section is not None:
            text = bm.group(1).strip()
            is_breaking = bool(_BREAKING_RE.search(text)) or cur_section == "Removed"
            is_security = bool(_SECURITY_RE.search(text)) or cur_section == "Security"
            cur_release["sections"][cur_section].append({
                "text": text,
                "breaking": is_breaking,
                "security": is_security,
            })

    total_items = sum(
        len(items)
        for rel in releases
        for items in rel["sections"].values()
    )
    return {
        "plugin": plugin_name,
        "release_count": len(releases),
        "total_items": total_items,
        "unknown_sections": sorted(set(unknown_sections)),
        "releases": releases,
    }


def _flatten_changelogs(changelogs: dict[str, str]) -> list[dict[str, Any]]:
    if not isinstance(changelogs, dict):
        raise ValueError("changelogs must be an object mapping plugin name to markdown")
    flat: list[dict[str, Any]] = []
    for plugin_name, md in sorted(changelogs.items()):
        parsed = parse_keepachangelog(str(md), plugin_name=str(plugin_name))
        for rel in parsed["releases"]:
            for sec, items in rel["sections"].items():
                for item in items:
                    flat.append({
                        "plugin": str(plugin_name),
                        "version": rel["version"],
                        "date": rel["date"],
                        "section": sec,
                        "text": item["text"],
                        "breaking": item["breaking"],
                        "security": item["security"],
                    })
    return flat


def filter_changelog_entries(
    changelogs: dict[str, str],
    since: str | None = None,
    until: str | None = None,
    sections: list[str] | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    """Filter changelog items across plugins."""
    items = _flatten_changelogs(changelogs)
    sec_filter = {s.strip().lower() for s in sections} if sections else None
    kw = keyword.strip().lower() if keyword else ""

    matched: list[dict[str, Any]] = []
    for entry in items:
        if since and (not entry["date"] or entry["date"] < since):
            continue
        if until and (not entry["date"] or entry["date"] > until):
            continue
        if sec_filter is not None and entry["section"].lower() not in sec_filter:
            continue
        if kw and kw not in entry["text"].lower() and kw not in entry["plugin"].lower():
            continue
        matched.append(entry)

    return {
        "total_scanned": len(items),
        "matched_count": len(matched),
        "entries": matched,
    }


def extract_breaking_and_security(changelogs: dict[str, str]) -> dict[str, Any]:
    """Extract breaking changes, deprecations, removals, and security items."""
    items = _flatten_changelogs(changelogs)
    breaking = [e for e in items if e["breaking"]]
    security = [e for e in items if e["security"]]
    deprecations = [e for e in items if e["section"] == "Deprecated"]

    urgency = "critical" if security else ("high" if breaking else ("medium" if deprecations else "low"))
    return {
        "urgency": urgency,
        "breaking_count": len(breaking),
        "security_count": len(security),
        "deprecation_count": len(deprecations),
        "breaking": breaking,
        "security": security,
        "deprecations": deprecations,
    }


def merge_release_bulletin(
    changelogs: dict[str, str],
    title: str = "SuperAI Plugin Release Bulletin",
    since: str | None = None,
) -> dict[str, Any]:
    """Merge multiple plugin changelogs into one bilingual Markdown bulletin."""
    filtered = filter_changelog_entries(changelogs, since=since)["entries"]
    filtered.sort(key=lambda e: (e["date"], e["plugin"], e["version"]), reverse=True)
    grouped: dict[str, list[dict[str, Any]]] = {s: [] for s in VALID_SECTIONS}
    for entry in filtered:
        key = entry["section"] if entry["section"] in grouped else "Changed"
        grouped[key].append(entry)

    alerts = extract_breaking_and_security(changelogs)
    zh_labels = {
        "Security": "安全修复",
        "Removed": "已移除",
        "Deprecated": "已废弃",
        "Added": "新增功能",
        "Changed": "变更优化",
        "Fixed": "缺陷修复",
    }
    lines = [
        f"# {title}",
        "",
        f"- Plugins / 插件数: {len(changelogs)} | Entries / 条目数: {len(filtered)} | Urgency / 紧急度: `{alerts['urgency']}`",
        "",
    ]
    for sec in ("Security", "Removed", "Deprecated", "Added", "Changed", "Fixed"):
        bucket = grouped[sec]
        if not bucket:
            continue
        lines.append(f"## {sec} / {zh_labels[sec]}")
        for item in bucket:
            date_tag = f" ({item['date']})" if item["date"] else ""
            lines.append(f"- **`{item['plugin']}` `{item['version']}`**{date_tag}: {item['text']}")
        lines.append("")

    return {
        "title": title,
        "plugin_count": len(changelogs),
        "entry_count": len(filtered),
        "urgency": alerts["urgency"],
        "markdown": "\n".join(lines).strip(),
    }


def lint_changelog_format(markdown: str) -> dict[str, Any]:
    """Validate Keep-a-Changelog structural rules."""
    parsed = parse_keepachangelog(markdown)
    errors: list[str] = []
    warnings: list[str] = []
    seen_versions: set[str] = set()

    if not parsed["releases"]:
        errors.append("No release headings matching '## [version] - YYYY-MM-DD' found")
    for rel in parsed["releases"]:
        ver = rel["version"]
        if ver in seen_versions:
            errors.append(f"Duplicate release version heading: {ver}")
        seen_versions.add(ver)
        if ver.lower() != "unreleased":
            if not _SEMVER_RE.match(ver):
                errors.append(f"Invalid SemVer version in heading: {ver}")
            if not rel["date"]:
                warnings.append(f"Release {ver} is missing ISO date (YYYY-MM-DD)")
        if not rel["sections"]:
            warnings.append(f"Release {ver} has no subsections")
        for sec, items in rel["sections"].items():
            if not items:
                warnings.append(f"Release {ver} section '{sec}' is empty")

    for unk in parsed["unknown_sections"]:
        warnings.append(f"Non-standard section name: '{unk}'")

    return {
        "valid": len(errors) == 0,
        "release_count": parsed["release_count"],
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_keepachangelog":
            res = parse_keepachangelog(args["markdown"], plugin_name=str(args.get("plugin_name", "plugin")))
        elif tool_name == "filter_changelog_entries":
            res = filter_changelog_entries(
                args["changelogs"],
                since=args.get("since"),
                until=args.get("until"),
                sections=args.get("sections"),
                keyword=args.get("keyword"),
            )
        elif tool_name == "extract_breaking_and_security":
            res = extract_breaking_and_security(args["changelogs"])
        elif tool_name == "merge_release_bulletin":
            res = merge_release_bulletin(
                args["changelogs"],
                title=str(args.get("title", "SuperAI Plugin Release Bulletin")),
                since=args.get("since"),
            )
        elif tool_name == "lint_changelog_format":
            res = lint_changelog_format(args["markdown"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-plugin changelog diff hub")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
