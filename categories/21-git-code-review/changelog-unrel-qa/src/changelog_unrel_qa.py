"""Unreleased Changelog vs Merged PR Drift QA (changelog-unrel-qa).

Pure Python 3.12 stdlib implementation providing:
- Keep-a-Changelog [Unreleased] section and subsection parser
- Reconciliation between merged PRs/commits and documented Unreleased bullets
- User-facing vs internal change filtering (skip-changelog labels / chore / test)
- Draft Keep-a-Changelog bullet generator and Markdown QA report
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-changelog-unrel-qa"

_SECTION_MAP = {
    "feat": "Added",
    "add": "Added",
    "fix": "Fixed",
    "bug": "Fixed",
    "perf": "Changed",
    "refactor": "Changed",
    "change": "Changed",
    "deprecate": "Deprecated",
    "remove": "Removed",
    "security": "Security",
}

_INTERNAL_TYPES = frozenset({"chore", "ci", "build", "test", "style", "docs"})
_ID_RE = r"(?<![A-Za-z0-9_])#(\d+)"


def parse_unreleased_section(changelog: str) -> dict[str, Any]:
    """Parse the [Unreleased] section from a Keep-a-Changelog Markdown string."""
    if not isinstance(changelog, str):
        raise ValueError("'changelog' must be a string.")

    lines = changelog.replace("\r\n", "\n").split("\n")
    start_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^##\s+\[?unreleased\]?", line.strip(), flags=re.IGNORECASE):
            start_idx = idx
            break

    if start_idx is None:
        return {
            "found": False,
            "entry_count": 0,
            "referenced_ids": [],
            "sections": {},
            "entries": [],
        }

    current_sub = "General"
    sections: dict[str, list[str]] = {}
    entries: list[dict[str, Any]] = []
    all_ids: list[str] = []

    for line in lines[start_idx + 1 :]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        sub_m = re.match(r"^###\s+(.+)$", stripped)
        if sub_m:
            current_sub = sub_m.group(1).strip()
            sections.setdefault(current_sub, [])
            continue
        item_m = re.match(r"^[-*]\s+(.+)$", stripped)
        if item_m:
            text = item_m.group(1).strip()
            refs = [f"#{i}" for i in re.findall(_ID_RE, text)]
            for r in refs:
                if r not in all_ids:
                    all_ids.append(r)
            sections.setdefault(current_sub, []).append(text)
            entries.append({"section": current_sub, "text": text, "refs": refs})

    return {
        "found": True,
        "entry_count": len(entries),
        "referenced_ids": all_ids,
        "sections": sections,
        "entries": entries,
    }


def _normalize_pr(raw: dict[str, Any], index: int) -> dict[str, Any]:
    raw_id = str(raw.get("id") or raw.get("number") or f"{index + 1}").strip()
    norm_id = raw_id if raw_id.startswith("#") else (f"#{raw_id}" if raw_id.isdigit() else raw_id)
    title = str(raw.get("title") or raw.get("subject") or "").strip()
    labels = [str(l).strip().lower() for l in (raw.get("labels") or [])]

    ctype = str(raw.get("type") or "").strip().lower()
    if not ctype:
        m = re.match(r"^([a-z]+)(?:\([^)]+\))?!?: ", title, flags=re.IGNORECASE)
        ctype = m.group(1).lower() if m else "change"

    skip_label = any(l in {"skip-changelog", "no-changelog", "internal"} for l in labels)
    user_facing = bool(raw.get("user_facing", (ctype not in _INTERNAL_TYPES) and not skip_label))
    return {
        "id": norm_id,
        "title": title,
        "type": ctype,
        "labels": labels,
        "user_facing": user_facing,
    }


def audit_changelog_drift(
    changelog: str,
    merged_prs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare merged PR records against the Unreleased changelog section."""
    if not isinstance(merged_prs, list):
        raise ValueError("'merged_prs' must be a list of PR/commit objects.")

    parsed = parse_unreleased_section(changelog)
    norm_prs = [_normalize_pr(raw, idx) for idx, raw in enumerate(merged_prs)]

    doc_refs = set(parsed["referenced_ids"])
    doc_texts = " ".join(e["text"].lower() for e in parsed["entries"])

    matched_prs: list[str] = []
    missing_user_facing: list[dict[str, Any]] = []
    ignored_internal: list[str] = []

    for pr in norm_prs:
        title_snippet = re.sub(r"^[a-z]+(?:\([^)]+\))?!?: ", "", pr["title"], flags=re.IGNORECASE).strip().lower()
        found_by_id = pr["id"] in doc_refs
        found_by_text = len(title_snippet) >= 8 and title_snippet[:18] in doc_texts
        if found_by_id or found_by_text:
            matched_prs.append(pr["id"])
        elif not pr["user_facing"]:
            ignored_internal.append(pr["id"])
        else:
            missing_user_facing.append(pr)

    known_pr_ids = {pr["id"] for pr in norm_prs}
    stray_refs = sorted(ref for ref in doc_refs if ref not in known_pr_ids)
    in_sync = parsed["found"] and not missing_user_facing and not stray_refs

    return {
        "unreleased_found": parsed["found"],
        "in_sync": in_sync,
        "total_prs": len(norm_prs),
        "matched_count": len(matched_prs),
        "missing_count": len(missing_user_facing),
        "ignored_internal_count": len(ignored_internal),
        "stray_reference_count": len(stray_refs),
        "missing_user_facing": missing_user_facing,
        "stray_references": stray_refs,
        "ignored_internal": ignored_internal,
    }


