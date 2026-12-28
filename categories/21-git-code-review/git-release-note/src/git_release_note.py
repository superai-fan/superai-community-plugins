"""PR metadata categorizer and bilingual release notes generator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-git-release-note"

CATEGORY_ORDER = [
    "breaking",
    "security",
    "features",
    "fixes",
    "performance",
    "docs",
    "maintenance",
]

CATEGORY_HEADERS_EN: dict[str, str] = {
    "breaking": "Breaking Changes",
    "security": "Security Updates",
    "features": "New Features",
    "fixes": "Bug Fixes",
    "performance": "Performance Improvements",
    "docs": "Documentation",
    "maintenance": "Maintenance & Chores",
}

CATEGORY_HEADERS_ZH: dict[str, str] = {
    "breaking": "破坏性变更",
    "security": "安全更新",
    "features": "新功能",
    "fixes": "缺陷修复",
    "performance": "性能优化",
    "docs": "文档更新",
    "maintenance": "维护与工程改进",
}

LABEL_TO_CATEGORY: dict[str, str] = {
    "breaking": "breaking",
    "breaking-change": "breaking",
    "major": "breaking",
    "security": "security",
    "sec": "security",
    "cve": "security",
    "feat": "features",
    "feature": "features",
    "enhancement": "features",
    "fix": "fixes",
    "bug": "fixes",
    "bugfix": "fixes",
    "hotfix": "fixes",
    "perf": "performance",
    "performance": "performance",
    "docs": "docs",
    "documentation": "docs",
    "chore": "maintenance",
    "refactor": "maintenance",
    "ci": "maintenance",
    "deps": "maintenance",
    "dependencies": "maintenance",
}

PREFIX_TO_CATEGORY: dict[str, str] = {
    "feat": "features",
    "feature": "features",
    "fix": "fixes",
    "bugfix": "fixes",
    "perf": "performance",
    "sec": "security",
    "security": "security",
    "docs": "docs",
    "doc": "docs",
    "chore": "maintenance",
    "refactor": "maintenance",
    "ci": "maintenance",
    "build": "maintenance",
    "test": "maintenance",
}

CONV_PATTERN = r"^(?P<ptype>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?:\s*(?P<desc>.+)$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "categorize_merged_prs",
        "description": "Group merged PR metadata into breaking, security, features, fixes, performance, docs, and maintenance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "ignore_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "extract_contributors",
        "description": "Aggregate deduplicated PR authors and highlight first-time contributors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "previous_contributors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "suggest_release_bump",
        "description": "Recommend a SemVer major/minor/patch bump based on categorized merged PRs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "current_version": {"type": "string"},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "render_release_notes",
        "description": "Render categorized bilingual Markdown release notes with highlights and contributor credits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "version": {"type": "string"},
                "release_date": {"type": "string"},
                "language": {"type": "string", "enum": ["bilingual", "en", "zh"]},
                "previous_contributors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prs", "version"],
        },
    },
]


def _classify_pr(raw: dict[str, Any], ignore_set: set[str]) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        raise ValueError("Each PR entry must be a JSON object.")
    number = raw.get("number", raw.get("id"))
    if number is None:
        raise ValueError("Each PR entry requires 'number' or 'id'.")
    title = str(raw.get("title", "")).strip()
    if not title:
        raise ValueError(f"PR #{number} requires a non-empty 'title'.")
    author = str(raw.get("author", "unknown")).strip() or "unknown"
    labels = [str(lbl).strip().lower() for lbl in (raw.get("labels") or []) if str(lbl).strip()]
    if any(lbl in ignore_set for lbl in labels):
        return None

    scope = ""
    display_title = title
    is_breaking = bool(raw.get("breaking", False))
    cat = ""

    match = re.match(CONV_PATTERN, title)
    if match:
        ptype = match.group("ptype").lower()
        scope = (match.group("scope") or "").strip()
        if match.group("bang"):
            is_breaking = True
        display_title = match.group("desc").strip()
        cat = PREFIX_TO_CATEGORY.get(ptype, "")

    for lbl in labels:
        mapped = LABEL_TO_CATEGORY.get(lbl)
        if mapped == "breaking":
            is_breaking = True
        elif mapped and not cat:
            cat = mapped

    if is_breaking:
        cat = "breaking"
    elif not cat:
        cat = "maintenance"

    highlight = bool(raw.get("highlight", False)) or "highlight" in labels or cat in {"breaking", "security"}
    return {
        "number": number,
        "title": title,
        "display_title": display_title,
        "scope": scope,
        "author": author,
        "labels": labels,
        "category": cat,
        "breaking": is_breaking,
        "highlight": highlight,
    }


def categorize_merged_prs(
    prs: list[dict[str, Any]],
    ignore_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Categorize merged PR entries and exclude ignored labels."""
    if not isinstance(prs, list):
        raise ValueError("'prs' must be a list of PR objects.")
    ignore_set = {str(lbl).strip().lower() for lbl in (ignore_labels or ["skip-changelog", "no-release-note"])}
    buckets: dict[str, list[dict[str, Any]]] = {cat: [] for cat in CATEGORY_ORDER}
    included: list[dict[str, Any]] = []
    skipped = 0

    for raw in prs:
        item = _classify_pr(raw, ignore_set)
        if item is None:
            skipped += 1
            continue
        buckets[item["category"]].append(item)
        included.append(item)

    counts = {cat: len(buckets[cat]) for cat in CATEGORY_ORDER}
    highlights = [p for p in included if p["highlight"]]
    return {
        "total_input_prs": len(prs),
        "included_count": len(included),
        "skipped_count": skipped,
        "highlight_count": len(highlights),
        "counts_by_category": counts,
        "buckets": buckets,
        "highlights": highlights,
    }


