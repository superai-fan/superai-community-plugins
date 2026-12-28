"""Mixed-Concern Diff Hunk Split Advisor (git-commit-split).

Pure Python 3.12 stdlib implementation providing:
- Unified diff hunk extraction with role and subsystem scope classification
- Mixed-concern detector flagging tangled source/docs/test/config/CI edits
- Atomic commit plan builder with suggested Conventional Commit headers
- Markdown split guide renderer with staging command hints
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-commit-split"

_DIFF_HEADER_RE = r"^diff --git a/(.+) b/(.+)$"
_HUNK_HEADER_RE = r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)"

_ROLE_ORDER = ("config", "core", "test", "docs", "ci", "style")
_ROLE_TO_TYPE = {
    "config": "build",
    "core": "feat",
    "test": "test",
    "docs": "docs",
    "ci": "ci",
    "style": "style",
}


def _classify_role_and_scope(path: str, added: list[str], removed: list[str]) -> tuple[str, str]:
    norm = path.replace("\\", "/").lstrip("/")
    low = norm.lower()
    base = low.rsplit("/", 1)[-1]
    parts = norm.split("/")

    if low.startswith(".github/") or "workflow" in low or base in {".gitlab-ci.yml", "jenkinsfile"}:
        role = "ci"
    elif low.endswith((".md", ".rst", ".txt")) or "docs" in [p.lower() for p in parts[:-1]]:
        role = "docs"
    elif base.startswith("test_") or base.endswith("_test.py") or "tests" in [p.lower() for p in parts[:-1]]:
        role = "test"
    elif base.endswith((".toml", ".json", ".yaml", ".yml", ".ini", ".cfg", ".lock")):
        role = "config"
    elif added and removed and [re.sub(r"\s+", "", x) for x in added if x.strip()] == [re.sub(r"\s+", "", x) for x in removed if x.strip()]:
        role = "style"
    else:
        role = "core"

    if len(parts) >= 2 and parts[0].lower() in {"src", "apps", "services", "packages", "lib"}:
        scope = parts[1].lower() if len(parts) >= 3 else parts[0].lower()
    elif len(parts) >= 2:
        scope = parts[0].lower()
    else:
        scope = base.rsplit(".", 1)[0]
    scope = re.sub(r"[^a-z0-9_-]", "", scope) or "root"
    return role, scope


def extract_commit_hunks(diff_text: str) -> dict[str, Any]:
    """Parse unified diff into hunk records tagged with concern role and subsystem scope."""
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")

    hunks: list[dict[str, Any]] = []
    cur_file = "<unknown>"
    cur_hunk: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal cur_hunk
        if cur_hunk is None:
            return
        role, scope = _classify_role_and_scope(cur_hunk["path"], cur_hunk["added_lines"], cur_hunk["removed_lines"])
        hunks.append(
            {
                "path": cur_hunk["path"],
                "old_start": cur_hunk["old_start"],
                "new_start": cur_hunk["new_start"],
                "added": len(cur_hunk["added_lines"]),
                "removed": len(cur_hunk["removed_lines"]),
                "total_changed": len(cur_hunk["added_lines"]) + len(cur_hunk["removed_lines"]),
                "role": role,
                "scope": scope,
            }
        )
        cur_hunk = None

    for raw in diff_text.replace("\r\n", "\n").split("\n"):
        gm = re.match(_DIFF_HEADER_RE, raw)
        if gm:
            flush()
            cur_file = gm.group(2).strip().replace("\\", "/")
            continue
        if raw.startswith("@@ "):
            flush()
            hm = re.match(_HUNK_HEADER_RE, raw)
            if hm:
                cur_hunk = {
                    "path": cur_file,
                    "old_start": int(hm.group(1)),
                    "new_start": int(hm.group(3)),
                    "added_lines": [],
                    "removed_lines": [],
                }
            continue
        if cur_hunk is not None:
            if raw.startswith("+") and not raw.startswith("+++"):
                cur_hunk["added_lines"].append(raw[1:])
            elif raw.startswith("-") and not raw.startswith("---"):
                cur_hunk["removed_lines"].append(raw[1:])

    flush()
    return {
        "hunk_count": len(hunks),
        "file_count": len({h["path"] for h in hunks}),
        "hunks": hunks,
    }


def detect_mixed_concerns(diff_text: str) -> dict[str, Any]:
    """Identify whether a diff mixes unrelated concerns (code/docs/test/ci/config/style)."""
    parsed = extract_commit_hunks(diff_text)
    roles: dict[str, int] = {}
    scopes: dict[str, int] = {}
    for h in parsed["hunks"]:
        roles[h["role"]] = roles.get(h["role"], 0) + h["total_changed"]
        scopes[h["scope"]] = scopes.get(h["scope"], 0) + h["total_changed"]

    role_count = len(roles)
    is_mixed = role_count >= 2 or len(scopes) >= 3
    return {
        "is_mixed": is_mixed,
        "role_count": role_count,
        "scope_count": len(scopes),
        "roles_changed_lines": roles,
        "scopes_changed_lines": scopes,
        "recommended_split_count": max(1, role_count),
    }


def plan_atomic_commits(diff_text: str) -> dict[str, Any]:
    """Group unified diff hunks into atomic commit proposals with Conventional Commit titles."""
    parsed = extract_commit_hunks(diff_text)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for h in parsed["hunks"]:
        role = h["role"]
        scope = h["scope"] if role == "core" else role
        groups.setdefault((role, scope), []).append(h)

    ordered_keys = sorted(
        groups.keys(),
        key=lambda k: (_ROLE_ORDER.index(k[0]) if k[0] in _ROLE_ORDER else 99, k[1]),
    )

    commits: list[dict[str, Any]] = []
    for idx, (role, scope) in enumerate(ordered_keys, start=1):
        hlist = groups[(role, scope)]
        files = sorted({h["path"] for h in hlist})
        added = sum(h["added"] for h in hlist)
        removed = sum(h["removed"] for h in hlist)
        ctype = _ROLE_TO_TYPE.get(role, "chore")
        title = f"{ctype}({scope}): update {len(files)} {role} file(s)" if scope != role else f"{ctype}: update {len(files)} {role} file(s)"
        if role == "core" and removed > added * 2:
            title = f"refactor({scope}): simplify {len(files)} file(s)"
        commits.append(
            {
                "order": idx,
                "role": role,
                "scope": scope,
                "suggested_message": title,
                "hunk_count": len(hlist),
                "added": added,
                "removed": removed,
                "files": files,
                "stage_command": f"git add {' '.join(files)}",
            }
        )

    return {
        "commit_count": len(commits),
        "total_hunks": parsed["hunk_count"],
        "commits": commits,
    }


def render_split_plan_md(diff_text: str) -> dict[str, Any]:
    """Render a Markdown atomic commit-split guide with staging commands."""
    mixed = detect_mixed_concerns(diff_text)
    plan = plan_atomic_commits(diff_text)
    lines = [
        "## Atomic Commit Split Plan",
        "",
        f"- **Mixed Concerns**: `{mixed['is_mixed']}` | Roles: {mixed['role_count']} | Proposed Commits: {plan['commit_count']}",
        "",
    ]
    for c in plan["commits"]:
        lines.append(f"### {c['order']}. `{c['suggested_message']}`")
        lines.append(f"- Lines: +{c['added']}/-{c['removed']} ({c['hunk_count']} hunk(s))")
        lines.append(f"- Stage: `{c['stage_command']}`")
        lines.append("")

    return {
        "mixed": mixed,
        "plan": plan,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_commit_hunks",
        "description": "Parse unified diff hunks and tag each with concern role and subsystem scope.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "detect_mixed_concerns",
        "description": "Detect whether a unified diff mixes unrelated source, test, docs, CI, or config concerns.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "plan_atomic_commits",
        "description": "Cluster diff hunks into ordered atomic commits with Conventional Commit titles.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "render_split_plan_md",
        "description": "Render a Markdown atomic commit-split guide with staging commands.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "extract_commit_hunks":
        return extract_commit_hunks(diff_text=args["diff_text"])
    if name == "detect_mixed_concerns":
        return detect_mixed_concerns(diff_text=args["diff_text"])
    if name == "plan_atomic_commits":
        return plan_atomic_commits(diff_text=args["diff_text"])
    if name == "render_split_plan_md":
        return render_split_plan_md(diff_text=args["diff_text"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Mixed-Concern Diff Hunk Split Advisor MCP plugin")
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
