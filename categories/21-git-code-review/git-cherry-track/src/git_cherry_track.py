"""Release-branch backport and cherry-pick parity tracker (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-git-cherry-track"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "track_backports",
        "description": "Match hotfix/backport commits on main against release branches by patch_id, cherry_of, or title.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_commits": {"type": "array", "items": {"type": "object"}},
                "release_branches": {"type": "object"},
                "only_labeled": {"type": "boolean"},
                "backport_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["main_commits", "release_branches"],
        },
    },
    {
        "name": "list_pending_cherry_picks",
        "description": "Produce an ordered queue of missing cherry-picks per release branch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_commits": {"type": "array", "items": {"type": "object"}},
                "release_branches": {"type": "object"},
                "only_labeled": {"type": "boolean"},
            },
            "required": ["main_commits", "release_branches"],
        },
    },
    {
        "name": "audit_backport_parity",
        "description": "Compute backport completion rates and highlight missing or diverged patches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_commits": {"type": "array", "items": {"type": "object"}},
                "release_branches": {"type": "object"},
                "only_labeled": {"type": "boolean"},
            },
            "required": ["main_commits", "release_branches"],
        },
    },
    {
        "name": "render_backport_report",
        "description": "Render a Markdown backport tracking matrix and advisory cherry-pick commands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_commits": {"type": "array", "items": {"type": "object"}},
                "release_branches": {"type": "object"},
                "only_labeled": {"type": "boolean"},
                "repo_name": {"type": "string"},
            },
            "required": ["main_commits", "release_branches"],
        },
    },
]


def _normalize_title(title: str) -> str:
    cleaned = str(title).strip().lower()
    cleaned = re.sub(r"\s*\(#\d+\)\s*$", "", cleaned)
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _normalize_commit(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each commit entry must be a JSON object.")
    sha = str(raw.get("sha", "")).strip()
    if not sha:
        raise ValueError("Each commit entry requires a non-empty 'sha'.")
    title = str(raw.get("title", "")).strip()
    labels = [str(lbl).strip().lower() for lbl in (raw.get("labels") or []) if str(lbl).strip()]
    targets = [str(t).strip() for t in (raw.get("backport_to") or []) if str(t).strip()]
    return {
        "sha": sha,
        "short_sha": sha[:10],
        "title": title,
        "norm_title": _normalize_title(title),
        "patch_id": str(raw.get("patch_id", "")).strip(),
        "cherry_of": str(raw.get("cherry_of", "")).strip(),
        "author": str(raw.get("author", "unknown")).strip() or "unknown",
        "labels": labels,
        "backport_to": targets,
        "is_hotfix": bool(raw.get("hotfix", False)) or title.lower().startswith(("fix", "hotfix", "sec")),
    }


def _should_track(commit: dict[str, Any], only_labeled: bool, label_set: set[str]) -> bool:
    if commit["backport_to"]:
        return True
    if any(lbl in label_set for lbl in commit["labels"]):
        return True
    return not only_labeled and commit["is_hotfix"]


def _match_in_branch(src: dict[str, Any], branch_commits: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    # Priority 1: explicit cherry_of SHA linkage.
    for dst in branch_commits:
        if dst["cherry_of"] and (dst["cherry_of"] == src["sha"] or src["sha"].startswith(dst["cherry_of"])):
            if src["patch_id"] and dst["patch_id"] and src["patch_id"] != dst["patch_id"]:
                return "diverged", dst
            return "applied", dst
    # Priority 2: exact patch_id match.
    if src["patch_id"]:
        for dst in branch_commits:
            if dst["patch_id"] == src["patch_id"]:
                return "applied", dst
    # Priority 3: normalized commit title match (check patch_id divergence).
    if src["norm_title"]:
        for dst in branch_commits:
            if dst["norm_title"] == src["norm_title"]:
                if src["patch_id"] and dst["patch_id"] and src["patch_id"] != dst["patch_id"]:
                    return "diverged", dst
                return "applied_by_title", dst
    return "missing", None


def track_backports(
    main_commits: list[dict[str, Any]],
    release_branches: dict[str, list[dict[str, Any]]],
    only_labeled: bool = False,
    backport_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Track main commits against each release branch and classify apply status."""
    if not isinstance(main_commits, list) or not isinstance(release_branches, dict):
        raise ValueError("'main_commits' must be a list and 'release_branches' must be an object.")
    label_set = {str(lbl).strip().lower() for lbl in (backport_labels or ["backport", "hotfix", "security", "cherry-pick"])}
    norm_main = [_normalize_commit(c) for c in main_commits]
    norm_branches = {
        str(bname): [_normalize_commit(c) for c in commits]
        for bname, commits in release_branches.items()
    }

    tracked = [c for c in norm_main if _should_track(c, only_labeled, label_set)]
    matrix: list[dict[str, Any]] = []
    missing_total = 0
    diverged_total = 0

    for src in tracked:
        branch_statuses: dict[str, dict[str, Any]] = {}
        for bname in sorted(norm_branches):
            if src["backport_to"] and bname not in src["backport_to"]:
                branch_statuses[bname] = {"status": "not_targeted", "matched_sha": None}
                continue
            status, match = _match_in_branch(src, norm_branches[bname])
            if status == "missing":
                missing_total += 1
            elif status == "diverged":
                diverged_total += 1
            branch_statuses[bname] = {
                "status": status,
                "matched_sha": match["short_sha"] if match else None,
            }
        matrix.append(
            {
                "sha": src["short_sha"],
                "full_sha": src["sha"],
                "title": src["title"],
                "author": src["author"],
                "patch_id": src["patch_id"],
                "branches": branch_statuses,
            }
        )

    return {
        "tracked_commit_count": len(tracked),
        "branch_count": len(norm_branches),
        "missing_count": missing_total,
        "diverged_count": diverged_total,
        "matrix": matrix,
    }


