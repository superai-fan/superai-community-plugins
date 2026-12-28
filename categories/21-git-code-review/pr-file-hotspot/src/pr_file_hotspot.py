"""High-churn and high-bug-ratio repository file hotspot radar (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-pr-file-hotspot"

BUGFIX_PREFIXES = ("fix", "bugfix", "hotfix", "revert", "patch", "sec", "security")
BUGFIX_KEYWORDS = ("crash", "regression", "panic", "deadlock", "race", "overflow", "bug", "error")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rank_file_hotspots",
        "description": "Score and rank repository files by commit frequency, bugfix ratio, churn volume, and author spread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer"},
                "min_commits": {"type": "integer"},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "score_pr_touch_risk",
        "description": "Evaluate risk of a PR touching files relative to historical repository hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "changed_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits", "changed_files"],
        },
    },
    {
        "name": "summarize_directory_risk",
        "description": "Aggregate hotspot risk scores by top-level or second-level directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "depth": {"type": "integer"},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "render_hotspot_radar",
        "description": "Render a Markdown hotspot radar report with file rankings and directory rollup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
                "top_n": {"type": "integer"},
            },
            "required": ["commits"],
        },
    },
]


def _is_bugfix_commit(raw: dict[str, Any]) -> bool:
    if "is_bugfix" in raw:
        return bool(raw["is_bugfix"])
    title = str(raw.get("title", "")).strip().lower()
    if any(title.startswith(pref) for pref in BUGFIX_PREFIXES):
        return True
    labels = [str(lbl).strip().lower() for lbl in (raw.get("labels") or [])]
    if any(lbl in {"bug", "bugfix", "hotfix", "regression", "security"} for lbl in labels):
        return True
    return any(kw in title for kw in BUGFIX_KEYWORDS)


def _norm_path(path: str) -> str:
    return str(path).strip().replace("\\", "/").lstrip("/")


def _risk_band(score: float) -> str:
    if score >= 70.0:
        return "critical"
    if score >= 45.0:
        return "high"
    if score >= 25.0:
        return "medium"
    return "low"


def _recommended_action(band: str, bug_ratio: float, author_count: int) -> str:
    if band == "critical":
        return "require_senior_review_and_refactor"
    if band == "high" and bug_ratio >= 0.4:
        return "add_regression_tests_and_split"
    if band == "high" and author_count >= 4:
        return "clarify_codeowners"
    if band == "medium":
        return "focused_review"
    return "standard_review"


def rank_file_hotspots(
    commits: list[dict[str, Any]],
    top_n: int = 15,
    min_commits: int = 1,
) -> dict[str, Any]:
    """Compute composite hotspot scores for all files touched in commit records."""
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list of commit objects.")
    limit = max(1, int(top_n))
    floor = max(1, int(min_commits))

    stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"commits": 0, "bugfix_commits": 0, "churn": 0, "authors": set()}
    )

    for raw in commits:
        if not isinstance(raw, dict):
            raise ValueError("Each commit entry must be a JSON object.")
        author = str(raw.get("author", "unknown")).strip() or "unknown"
        is_bug = _is_bugfix_commit(raw)
        files = raw.get("files") or []
        if not isinstance(files, list):
            raise ValueError("Commit 'files' must be a list.")
        for fitem in files:
            if isinstance(fitem, str):
                path = _norm_path(fitem)
                churn = 1
            elif isinstance(fitem, dict):
                path = _norm_path(str(fitem.get("path", "")))
                churn = max(0, int(fitem.get("churn", int(fitem.get("additions", 0)) + int(fitem.get("deletions", 0)))))
            else:
                continue
            if not path:
                continue
            rec = stats[path]
            rec["commits"] += 1
            if is_bug:
                rec["bugfix_commits"] += 1
            rec["churn"] += churn
            rec["authors"].add(author)

    if not stats:
        return {"total_files": 0, "hotspot_count": 0, "hotspots": []}

    max_commits = max(r["commits"] for r in stats.values())
    max_churn = max(1, max(r["churn"] for r in stats.values()))
    max_authors = max(1, max(len(r["authors"]) for r in stats.values()))

    rows: list[dict[str, Any]] = []
    for path, rec in stats.items():
        if rec["commits"] < floor:
            continue
        bug_ratio = rec["bugfix_commits"] / rec["commits"]
        freq_pts = (rec["commits"] / max_commits) * 35.0
        bug_pts = bug_ratio * 35.0
        churn_pts = (rec["churn"] / max_churn) * 20.0
        author_pts = (len(rec["authors"]) / max_authors) * 10.0
        score = round(min(100.0, freq_pts + bug_pts + churn_pts + author_pts), 1)
        band = _risk_band(score)
        rows.append(
            {
                "path": path,
                "hotspot_score": score,
                "risk_band": band,
                "commit_count": rec["commits"],
                "bugfix_count": rec["bugfix_commits"],
                "bugfix_ratio_pct": round(bug_ratio * 100.0, 1),
                "total_churn": rec["churn"],
                "author_count": len(rec["authors"]),
                "action": _recommended_action(band, bug_ratio, len(rec["authors"])),
            }
        )

    rows.sort(key=lambda r: (-r["hotspot_score"], -r["bugfix_count"], -r["commit_count"], r["path"]))
    return {
        "total_files": len(rows),
        "hotspot_count": len(rows[:limit]),
        "hotspots": rows[:limit],
    }


def score_pr_touch_risk(
    commits: list[dict[str, Any]],
    changed_files: list[str],
) -> dict[str, Any]:
    """Score a PR's touched files against repository hotspot rankings."""
    if not isinstance(changed_files, list):
        raise ValueError("'changed_files' must be a list of file paths.")
    ranked = rank_file_hotspots(commits, top_n=10000, min_commits=1)
    by_path = {row["path"]: row for row in ranked["hotspots"]}
    matched: list[dict[str, Any]] = []
    unseen: list[str] = []

    for raw_path in changed_files:
        norm = _norm_path(raw_path)
        if not norm:
            continue
        if norm in by_path:
            matched.append(by_path[norm])
        else:
            unseen.append(norm)

    matched.sort(key=lambda r: (-r["hotspot_score"], r["path"]))
    max_score = matched[0]["hotspot_score"] if matched else 0.0
    avg_score = round(sum(r["hotspot_score"] for r in matched) / len(matched), 1) if matched else 0.0
    return {
        "touched_file_count": len(matched) + len(unseen),
        "known_hotspot_hits": len(matched),
        "new_or_unseen_files": unseen,
        "max_hotspot_score": max_score,
        "avg_hotspot_score": avg_score,
        "overall_risk_band": _risk_band(max_score),
        "requires_extra_review": max_score >= 45.0,
        "matched_hotspots": matched,
    }


