"""Release cadence, lead time, and DORA KPI calculator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-git-release-cad"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_dora_metrics",
        "description": "Calculate DORA deployment frequency, lead time (p50/p90), change failure rate, and MTTR.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "releases": {"type": "array", "items": {"type": "object"}},
                "incidents": {"type": "array", "items": {"type": "object"}},
                "window_days": {"type": "number"},
            },
            "required": ["releases"],
        },
    },
    {
        "name": "compare_dora_periods",
        "description": "Compare baseline and current DORA metric objects to report deltas and trends.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "current": {"type": "object"},
            },
            "required": ["baseline", "current"],
        },
    },
    {
        "name": "analyze_release_cadence",
        "description": "Compute inter-release gaps, longest freeze period, and cadence coefficient of variation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "releases": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["releases"],
        },
    },
    {
        "name": "render_dora_report",
        "description": "Render a Markdown DORA scorecard with performance tiers and release cadence stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "releases": {"type": "array", "items": {"type": "object"}},
                "incidents": {"type": "array", "items": {"type": "object"}},
                "window_days": {"type": "number"},
                "team_name": {"type": "string"},
            },
            "required": ["releases"],
        },
    },
]


def _parse_iso(value: str) -> datetime:
    cleaned = str(value).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: {value}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    frac = idx - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 2)


def _tier_freq(deploys_per_week: float) -> str:
    if deploys_per_week >= 7.0:
        return "elite"
    if deploys_per_week >= 1.0:
        return "high"
    if deploys_per_week >= 0.25:
        return "medium"
    return "low"


def _tier_lead_time(p50_hours: float) -> str:
    if p50_hours <= 24.0:
        return "elite"
    if p50_hours <= 168.0:
        return "high"
    if p50_hours <= 720.0:
        return "medium"
    return "low"


def _tier_cfr(cfr_pct: float) -> str:
    if cfr_pct <= 5.0:
        return "elite"
    if cfr_pct <= 15.0:
        return "high"
    if cfr_pct <= 30.0:
        return "medium"
    return "low"


def _tier_mttr(mttr_hours: float) -> str:
    if mttr_hours <= 1.0:
        return "elite"
    if mttr_hours <= 24.0:
        return "high"
    if mttr_hours <= 168.0:
        return "medium"
    return "low"


def compute_dora_metrics(
    releases: list[dict[str, Any]],
    incidents: list[dict[str, Any]] | None = None,
    window_days: float = 30.0,
) -> dict[str, Any]:
    """Compute DORA four-key metrics and performance tier ratings."""
    if not isinstance(releases, list):
        raise ValueError("'releases' must be a list of release objects.")
    days = float(window_days)
    if days <= 0:
        raise ValueError("'window_days' must be positive.")

    total_releases = len(releases)
    failed_releases = 0
    lead_times: list[float] = []

    for raw in releases:
        if not isinstance(raw, dict):
            raise ValueError("Each release entry must be a JSON object.")
        if bool(raw.get("failed", False)):
            failed_releases += 1
        if "lead_time_hours" in raw:
            lead_times.append(max(0.0, float(raw["lead_time_hours"])))
        elif raw.get("first_commit_at") and raw.get("released_at"):
            delta_h = (_parse_iso(str(raw["released_at"])) - _parse_iso(str(raw["first_commit_at"]))).total_seconds() / 3600.0
            lead_times.append(max(0.0, delta_h))

    inc_list = incidents or []
    if not isinstance(inc_list, list):
        raise ValueError("'incidents' must be a list of incident objects.")
    mttr_values: list[float] = []
    for inc in inc_list:
        if not isinstance(inc, dict):
            raise ValueError("Each incident entry must be a JSON object.")
        if "recovery_hours" in inc:
            mttr_values.append(max(0.0, float(inc["recovery_hours"])))
        elif inc.get("started_at") and inc.get("resolved_at"):
            delta_h = (_parse_iso(str(inc["resolved_at"])) - _parse_iso(str(inc["started_at"]))).total_seconds() / 3600.0
            mttr_values.append(max(0.0, delta_h))

    deploys_per_week = round(total_releases / (days / 7.0), 2)
    lead_p50 = _percentile(lead_times, 50)
    lead_p90 = _percentile(lead_times, 90)
    cfr_pct = round((failed_releases / total_releases) * 100.0, 1) if total_releases else 0.0
    mttr_avg = round(sum(mttr_values) / len(mttr_values), 2) if mttr_values else 0.0

    tiers = {
        "deployment_frequency": _tier_freq(deploys_per_week),
        "lead_time": _tier_lead_time(lead_p50) if lead_times else "unknown",
        "change_failure_rate": _tier_cfr(cfr_pct) if total_releases else "unknown",
        "mttr": _tier_mttr(mttr_avg) if mttr_values else "elite",
    }

    tier_score = {"elite": 4, "high": 3, "medium": 2, "low": 1}
    rated = [tier_score[v] for v in tiers.values() if v in tier_score]
    avg_tier = sum(rated) / len(rated) if rated else 0.0
    overall = "elite" if avg_tier >= 3.5 else ("high" if avg_tier >= 2.5 else ("medium" if avg_tier >= 1.5 else "low"))

    return {
        "window_days": days,
        "release_count": total_releases,
        "failed_release_count": failed_releases,
        "incident_count": len(inc_list),
        "deploys_per_week": deploys_per_week,
        "lead_time_p50_hours": lead_p50,
        "lead_time_p90_hours": lead_p90,
        "change_failure_rate_pct": cfr_pct,
        "mttr_hours": mttr_avg,
        "tiers": tiers,
        "overall_tier": overall,
    }


def compare_dora_periods(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two compute_dora_metrics outputs and report improvement direction."""
    if not isinstance(baseline, dict) or not isinstance(current, dict):
        raise ValueError("Both 'baseline' and 'current' must be DORA metric objects.")
    freq_delta = round(float(current.get("deploys_per_week", 0)) - float(baseline.get("deploys_per_week", 0)), 2)
    lt_delta = round(float(current.get("lead_time_p50_hours", 0)) - float(baseline.get("lead_time_p50_hours", 0)), 2)
    cfr_delta = round(float(current.get("change_failure_rate_pct", 0)) - float(baseline.get("change_failure_rate_pct", 0)), 1)
    mttr_delta = round(float(current.get("mttr_hours", 0)) - float(baseline.get("mttr_hours", 0)), 2)

    return {
        "deploys_per_week_delta": freq_delta,
        "lead_time_p50_hours_delta": lt_delta,
        "change_failure_rate_pct_delta": cfr_delta,
        "mttr_hours_delta": mttr_delta,
        "trends": {
            "deployment_frequency": "improved" if freq_delta > 0 else ("regressed" if freq_delta < 0 else "flat"),
            "lead_time": "improved" if lt_delta < 0 else ("regressed" if lt_delta > 0 else "flat"),
            "change_failure_rate": "improved" if cfr_delta < 0 else ("regressed" if cfr_delta > 0 else "flat"),
            "mttr": "improved" if mttr_delta < 0 else ("regressed" if mttr_delta > 0 else "flat"),
        },
    }