def list_pending_cherry_picks(
    main_commits: list[dict[str, Any]],
    release_branches: dict[str, list[dict[str, Any]]],
    only_labeled: bool = False,
) -> dict[str, Any]:
    """Build ordered missing cherry-pick queues per release branch."""
    tracked = track_backports(main_commits, release_branches, only_labeled=only_labeled)
    queues: dict[str, list[dict[str, str]]] = {bname: [] for bname in sorted(release_branches)}
    for row in tracked["matrix"]:
        for bname, info in row["branches"].items():
            if info["status"] == "missing":
                queues[bname].append(
                    {
                        "sha": row["full_sha"],
                        "short_sha": row["sha"],
                        "title": row["title"],
                        "command": f"git cherry-pick -x {row['sha']}",
                    }
                )
    return {
        "pending_total": sum(len(v) for v in queues.values()),
        "queues": queues,
    }


def audit_backport_parity(
    main_commits: list[dict[str, Any]],
    release_branches: dict[str, list[dict[str, Any]]],
    only_labeled: bool = False,
) -> dict[str, Any]:
    """Compute completion parity percentage per release branch."""
    tracked = track_backports(main_commits, release_branches, only_labeled=only_labeled)
    branch_stats: dict[str, dict[str, Any]] = {}
    for bname in sorted(release_branches):
        applicable = 0
        applied = 0
        missing = 0
        diverged = 0
        for row in tracked["matrix"]:
            st = row["branches"][bname]["status"]
            if st == "not_targeted":
                continue
            applicable += 1
            if st in {"applied", "applied_by_title"}:
                applied += 1
            elif st == "missing":
                missing += 1
            elif st == "diverged":
                diverged += 1
        pct = round((applied / applicable) * 100.0, 1) if applicable else 100.0
        branch_stats[bname] = {
            "applicable": applicable,
            "applied": applied,
            "missing": missing,
            "diverged": diverged,
            "parity_pct": pct,
        }

    all_clean = tracked["missing_count"] == 0 and tracked["diverged_count"] == 0
    return {
        "tracked_commit_count": tracked["tracked_commit_count"],
        "passed": all_clean,
        "missing_count": tracked["missing_count"],
        "diverged_count": tracked["diverged_count"],
        "branches": branch_stats,
    }


def render_backport_report(
    main_commits: list[dict[str, Any]],
    release_branches: dict[str, list[dict[str, Any]]],
    only_labeled: bool = False,
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown backport matrix and advisory cherry-pick checklist."""
    tracked = track_backports(main_commits, release_branches, only_labeled=only_labeled)
    parity = audit_backport_parity(main_commits, release_branches, only_labeled=only_labeled)
    pending = list_pending_cherry_picks(main_commits, release_branches, only_labeled=only_labeled)
    branch_names = sorted(release_branches)

    lines = [
        f"# Backport & Cherry-Pick Report: {repo_name}",
        "",
        f"- Tracked commits: **{tracked['tracked_commit_count']}** | Missing: **{tracked['missing_count']}** | Diverged: **{tracked['diverged_count']}**",
        f"- Parity verdict: **{'PASS' if parity['passed'] else 'ACTION_REQUIRED'}**",
        "",
    ]
    if tracked["matrix"] and branch_names:
        hdr = "| Commit | Title | " + " | ".join(branch_names) + " |"
        sep = "| --- | --- | " + " | ".join("---" for _ in branch_names) + " |"
        lines.extend(["## Backport Matrix / 回溯矩阵", "", hdr, sep])
        for row in tracked["matrix"]:
            cells = [row["branches"][b]["status"] for b in branch_names]
            lines.append(f"| `{row['sha']}` | {row['title']} | " + " | ".join(cells) + " |")
        lines.append("")

    if pending["pending_total"] > 0:
        lines.append("## Pending Cherry-Picks / 待回溯补丁")
        lines.append("")
        for bname, items in pending["queues"].items():
            if not items:
                continue
            lines.append(f"### `{bname}` ({len(items)})")
            for item in items:
                lines.append(f"- `{item['command']}` — {item['title']}")
            lines.append("")

    return {
        "repo_name": repo_name,
        "passed": parity["passed"],
        "missing_count": tracked["missing_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-cherry-track."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "track_backports":
        return track_backports(
            main_commits=args.get("main_commits", []),
            release_branches=args.get("release_branches", {}),
            only_labeled=bool(args.get("only_labeled", False)),
            backport_labels=args.get("backport_labels"),
        )
    if name == "list_pending_cherry_picks":
        return list_pending_cherry_picks(
            main_commits=args.get("main_commits", []),
            release_branches=args.get("release_branches", {}),
            only_labeled=bool(args.get("only_labeled", False)),
        )
    if name == "audit_backport_parity":
        return audit_backport_parity(
            main_commits=args.get("main_commits", []),
            release_branches=args.get("release_branches", {}),
            only_labeled=bool(args.get("only_labeled", False)),
        )
    if name == "render_backport_report":
        return render_backport_report(
            main_commits=args.get("main_commits", []),
            release_branches=args.get("release_branches", {}),
            only_labeled=bool(args.get("only_labeled", False)),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_cherry_track", description="Release backport tracker CLI")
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
