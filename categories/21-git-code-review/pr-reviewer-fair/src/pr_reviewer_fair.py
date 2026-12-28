"""Code review load equity, rubber-stamp, and bus-factor analyzer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from statistics import median
from typing import Any

PLUGIN_ID = "superai-pr-reviewer-fair"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_review_equity",
        "description": "Compute reviewer workload Gini index, bus-factor concentration, and response-time inequality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviews": {"type": "array", "items": {"type": "object"}},
                "team_members": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["reviews"],
        },
    },
    {
        "name": "detect_rubber_stamps",
        "description": "Identify fast zero-comment approvals on non-trivial PRs and compute per-reviewer ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviews": {"type": "array", "items": {"type": "object"}},
                "max_minutes": {"type": "number"},
                "min_changed_lines": {"type": "integer"},
                "max_comments": {"type": "integer"},
            },
            "required": ["reviews"],
        },
    },
    {
        "name": "suggest_review_rotation",
        "description": "Generate reviewer rebalancing and rotation recommendations to reduce Gini and bus-factor risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviews": {"type": "array", "items": {"type": "object"}},
                "team_members": {"type": "array", "items": {"type": "string"}},
                "target_share_pct": {"type": "number"},
            },
            "required": ["reviews"],
        },
    },
    {
        "name": "render_equity_report",
        "description": "Render a Markdown audit report of review equity, bottlenecks, rubber-stamps, and rotation tips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviews": {"type": "array", "items": {"type": "object"}},
                "team_name": {"type": "string"},
                "team_members": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["reviews"],
        },
    },
]


def _normalize_review(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each review entry must be a JSON object.")
    reviewer = str(raw.get("reviewer", "")).strip()
    if not reviewer:
        raise ValueError("Each review entry requires a non-empty 'reviewer'.")
    pr_id = raw.get("pr_id", "unknown")
    author = str(raw.get("author", "")).strip()
    response_hours = max(0.0, float(raw.get("response_hours", 0.0)))
    if "review_minutes" in raw:
        review_minutes = max(0.0, float(raw["review_minutes"]))
    else:
        review_minutes = round(response_hours * 60.0, 1)
    comments = max(0, int(raw.get("comments", 0)))
    changed_lines = max(0, int(raw.get("changed_lines", 0)))
    approved = bool(raw.get("approved", False))
    module = str(raw.get("module", "general")).strip() or "general"
    return {
        "pr_id": pr_id,
        "reviewer": reviewer,
        "author": author,
        "response_hours": round(response_hours, 2),
        "review_minutes": round(review_minutes, 1),
        "comments": comments,
        "changed_lines": changed_lines,
        "approved": approved,
        "module": module,
    }


def _gini_coefficient(values: list[float]) -> float:
    non_neg = [max(0.0, float(val)) for val in values]
    n = len(non_neg)
    if n == 0:
        return 0.0
    total = sum(non_neg)
    if total == 0.0:
        return 0.0
    sorted_vals = sorted(non_neg)
    weighted_sum = sum((idx + 1) * val for idx, val in enumerate(sorted_vals))
    gini = (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n
    return round(max(0.0, min(1.0, gini)), 3)


def _equity_band(gini: float) -> str:
    if gini < 0.25:
        return "balanced"
    if gini < 0.45:
        return "moderate_skew"
    if gini < 0.65:
        return "concentrated"
    return "severe_bottleneck"


def _bus_factor(sorted_counts: list[int], threshold_pct: float = 0.5) -> int:
    total = sum(sorted_counts)
    if total == 0:
        return 0
    acc = 0
    for idx, count in enumerate(sorted_counts, 1):
        acc += count
        if acc / total >= threshold_pct:
            return idx
    return len(sorted_counts)


def analyze_review_equity(
    reviews: list[dict[str, Any]],
    team_members: list[str] | None = None,
) -> dict[str, Any]:
    """Compute workload distribution, Gini index, response-time spread, and bus factor."""
    if not isinstance(reviews, list):
        raise ValueError("'reviews' must be a list of review objects.")
    norm = [_normalize_review(item) for item in reviews]

    stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"review_count": 0, "approved_count": 0, "comments": 0, "lines": 0, "hours": [], "modules": set()}
    )
    if team_members:
        for member in team_members:
            clean = str(member).strip()
            if clean:
                _ = stats[clean]

    for rev in norm:
        rec = stats[rev["reviewer"]]
        rec["review_count"] += 1
        if rev["approved"]:
            rec["approved_count"] += 1
        rec["comments"] += rev["comments"]
        rec["lines"] += rev["changed_lines"]
        rec["hours"].append(rev["response_hours"])
        rec["modules"].add(rev["module"])

    total_reviews = len(norm)
    rows: list[dict[str, Any]] = []
    for reviewer, rec in stats.items():
        cnt = rec["review_count"]
        share = round((cnt / total_reviews) * 100.0, 1) if total_reviews else 0.0
        avg_h = round(sum(rec["hours"]) / cnt, 2) if cnt else 0.0
        med_h = round(float(median(rec["hours"])), 2) if cnt else 0.0
        avg_comments = round(rec["comments"] / cnt, 2) if cnt else 0.0
        rows.append(
            {
                "reviewer": reviewer,
                "review_count": cnt,
                "share_pct": share,
                "approved_count": rec["approved_count"],
                "total_comments": rec["comments"],
                "avg_comments": avg_comments,
                "total_changed_lines": rec["lines"],
                "avg_response_hours": avg_h,
                "median_response_hours": med_h,
                "modules": sorted(rec["modules"]),
            }
        )

    rows.sort(key=lambda r: (-r["review_count"], -r["total_changed_lines"], r["reviewer"]))
    counts_only = [r["review_count"] for r in rows]
    resp_hours = [r["avg_response_hours"] for r in rows if r["review_count"] > 0]
    gini_vol = _gini_coefficient([float(c) for c in counts_only])
    gini_resp = _gini_coefficient(resp_hours)
    top_share = rows[0]["share_pct"] if rows else 0.0

    return {
        "total_reviews": total_reviews,
        "reviewer_count": len(rows),
        "volume_gini": gini_vol,
        "response_time_gini": gini_resp,
        "equity_band": _equity_band(gini_vol),
        "bus_factor_50pct": _bus_factor(counts_only, 0.5),
        "top_reviewer": rows[0]["reviewer"] if rows else None,
        "top_reviewer_share_pct": top_share,
        "reviewers": rows,
    }


def detect_rubber_stamps(
    reviews: list[dict[str, Any]],
    max_minutes: float = 5.0,
    min_changed_lines: int = 80,
    max_comments: int = 0,
) -> dict[str, Any]:
    """Flag fast low-comment approvals on sizable PRs."""
    if not isinstance(reviews, list):
        raise ValueError("'reviews' must be a list of review objects.")
    norm = [_normalize_review(item) for item in reviews]
    min_lines = max(0, int(min_changed_lines))
    cap_min = max(0.0, float(max_minutes))
    cap_comments = max(0, int(max_comments))

    flagged: list[dict[str, Any]] = []
    by_reviewer_total: dict[str, int] = defaultdict(int)
    by_reviewer_flagged: dict[str, int] = defaultdict(int)

    for rev in norm:
        if not rev["approved"]:
            continue
        by_reviewer_total[rev["reviewer"]] += 1
        if (
            rev["changed_lines"] >= min_lines
            and rev["review_minutes"] <= cap_min
            and rev["comments"] <= cap_comments
        ):
            by_reviewer_flagged[rev["reviewer"]] += 1
            flagged.append(rev)

    reviewer_ratios: list[dict[str, Any]] = []
    for reviewer, total_app in sorted(by_reviewer_total.items()):
        stamp_cnt = by_reviewer_flagged[reviewer]
        ratio = round((stamp_cnt / total_app) * 100.0, 1) if total_app else 0.0
        reviewer_ratios.append(
            {
                "reviewer": reviewer,
                "approvals": total_app,
                "rubber_stamps": stamp_cnt,
                "rubber_stamp_pct": ratio,
            }
        )
    reviewer_ratios.sort(key=lambda r: (-r["rubber_stamp_pct"], -r["rubber_stamps"], r["reviewer"]))
    total_approvals = sum(by_reviewer_total.values())
    overall_pct = round((len(flagged) / total_approvals) * 100.0, 1) if total_approvals else 0.0

    return {
        "total_approvals": total_approvals,
        "rubber_stamp_count": len(flagged),
        "overall_rubber_stamp_pct": overall_pct,
        "thresholds": {
            "max_minutes": cap_min,
            "min_changed_lines": min_lines,
            "max_comments": cap_comments,
        },
        "by_reviewer": reviewer_ratios,
        "flagged_reviews": flagged,
    }


def suggest_review_rotation(
    reviews: list[dict[str, Any]],
    team_members: list[str] | None = None,
    target_share_pct: float | None = None,
) -> dict[str, Any]:
    """Generate reviewer rebalancing pairings between overloaded and underutilized members."""
    equity = analyze_review_equity(reviews, team_members=team_members)
    rows = equity["reviewers"]
    if len(rows) < 2 or equity["total_reviews"] == 0:
        return {
            "volume_gini": equity["volume_gini"],
            "equity_band": equity["equity_band"],
            "target_share_pct": 100.0 if rows else 0.0,
            "overloaded": [],
            "underutilized": [],
            "recommendations": [],
        }

    even_share = 100.0 / len(rows)
    target = float(target_share_pct) if target_share_pct is not None else round(even_share * 1.25, 1)
    floor_share = round(even_share * 0.75, 1)

    overloaded = [r for r in rows if r["share_pct"] > target]
    underutilized = sorted([r for r in rows if r["share_pct"] < floor_share], key=lambda r: (r["share_pct"], r["reviewer"]))

    recommendations: list[dict[str, Any]] = []
    for idx, heavy in enumerate(overloaded):
        if not underutilized:
            break
        buddy = underutilized[idx % len(underutilized)]
        excess_pct = round(heavy["share_pct"] - even_share, 1)
        shift_count = max(1, round((excess_pct / 100.0) * equity["total_reviews"]))
        recommendations.append(
            {
                "from_reviewer": heavy["reviewer"],
                "to_reviewer": buddy["reviewer"],
                "suggested_shift_reviews": shift_count,
                "focus_modules": heavy["modules"],
                "rationale": (
                    f"{heavy['reviewer']} carries {heavy['share_pct']}% vs {buddy['reviewer']} at {buddy['share_pct']}%; "
                    f"shadow and shift ~{shift_count} review(s)."
                ),
            }
        )

    return {
        "volume_gini": equity["volume_gini"],
        "equity_band": equity["equity_band"],
        "even_share_pct": round(even_share, 1),
        "target_share_pct": target,
        "overloaded": [r["reviewer"] for r in overloaded],
        "underutilized": [r["reviewer"] for r in underutilized],
        "recommendations": recommendations,
    }


def render_equity_report(
    reviews: list[dict[str, Any]],
    team_name: str = "engineering-team",
    team_members: list[str] | None = None,
) -> dict[str, Any]:
    """Render a Markdown code review fairness and bottleneck audit report."""
    eq = analyze_review_equity(reviews, team_members=team_members)
    rs = detect_rubber_stamps(reviews)
    rot = suggest_review_rotation(reviews, team_members=team_members)

    lines = [
        f"# Code Review Equity Report: {team_name}",
        "",
        f"- Total reviews: **{eq['total_reviews']}** across **{eq['reviewer_count']}** reviewer(s)",
        f"- Volume Gini index: **{eq['volume_gini']}** (`{eq['equity_band']}`)",
        f"- Bus factor (50% volume): **{eq['bus_factor_50pct']}**",
        f"- Top reviewer share: **{eq['top_reviewer']}** ({eq['top_reviewer_share_pct']}%)",
        f"- Rubber-stamp approvals: **{rs['rubber_stamp_count']} / {rs['total_approvals']}** ({rs['overall_rubber_stamp_pct']}%)",
        "",
        "## Reviewer Breakdown / 评审人分布",
        "",
        "| Reviewer | Reviews | Share | Avg Resp (h) | Avg Comments |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for rev in eq["reviewers"]:
        lines.append(
            f"| {rev['reviewer']} | {rev['review_count']} | {rev['share_pct']}% | {rev['avg_response_hours']} | {rev['avg_comments']} |"
        )

    if rot["recommendations"]:
        lines.append("")
        lines.append("## Rotation Suggestions / 轮值分流建议")
        lines.append("")
        for rec in rot["recommendations"]:
            lines.append(f"- **{rec['from_reviewer']} -> {rec['to_reviewer']}**: {rec['rationale']}")

    return {
        "team_name": team_name,
        "volume_gini": eq["volume_gini"],
        "bus_factor_50pct": eq["bus_factor_50pct"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-reviewer-fair."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "analyze_review_equity":
        return analyze_review_equity(
            reviews=args.get("reviews", []),
            team_members=args.get("team_members"),
        )
    if name == "detect_rubber_stamps":
        return detect_rubber_stamps(
            reviews=args.get("reviews", []),
            max_minutes=float(args.get("max_minutes", 5.0)),
            min_changed_lines=int(args.get("min_changed_lines", 80)),
            max_comments=int(args.get("max_comments", 0)),
        )
    if name == "suggest_review_rotation":
        return suggest_review_rotation(
            reviews=args.get("reviews", []),
            team_members=args.get("team_members"),
            target_share_pct=args.get("target_share_pct"),
        )
    if name == "render_equity_report":
        return render_equity_report(
            reviews=args.get("reviews", []),
            team_name=str(args.get("team_name", "engineering-team")),
            team_members=args.get("team_members"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_reviewer_fair", description="Code review load equity auditor CLI")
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
