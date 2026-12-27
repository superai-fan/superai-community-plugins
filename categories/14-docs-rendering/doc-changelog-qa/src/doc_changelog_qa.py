"""Keep-a-Changelog 1.1 taxonomy, date, SemVer order, and compare-link auditor."""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-changelog-qa"

_VALID_CATEGORIES = frozenset({"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"})
_HEAD_PAT = r"^##[ \t]+\[([^\]]+)\](?:[ \t]*-[ \t]*([^\s]+))?(?:[ \t]+\[YANKED\])?[ \t]*$"
_CAT_PAT = r"^###[ \t]+(.+?)[ \t]*$"
_LINK_DEF_PAT = r"^\[([^\]]+)\]:[ \t]+(\S+)[ \t]*$"
_SEMVER_PAT = r"^v?(\d+)\.(\d+)\.(\d+)$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_changelog",
        "description": "Audit a CHANGELOG.md file for Keep-a-Changelog taxonomy, dates, ordering, and links.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "check_version_ordering",
        "description": "Verify SemVer versions and release dates appear in descending order without duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "check_compare_links",
        "description": "Verify every changelog heading has a matching bottom compare link with no orphan links.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "render_changelog_qa_markdown",
        "description": "Render a Markdown QA report summarizing changelog compliance score and findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}, "title": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    m = re.match(_SEMVER_PAT, raw.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _parse_doc(markdown: str) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    sections: list[dict[str, Any]] = []
    links: dict[str, str] = {}
    dup_links: list[str] = []
    cur: dict[str, Any] | None = None
    cur_cat: str | None = None

    for line_no, line in enumerate(lines, start=1):
        lm = re.match(_LINK_DEF_PAT, line)
        if lm:
            key = lm.group(1).strip()
            if key in links:
                dup_links.append(key)
            links[key] = lm.group(2).strip()
            cur = None
            cur_cat = None
            continue
        hm = re.match(_HEAD_PAT, line)
        if hm:
            cur = {
                "line": line_no,
                "version": hm.group(1).strip(),
                "date": (hm.group(2) or "").strip(),
                "categories": [],
                "entries": 0,
            }
            sections.append(cur)
            cur_cat = None
            continue
        if cur is not None:
            cm = re.match(_CAT_PAT, line)
            if cm:
                cname = cm.group(1).strip()
                cur_cat = cname
                cur["categories"].append({"name": cname, "line": line_no, "entries": 0})
                continue
            if cur_cat is not None and line.lstrip().startswith(("-", "*")):
                if line.lstrip()[1:].strip():
                    cur["categories"][-1]["entries"] += 1
                    cur["entries"] += 1

    return sections, links, dup_links


