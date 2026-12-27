"""Incident Paging Load & Burnout Simulator (superai-escalation-sim-lab).

Pure Python 3.12 standard-library simulator for on-call paging load fairness,
quiet-hour violation tracking, escalation-chain acknowledgement latency,
burnout risk scoring, and rotation staffing recommendations.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-escalation-sim-lab"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_paging_load",
        "description": "Analyze paging counts per responder, quiet-hour violations, weekend pages, and Gini load inequality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "simulate_escalation_chain",
        "description": "Run a deterministic Monte Carlo simulation of a multi-tier escalation chain to estimate ack latency and drop rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "iterations": {"type": "integer", "minimum": 10, "maximum": 10000, "default": 500},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["tiers"],
        },
    },
    {
        "name": "score_burnout_risk",
        "description": "Score individual and team on-call burnout risk (0-100) from paging load, quiet-hour wakes, and non-actionable noise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
                "weeks": {"type": "number", "exclusiveMinimum": 0, "default": 2.0},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "recommend_rotation_adjustments",
        "description": "Generate actionable staffing, follow-the-sun, and noise-reduction recommendations from paging history.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "rotation_size": {"type": "integer", "minimum": 1, "default": 4},
                "quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
                "weeks": {"type": "number", "exclusiveMinimum": 0, "default": 2.0},
                "target_off_hours_per_week": {"type": "number", "minimum": 0, "default": 2.0},
            },
            "required": ["pages"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_quiet_hour(hour: int, start_hr: int, end_hr: int) -> bool:
    if start_hr == end_hr:
        return False
    if start_hr < end_hr:
        return start_hr <= hour < end_hr
    return hour >= start_hr or hour < end_hr


def _gini(values: list[float]) -> float:
    if not values or len(values) == 1:
        return 0.0
    total = sum(values)
    if total == 0:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    weighted_sum = sum((idx + 1) * val for idx, val in enumerate(ordered))
    return round((2.0 * weighted_sum) / (n * total) - (n + 1.0) / n, 3)


def _validate_quiet_hours(quiet_hours: list[int] | None) -> tuple[int, int]:
    qh = quiet_hours if quiet_hours is not None else [22, 8]
    if len(qh) != 2:
        raise ValueError("quiet_hours must be a 2-element [start_hour, end_hour] list")
    s, e = int(qh[0]), int(qh[1])
    if not (0 <= s <= 23 and 0 <= e <= 23):
        raise ValueError("quiet_hours values must be between 0 and 23")
    return s, e


def analyze_paging_load(
    pages: list[dict[str, Any]],
    quiet_hours: list[int] | None = None,
) -> dict[str, Any]:
    """Analyze paging distribution, quiet-hour violations, and fairness Gini."""
    if not isinstance(pages, list):
        raise ValueError("pages must be a list")
    q_start, q_end = _validate_quiet_hours(quiet_hours)

    by_responder: dict[str, dict[str, Any]] = {}
    quiet_total = 0
    weekend_total = 0
    non_actionable_total = 0
    day_counts: dict[str, int] = {}

    for idx, raw in enumerate(pages):
        if not isinstance(raw, dict):
            raise ValueError(f"pages[{idx}] must be an object")
        responder = str(raw.get("responder", "")).strip()
        if not responder:
            raise ValueError(f"pages[{idx}].responder must be non-empty")
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"pages[{idx}].timestamp")
        actionable = bool(raw.get("actionable", True))
        quiet = _is_quiet_hour(dt.hour, q_start, q_end)
        weekend = dt.weekday() >= 5
        day_key = dt.strftime("%Y-%m-%d")

        day_counts[day_key] = day_counts.get(day_key, 0) + 1
        stats = by_responder.setdefault(
            responder,
            {
                "responder": responder,
                "total_pages": 0,
                "quiet_hour_pages": 0,
                "weekend_pages": 0,
                "non_actionable_pages": 0,
                "quiet_dates": set(),
            },
        )
        stats["total_pages"] += 1
        if quiet:
            stats["quiet_hour_pages"] += 1
            stats["quiet_dates"].add(day_key)
            quiet_total += 1
        if weekend:
            stats["weekend_pages"] += 1
            weekend_total += 1
        if not actionable:
            stats["non_actionable_pages"] += 1
            non_actionable_total += 1

    responder_rows: list[dict[str, Any]] = []
    for stats in sorted(by_responder.values(), key=lambda r: (-r["total_pages"], r["responder"])):
        responder_rows.append(
            {
                "responder": stats["responder"],
                "total_pages": stats["total_pages"],
                "quiet_hour_pages": stats["quiet_hour_pages"],
                "weekend_pages": stats["weekend_pages"],
                "non_actionable_pages": stats["non_actionable_pages"],
                "quiet_nights_disturbed": len(stats["quiet_dates"]),
            }
        )

    total = len(pages)
    gini_val = _gini([float(r["total_pages"]) for r in responder_rows])
    peak_day = max(day_counts.items(), key=lambda kv: kv[1]) if day_counts else None

    return {
        "total_pages": total,
        "responder_count": len(responder_rows),
        "quiet_hour_pages": quiet_total,
        "quiet_hour_pct": round((quiet_total / total * 100.0) if total else 0.0, 2),
        "weekend_pages": weekend_total,
        "weekend_pct": round((weekend_total / total * 100.0) if total else 0.0, 2),
        "non_actionable_pages": non_actionable_total,
        "non_actionable_pct": round((non_actionable_total / total * 100.0) if total else 0.0, 2),
        "load_gini": gini_val,
        "peak_day": {"date": peak_day[0], "pages": peak_day[1]} if peak_day else None,
        "responders": responder_rows,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * pct
    low = int(pos)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = pos - low
    return round(sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac, 2)


def simulate_escalation_chain(
    tiers: list[dict[str, Any]],
    iterations: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate a multi-tier escalation chain using deterministic Monte Carlo."""
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("tiers must be a non-empty list")
    iters = int(iterations)
    if iters < 10 or iters > 10000:
        raise ValueError("iterations must be between 10 and 10000")

    clean_tiers: list[dict[str, Any]] = []
    for idx, raw in enumerate(tiers):
        if not isinstance(raw, dict):
            raise ValueError(f"tiers[{idx}] must be an object")
        name = str(raw.get("name", f"tier-{idx + 1}")).strip()
        timeout = float(raw.get("timeout_minutes", 5.0))
        prob = float(raw.get("ack_probability", 0.8))
        if timeout <= 0:
            raise ValueError(f"tiers[{idx}].timeout_minutes must be positive")
        if prob < 0.0 or prob > 1.0:
            raise ValueError(f"tiers[{idx}].ack_probability must be between 0 and 1")
        clean_tiers.append({"name": name, "timeout_minutes": timeout, "ack_probability": prob})

    rng = random.Random(int(seed))
    ack_latencies: list[float] = []
    tier_hits: dict[str, int] = {t["name"]: 0 for t in clean_tiers}
    unacked_count = 0
    escalated_count = 0

    for _ in range(iters):
        elapsed = 0.0
        acked = False
        for tier_idx, tier in enumerate(clean_tiers):
            if rng.random() <= tier["ack_probability"]:
                ack_time = rng.uniform(0.2, tier["timeout_minutes"])
                elapsed += ack_time
                tier_hits[tier["name"]] += 1
                if tier_idx > 0:
                    escalated_count += 1
                ack_latencies.append(round(elapsed, 2))
                acked = True
                break
            elapsed += tier["timeout_minutes"]
        if not acked:
            unacked_count += 1

    ack_latencies.sort()
    avg_lat = round(sum(ack_latencies) / len(ack_latencies), 2) if ack_latencies else None
    return {
        "iterations": iters,
        "seed": int(seed),
        "tier_count": len(clean_tiers),
        "ack_rate_pct": round((len(ack_latencies) / iters) * 100.0, 2),
        "escalation_rate_pct": round((escalated_count / iters) * 100.0, 2),
        "unacked_drop_rate_pct": round((unacked_count / iters) * 100.0, 2),
        "avg_ack_minutes": avg_lat,
        "p50_ack_minutes": _percentile(ack_latencies, 0.50),
        "p95_ack_minutes": _percentile(ack_latencies, 0.95),
        "tier_ack_counts": tier_hits,
    }


