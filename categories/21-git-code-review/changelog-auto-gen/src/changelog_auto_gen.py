"""Conventional Commits parser, SemVer calculator, and Keep-a-Changelog generator.

Pure Python 3.12 standard library implementation. Offline only.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import json
import re
from typing import Any

PLUGIN_ID = "superai-changelog-auto-gen"

COMMIT_HEADER_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?:\s+(?P<desc>.+?)\s*$"
)
SEMVER_RE = re.compile(
    r"^(?P<prefix>v)?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)(?:-(?P<pre>[0-9A-Za-z.-]+))?$"
)
BREAKING_FOOTER_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(.+)$", re.MULTILINE)
ISSUE_REF_RE = re.compile(r"(?:^|\s)#(\d+)\b")

KNOWN_TYPES = (
    "feat",
    "fix",
    "perf",
    "refactor",
    "docs",
    "style",
    "test",
    "build",
    "ci",
    "chore",
    "revert",
)

SECTION_TITLES: dict[str, str] = {
    "breaking": "Breaking Changes",
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Performance",
    "docs": "Documentation",
    "refactor": "Changed",
    "revert": "Reverted",
    "test": "Tests",
    "build": "Build",
    "ci": "CI",
    "chore": "Maintenance",
    "style": "Style",
    "other": "Other",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_conventional_commits",
        "description": "Parse commit messages (strings or objects) using Conventional Commits syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {
                    "type": "array",
                    "description": "List of commit strings or {sha, message, body, author, date} objects.",
                },
            },
            "required": ["commits"],
        },
    },
    {
        "name": "calculate_semver_bump",
        "description": "Compute next SemVer version and bump type from commit list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "string", "description": "Current SemVer string, e.g. 1.2.3"},
                "commits": {"type": "array", "description": "Commit strings or objects."},
                "pre_1_0_strict": {"type": "boolean", "default": False},
            },
            "required": ["current_version", "commits"],
        },
    },
    {
        "name": "generate_changelog",
        "description": "Generate Keep-a-Changelog Markdown and release-notes summary grouped by type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "description": "Release version label (e.g. 1.3.0 or Unreleased)."},
                "commits": {"type": "array", "description": "Commit strings or objects."},
                "release_date": {"type": "string", "description": "YYYY-MM-DD release date."},
                "include_non_conventional": {"type": "boolean", "default": False},
                "include_chore": {"type": "boolean", "default": False},
            },
            "required": ["commits"],
        },
    },
]


def _normalize_commit_entry(raw: Any) -> tuple[str, str, str, str]:
    """Return (sha, subject, body, author)."""
    if isinstance(raw, str):
        lines = raw.strip().splitlines()
        if not lines:
            return "", "", "", ""
        return "", lines[0].strip(), "\n".join(lines[1:]).strip(), ""
    if isinstance(raw, dict):
        sha = str(raw.get("sha", ""))[:7]
        msg = str(raw.get("message", raw.get("subject", ""))).strip()
        lines = msg.splitlines() if msg else [""]
        subject = lines[0].strip()
        extra_body = "\n".join(lines[1:]).strip()
        body = str(raw.get("body", "")).strip()
        full_body = "\n".join(p for p in (extra_body, body) if p)
        author = str(raw.get("author", "")).strip()
        return sha, subject, full_body, author
    raise ValueError("Each commit entry must be a string or object")


def parse_conventional_commits(commits: list[Any]) -> dict[str, Any]:
    """Parse commit messages according to Conventional Commits v1.0.0."""
    if not isinstance(commits, list):
        raise ValueError("commits must be a list")

    parsed: list[dict[str, Any]] = []
    invalid_count = 0

    for raw in commits:
        sha, subject, body, author = _normalize_commit_entry(raw)
        if not subject:
            continue
        match = COMMIT_HEADER_RE.match(subject)
        full_text = f"{subject}\n{body}"
        issues = sorted(set(ISSUE_REF_RE.findall(full_text)), key=int)
        breaking_notes = [m.strip() for m in BREAKING_FOOTER_RE.findall(body)]

        if match:
            ctype = match.group("type")
            scope = match.group("scope") or None
            bang = bool(match.group("bang"))
            desc = match.group("desc").strip()
            is_breaking = bang or bool(breaking_notes)
            is_conv = ctype in KNOWN_TYPES
            if not is_conv:
                invalid_count += 1
            parsed.append({
                "sha": sha,
                "raw_subject": subject,
                "type": ctype if is_conv else "other",
                "scope": scope,
                "description": desc,
                "breaking": is_breaking,
                "breaking_notes": breaking_notes,
                "issues": [f"#{num}" for num in issues],
                "author": author,
                "conventional": is_conv,
            })
        else:
            invalid_count += 1
            parsed.append({
                "sha": sha,
                "raw_subject": subject,
                "type": "other",
                "scope": None,
                "description": subject,
                "breaking": bool(breaking_notes),
                "breaking_notes": breaking_notes,
                "issues": [f"#{num}" for num in issues],
                "author": author,
                "conventional": False,
            })

    return {
        "commits": parsed,
        "summary": {
            "total": len(parsed),
            "conventional": len(parsed) - invalid_count,
            "non_conventional": invalid_count,
            "breaking": sum(1 for c in parsed if c["breaking"]),
        },
    }


def calculate_semver_bump(
    current_version: str,
    commits: list[Any],
    pre_1_0_strict: bool = False,
) -> dict[str, Any]:
    """Compute SemVer bump type and next version string from commits."""
    if not isinstance(current_version, str):
        raise ValueError("current_version must be a string")
    m_ver = SEMVER_RE.match(current_version.strip())
    if not m_ver:
        raise ValueError(f"Invalid SemVer string: {current_version!r}")

    prefix = m_ver.group("prefix") or ""
    major = int(m_ver.group("major"))
    minor = int(m_ver.group("minor"))
    patch = int(m_ver.group("patch"))

    parsed = parse_conventional_commits(commits)["commits"]
    has_breaking = any(c["breaking"] for c in parsed)
    has_feat = any(c["type"] == "feat" for c in parsed)
    has_patch = any(c["type"] in ("fix", "perf", "revert") for c in parsed)

    if has_breaking:
        if major == 0 and not pre_1_0_strict:
            bump = "minor"
            reason = "Breaking change on 0.x version bumps minor."
        else:
            bump = "major"
            reason = "Breaking change detected."
    elif has_feat:
        if major == 0 and not pre_1_0_strict:
            bump = "patch"
            reason = "Feature commit on 0.x version bumps patch."
        else:
            bump = "minor"
            reason = "Feature commit (feat) detected."
    elif has_patch:
        bump = "patch"
        reason = "Bug fix, performance, or revert commit detected."
    else:
        bump = "none"
        reason = "No release-triggering commits found."

    if bump == "major":
        major += 1
        minor = 0
        patch = 0
    elif bump == "minor":
        minor += 1
        patch = 0
    elif bump == "patch":
        patch += 1

    next_ver = f"{prefix}{major}.{minor}.{patch}"
    return {
        "current_version": current_version.strip(),
        "next_version": next_ver,
        "bump": bump,
        "reason": reason,
        "counts": {
            "breaking": sum(1 for c in parsed if c["breaking"]),
            "feat": sum(1 for c in parsed if c["type"] == "feat"),
            "fix": sum(1 for c in parsed if c["type"] == "fix"),
            "perf": sum(1 for c in parsed if c["type"] == "perf"),
        },
    }


def _format_item(entry: dict[str, Any]) -> str:
    prefix = f"**{entry['scope']}**: " if entry.get("scope") else ""
    parts = [f"- {prefix}{entry['description']}"]
    if entry.get("issues"):
        parts.append(f"({', '.join(entry['issues'])})")
    if entry.get("sha"):
        parts.append(f"[`{entry['sha']}`]")
    return " ".join(parts)


def generate_changelog(
    commits: list[Any],
    version: str = "Unreleased",
    release_date: str | None = None,
    include_non_conventional: bool = False,
    include_chore: bool = False,
) -> dict[str, Any]:
    """Generate Keep-a-Changelog Markdown and grouped release-notes summary."""
    parsed = parse_conventional_commits(commits)["commits"]
    date_label = release_date.strip() if isinstance(release_date, str) and release_date.strip() else dt.date.today().isoformat()

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in parsed:
        if c["breaking"]:
            groups["breaking"].append(c)
        if not c["conventional"] and not include_non_conventional:
            continue
        if c["type"] in ("chore", "style", "build", "ci") and not include_chore:
            continue
        groups[c["type"]].append(c)

    ordered_keys = ["breaking", "feat", "fix", "perf", "docs", "refactor", "revert", "test", "build", "ci", "chore", "style", "other"]
    heading = f"## [{version}] - {date_label}" if version != "Unreleased" else "## [Unreleased]"
    lines = [heading, ""]

    rendered_groups: dict[str, list[str]] = {}
    for key in ordered_keys:
        items = groups.get(key, [])
        if not items:
            continue
        title = SECTION_TITLES[key]
        lines.append(f"### {title}")
        formatted = [_format_item(item) for item in items]
        if key == "breaking":
            notes = []
            for item in items:
                if item["breaking_notes"]:
                    notes.extend(f"- {n}" for n in item["breaking_notes"])
                else:
                    notes.append(_format_item(item))
            formatted = notes
        rendered_groups[key] = formatted
        lines.extend(formatted)
        lines.append("")

    if not rendered_groups:
        lines.append("No notable changes recorded.")
        lines.append("")

    summary_parts = []
    for key in ("breaking", "feat", "fix", "perf", "docs"):
        if groups.get(key):
            summary_parts.append(f"{len(groups[key])} {key}")
    release_summary = (
        f"Release {version}: " + ", ".join(summary_parts) + "."
        if summary_parts
        else f"Release {version}: maintenance updates only."
    )

    return {
        "version": version,
        "release_date": date_label,
        "summary": release_summary,
        "groups": rendered_groups,
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_conventional_commits":
            if "commits" not in args:
                return {"ok": False, "error": "Missing required argument: commits"}
            return {"ok": True, "result": parse_conventional_commits(args["commits"])}
        if tool_name == "calculate_semver_bump":
            if "current_version" not in args or "commits" not in args:
                return {"ok": False, "error": "Missing required arguments: current_version, commits"}
            return {
                "ok": True,
                "result": calculate_semver_bump(
                    current_version=args["current_version"],
                    commits=args["commits"],
                    pre_1_0_strict=bool(args.get("pre_1_0_strict", False)),
                ),
            }
        if tool_name == "generate_changelog":
            if "commits" not in args:
                return {"ok": False, "error": "Missing required argument: commits"}
            return {
                "ok": True,
                "result": generate_changelog(
                    commits=args["commits"],
                    version=str(args.get("version", "Unreleased")),
                    release_date=args.get("release_date"),
                    include_non_conventional=bool(args.get("include_non_conventional", False)),
                    include_chore=bool(args.get("include_chore", False)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conventional Commits changelog generator")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
