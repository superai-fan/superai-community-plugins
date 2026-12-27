"""Keep-a-Changelog [Unreleased] validator, SemVer bumper, and release promoter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-changelog-semver"

_DEFAULT_REPO_URL = "https://repo.example.com/project"
_VALID_CATEGORIES = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
_RELEASE_HEAD_PAT = r"^##[ \t]+\[([^\]]+)\](?:[ \t]*-[ \t]*(\d{4}-\d{2}-\d{2}))?[ \t]*$"
_CAT_HEAD_PAT = r"^###[ \t]+([A-Za-z]+)[ \t]*$"
_SEMVER_PAT = r"^v?(\d+)\.(\d+)\.(\d+)$"
_COMPARE_DEF_PAT = r"^\[([^\]]+)\]:[ \t]+(\S+)[ \t]*$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_unreleased",
        "description": "Validate Keep-a-Changelog [Unreleased] section headings and entry formatting.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "recommend_next_version",
        "description": "Recommend the next SemVer version bump based on [Unreleased] categories and breaking notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "current_version": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "promote_unreleased",
        "description": "Promote [Unreleased] items into a dated SemVer heading and update compare links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "version": {"type": "string"},
                "release_date": {"type": "string"},
                "repo_url": {"type": "string"},
            },
            "required": ["markdown", "version", "release_date"],
        },
    },
    {
        "name": "list_release_history",
        "description": "List all released SemVer headings, dates, and entry counts from a changelog.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _safe_repo_url(raw: str | None) -> str:
    cand = (raw or "").strip()
    if not cand.startswith(("https://", "http://")):
        return _DEFAULT_REPO_URL
    return cand.rstrip("/")


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    m = re.match(_SEMVER_PAT, str(raw).strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _parse_sections(markdown: str) -> tuple[list[dict[str, Any]], int | None, int | None]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    sections: list[dict[str, Any]] = []
    unrel_start: int | None = None
    unrel_end: int | None = None

    i = 0
    while i < len(lines):
        rm = re.match(_RELEASE_HEAD_PAT, lines[i])
        if rm:
            ver = rm.group(1).strip()
            rdate = rm.group(2) or ""
            start = i
            j = i + 1
            while j < len(lines) and not re.match(_RELEASE_HEAD_PAT, lines[j]) and not re.match(_COMPARE_DEF_PAT, lines[j]):
                j += 1
            body = lines[start + 1 : j]
            if ver.lower() == "unreleased":
                unrel_start, unrel_end = start, j
            cats: dict[str, list[str]] = {}
            cur_cat = ""
            for bl in body:
                cm = re.match(_CAT_HEAD_PAT, bl)
                if cm:
                    cur_cat = cm.group(1).strip()
                    cats.setdefault(cur_cat, [])
                elif bl.lstrip().startswith(("-", "*")) and cur_cat:
                    entry = bl.lstrip()[1:].strip()
                    if entry:
                        cats[cur_cat].append(entry)
            sections.append(
                {
                    "version": ver,
                    "date": rdate,
                    "start": start,
                    "end": j,
                    "categories": cats,
                    "body_lines": body,
                }
            )
            i = j
            continue
        i += 1
    return sections, unrel_start, unrel_end


def validate_unreleased(markdown: str) -> dict[str, Any]:
    """Validate [Unreleased] structure, category names, and bullet presence."""
    sections, u_start, _ = _parse_sections(markdown)
    issues: list[dict[str, str]] = []
    if u_start is None:
        issues.append({"severity": "error", "code": "missing_unreleased", "message": "Missing ## [Unreleased] heading"})
        return {"valid": False, "entry_count": 0, "categories": {}, "issues": issues}

    unrel = next(s for s in sections if s["version"].lower() == "unreleased")
    total_entries = sum(len(v) for v in unrel["categories"].values())
    for cat, entries in unrel["categories"].items():
        if cat not in _VALID_CATEGORIES:
            issues.append(
                {
                    "severity": "warning",
                    "code": "unknown_category",
                    "message": f"Non-standard category '### {cat}' (expected {', '.join(_VALID_CATEGORIES)})",
                }
            )
        if not entries:
            issues.append(
                {
                    "severity": "warning",
                    "code": "empty_category",
                    "message": f"Empty category '### {cat}' inside [Unreleased]",
                }
            )
    if total_entries == 0:
        issues.append({"severity": "error", "code": "empty_unreleased", "message": "[Unreleased] contains no entries to release"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "entry_count": total_entries,
        "categories": unrel["categories"],
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def list_release_history(markdown: str) -> dict[str, Any]:
    """Return all released SemVer versions, dates, and entry counts."""
    sections, _, _ = _parse_sections(markdown)
    releases = [
        {
            "version": s["version"],
            "date": s["date"],
            "entry_count": sum(len(v) for v in s["categories"].values()),
            "categories": {k: len(v) for k, v in s["categories"].items()},
        }
        for s in sections
        if s["version"].lower() != "unreleased"
    ]
    return {"release_count": len(releases), "releases": releases}


def recommend_next_version(markdown: str, current_version: str | None = None) -> dict[str, Any]:
    """Analyze [Unreleased] changes and recommend major, minor, or patch bump."""
    val = validate_unreleased(markdown)
    hist = list_release_history(markdown)
    base_ver = current_version or (hist["releases"][0]["version"] if hist["releases"] else "0.1.0")
    sv = _parse_semver(base_ver)
    if sv is None:
        raise ValueError(f"Invalid current_version SemVer: {base_ver}")

    cats = val["categories"]
    all_text = " ".join(item for items in cats.values() for item in items).lower()
    has_breaking = "breaking" in all_text or "incompatible" in all_text or "removed" in {k.lower() for k in cats}
    has_feature = any(k in ("Added", "Deprecated") and cats[k] for k in cats)

    if has_breaking and sv[0] >= 1:
        bump = "major"
        nxt = f"{sv[0] + 1}.0.0"
    elif has_feature or (has_breaking and sv[0] == 0):
        bump = "minor"
        nxt = f"{sv[0]}.{sv[1] + 1}.0"
    elif val["entry_count"] > 0:
        bump = "patch"
        nxt = f"{sv[0]}.{sv[1]}.{sv[2] + 1}"
    else:
        bump = "none"
        nxt = f"{sv[0]}.{sv[1]}.{sv[2]}"

    return {
        "current_version": f"{sv[0]}.{sv[1]}.{sv[2]}",
        "recommended_bump": bump,
        "recommended_version": nxt,
        "entry_count": val["entry_count"],
    }


def promote_unreleased(
    markdown: str,
    version: str,
    release_date: str,
    repo_url: str | None = None,
) -> dict[str, Any]:
    """Promote [Unreleased] into a dated SemVer heading and refresh compare links."""
    sv = _parse_semver(version)
    if sv is None:
        raise ValueError(f"Invalid SemVer version: {version}")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(release_date).strip()):
        raise ValueError("release_date must be YYYY-MM-DD")
    ver_clean = f"{sv[0]}.{sv[1]}.{sv[2]}"
    val = validate_unreleased(markdown)
    if not val["valid"]:
        raise ValueError(val["issues"][0]["message"])

    base_url = _safe_repo_url(repo_url)
    sections, u_start, u_end = _parse_sections(markdown)
    assert u_start is not None and u_end is not None
    hist = list_release_history(markdown)
    prev_ver = hist["releases"][0]["version"].lstrip("vV") if hist["releases"] else ""

    lines = markdown.splitlines()
    unrel_body = [ln for ln in lines[u_start + 1 : u_end]]
    while unrel_body and not unrel_body[0].strip():
        unrel_body.pop(0)
    while unrel_body and not unrel_body[-1].strip():
        unrel_body.pop()

    # Strip existing compare links at bottom so we can rewrite cleanly.
    link_map: dict[str, str] = {}
    content_lines: list[str] = []
    for idx, ln in enumerate(lines):
        if u_start <= idx < u_end:
            if idx == u_start:
                content_lines.append("## [Unreleased]")
                content_lines.append("")
                content_lines.append(f"## [{ver_clean}] - {release_date.strip()}")
                content_lines.append("")
                content_lines.extend(unrel_body)
                content_lines.append("")
            continue
        cm = re.match(_COMPARE_DEF_PAT, ln)
        if cm:
            link_map[cm.group(1).strip()] = cm.group(2).strip()
            continue
        content_lines.append(ln)

    while content_lines and not content_lines[-1].strip():
        content_lines.pop()

    # Build refreshed compare links with [Unreleased] and new version at the top.
    new_links = [f"[Unreleased]: {base_url}/compare/v{ver_clean}...HEAD"]
    if prev_ver:
        new_links.append(f"[{ver_clean}]: {base_url}/compare/v{prev_ver}...v{ver_clean}")
    else:
        new_links.append(f"[{ver_clean}]: {base_url}/releases/tag/v{ver_clean}")
    for k, url in link_map.items():
        if k.lower() != "unreleased" and k != ver_clean:
            new_links.append(f"[{k}]: {url}")

    result_md = "\n".join(content_lines) + "\n\n" + "\n".join(new_links) + "\n"
    return {
        "promoted_version": ver_clean,
        "previous_version": prev_ver or None,
        "release_date": release_date.strip(),
        "entry_count": val["entry_count"],
        "markdown": result_md,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_unreleased":
        return validate_unreleased(args.get("markdown", ""))
    if name == "recommend_next_version":
        return recommend_next_version(args.get("markdown", ""), current_version=args.get("current_version"))
    if name == "promote_unreleased":
        return promote_unreleased(
            args.get("markdown", ""),
            version=str(args.get("version", "")),
            release_date=str(args.get("release_date", "")),
            repo_url=args.get("repo_url"),
        )
    if name == "list_release_history":
        return list_release_history(args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SemVer changelog promoter CLI")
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