def score_burnout_risk(
    pages: list[dict[str, Any]],
    quiet_hours: list[int] | None = None,
    weeks: float = 2.0,
) -> dict[str, Any]:
    """Score per-responder and team on-call burnout risk (0-100)."""
    wk = float(weeks)
    if wk <= 0:
        raise ValueError("weeks must be positive")
    load = analyze_paging_load(pages, quiet_hours=quiet_hours)

    scored: list[dict[str, Any]] = []
    for row in load["responders"]:
        pages_per_wk = row["total_pages"] / wk
        quiet_per_wk = row["quiet_hour_pages"] / wk
        noise_ratio = row["non_actionable_pages"] / max(1, row["total_pages"])
        risk = (
            min(35.0, pages_per_wk * 3.5)
            + min(35.0, quiet_per_wk * 8.5)
            + min(20.0, noise_ratio * 25.0)
            + min(10.0, row["weekend_pages"] * 2.5)
        )
        score = round(min(100.0, risk), 1)
        if score >= 65:
            tier = "high_risk"
        elif score >= 35:
            tier = "watch"
        else:
            tier = "healthy"
        scored.append(
            {
                "responder": row["responder"],
                "pages_per_week": round(pages_per_wk, 2),
                "quiet_pages_per_week": round(quiet_per_wk, 2),
                "non_actionable_pct": round(noise_ratio * 100.0, 1),
                "burnout_score": score,
                "risk_tier": tier,
            }
        )

    team_score = round(sum(r["burnout_score"] for r in scored) / len(scored), 1) if scored else 0.0
    if team_score >= 65:
        team_tier = "high_risk"
    elif team_score >= 35:
        team_tier = "watch"
    else:
        team_tier = "healthy"

    return {
        "weeks_evaluated": wk,
        "team_burnout_score": team_score,
        "team_risk_tier": team_tier,
        "load_gini": load["load_gini"],
        "responders": scored,
    }


