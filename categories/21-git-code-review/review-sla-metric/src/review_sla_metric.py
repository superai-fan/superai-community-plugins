"""PR Cycle-Time, Bottleneck & Review SLA Board (review-sla-metric).

Pure Python 3.12 stdlib implementation providing:
- PR pickup (time-to-first-review), review rounds, and merge latency percentiles
- SLA breach tracking against configurable target hours
- Reviewer workload distribution and Gini inequality coefficient
- Phase bottleneck detector and Markdown executive SLA board renderer
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any

PLUGIN_ID = "superai-review-sla-metric"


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
    frac = rank - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 2)


def _normalize_prs(prs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(prs, list) or not prs:
        raise ValueError("'prs' must be a non-empty list of PR metric objects.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(prs):
        if not isinstance(raw, dict):
            raise ValueError(f"PR entry at index {idx} must be an object.")
        first_rev = float(raw.get("first_review_hours", 0.0))
        merge_h = float(raw.get("merge_hours", first_rev))
        if first_rev < 0 or merge_h < 0:
            raise ValueError(f"PR entry at index {idx} cannot have negative hours.")
        norm.append(
            {
                "id": str(raw.get("id") or f"PR-{idx + 1}"),
                "reviewer": str(raw.get("reviewer") or "unassigned"),
                "lines_changed": max(0, int(raw.get("lines_changed", 0) or 0)),
                "first_review_hours": first_rev,
                "merge_hours": max(merge_h, first_rev),
                "rounds": max(1, int(raw.get("rounds", 1) or 1)),
            }
        )
    return norm


def compute_cycle_metrics(
    prs: list[dict[str, Any]],
    first_review_sla_hours: float = 4.0,
    merge_sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Compute pickup and merge latency percentiles, rounds, and SLA breach rates."""
    if first_review_sla_hours <= 0 or merge_sla_hours <= 0:
        raise ValueError("SLA hour targets must be positive.")
    norm = _normalize_prs(prs)

    pickups = [p["first_review_hours"] for p in norm]
    merges = [p["merge_hours"] for p in norm]
    rounds = [float(p["rounds"]) for p in norm]

    pickup_breaches = [p["id"] for p in norm if p["first_review_hours"] > first_review_sla_hours]
    merge_breaches = [p["id"] for p in norm if p["merge_hours"] > merge_sla_hours]
    count = len(norm)

    return {
        "pr_count": count,
        "first_review_hours": {
            "p50": _percentile(pickups, 50),
            "p90": _percentile(pickups, 90),
            "mean": round(sum(pickups) / count, 2),
            "sla_target": first_review_sla_hours,
            "breach_count": len(pickup_breaches),
            "compliance_pct": round(((count - len(pickup_breaches)) / count) * 100.0, 1),
        },
        "merge_hours": {
            "p50": _percentile(merges, 50),
            "p90": _percentile(merges, 90),
            "mean": round(sum(merges) / count, 2),
            "sla_target": merge_sla_hours,
            "breach_count": len(merge_breaches),
            "compliance_pct": round(((count - len(merge_breaches)) / count) * 100.0, 1),
        },
        "review_rounds": {
            "p50": _percentile(rounds, 50),
            "p90": _percentile(rounds, 90),
            "mean": round(sum(rounds) / count, 2),
        },
        "pickup_breach_prs": pickup_breaches,
        "merge_breach_prs": merge_breaches,
    }