def analyze_release_cadence(releases: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute inter-release interval statistics and cadence regularity."""
    if not isinstance(releases, list):
        raise ValueError("'releases' must be a list of release objects.")
    timestamps: list[datetime] = []
    for raw in releases:
        if isinstance(raw, dict) and raw.get("released_at"):
            timestamps.append(_parse_iso(str(raw["released_at"])))
    timestamps.sort()
    if len(timestamps) < 2:
        return {
            "release_count": len(timestamps),
            "interval_count": 0,
            "avg_gap_days": 0.0,
            "max_gap_days": 0.0,
            "min_gap_days": 0.0,
            "regularity": "insufficient_data",
        }
    gaps = [
        round((timestamps[i] - timestamps[i - 1]).total_seconds() / 86400.0, 2)
        for i in range(1, len(timestamps))
    ]
    avg_gap = sum(gaps) / len(gaps)
    var = sum((g - avg_gap) ** 2 for g in gaps) / len(gaps)
    cv = (math.sqrt(var) / avg_gap) if avg_gap > 0 else 0.0
    regularity = "steady" if cv < 0.35 else ("variable" if cv < 0.75 else "bursty")
    return {
        "release_count": len(timestamps),
        "interval_count": len(gaps),
        "avg_gap_days": round(avg_gap, 2),
        "min_gap_days": round(min(gaps), 2),
        "max_gap_days": round(max(gaps), 2),
        "coefficient_of_variation": round(cv, 2),
        "regularity": regularity,
    }


def render_dora_report(
    releases: list[dict[str, Any]],
    incidents: list[dict[str, Any]] | None = None,
    window_days: float = 30.0,
    team_name: str = "engineering",
) -> dict[str, Any]:
    """Render a Markdown DORA metrics scorecard."""
    metrics = compute_dora_metrics(releases, incidents=incidents, window_days=window_days)
    cadence = analyze_release_cadence(releases)

    lines = [
        f"# DORA Delivery Scorecard: {team_name}",
        "",
        f"- Window: **{metrics['window_days']}d** | Overall tier: **{metrics['overall_tier'].upper()}**",
        f"- Releases: **{metrics['release_count']}** (failed={metrics['failed_release_count']}) | Incidents: **{metrics['incident_count']}**",
        "",
        "| Metric | Value | Tier |",
        "| --- | --- | --- |",
        f"| Deployment Frequency | {metrics['deploys_per_week']} / week | {metrics['tiers']['deployment_frequency']} |",
        f"| Lead Time (p50 / p90) | {metrics['lead_time_p50_hours']}h / {metrics['lead_time_p90_hours']}h | {metrics['tiers']['lead_time']} |",
        f"| Change Failure Rate | {metrics['change_failure_rate_pct']}% | {metrics['tiers']['change_failure_rate']} |",
        f"| MTTR | {metrics['mttr_hours']}h | {metrics['tiers']['mttr']} |",
        "",
        "## Release Cadence / 发版节奏",
        "",
        f"- Avg gap: **{cadence['avg_gap_days']}d** | Max freeze gap: **{cadence['max_gap_days']}d** | Regularity: **{cadence['regularity']}**",
    ]
    return {
        "team_name": team_name,
        "overall_tier": metrics["overall_tier"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-release-cad."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_dora_metrics":
        return compute_dora_metrics(
            releases=args.get("releases", []),
            incidents=args.get("incidents"),
            window_days=float(args.get("window_days", 30.0)),
        )
    if name == "compare_dora_periods":
        return compare_dora_periods(baseline=args.get("baseline", {}), current=args.get("current", {}))
    if name == "analyze_release_cadence":
        return analyze_release_cadence(releases=args.get("releases", []))
    if name == "render_dora_report":
        return render_dora_report(
            releases=args.get("releases", []),
            incidents=args.get("incidents"),
            window_days=float(args.get("window_days", 30.0)),
            team_name=str(args.get("team_name", "engineering")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_release_cad", description="DORA metrics & release cadence CLI")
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
