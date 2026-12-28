"""Contributors, Authors & Mailmap Hygiene QA (git-mailmap-lint).

Pure Python 3.12 stdlib implementation providing:
- Duplicate contributor identity clustering (name/email normalization)
- Canonical .mailmap rule generator
- Existing .mailmap syntax and duplicate-entry auditor
- Deduplicated AUTHORS.md Markdown generator (bot filtering optional)
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-mailmap-lint"

_MAILMAP_LINE_RE = r"^([^<]+?)\s+<([^>]+)>(?:\s+([^<]+?)\s+<([^>]+)>|\s+<([^>]+)>)?$"


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _is_bot(name: str, email: str) -> bool:
    combined = f"{name} {email}".lower()
    return "[bot]" in combined or "dependabot" in combined or "renovate" in combined or combined.startswith("bot ")


def _normalize_commits(commits: list[dict[str, Any]]) -> list[tuple[str, str]]:
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of {name, email} objects.")
    entries: list[tuple[str, str]] = []
    for idx, raw in enumerate(commits):
        if not isinstance(raw, dict):
            raise ValueError(f"Entry at index {idx} must be an object.")
        name = str(raw.get("name") or raw.get("author") or "").strip()
        email = str(raw.get("email") or "").strip().lower()
        if not name or not email:
            raise ValueError(f"Entry at index {idx} requires non-empty 'name' and 'email'.")
        entries.append((name, email))
    return entries


def detect_duplicate_identities(commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Cluster contributor (name, email) aliases into unified canonical identities."""
    entries = _normalize_commits(commits)
    pair_counts: Counter[tuple[str, str]] = Counter(entries)

    # Union-find over distinct (name, email) pairs
    keys = sorted(pair_counts.keys())
    parent = {k: k for k in keys}

    def find(x: tuple[str, str]) -> tuple[str, str]:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: tuple[str, str], b: tuple[str, str]) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_name_key: dict[str, tuple[str, str]] = {}
    by_email: dict[str, tuple[str, str]] = {}

    for k in keys:
        name, email = k
        nkey = _norm_name(name)
        if nkey and nkey in by_name_key:
            union(k, by_name_key[nkey])
        elif nkey:
            by_name_key[nkey] = k
        if email in by_email:
            union(k, by_email[email])
        else:
            by_email[email] = k

    groups: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for k in keys:
        groups.setdefault(find(k), []).append(k)

    clusters: list[dict[str, Any]] = []
    duplicate_clusters: list[dict[str, Any]] = []

    for members in groups.values():
        members_sorted = sorted(members, key=lambda m: (-pair_counts[m], m[0], m[1]))
        canonical_name, canonical_email = members_sorted[0]
        total_commits = sum(pair_counts[m] for m in members_sorted)
        aliases = [{"name": m[0], "email": m[1], "commits": pair_counts[m]} for m in members_sorted[1:]]
        rec = {
            "canonical_name": canonical_name,
            "canonical_email": canonical_email,
            "total_commits": total_commits,
            "is_bot": _is_bot(canonical_name, canonical_email),
            "alias_count": len(aliases),
            "aliases": aliases,
        }
        clusters.append(rec)
        if aliases:
            duplicate_clusters.append(rec)

    clusters.sort(key=lambda c: (-c["total_commits"], c["canonical_name"].lower()))
    duplicate_clusters.sort(key=lambda c: (-c["alias_count"], -c["total_commits"]))
    return {
        "raw_identity_count": len(keys),
        "canonical_count": len(clusters),
        "duplicate_cluster_count": len(duplicate_clusters),
        "duplicates": duplicate_clusters,
        "contributors": clusters,
    }