def check_version_ordering(markdown: str) -> dict[str, Any]:
    """Verify descending SemVer and date monotonicity across releases."""
    sections, _, _ = _parse_doc(markdown)
    issues: list[dict[str, Any]] = []
    seen_vers: set[str] = set()
    prev_sv: tuple[int, int, int] | None = None
    prev_date: date | None = None
    releases = [s for s in sections if s["version"].lower() != "unreleased"]

    for s in releases:
        ver = s["version"]
        if ver in seen_vers:
            issues.append({"line": s["line"], "severity": "error", "code": "duplicate_version", "message": f"Duplicate version '{ver}'"})
        seen_vers.add(ver)

        sv = _parse_semver(ver)
        if sv is None:
            issues.append({"line": s["line"], "severity": "error", "code": "invalid_semver", "message": f"Invalid SemVer '{ver}'"})
        else:
            if prev_sv is not None and sv >= prev_sv:
                issues.append({"line": s["line"], "severity": "error", "code": "version_order", "message": f"Version '{ver}' is not strictly less than previous '{'.'.join(map(str, prev_sv))}'"})
            prev_sv = sv

        if not s["date"]:
            issues.append({"line": s["line"], "severity": "error", "code": "missing_date", "message": f"Release '{ver}' missing ISO date"})
        else:
            try:
                rd = date.fromisoformat(s["date"])
                if prev_date is not None and rd > prev_date:
                    issues.append({"line": s["line"], "severity": "warning", "code": "date_order", "message": f"Release '{ver}' date {rd.isoformat()} is newer than previous {prev_date.isoformat()}"})
                prev_date = rd
            except ValueError:
                issues.append({"line": s["line"], "severity": "error", "code": "invalid_date", "message": f"Release '{ver}' has invalid date '{s['date']}'"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "release_count": len(releases),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def check_compare_links(markdown: str) -> dict[str, Any]:
    """Check that all changelog version headings match bottom reference links."""
    sections, links, dup_links = _parse_doc(markdown)
    heading_labels = {s["version"] for s in sections}
    link_labels = set(links.keys())
    missing = sorted(heading_labels - link_labels)
    orphan = sorted(link_labels - heading_labels)
    issues: list[dict[str, Any]] = []
    for m in missing:
        issues.append({"line": 0, "severity": "warning", "code": "missing_compare_link", "message": f"Missing bottom compare link for '[{m}]'"})
    for o in orphan:
        issues.append({"line": 0, "severity": "warning", "code": "orphan_compare_link", "message": f"Orphan compare link '[{o}]' has no matching heading"})
    for d in sorted(set(dup_links)):
        issues.append({"line": 0, "severity": "error", "code": "duplicate_compare_link", "message": f"Duplicate compare link '[{d}]'"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "missing_links": missing,
        "orphan_links": orphan,
        "duplicate_links": sorted(set(dup_links)),
        "issues": issues,
    }


def audit_changelog(markdown: str) -> dict[str, Any]:
    """Run full Keep-a-Changelog format, ordering, and compare-link audit."""
    sections, _, _ = _parse_doc(markdown)
    order_res = check_version_ordering(markdown)
    link_res = check_compare_links(markdown)
    issues: list[dict[str, Any]] = list(order_res["issues"]) + list(link_res["issues"])

    if not any(s["version"].lower() == "unreleased" for s in sections):
        issues.append({"line": 1, "severity": "warning", "code": "missing_unreleased", "message": "Missing ## [Unreleased] section"})

    for s in sections:
        if s["version"].lower() != "unreleased" and s["entries"] == 0:
            issues.append({"line": s["line"], "severity": "warning", "code": "empty_release", "message": f"Release '{s['version']}' has no entries"})
        for cat in s["categories"]:
            if cat["name"] not in _VALID_CATEGORIES:
                issues.append({"line": cat["line"], "severity": "warning", "code": "invalid_category", "message": f"Non-standard category '### {cat['name']}'"})
            if cat["entries"] == 0:
                issues.append({"line": cat["line"], "severity": "warning", "code": "empty_category", "message": f"Empty category '### {cat['name']}'"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = len(issues) - errors
    score = round(max(0.0, 100.0 - errors * 20.0 - warnings * 5.0), 1)
    return {
        "valid": errors == 0,
        "section_count": len(sections),
        "release_count": order_res["release_count"],
        "error_count": errors,
        "warning_count": warnings,
        "score": score,
        "issues": issues,
    }


def render_changelog_qa_markdown(markdown: str, title: str = "CHANGELOG QA Report") -> dict[str, Any]:
    """Format changelog audit results as a Markdown summary."""
    res = audit_changelog(markdown)
    status = "PASS" if res["valid"] else "FAIL"
    lines = [
        f"# {title}",
        "",
        f"- **Status:** {status} | **Score:** {res['score']:.1f}/100 | **Releases:** {res['release_count']} | **Errors:** {res['error_count']} | **Warnings:** {res['warning_count']}",
    ]
    if res["issues"]:
        lines.extend(["", "| Line | Severity | Code | Message |", "| ---: | :---: | --- | --- |"])
        for iss in res["issues"]:
            lines.append(f"| {iss['line'] or '-'} | {iss['severity']} | `{iss['code']}` | {iss['message']} |")
    return {"valid": res["valid"], "score": res["score"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_changelog":
        return audit_changelog(args.get("markdown", ""))
    if name == "check_version_ordering":
        return check_version_ordering(args.get("markdown", ""))
    if name == "check_compare_links":
        return check_compare_links(args.get("markdown", ""))
    if name == "render_changelog_qa_markdown":
        return render_changelog_qa_markdown(args.get("markdown", ""), title=str(args.get("title", "CHANGELOG QA Report")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keep-a-Changelog auditor CLI")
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
