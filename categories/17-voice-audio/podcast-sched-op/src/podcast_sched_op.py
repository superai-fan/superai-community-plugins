"""Podcast Publishing Cadence & Buffer Planner using pure Python stdlib."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-sched-op"

CADENCE_DAYS = {"weekly": 7, "biweekly": 14, "monthly": 30}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_publish_schedule",
        "description": "Build a backward-scheduled episode production calendar (record/edit/qa/publish) and Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "First publish date YYYY-MM-DD."},
                "episode_count": {"type": "integer", "default": 6},
                "cadence": {"type": "string", "enum": list(CADENCE_DAYS.keys()), "default": "weekly"},
                "start_episode": {"type": "integer", "default": 1},
                "edit_lead_days": {"type": "integer", "default": 5},
                "qa_lead_days": {"type": "integer", "default": 2},
                "record_lead_days": {"type": "integer", "default": 10},
            },
            "required": ["start_date"],
        },
    },
    {
        "name": "audit_buffer_runway",
        "description": "Compute episode buffer runway weeks, burn/refill delta, and recommended batch recordings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "banked_episodes": {"type": "integer"},
                "cadence": {"type": "string", "enum": list(CADENCE_DAYS.keys()), "default": "weekly"},
                "produce_per_month": {"type": "number"},
                "target_buffer_episodes": {"type": "integer", "default": 4},
                "as_of_date": {"type": "string"},
            },
            "required": ["banked_episodes", "produce_per_month"],
        },
    },
    {
        "name": "simulate_holiday_slip",
        "description": "Detect publish-date collisions with blackout dates and compute shifted safe publish dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "publish_dates": {"type": "array", "items": {"type": "string"}},
                "blackout_dates": {"type": "array", "items": {"type": "string"}},
                "strategy": {"type": "string", "enum": ["skip_slot", "shift_after"], "default": "shift_after"},
                "cadence": {"type": "string", "enum": list(CADENCE_DAYS.keys()), "default": "weekly"},
            },
            "required": ["publish_dates", "blackout_dates"],
        },
    },
    {
        "name": "find_pipeline_bottlenecks",
        "description": "Analyze per-stage turnaround days across episodes to flag bottleneck stages and SLA breaches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "stage_sla_days": {"type": "object"},
            },
            "required": ["episodes"],
        },
    },
]


def _parse_date(raw: str) -> datetime.date:
    return datetime.date.fromisoformat(str(raw).strip())


def build_publish_schedule(
    start_date: str,
    episode_count: int = 6,
    cadence: str = "weekly",
    start_episode: int = 1,
    edit_lead_days: int = 5,
    qa_lead_days: int = 2,
    record_lead_days: int = 10,
) -> dict[str, Any]:
    """Build backward-scheduled production milestones for a batch of podcast episodes."""
    if cadence not in CADENCE_DAYS:
        raise ValueError(f"Unsupported cadence: {cadence}.")
    if episode_count < 1:
        raise ValueError("episode_count must be at least 1.")
    first = _parse_date(start_date)
    step = CADENCE_DAYS[cadence]

    rows: list[dict[str, Any]] = []
    md = [
        "| Ep | Record | Edit Done | QA Done | Publish |",
        "| --- | --- | --- | --- | --- |",
    ]
    for i in range(int(episode_count)):
        ep_num = int(start_episode) + i
        pub = first + datetime.timedelta(days=i * step)
        rec = pub - datetime.timedelta(days=max(qa_lead_days, edit_lead_days, record_lead_days))
        edt = pub - datetime.timedelta(days=max(qa_lead_days, edit_lead_days))
        qa = pub - datetime.timedelta(days=max(0, qa_lead_days))
        rows.append(
            {
                "episode": ep_num,
                "record_date": rec.isoformat(),
                "edit_date": edt.isoformat(),
                "qa_date": qa.isoformat(),
                "publish_date": pub.isoformat(),
            }
        )
        md.append(f"| #{ep_num:02d} | {rec} | {edt} | {qa} | **{pub}** |")

    return {
        "cadence": cadence,
        "episode_count": len(rows),
        "first_publish_date": rows[0]["publish_date"],
        "last_publish_date": rows[-1]["publish_date"],
        "schedule": rows,
        "markdown": "\n".join(md) + "\n",
    }


def audit_buffer_runway(
    banked_episodes: int,
    produce_per_month: float,
    cadence: str = "weekly",
    target_buffer_episodes: int = 4,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Evaluate banked-episode runway and sustainable production balance."""
    if cadence not in CADENCE_DAYS:
        raise ValueError(f"Unsupported cadence: {cadence}.")
    if banked_episodes < 0 or produce_per_month < 0.0:
        raise ValueError("banked_episodes and produce_per_month must be non-negative.")

    consume_per_month = 30.0 / CADENCE_DAYS[cadence]
    net_per_month = produce_per_month - consume_per_month
    direct_weeks = banked_episodes * (CADENCE_DAYS[cadence] / 7.0)

    if net_per_month >= 0.0:
        runway_months = None
        exhaustion_date = None
        risk = "healthy" if banked_episodes >= target_buffer_episodes else "thin_buffer"
    else:
        burn_rate = abs(net_per_month)
        runway_months = banked_episodes / burn_rate
        base_date = _parse_date(as_of_date) if as_of_date else datetime.date(2026, 1, 1)
        exhaustion_date = (base_date + datetime.timedelta(days=int(round(runway_months * 30.0)))).isoformat()
        risk = "critical" if runway_months < 1.5 else ("warning" if runway_months < 3.0 else "watch")

    batch_needed = max(0, int(target_buffer_episodes) - int(banked_episodes))
    return {
        "cadence": cadence,
        "banked_episodes": int(banked_episodes),
        "target_buffer_episodes": int(target_buffer_episodes),
        "consume_per_month": round(consume_per_month, 2),
        "produce_per_month": round(float(produce_per_month), 2),
        "net_per_month": round(net_per_month, 2),
        "direct_buffer_weeks": round(direct_weeks, 1),
        "runway_months_until_empty": round(runway_months, 2) if runway_months is not None else None,
        "projected_exhaustion_date": exhaustion_date,
        "batch_to_record": batch_needed,
        "risk_level": risk,
    }