def generate_mailmap_rules(commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Emit canonical Git .mailmap rules resolving detected identity aliases."""
    detected = detect_duplicate_identities(commits)
    lines: list[str] = []
    for cluster in detected["duplicates"]:
        cname = cluster["canonical_name"]
        cemail = cluster["canonical_email"]
        for alias in cluster["aliases"]:
            aname = alias["name"]
            aemail = alias["email"]
            if aemail == cemail and aname != cname:
                lines.append(f"{cname} <{cemail}> {aname} <{aemail}>")
            elif aemail != cemail and aname == cname:
                lines.append(f"{cname} <{cemail}> <{aemail}>")
            else:
                lines.append(f"{cname} <{cemail}> {aname} <{aemail}>")

    mailmap_text = ("\n".join(lines) + "\n") if lines else ""
    return {
        "rule_count": len(lines),
        "duplicate_clusters": detected["duplicate_cluster_count"],
        "mailmap": mailmap_text,
    }


def audit_existing_mailmap(mailmap_text: str) -> dict[str, Any]:
    """Validate syntax and duplicate mappings in an existing .mailmap file."""
    if not isinstance(mailmap_text, str):
        raise ValueError("'mailmap_text' must be a string.")
    findings: list[dict[str, Any]] = []
    seen_targets: set[str] = set()
    valid_rules = 0

    for line_no, raw in enumerate(mailmap_text.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = re.fullmatch(_MAILMAP_LINE_RE, stripped)
        if not m:
            findings.append({"line": line_no, "rule": "invalid_syntax", "severity": "error", "detail": f"Malformed mailmap line: {stripped}"})
            continue
        valid_rules += 1
        alias_email = (m.group(4) or m.group(5) or "").strip().lower()
        alias_name = (m.group(3) or "").strip().lower()
        key = f"{alias_name}<{alias_email}>"
        if alias_email and key in seen_targets:
            findings.append({"line": line_no, "rule": "duplicate_mapping", "severity": "warning", "detail": f"Duplicate mapping for alias '{key}'."})
        if alias_email:
            seen_targets.add(key)

    err_count = sum(1 for f in findings if f["severity"] == "error")
    return {
        "valid_rule_count": valid_rules,
        "error_count": err_count,
        "warning_count": len(findings) - err_count,
        "passed": err_count == 0,
        "findings": findings,
    }


def render_authors_md(
    commits: list[dict[str, Any]],
    exclude_bots: bool = True,
    title: str = "Contributors",
) -> dict[str, Any]:
    """Render a deduplicated AUTHORS.md roster ordered by commit count."""
    detected = detect_duplicate_identities(commits)
    rows = [c for c in detected["contributors"] if not (exclude_bots and c["is_bot"])]

    lines = [f"# {title}", "", f"Total contributors: {len(rows)}", ""]
    for c in rows:
        lines.append(f"- **{c['canonical_name']}** <{c['canonical_email']}> — {c['total_commits']} commit(s)")

    return {
        "contributor_count": len(rows),
        "excluded_bots": len(detected["contributors"]) - len(rows),
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_duplicate_identities",
        "description": "Cluster duplicate contributor names and emails from git-log metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {"commits": {"type": "array"}},
            "required": ["commits"],
        },
    },
    {
        "name": "generate_mailmap_rules",
        "description": "Generate canonical Git .mailmap lines resolving detected aliases.",
        "inputSchema": {
            "type": "object",
            "properties": {"commits": {"type": "array"}},
            "required": ["commits"],
        },
    },
    {
        "name": "audit_existing_mailmap",
        "description": "Validate .mailmap syntax and detect duplicate alias mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {"mailmap_text": {"type": "string"}},
            "required": ["mailmap_text"],
        },
    },
    {
        "name": "render_authors_md",
        "description": "Render a deduplicated AUTHORS.md contributors roster ordered by commit count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "exclude_bots": {"type": "boolean", "default": True},
                "title": {"type": "string", "default": "Contributors"},
            },
            "required": ["commits"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "detect_duplicate_identities":
        return detect_duplicate_identities(commits=args["commits"])
    if name == "generate_mailmap_rules":
        return generate_mailmap_rules(commits=args["commits"])
    if name == "audit_existing_mailmap":
        return audit_existing_mailmap(mailmap_text=args["mailmap_text"])
    if name == "render_authors_md":
        return render_authors_md(
            commits=args["commits"],
            exclude_bots=bool(args.get("exclude_bots", True)),
            title=str(args.get("title", "Contributors")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Contributors, Authors & Mailmap Hygiene QA MCP plugin")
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