def extract_contributors(
    prs: list[dict[str, Any]],
    previous_contributors: list[str] | None = None,
) -> dict[str, Any]:
    """Extract sorted contributor counts and mark first-time contributors."""
    if not isinstance(prs, list):
        raise ValueError("'prs' must be a list of PR objects.")
    prev = {str(c).strip().lower() for c in (previous_contributors or []) if str(c).strip()}
    counts: Counter[str] = Counter()
    for raw in prs:
        if not isinstance(raw, dict):
            raise ValueError("Each PR entry must be a JSON object.")
        author = str(raw.get("author", "")).strip()
        if author:
            counts[author] += 1

    contributors = [
        {
            "author": author,
            "pr_count": cnt,
            "first_time": author.lower() not in prev if previous_contributors is not None else False,
        }
        for author, cnt in counts.most_common()
    ]
    contributors.sort(key=lambda c: (-c["pr_count"], c["author"]))
    first_timers = [c["author"] for c in contributors if c["first_time"]]
    return {
        "contributor_count": len(contributors),
        "first_time_count": len(first_timers),
        "first_time_contributors": first_timers,
        "contributors": contributors,
    }


def _bump_semver(current: str, bump: str) -> str | None:
    cleaned = current.strip()
    has_v = cleaned.startswith("v")
    body = cleaned[1:] if has_v else cleaned
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)$", body)
    if not match:
        return None
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if bump == "major":
        major, minor, patch = major + 1, 0, 0
    elif bump == "minor":
        minor, patch = minor + 1, 0
    elif bump == "patch":
        patch += 1
    prefix = "v" if has_v else ""
    return f"{prefix}{major}.{minor}.{patch}"