def simulate_holiday_slip(
    publish_dates: list[str],
    blackout_dates: list[str],
    strategy: str = "shift_after",
    cadence: str = "weekly",
) -> dict[str, Any]:
    """Check publish dates against holiday blackout dates and compute adjusted dates."""
    if strategy not in ("skip_slot", "shift_after"):
        raise ValueError("strategy must be 'skip_slot' or 'shift_after'.")
    if cadence not in CADENCE_DAYS:
        raise ValueError(f"Unsupported cadence: {cadence}.")
    if not publish_dates:
        raise ValueError("publish_dates must be non-empty.")

    step = CADENCE_DAYS[cadence]
    blackouts = {_parse_date(d) for d in blackout_dates}
    collisions: list[str] = []
    adjusted: list[dict[str, str]] = []
    shift_days = 0

    for raw in publish_dates:
        orig = _parse_date(raw)
        cand = orig + datetime.timedelta(days=shift_days)
        hit = cand in blackouts
        if hit:
            collisions.append(orig.isoformat())
            if strategy == "skip_slot":
                while cand in blackouts:
                    cand += datetime.timedelta(days=step)
                    shift_days += step
            else:
                while cand in blackouts:
                    cand += datetime.timedelta(days=1)
        adjusted.append(
            {
                "original_date": orig.isoformat(),
                "adjusted_date": cand.isoformat(),
                "status": "shifted" if cand != orig else "on_schedule",
            }
        )

    return {
        "strategy": strategy,
        "collision_count": len(collisions),
        "colliding_original_dates": collisions,
        "total_schedule_slip_days": shift_days,
        "adjusted_dates": adjusted,
    }


def find_pipeline_bottlenecks(
    episodes: list[dict[str, Any]],
    stage_sla_days: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Measure average/max turnaround per stage and detect SLA bottlenecks."""
    if not episodes:
        raise ValueError("episodes must be non-empty.")
    slas = stage_sla_days or {"record": 3.0, "edit": 4.0, "qa": 2.0, "assets": 2.0}
    buckets: dict[str, list[float]] = {}
    breaches: list[dict[str, Any]] = []

    for idx, ep in enumerate(episodes, start=1):
        label = str(ep.get("episode", f"ep_{idx}"))
        stages = ep.get("stages", {})
        for st_name, days_raw in stages.items():
            days = float(days_raw)
            buckets.setdefault(st_name, []).append(days)
            sla = slas.get(st_name)
            if sla is not None and days > sla:
                breaches.append({"episode": label, "stage": st_name, "days": days, "sla_days": sla})

    summary: list[dict[str, Any]] = []
    for st_name, vals in buckets.items():
        avg_d = sum(vals) / len(vals)
        sla = slas.get(st_name)
        summary.append(
            {
                "stage": st_name,
                "count": len(vals),
                "avg_days": round(avg_d, 2),
                "max_days": round(max(vals), 2),
                "sla_days": sla,
                "breach_count": sum(1 for b in breaches if b["stage"] == st_name),
            }
        )
    summary.sort(key=lambda s: s["avg_days"], reverse=True)
    return {
        "episode_count": len(episodes),
        "bottleneck_stage": summary[0]["stage"] if summary else None,
        "breach_count": len(breaches),
        "stages": summary,
        "breaches": breaches,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-sched-op."""
    args = arguments or {}
    if name == "build_publish_schedule":
        return build_publish_schedule(**args)
    if name == "audit_buffer_runway":
        return audit_buffer_runway(**args)
    if name == "simulate_holiday_slip":
        return simulate_holiday_slip(**args)
    if name == "find_pipeline_bottlenecks":
        return find_pipeline_bottlenecks(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Publishing Cadence & Buffer Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