def recommend_rotation_adjustments(
    pages: list[dict[str, Any]],
    rotation_size: int = 4,
    quiet_hours: list[int] | None = None,
    weeks: float = 2.0,
    target_off_hours_per_week: float = 2.0,
) -> dict[str, Any]:
    """Generate concrete rotation staffing and noise-reduction adjustments."""
    rot = int(rotation_size)
    if rot < 1:
        raise ValueError("rotation_size must be >= 1")
    load = analyze_paging_load(pages, quiet_hours=quiet_hours)
    burnout = score_burnout_risk(pages, quiet_hours=quiet_hours, weeks=weeks)
    off_per_wk = (load["quiet_hour_pages"] / float(weeks)) / rot

    actions: list[dict[str, Any]] = []
    if load["non_actionable_pct"] >= 30.0:
        actions.append(
            {
                "priority": "P0",
                "category": "noise_reduction",
                "action": f"Convert non-actionable rules ({load['non_actionable_pct']}% of pages) to async ticket queues.",
            }
        )
    if off_per_wk > float(target_off_hours_per_week):
        actions.append(
            {
                "priority": "P0",
                "category": "follow_the_sun",
                "action": (
                    f"Add a secondary timezone shift or expand rotation above {rot} engineers "
                    f"(current quiet-hour load: {off_per_wk:.2f}/eng/week vs target {target_off_hours_per_week:.2f})."
                ),
            }
        )
    if load["load_gini"] >= 0.35:
        actions.append(
            {
                "priority": "P1",
                "category": "load_balancing",
                "action": f"Rebalance shift overrides to reduce paging skew (Gini={load['load_gini']}).",
            }
        )
    if rot < 5:
        actions.append(
            {
                "priority": "P1",
                "category": "staffing",
                "action": f"Grow rotation from {rot} to at least 5 engineers to keep recovery weeks healthy.",
            }
        )
    if not actions:
        actions.append(
            {
                "priority": "P2",
                "category": "steady_state",
                "action": "Current rotation meets sustainability targets; continue bi-weekly review.",
            }
        )

    return {
        "rotation_size": rot,
        "team_burnout_score": burnout["team_burnout_score"],
        "team_risk_tier": burnout["team_risk_tier"],
        "quiet_pages_per_engineer_week": round(off_per_wk, 2),
        "target_off_hours_per_week": float(target_off_hours_per_week),
        "recommendation_count": len(actions),
        "recommendations": actions,
    }


TOOL_HANDLERS = {
    "analyze_paging_load": analyze_paging_load,
    "simulate_escalation_chain": simulate_escalation_chain,
    "score_burnout_risk": score_burnout_risk,
    "recommend_rotation_adjustments": recommend_rotation_adjustments,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Incident Paging Load & Burnout Simulator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