def draft_missing_entries(
    changelog: str,
    merged_prs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate categorized Keep-a-Changelog bullet drafts for undocumented PRs."""
    drift = audit_changelog_drift(changelog, merged_prs)
    grouped: dict[str, list[str]] = {}

    for pr in drift["missing_user_facing"]:
        section = _SECTION_MAP.get(pr["type"], "Changed")
        if "security" in pr["labels"]:
            section = "Security"
        clean_title = re.sub(r"^[a-z]+(?:\([^)]+\))?!?: ", "", pr["title"], flags=re.IGNORECASE).strip()
        bullet = f"- {clean_title} ({pr['id']})"
        grouped.setdefault(section, []).append(bullet)

    lines: list[str] = []
    for sec in ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"):
        bullets = grouped.get(sec, [])
        if not bullets:
            continue
        lines.append(f"### {sec}")
        lines.extend(bullets)
        lines.append("")

    return {
        "missing_count": drift["missing_count"],
        "grouped": grouped,
        "markdown_patch": "\n".join(lines).strip() + ("\n" if lines else ""),
    }


def render_drift_report(
    changelog: str,
    merged_prs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Render a Markdown QA reconciliation report between Unreleased and merged PRs."""
    drift = audit_changelog_drift(changelog, merged_prs)
    draft = draft_missing_entries(changelog, merged_prs)

    status = "SYNCED" if drift["in_sync"] else "DRIFT_DETECTED"
    lines = [
        f"## Changelog Unreleased QA — `{status}`",
        "",
        f"- **Unreleased Section Found**: `{drift['unreleased_found']}`",
        f"- **Merged PRs**: {drift['total_prs']} (matched: {drift['matched_count']}, missing: {drift['missing_count']}, internal skipped: {drift['ignored_internal_count']})",
        f"- **Stray Changelog Refs**: {drift['stray_reference_count']}",
        "",
    ]
    if drift["stray_references"]:
        lines.append(f"- Stray IDs: {', '.join(drift['stray_references'])}")
        lines.append("")
    if draft["markdown_patch"]:
        lines.extend(["### Suggested Additions", draft["markdown_patch"].rstrip()])

    return {
        "drift": drift,
        "draft": draft,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_unreleased_section",
        "description": "Parse Keep-a-Changelog [Unreleased] subsections, entries, and referenced IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {"changelog": {"type": "string"}},
            "required": ["changelog"],
        },
    },
    {
        "name": "audit_changelog_drift",
        "description": "Compare merged PR records against Unreleased changelog entries for drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
                "merged_prs": {"type": "array"},
            },
            "required": ["changelog", "merged_prs"],
        },
    },
    {
        "name": "draft_missing_entries",
        "description": "Generate Keep-a-Changelog draft bullets grouped by section for missing PRs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
                "merged_prs": {"type": "array"},
            },
            "required": ["changelog", "merged_prs"],
        },
    },
    {
        "name": "render_drift_report",
        "description": "Render a Markdown reconciliation report with sync status and drafted patch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
                "merged_prs": {"type": "array"},
            },
            "required": ["changelog", "merged_prs"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_unreleased_section":
        return parse_unreleased_section(changelog=args["changelog"])
    if name == "audit_changelog_drift":
        return audit_changelog_drift(changelog=args["changelog"], merged_prs=args["merged_prs"])
    if name == "draft_missing_entries":
        return draft_missing_entries(changelog=args["changelog"], merged_prs=args["merged_prs"])
    if name == "render_drift_report":
        return render_drift_report(changelog=args["changelog"], merged_prs=args["merged_prs"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Unreleased Changelog vs Merged PR Drift QA MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