def _gini_coefficient(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n <= 1 or total <= 0:
        return 0.0
    ordered = sorted(values)
    weighted_sum = sum((i + 1) * val for i, val in enumerate(ordered))
    gini = (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n
    return round(max(0.0, min(1.0, gini)), 3)


def compute_reviewer_gini(prs: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure reviewer share distribution and workload Gini inequality coefficient."""
    norm = _normalize_prs(prs)
    counts: dict[str, int] = {}
    lines: dict[str, int] = {}

    for pr in norm:
        rev = pr["reviewer"]
        counts[rev] = counts.get(rev, 0) + 1
        lines[rev] = lines.get(rev, 0) + pr["lines_changed"]

    total_prs = len(norm)
    breakdown = [
        {
            "reviewer": rev,
            "reviews": counts[rev],
            "share_pct": round((counts[rev] / total_prs) * 100.0, 1),
            "lines_reviewed": lines[rev],
        }
        for rev in sorted(counts, key=lambda r: (-counts[r], r))
    ]
    gini = _gini_coefficient([float(c) for c in counts.values()])
    balance = "balanced" if gini < 0.25 else ("moderate_skew" if gini < 0.45 else "high_skew")

    return {
        "reviewer_count": len(breakdown),
        "gini_coefficient": gini,
        "balance_status": balance,
        "reviewers": breakdown,
    }


def identify_review_bottlenecks(
    prs: list[dict[str, Any]],
    first_review_sla_hours: float = 4.0,
    merge_sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Decompose review cycle time into pickup vs iteration phases and flag bottlenecks."""
    norm = _normalize_prs(prs)
    pickup_share_sum = 0.0
    iter_share_sum = 0.0
    multi_round = 0
    large_prs = 0

    for pr in norm:
        total = max(pr["merge_hours"], 0.001)
        pickup = pr["first_review_hours"]
        pickup_share_sum += pickup / total
        iter_share_sum += (total - pickup) / total
        if pr["rounds"] >= 3:
            multi_round += 1
        if pr["lines_changed"] >= 400:
            large_prs += 1

    count = len(norm)
    avg_pickup_pct = round((pickup_share_sum / count) * 100.0, 1)
    avg_iter_pct = round((iter_share_sum / count) * 100.0, 1)
    gini = compute_reviewer_gini(prs)
    metrics = compute_cycle_metrics(prs, first_review_sla_hours, merge_sla_hours)

    bottlenecks: list[dict[str, str]] = []
    if metrics["first_review_hours"]["compliance_pct"] < 80.0 or avg_pickup_pct >= 55.0:
        bottlenecks.append(
            {
                "phase": "pickup_wait",
                "severity": "high",
                "detail": f"First-review wait accounts for {avg_pickup_pct}% of cycle time ({metrics['first_review_hours']['compliance_pct']}% SLA compliance).",
            }
        )
    if multi_round / count >= 0.3:
        bottlenecks.append(
            {
                "phase": "review_churn",
                "severity": "medium",
                "detail": f"{multi_round}/{count} PRs require 3+ review rounds.",
            }
        )
    if large_prs / count >= 0.25:
        bottlenecks.append(
            {
                "phase": "oversized_prs",
                "severity": "medium",
                "detail": f"{large_prs}/{count} PRs exceed 400 changed lines.",
            }
        )
    if gini["gini_coefficient"] >= 0.4:
        bottlenecks.append(
            {
                "phase": "reviewer_concentration",
                "severity": "high",
                "detail": f"High reviewer load skew (Gini={gini['gini_coefficient']}).",
            }
        )

    dominant = bottlenecks[0]["phase"] if bottlenecks else "none"
    return {
        "dominant_bottleneck": dominant,
        "avg_pickup_share_pct": avg_pickup_pct,
        "avg_iteration_share_pct": avg_iter_pct,
        "bottleneck_count": len(bottlenecks),
        "bottlenecks": bottlenecks,
    }


def render_sla_dashboard(
    prs: list[dict[str, Any]],
    first_review_sla_hours: float = 4.0,
    merge_sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Render a concise Markdown SLA scorecard combining cycle, Gini, and bottleneck metrics."""
    cycle = compute_cycle_metrics(prs, first_review_sla_hours, merge_sla_hours)
    gini = compute_reviewer_gini(prs)
    bneck = identify_review_bottlenecks(prs, first_review_sla_hours, merge_sla_hours)

    lines = [
        "## Review SLA Scorecard",
        "",
        f"- **PRs Evaluated**: {cycle['pr_count']} | **Dominant Bottleneck**: `{bneck['dominant_bottleneck']}`",
        f"- **Time to First Review**: p50=`{cycle['first_review_hours']['p50']}h`, p90=`{cycle['first_review_hours']['p90']}h` (SLA `{cycle['first_review_hours']['compliance_pct']}%`)",
        f"- **Time to Merge**: p50=`{cycle['merge_hours']['p50']}h`, p90=`{cycle['merge_hours']['p90']}h` (SLA `{cycle['merge_hours']['compliance_pct']}%`)",
        f"- **Reviewer Load Gini**: `{gini['gini_coefficient']}` (`{gini['balance_status']}`)",
    ]
    if bneck["bottlenecks"]:
        lines.extend(["", "### Bottlenecks"])
        for item in bneck["bottlenecks"]:
            lines.append(f"- [{item['severity'].upper()}] `{item['phase']}`: {item['detail']}")

    return {
        "cycle": cycle,
        "gini": gini,
        "bottlenecks": bneck,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_cycle_metrics",
        "description": "Calculate p50/p90/mean pickup time, merge latency, review rounds, and SLA compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array"},
                "first_review_sla_hours": {"type": "number", "default": 4.0},
                "merge_sla_hours": {"type": "number", "default": 24.0},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "compute_reviewer_gini",
        "description": "Compute reviewer workload share distribution and Gini inequality coefficient.",
        "inputSchema": {
            "type": "object",
            "properties": {"prs": {"type": "array"}},
            "required": ["prs"],
        },
    },
    {
        "name": "identify_review_bottlenecks",
        "description": "Decompose cycle time into pickup vs iteration phases and flag team bottlenecks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array"},
                "first_review_sla_hours": {"type": "number", "default": 4.0},
                "merge_sla_hours": {"type": "number", "default": 24.0},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "render_sla_dashboard",
        "description": "Render a Markdown executive review SLA scorecard and bottleneck summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array"},
                "first_review_sla_hours": {"type": "number", "default": 4.0},
                "merge_sla_hours": {"type": "number", "default": 24.0},
            },
            "required": ["prs"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "compute_cycle_metrics":
        return compute_cycle_metrics(
            prs=args["prs"],
            first_review_sla_hours=float(args.get("first_review_sla_hours", 4.0)),
            merge_sla_hours=float(args.get("merge_sla_hours", 24.0)),
        )
    if name == "compute_reviewer_gini":
        return compute_reviewer_gini(prs=args["prs"])
    if name == "identify_review_bottlenecks":
        return identify_review_bottlenecks(
            prs=args["prs"],
            first_review_sla_hours=float(args.get("first_review_sla_hours", 4.0)),
            merge_sla_hours=float(args.get("merge_sla_hours", 24.0)),
        )
    if name == "render_sla_dashboard":
        return render_sla_dashboard(
            prs=args["prs"],
            first_review_sla_hours=float(args.get("first_review_sla_hours", 4.0)),
            merge_sla_hours=float(args.get("merge_sla_hours", 24.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="PR Cycle-Time, Bottleneck & Review SLA Board MCP plugin")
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