def summarize_directory_risk(commits: list[dict[str, Any]], depth: int = 2) -> dict[str, Any]:
    """Aggregate file-level hotspot risk by directory prefix."""
    lvl = max(1, int(depth))
    ranked = rank_file_hotspots(commits, top_n=10000, min_commits=1)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in ranked["hotspots"]:
        parts = row["path"].split("/")
        if len(parts) <= 1:
            key = "<root>"
        else:
            dir_parts = parts[:-1][:lvl]
            key = "/".join(dir_parts)
        groups[key].append(row)

    summary: list[dict[str, Any]] = []
    for dkey, items in groups.items():
        avg_sc = round(sum(i["hotspot_score"] for i in items) / len(items), 1)
        peak_sc = max(i["hotspot_score"] for i in items)
        tot_bugs = sum(i["bugfix_count"] for i in items)
        summary.append(
            {
                "directory": dkey,
                "file_count": len(items),
                "avg_hotspot_score": avg_sc,
                "peak_hotspot_score": peak_sc,
                "total_bugfix_commits": tot_bugs,
                "risk_band": _risk_band(peak_sc),
            }
        )
    summary.sort(key=lambda s: (-s["peak_hotspot_score"], -s["avg_hotspot_score"], s["directory"]))
    return {"directory_count": len(summary), "directories": summary}


def render_hotspot_radar(
    commits: list[dict[str, Any]],
    repo_name: str = "repository",
    top_n: int = 10,
) -> dict[str, Any]:
    """Render a Markdown file hotspot radar report."""
    ranked = rank_file_hotspots(commits, top_n=top_n)
    dirs = summarize_directory_risk(commits, depth=2)

    lines = [
        f"# File Hotspot Radar: {repo_name}",
        "",
        f"- Files analyzed: **{ranked['total_files']}** | Showing top **{ranked['hotspot_count']}**",
        "",
    ]
    if ranked["hotspots"]:
        lines.append("## Top Risky Files / 高危热点文件")
        lines.append("")
        lines.append("| File | Score | Band | Commits | Bugfix % | Churn | Authors | Action |")
        lines.append("| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |")
        for row in ranked["hotspots"]:
            lines.append(
                f"| `{row['path']}` | {row['hotspot_score']} | {row['risk_band']} | {row['commit_count']} | {row['bugfix_ratio_pct']}% | {row['total_churn']} | {row['author_count']} | {row['action']} |"
            )
        lines.append("")

    if dirs["directories"]:
        lines.append("## Directory Rollup / 目录风险汇总")
        lines.append("")
        lines.append("| Directory | Files | Peak | Avg | Bugfixes |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for drow in dirs["directories"][:8]:
            lines.append(
                f"| `{drow['directory']}` | {drow['file_count']} | {drow['peak_hotspot_score']} | {drow['avg_hotspot_score']} | {drow['total_bugfix_commits']} |"
            )

    return {
        "repo_name": repo_name,
        "hotspot_count": ranked["hotspot_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-file-hotspot."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "rank_file_hotspots":
        return rank_file_hotspots(
            commits=args.get("commits", []),
            top_n=int(args.get("top_n", 15)),
            min_commits=int(args.get("min_commits", 1)),
        )
    if name == "score_pr_touch_risk":
        return score_pr_touch_risk(
            commits=args.get("commits", []),
            changed_files=args.get("changed_files", []),
        )
    if name == "summarize_directory_risk":
        return summarize_directory_risk(
            commits=args.get("commits", []),
            depth=int(args.get("depth", 2)),
        )
    if name == "render_hotspot_radar":
        return render_hotspot_radar(
            commits=args.get("commits", []),
            repo_name=str(args.get("repo_name", "repository")),
            top_n=int(args.get("top_n", 10)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_file_hotspot", description="File hotspot risk radar CLI")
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
