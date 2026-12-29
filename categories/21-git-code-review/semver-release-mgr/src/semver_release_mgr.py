"""Conventional Commit & Release Planner (semver-release-mgr).

Pure Python 3.12 stdlib implementation providing:
- Conventional Commits 1.0.0 parsing and validation
- SemVer 2.0.0 version bump planning with prerelease and 0.x policies
- Breaking-change extraction and migration impact grouping
- Release notes generation and readiness gate checklist builder
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import re
from typing import Any

PLUGIN_ID = "superai-semver-release-mgr"

ALLOWED_TYPES: dict[str, str] = {
    "feat": "Features",
    "fix": "Bug Fixes",
    "perf": "Performance Improvements",
    "refactor": "Code Refactoring",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build System",
    "ci": "Continuous Integration",
    "chore": "Chores",
    "style": "Code Style",
    "revert": "Reverts",
}

DEFAULT_MINOR_TYPES = frozenset({"feat"})
DEFAULT_PATCH_TYPES = frozenset({"fix", "perf", "revert"})

_HEADER_PATTERN = r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^()\r\n]+)\))?(?P<breaking>!)?: (?P<description>.+)$"
_SEMVER_PATTERN = (
    r"^v?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_FOOTER_PATTERN = r"^(?P<token>[A-Za-z][A-Za-z0-9-]*|BREAKING CHANGE)(?:: | #)(?P<value>.*)$"
_ISSUE_PATTERN = r"(?<![A-Za-z0-9_])#(\d+)"


@dataclass(frozen=True)
class SemVer:
    """Parsed SemVer 2.0.0 version."""

    major: int
    minor: int
    patch: int
    prerelease: str | None = None
    build: str | None = None

    def format(self, prefix: str = "") -> str:
        core = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            core = f"{core}-{self.prerelease}"
        if self.build:
            core = f"{core}+{self.build}"
        return f"{prefix}{core}"

    def core_tuple(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)


def parse_semver(version: str) -> SemVer:
    """Parse a SemVer 2.0.0 string with optional leading 'v'."""
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Version must be a non-empty string.")
    match = re.fullmatch(_SEMVER_PATTERN, version.strip())
    if not match:
        raise ValueError(f"Invalid SemVer version: {version!r}")
    return SemVer(
        major=int(match.group("major")),
        minor=int(match.group("minor")),
        patch=int(match.group("patch")),
        prerelease=match.group("prerelease"),
        build=match.group("build"),
    )


def _normalize_commit_entry(entry: str | dict[str, Any], index: int) -> dict[str, Any]:
    if isinstance(entry, str):
        return {
            "sha": f"commit-{index + 1}",
            "author": "",
            "message": entry,
            "date": "",
        }
    if isinstance(entry, dict):
        message = entry.get("message")
        if message is None:
            subject = str(entry.get("subject", "")).strip()
            body = str(entry.get("body", "")).strip()
            message = f"{subject}\n\n{body}".strip() if body else subject
        return {
            "sha": str(entry.get("sha") or f"commit-{index + 1}"),
            "author": str(entry.get("author") or ""),
            "message": str(message),
            "date": str(entry.get("date") or ""),
        }
    raise ValueError(f"Commit entry at index {index} must be a string or object.")


def _extract_issues(text: str) -> list[str]:
    seen: list[str] = []
    for match in re.finditer(_ISSUE_PATTERN, text):
        ref = f"#{match.group(1)}"
        if ref not in seen:
            seen.append(ref)
    return seen


def _split_body_and_footers(lines: list[str]) -> tuple[str, list[dict[str, str]]]:
    body_lines: list[str] = []
    footers: list[dict[str, str]] = []
    in_footers = False

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if not in_footers:
            footer_match = re.match(_FOOTER_PATTERN, line)
            if footer_match and (idx == 0 or not lines[idx - 1].strip() or footers):
                in_footers = True
                footers.append(
                    {
                        "token": footer_match.group("token"),
                        "value": footer_match.group("value").strip(),
                    }
                )
            else:
                body_lines.append(line)
        else:
            footer_match = re.match(_FOOTER_PATTERN, line)
            if footer_match:
                footers.append(
                    {
                        "token": footer_match.group("token"),
                        "value": footer_match.group("value").strip(),
                    }
                )
            elif stripped and footers:
                footers[-1]["value"] = f"{footers[-1]['value']} {stripped}".strip()
        idx += 1

    body = "\n".join(body_lines).strip()
    return body, footers


def _parse_single_commit(
    entry: str | dict[str, Any],
    index: int,
    allow_custom_types: bool = False,
) -> dict[str, Any]:
    norm = _normalize_commit_entry(entry, index)
    raw_message = norm["message"].replace("\r\n", "\n").strip()
    if not raw_message:
        return {
            "sha": norm["sha"],
            "author": norm["author"],
            "date": norm["date"],
            "header": "",
            "valid": False,
            "type": None,
            "scope": None,
            "description": "",
            "body": "",
            "footers": [],
            "breaking": False,
            "breaking_notes": [],
            "issues": [],
            "errors": ["Commit message is empty."],
        }

    lines = raw_message.split("\n")
    header = lines[0].strip()
    rest = lines[1:]
    while rest and not rest[0].strip():
        rest = rest[1:]

    errors: list[str] = []
    match = re.match(_HEADER_PATTERN, header)
    if not match:
        if header.startswith("Merge "):
            errors.append("Merge commit is not a Conventional Commit header.")
        else:
            errors.append("Header does not match '<type>(<scope>)!: <description>'.")
        body, footers = _split_body_and_footers(rest)
        return {
            "sha": norm["sha"],
            "author": norm["author"],
            "date": norm["date"],
            "header": header,
            "valid": False,
            "type": None,
            "scope": None,
            "description": header,
            "body": body,
            "footers": footers,
            "breaking": False,
            "breaking_notes": [],
            "issues": _extract_issues(raw_message),
            "errors": errors,
        }

    commit_type = match.group("type").lower()
    if match.group("type") != commit_type:
        errors.append("Commit type should be lowercase.")
    if not allow_custom_types and commit_type not in ALLOWED_TYPES:
        errors.append(f"Unsupported commit type '{commit_type}'.")

    scope = match.group("scope").strip() if match.group("scope") else None
    description = match.group("description").strip()
    if len(description) > 100:
        errors.append("Header description exceeds 100 characters.")
    if description.endswith("."):
        errors.append("Header description should not end with a trailing period.")

    body, footers = _split_body_and_footers(rest)
    breaking_notes: list[str] = []
    for footer in footers:
        token_upper = footer["token"].upper()
        if token_upper in {"BREAKING CHANGE", "BREAKING-CHANGE"}:
            if footer["value"]:
                breaking_notes.append(footer["value"])

    has_bang = bool(match.group("breaking"))
    breaking = has_bang or bool(breaking_notes)
    if has_bang and not breaking_notes:
        breaking_notes.append(description)

    valid = not any(
        err.startswith("Unsupported commit type") or err.startswith("Header does not match")
        for err in errors
    )
    return {
        "sha": norm["sha"],
        "author": norm["author"],
        "date": norm["date"],
        "header": header,
        "valid": valid,
        "type": commit_type,
        "scope": scope,
        "description": description,
        "body": body,
        "footers": footers,
        "breaking": breaking,
        "breaking_notes": breaking_notes,
        "issues": _extract_issues(raw_message),
        "errors": errors,
    }


def parse_conventional_commits(
    commits: list[str | dict[str, Any]],
    allow_custom_types: bool = False,
) -> dict[str, Any]:
    """Parse a list of commits and return structured records and summary counts."""
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list.")

    parsed = [
        _parse_single_commit(entry, idx, allow_custom_types=allow_custom_types)
        for idx, entry in enumerate(commits)
    ]
    by_type: dict[str, int] = {}
    valid_count = 0
    breaking_count = 0
    invalid_count = 0
    all_issues: list[str] = []

    for item in parsed:
        if item["valid"]:
            valid_count += 1
            ctype = str(item["type"])
            by_type[ctype] = by_type.get(ctype, 0) + 1
        else:
            invalid_count += 1
        if item["breaking"]:
            breaking_count += 1
        for ref in item["issues"]:
            if ref not in all_issues:
                all_issues.append(ref)

    return {
        "commits": parsed,
        "summary": {
            "total": len(parsed),
            "valid": valid_count,
            "invalid": invalid_count,
            "breaking": breaking_count,
            "by_type": by_type,
            "referenced_issues": all_issues,
        },
    }


def _increment_prerelease(current: str, channel: str) -> str:
    parts = current.split(".")
    if parts[0] == channel:
        if len(parts) >= 2 and parts[-1].isdigit():
            parts[-1] = str(int(parts[-1]) + 1)
            return ".".join(parts)
        return f"{channel}.1"
    return f"{channel}.0"


def _bump_rank(bump: str) -> int:
    return {"none": 0, "patch": 1, "minor": 2, "major": 3}.get(bump, 0)


def _apply_bump(ver: SemVer, bump: str) -> SemVer:
    if bump == "major":
        return SemVer(ver.major + 1, 0, 0)
    if bump == "minor":
        return SemVer(ver.major, ver.minor + 1, 0)
    if bump == "patch":
        return SemVer(ver.major, ver.minor, ver.patch + 1)
    return SemVer(ver.major, ver.minor, ver.patch)


def plan_semver_release(
    current_version: str,
    commits: list[str | dict[str, Any]],
    prerelease_channel: str | None = None,
    graduate: bool = False,
    treat_breaking_as_minor_in_zero: bool = True,
    build_metadata: str | None = None,
    tag_prefix: str = "v",
    allow_custom_types: bool = False,
) -> dict[str, Any]:
    """Plan the next SemVer version based on Conventional Commits and policy flags."""
    cur = parse_semver(current_version)
    parsed_result = parse_conventional_commits(commits, allow_custom_types=allow_custom_types)
    parsed_commits = parsed_result["commits"]

    if prerelease_channel is not None:
        cleaned_channel = prerelease_channel.strip()
        if not cleaned_channel or not re.fullmatch(r"[0-9A-Za-z-]+", cleaned_channel):
            raise ValueError(f"Invalid prerelease channel: {prerelease_channel!r}")
    else:
        cleaned_channel = None

    if build_metadata is not None:
        cleaned_build = build_metadata.strip()
        if not cleaned_build or not re.fullmatch(r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*", cleaned_build):
            raise ValueError(f"Invalid build metadata: {build_metadata!r}")
    else:
        cleaned_build = None

    bump = "none"
    reasons: list[str] = []

    for item in parsed_commits:
        if not item["valid"]:
            continue
        ctype = item["type"]
        if item["breaking"]:
            candidate = "minor" if (cur.major == 0 and treat_breaking_as_minor_in_zero) else "major"
            reasons.append(f"{item['sha']}: breaking change triggers {candidate} bump")
        elif ctype in DEFAULT_MINOR_TYPES:
            candidate = "minor" if cur.major > 0 else "patch"
            reasons.append(f"{item['sha']}: '{ctype}' triggers {candidate} bump")
        elif ctype in DEFAULT_PATCH_TYPES:
            candidate = "patch"
            reasons.append(f"{item['sha']}: '{ctype}' triggers patch bump")
        else:
            candidate = "none"
        if _bump_rank(candidate) > _bump_rank(bump):
            bump = candidate

    if graduate and cur.prerelease:
        next_ver = SemVer(cur.major, cur.minor, cur.patch, prerelease=None, build=cleaned_build)
        effective_bump = "graduate"
        reasons.append(f"Graduated prerelease {cur.format()} to stable {next_ver.format()}.")
    elif bump == "none":
        next_ver = SemVer(cur.major, cur.minor, cur.patch, prerelease=cur.prerelease, build=cleaned_build)
        effective_bump = "none"
    elif cleaned_channel:
        if cur.prerelease:
            next_pre = _increment_prerelease(cur.prerelease, cleaned_channel)
            next_ver = SemVer(cur.major, cur.minor, cur.patch, prerelease=next_pre, build=cleaned_build)
            effective_bump = f"prerelease-{cleaned_channel}"
            reasons.append(f"Advanced prerelease counter on channel '{cleaned_channel}'.")
        else:
            bumped = _apply_bump(cur, bump)
            next_ver = SemVer(
                bumped.major,
                bumped.minor,
                bumped.patch,
                prerelease=f"{cleaned_channel}.0",
                build=cleaned_build,
            )
            effective_bump = f"{bump}+{cleaned_channel}"
    elif cur.prerelease:
        next_ver = SemVer(cur.major, cur.minor, cur.patch, prerelease=None, build=cleaned_build)
        effective_bump = "graduate"
        reasons.append("No prerelease channel specified; promoting current prerelease to stable.")
    else:
        bumped = _apply_bump(cur, bump)
        next_ver = SemVer(bumped.major, bumped.minor, bumped.patch, prerelease=None, build=cleaned_build)
        effective_bump = bump

    return {
        "current_version": cur.format(),
        "next_version": next_ver.format(),
        "next_tag": next_ver.format(prefix=tag_prefix),
        "bump": effective_bump,
        "core_bump": bump,
        "should_release": effective_bump != "none",
        "is_prerelease": next_ver.prerelease is not None,
        "zero_major_mode": cur.major == 0,
        "reasons": reasons,
        "commit_summary": parsed_result["summary"],
    }


def _classify_migration_impact(note: str) -> str:
    lowered = note.lower()
    high_markers = ("remove", "drop", "delete", "rename", "incompatible", "schema", "migration", "auth")
    medium_markers = ("default", "change", "replace", "require", "deprecate", "format")
    if any(token in lowered for token in high_markers):
        return "high"
    if any(token in lowered for token in medium_markers):
        return "medium"
    return "low"


def extract_breaking_changes(
    commits: list[str | dict[str, Any]],
    allow_custom_types: bool = False,
) -> dict[str, Any]:
    """Extract all breaking changes and group them by scope and migration impact."""
    parsed_result = parse_conventional_commits(commits, allow_custom_types=allow_custom_types)
    items: list[dict[str, Any]] = []
    by_scope: dict[str, list[dict[str, Any]]] = {}
    impact_counts = {"high": 0, "medium": 0, "low": 0}

    for commit in parsed_result["commits"]:
        if not commit["breaking"]:
            continue
        scope_key = commit["scope"] or "general"
        for note in commit["breaking_notes"]:
            impact = _classify_migration_impact(note)
            impact_counts[impact] += 1
            record = {
                "sha": commit["sha"],
                "scope": scope_key,
                "type": commit["type"],
                "description": commit["description"],
                "note": note,
                "impact": impact,
                "issues": commit["issues"],
            }
            items.append(record)
            by_scope.setdefault(scope_key, []).append(record)

    return {
        "has_breaking_changes": bool(items),
        "total_breaking": len(items),
        "impact_counts": impact_counts,
        "by_scope": by_scope,
        "items": items,
    }


def build_release_checklist(
    current_version: str,
    commits: list[str | dict[str, Any]],
    prerelease_channel: str | None = None,
    graduate: bool = False,
    tag_prefix: str = "v",
    release_date: str = "",
) -> dict[str, Any]:
    """Build Markdown release notes and a structured release readiness checklist."""
    plan = plan_semver_release(
        current_version=current_version,
        commits=commits,
        prerelease_channel=prerelease_channel,
        graduate=graduate,
        tag_prefix=tag_prefix,
    )
    parsed = parse_conventional_commits(commits)
    breaking = extract_breaking_changes(commits)

    grouped: dict[str, list[dict[str, Any]]] = {}
    invalid_commits: list[dict[str, Any]] = []
    for commit in parsed["commits"]:
        if not commit["valid"]:
            invalid_commits.append(commit)
            continue
        section = ALLOWED_TYPES.get(str(commit["type"]), "Other Changes")
        grouped.setdefault(section, []).append(commit)

    header_date = f" ({release_date})" if release_date else ""
    lines = [f"## {plan['next_tag']}{header_date}", ""]
    if breaking["has_breaking_changes"]:
        lines.append("### Breaking Changes")
        for item in breaking["items"]:
            scope_prefix = f"**{item['scope']}**: " if item["scope"] != "general" else ""
            issues_suffix = f" ({', '.join(item['issues'])})" if item["issues"] else ""
            lines.append(f"- {scope_prefix}{item['note']} [{item['impact']} impact]{issues_suffix}")
        lines.append("")

    for section_name in ALLOWED_TYPES.values():
        entries = grouped.get(section_name, [])
        if not entries:
            continue
        lines.append(f"### {section_name}")
        for entry in entries:
            scope_prefix = f"**{entry['scope']}**: " if entry["scope"] else ""
            issues_suffix = f" ({', '.join(entry['issues'])})" if entry["issues"] else ""
            lines.append(f"- {scope_prefix}{entry['description']} (`{entry['sha']}`){issues_suffix}")
        lines.append("")

    if breaking["impact_counts"]["high"] > 0:
        risk_level = "high"
    elif breaking["has_breaking_changes"] or invalid_commits:
        risk_level = "medium"
    elif plan["should_release"]:
        risk_level = "low"
    else:
        risk_level = "none"

    checklist = [
        {
            "id": "version_bump",
            "title": "Confirm SemVer bump calculation",
            "status": "ready" if plan["should_release"] else "blocked",
            "detail": f"{plan['current_version']} -> {plan['next_version']} ({plan['bump']})",
        },
        {
            "id": "commit_hygiene",
            "title": "Validate Conventional Commit formatting",
            "status": "ready" if not invalid_commits else "attention",
            "detail": (
                "All commits conform to Conventional Commits."
                if not invalid_commits
                else f"{len(invalid_commits)} non-conforming commit(s) require manual review."
            ),
        },
        {
            "id": "breaking_migration",
            "title": "Verify breaking-change migration guide",
            "status": "attention" if breaking["has_breaking_changes"] else "ready",
            "detail": (
                f"{breaking['total_breaking']} breaking change(s) documented."
                if breaking["has_breaking_changes"]
                else "No breaking changes detected."
            ),
        },
        {
            "id": "ci_green",
            "title": "Confirm test suite and static checks pass on release commit",
            "status": "pending",
            "detail": "Run full CI matrix prior to tagging.",
        },
        {
            "id": "tag_and_rollback",
            "title": "Prepare annotated tag and rollback plan",
            "status": "pending",
            "detail": f"Target tag: {plan['next_tag']}; previous stable: {tag_prefix}{plan['current_version']}.",
        },
    ]

    return {
        "plan": plan,
        "risk_level": risk_level,
        "breaking_summary": breaking,
        "checklist": checklist,
        "release_notes_markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_conventional_commits",
        "description": "Parse commit messages into structured Conventional Commit records with validation diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {
                    "type": "array",
                    "description": "List of raw commit strings or objects with sha/subject/body/message/author/date.",
                },
                "allow_custom_types": {"type": "boolean", "default": False},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "plan_semver_release",
        "description": "Compute the next SemVer version with prerelease channel, graduation, and 0.x policy support.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "string"},
                "commits": {"type": "array"},
                "prerelease_channel": {"type": ["string", "null"]},
                "graduate": {"type": "boolean", "default": False},
                "treat_breaking_as_minor_in_zero": {"type": "boolean", "default": True},
                "build_metadata": {"type": ["string", "null"]},
                "tag_prefix": {"type": "string", "default": "v"},
                "allow_custom_types": {"type": "boolean", "default": False},
            },
            "required": ["current_version", "commits"],
        },
    },
    {
        "name": "extract_breaking_changes",
        "description": "Extract breaking changes from '!' markers and BREAKING CHANGE footers grouped by scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "allow_custom_types": {"type": "boolean", "default": False},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "build_release_checklist",
        "description": "Generate Markdown release notes and a release-gate readiness checklist with risk level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "string"},
                "commits": {"type": "array"},
                "prerelease_channel": {"type": ["string", "null"]},
                "graduate": {"type": "boolean", "default": False},
                "tag_prefix": {"type": "string", "default": "v"},
                "release_date": {"type": "string", "default": ""},
            },
            "required": ["current_version", "commits"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_conventional_commits":
        return parse_conventional_commits(
            commits=args["commits"],
            allow_custom_types=bool(args.get("allow_custom_types", False)),
        )
    if name == "plan_semver_release":
        return plan_semver_release(
            current_version=args["current_version"],
            commits=args["commits"],
            prerelease_channel=args.get("prerelease_channel"),
            graduate=bool(args.get("graduate", False)),
            treat_breaking_as_minor_in_zero=bool(args.get("treat_breaking_as_minor_in_zero", True)),
            build_metadata=args.get("build_metadata"),
            tag_prefix=str(args.get("tag_prefix", "v")),
            allow_custom_types=bool(args.get("allow_custom_types", False)),
        )
    if name == "extract_breaking_changes":
        return extract_breaking_changes(
            commits=args["commits"],
            allow_custom_types=bool(args.get("allow_custom_types", False)),
        )
    if name == "build_release_checklist":
        return build_release_checklist(
            current_version=args["current_version"],
            commits=args["commits"],
            prerelease_channel=args.get("prerelease_channel"),
            graduate=bool(args.get("graduate", False)),
            tag_prefix=str(args.get("tag_prefix", "v")),
            release_date=str(args.get("release_date", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Conventional Commit & Release Planner MCP plugin")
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
