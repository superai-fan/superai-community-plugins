"""Repo Velocity, Review-Turn & Author Stats (git-commit-stats).

Pure Python 3.12 stdlib implementation providing:
- ISO-week velocity, weekday/hour distribution, and after-hours commit share
- Author share leaderboard and top-1 / top-3 concentration ratios
- PR size trend and review-turn percentile summarizer
- Combined Markdown repository velocity report renderer
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import math
from typing import Any

PLUGIN_ID = "superai-git-commit-stats"

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _parse_iso(ts: str) -> datetime:
    cleaned = str(ts).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: {ts!r}") from exc


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(ordered[lo], 2)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo), 2)


def compute_commit_velocity(
    commits: list[dict[str, Any]],
    work_hour_start: int = 9,
    work_hour_end: int = 18,
) -> dict[str, Any]:
    """Compute weekly commit velocity, weekday/hour histograms, and after-hours ratio."""
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of commit objects.")

    weekly: Counter[str] = Counter()
    weekday_counts: dict[str, int] = {d: 0 for d in _WEEKDAYS}
    hour_counts: dict[int, int] = {h: 0 for h in range(24)}
    after_hours = 0
    weekend = 0

    for entry in commits:
        dt = _parse_iso(str(entry.get("timestamp", "")))
        iso_y, iso_w, _ = dt.isocalendar()
        weekly[f"{iso_y}-W{iso_w:02d}"] += 1
        wd_idx = dt.weekday()
        weekday_counts[_WEEKDAYS[wd_idx]] += 1
        hour_counts[dt.hour] += 1
        if wd_idx >= 5:
            weekend += 1
        if wd_idx >= 5 or dt.hour < work_hour_start or dt.hour >= work_hour_end:
            after_hours += 1

    total = len(commits)
    week_list = [{"week": w, "commits": weekly[w]} for w in sorted(weekly)]
    avg_weekly = round(total / len(week_list), 2) if week_list else 0.0
    peak_day = max(weekday_counts.items(), key=lambda kv: kv[1])[0]

    return {
        "total_commits": total,
        "week_count": len(week_list),
        "avg_commits_per_week": avg_weekly,
        "peak_weekday": peak_day,
        "weekend_share_pct": round((weekend / total) * 100.0, 1),
        "after_hours_share_pct": round((after_hours / total) * 100.0, 1),
        "weekly_velocity": week_list,
        "weekday_histogram": weekday_counts,
        "hour_histogram": {str(k): v for k, v in hour_counts.items() if v > 0},
    }


def analyze_author_concentration(commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-author commit shares and top-1 / top-3 concentration ratios."""
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of commit objects.")

    counts: Counter[str] = Counter()
    churn: Counter[str] = Counter()
    for entry in commits:
        author = str(entry.get("author") or "unknown").strip() or "unknown"
        counts[author] += 1
        lines = int(entry.get("lines_changed", 0) or 0)
        churn[author] += max(0, lines)

    total = sum(counts.values())
    authors = [
        {
            "author": author,
            "commits": count,
            "share_pct": round((count / total) * 100.0, 1),
            "lines_changed": churn[author],
        }
        for author, count in counts.most_common()
    ]
    top1 = authors[0]["share_pct"] if authors else 0.0
    top3 = round(sum(a["share_pct"] for a in authors[:3]), 1)
    concentration_risk = "high" if top1 >= 60.0 else ("medium" if top1 >= 40.0 else "low")

    return {
        "author_count": len(authors),
        "total_commits": total,
        "top1_share_pct": top1,
        "top3_share_pct": top3,
        "concentration_risk": concentration_risk,
        "authors": authors,
    }


def summarize_pr_trends(prs: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize PR sizes, review rounds, and trend direction across ordered PR records."""
    if not isinstance(prs, list) or not prs:
        raise ValueError("'prs' must be a non-empty list of PR objects.")

    sizes = [float(max(0, int(p.get("lines_changed", 0) or 0))) for p in prs]
    turns = [float(max(1, int(p.get("review_turns", p.get("rounds", 1)) or 1))) for p in prs]
    count = len(prs)

    trend = "stable"
    if count >= 4:
        mid = count // 2
        first_avg = sum(sizes[:mid]) / mid
        second_avg = sum(sizes[mid:]) / (count - mid)
        if second_avg > first_avg * 1.2:
            trend = "growing"
        elif second_avg < first_avg * 0.8:
            trend = "shrinking"

    return {
        "pr_count": count,
        "size_lines": {
            "p50": _percentile(sizes, 50),
            "p90": _percentile(sizes, 90),
            "mean": round(sum(sizes) / count, 1),
        },
        "review_turns": {
            "p50": _percentile(turns, 50),
            "p90": _percentile(turns, 90),
            "mean": round(sum(turns) / count, 2),
        },
        "size_trend": trend,
    }


def render_velocity_report(
    commits: list[dict[str, Any]],
    prs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a combined Markdown repository velocity and author stats report."""
    vel = compute_commit_velocity(commits)
    conc = analyze_author_concentration(commits)
    pr_sum = summarize_pr_trends(prs) if prs else None

    lines = [
        "## Repository Velocity Report",
        "",
        f"- **Commits**: {vel['total_commits']} across {vel['week_count']} week(s) (avg `{vel['avg_commits_per_week']}/week`)",
        f"- **Peak Day**: `{vel['peak_weekday']}` | **After-Hours Share**: `{vel['after_hours_share_pct']}%`",
        f"- **Authors**: {conc['author_count']} (Top-1 share `{conc['top1_share_pct']}%`, risk `{conc['concentration_risk']}`)",
    ]
    if pr_sum:
        lines.append(
            f"- **PR Size**: p50=`{pr_sum['size_lines']['p50']}`, p90=`{pr_sum['size_lines']['p90']}` (trend `{pr_sum['size_trend']}`); avg review turns=`{pr_sum['review_turns']['mean']}`"
        )

    return {
        "velocity": vel,
        "concentration": conc,
        "pr_summary": pr_sum,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_commit_velocity",
        "description": "Compute weekly commit velocity, weekday/hour histograms, and after-hours share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "work_hour_start": {"type": "integer", "default": 9},
                "work_hour_end": {"type": "integer", "default": 18},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "analyze_author_concentration",
        "description": "Calculate author commit shares and top-1/top-3 concentration risk.",
        "inputSchema": {
            "type": "object",
            "properties": {"commits": {"type": "array"}},
            "required": ["commits"],
        },
    },
    {
        "name": "summarize_pr_trends",
        "description": "Summarize PR size percentiles, review-turn averages, and trend direction.",
        "inputSchema": {
            "type": "object",
            "properties": {"prs": {"type": "array"}},
            "required": ["prs"],
        },
    },
    {
        "name": "render_velocity_report",
        "description": "Render a combined Markdown repository velocity and maintainer report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "prs": {"type": ["array", "null"]},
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

    if name == "compute_commit_velocity":
        return compute_commit_velocity(
            commits=args["commits"],
            work_hour_start=int(args.get("work_hour_start", 9)),
            work_hour_end=int(args.get("work_hour_end", 18)),
        )
    if name == "analyze_author_concentration":
        return analyze_author_concentration(commits=args["commits"])
    if name == "summarize_pr_trends":
        return summarize_pr_trends(prs=args["prs"])
    if name == "render_velocity_report":
        return render_velocity_report(commits=args["commits"], prs=args.get("prs"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Repo Velocity, Review-Turn & Author Stats MCP plugin")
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