def suggest_release_bump(
    prs: list[dict[str, Any]],
    current_version: str = "1.0.0",
) -> dict[str, Any]:
    """Recommend major/minor/patch SemVer bump based on categorized PRs."""
    cat = categorize_merged_prs(prs)
    counts = cat["counts_by_category"]
    if counts["breaking"] > 0:
        bump = "major"
        reason = f"Contains {counts['breaking']} breaking change PR(s)."
    elif counts["features"] > 0:
        bump = "minor"
        reason = f"Contains {counts['features']} new feature PR(s) with no breaking changes."
    elif cat["included_count"] > 0:
        bump = "patch"
        reason = "Contains fixes, security, performance, docs, or maintenance updates only."
    else:
        bump = "none"
        reason = "No release-note-eligible PRs included."

    next_ver = _bump_semver(current_version, bump) if bump != "none" else current_version
    return {
        "current_version": current_version,
        "recommended_bump": bump,
        "next_version": next_ver,
        "reason": reason,
        "counts_by_category": counts,
    }


def _header_text(cat: str, language: str) -> str:
    if language == "en":
        return CATEGORY_HEADERS_EN[cat]
    if language == "zh":
        return CATEGORY_HEADERS_ZH[cat]
    return f"{CATEGORY_HEADERS_EN[cat]} / {CATEGORY_HEADERS_ZH[cat]}"


def render_release_notes(
    prs: list[dict[str, Any]],
    version: str,
    release_date: str | None = None,
    language: str = "bilingual",
    previous_contributors: list[str] | None = None,
) -> dict[str, Any]:
    """Generate categorized Markdown release notes with badges and contributor credits."""
    ver = str(version).strip()
    if not ver:
        raise ValueError("'version' must be non-empty.")
    lang = language if language in {"bilingual", "en", "zh"} else "bilingual"
    cat = categorize_merged_prs(prs)
    contrib = extract_contributors(prs, previous_contributors=previous_contributors)

    title_line = f"# Release {ver}" + (f" ({release_date})" if release_date else "")
    lines = [title_line, ""]

    if cat["highlights"]:
        lines.append("## Highlights / 核心亮点" if lang == "bilingual" else ("## Highlights" if lang == "en" else "## 核心亮点"))
        lines.append("")
        for item in cat["highlights"]:
            badge = "[BREAKING]" if item["breaking"] else ("[SECURITY]" if item["category"] == "security" else "[HIGHLIGHT]")
            lines.append(f"- **{badge}** {item['display_title']} (#{item['number']}) — @{item['author']}")
        lines.append("")

    for key in CATEGORY_ORDER:
        items = cat["buckets"][key]
        if not items:
            continue
        lines.append(f"## {_header_text(key, lang)}")
        lines.append("")
        for item in items:
            scope_prefix = f"**{item['scope']}**: " if item["scope"] else ""
            lines.append(f"- {scope_prefix}{item['display_title']} (#{item['number']}) — @{item['author']}")
        lines.append("")

    if contrib["contributors"]:
        lines.append("## Contributors / 贡献者鸣谢" if lang == "bilingual" else ("## Contributors" if lang == "en" else "## 贡献者鸣谢"))
        lines.append("")
        names = []
        for entry in contrib["contributors"]:
            tag = " *(first-time)*" if entry["first_time"] else ""
            names.append(f"@{entry['author']} ({entry['pr_count']}){tag}")
        lines.append(", ".join(names))

    return {
        "version": ver,
        "included_count": cat["included_count"],
        "counts_by_category": cat["counts_by_category"],
        "contributor_count": contrib["contributor_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-release-note."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "categorize_merged_prs":
        return categorize_merged_prs(
            prs=args.get("prs", []),
            ignore_labels=args.get("ignore_labels"),
        )
    if name == "extract_contributors":
        return extract_contributors(
            prs=args.get("prs", []),
            previous_contributors=args.get("previous_contributors"),
        )
    if name == "suggest_release_bump":
        return suggest_release_bump(
            prs=args.get("prs", []),
            current_version=str(args.get("current_version", "1.0.0")),
        )
    if name == "render_release_notes":
        return render_release_notes(
            prs=args.get("prs", []),
            version=str(args.get("version", "")),
            release_date=args.get("release_date"),
            language=str(args.get("language", "bilingual")),
            previous_contributors=args.get("previous_contributors"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_release_note", description="PR metadata release notes CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
