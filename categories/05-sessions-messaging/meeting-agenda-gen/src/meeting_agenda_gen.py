"""Pure-stdlib time-boxed meeting agenda builder, rebalancer, and overrun simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-agenda-gen"

_CLOCK_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_PRIORITY_WEIGHTS: dict[str, float] = {"high": 1.5, "medium": 1.0, "low": 0.6}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_meeting_agenda",
        "description": "Build a time-boxed meeting agenda with clock times, buffer allocation, and invariant checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "total_minutes": {"type": "integer"},
                "topics": {"type": "array", "items": {"type": "object"}},
                "start_time": {"type": "string"},
                "buffer_minutes": {"type": "integer"},
                "attendees": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "total_minutes", "topics"],
        },
    },
    {
        "name": "validate_agenda_invariants",
        "description": "Check owner, goal, pre-read, duration, and speaking balance invariants on an agenda.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agenda": {"type": "object"},
            },
            "required": ["agenda"],
        },
    },
    {
        "name": "rebalance_agenda_slots",
        "description": "Rebalance topic durations by priority weight while respecting locked slots and buffer time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topics": {"type": "array", "items": {"type": "object"}},
                "total_minutes": {"type": "integer"},
                "buffer_minutes": {"type": "integer"},
                "min_slot_minutes": {"type": "integer"},
            },
            "required": ["topics", "total_minutes"],
        },
    },
    {
        "name": "simulate_meeting_overrun",
        "description": "Simulate deterministic meeting overrun risk and identify high-risk topics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agenda": {"type": "object"},
                "variance_factor": {"type": "number"},
                "trials": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["agenda"],
        },
    },
    {
        "name": "export_agenda_markdown",
        "description": "Export a structured Markdown meeting agenda with optional follow-up notes stub.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agenda": {"type": "object"},
                "include_followup_stub": {"type": "boolean"},
            },
            "required": ["agenda"],
        },
    },
]


def _parse_clock(start_time: str) -> int:
    m = _CLOCK_RE.match(start_time.strip())
    if not m:
        raise ValueError(f"Invalid start_time '{start_time}'; expected HH:MM")
    return int(m.group(1)) * 60 + int(m.group(2))


def _format_clock(total_minutes: int) -> str:
    wrapped = total_minutes % (24 * 60)
    return f"{wrapped // 60:02d}:{wrapped % 60:02d}"


def _validate_topics(topics: Any) -> list[dict[str, Any]]:
    if not isinstance(topics, list) or not topics:
        raise ValueError("topics must be a non-empty list of objects")
    out: list[dict[str, Any]] = []
    for idx, t in enumerate(topics, start=1):
        if not isinstance(t, dict) or not str(t.get("title", "")).strip():
            raise ValueError(f"topic #{idx} must be an object with non-empty 'title'")
        out.append(t)
    return out


def validate_agenda_invariants(agenda: dict[str, Any]) -> dict[str, Any]:
    """Check owner, goal, pre-read, duration, and owner speaking-share invariants."""
    if not isinstance(agenda, dict):
        raise ValueError("agenda must be an object")
    topics = agenda.get("topics", [])
    total_budget = int(agenda.get("total_minutes", 0))
    buffer_min = int(agenda.get("buffer_minutes", 0))
    usable = max(0, total_budget - buffer_min)
    issues: list[dict[str, str]] = []
    owner_minutes: dict[str, int] = {}
    sum_topic_min = 0

    for idx, topic in enumerate(topics, start=1):
        title = str(topic.get("title", f"Topic {idx}"))
        mins = int(topic.get("minutes", 0))
        sum_topic_min += max(0, mins)
        if mins <= 0:
            issues.append({"severity": "error", "code": "non_positive_duration", "topic": title, "message": "Duration must be > 0 minutes."})
        owner = str(topic.get("owner", "")).strip()
        if not owner:
            issues.append({"severity": "warning", "code": "missing_owner", "topic": title, "message": "Assign a topic owner."})
        else:
            owner_minutes[owner] = owner_minutes.get(owner, 0) + max(0, mins)
        if not str(topic.get("goal", "")).strip():
            issues.append({"severity": "warning", "code": "missing_goal", "topic": title, "message": "Define an explicit outcome/goal."})
        if mins > 10 and not str(topic.get("pre_read", "")).strip():
            issues.append({"severity": "warning", "code": "missing_pre_read", "topic": title, "message": "Deep-dive topic (>10m) should list a pre-read."})

    overrun = max(0, sum_topic_min - usable)
    if overrun > 0:
        issues.append({
            "severity": "error",
            "code": "agenda_overrun",
            "topic": "ALL",
            "message": f"Scheduled topic minutes ({sum_topic_min}m) exceed usable budget ({usable}m) by {overrun}m.",
        })

    if owner_minutes and sum_topic_min > 0 and len(owner_minutes) >= 2:
        top_owner, top_mins = max(owner_minutes.items(), key=lambda kv: kv[1])
        if top_mins / sum_topic_min > 0.7:
            issues.append({
                "severity": "info",
                "code": "owner_concentration",
                "topic": top_owner,
                "message": f"{top_owner} holds {round((top_mins / sum_topic_min) * 100)}% of speaking time.",
            })

    penalty = sum(18 if i["severity"] == "error" else 7 if i["severity"] == "warning" else 2 for i in issues)
    readiness = max(0, 100 - penalty)
    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "readiness_score": readiness,
        "issue_count": len(issues),
        "overrun_minutes": overrun,
        "usable_minutes": usable,
        "topic_minutes": sum_topic_min,
        "owner_minutes": owner_minutes,
        "issues": issues,
    }


def build_meeting_agenda(
    title: str,
    total_minutes: int,
    topics: list[dict[str, Any]],
    start_time: str = "09:00",
    buffer_minutes: int = 5,
    attendees: list[str] | None = None,
) -> dict[str, Any]:
    """Build a clock-scheduled meeting agenda with readiness checks."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if total_minutes <= 0:
        raise ValueError("total_minutes must be positive")
    if buffer_minutes < 0 or buffer_minutes >= total_minutes:
        raise ValueError("buffer_minutes must be >= 0 and < total_minutes")
    raw_topics = _validate_topics(topics)
    cursor = _parse_clock(start_time)

    scheduled: list[dict[str, Any]] = []
    for idx, topic in enumerate(raw_topics, start=1):
        mins = int(topic.get("minutes", 0))
        start_str = _format_clock(cursor)
        end_cursor = cursor + max(0, mins)
        end_str = _format_clock(end_cursor)
        cursor = end_cursor
        scheduled.append({
            "slot": idx,
            "title": str(topic["title"]).strip(),
            "minutes": mins,
            "start": start_str,
            "end": end_str,
            "owner": str(topic.get("owner", "")).strip(),
            "goal": str(topic.get("goal", "")).strip(),
            "pre_read": str(topic.get("pre_read", "")).strip(),
            "priority": str(topic.get("priority", "medium")).lower(),
            "kind": str(topic.get("kind", "discussion")).lower(),
            "locked": bool(topic.get("locked", False)),
        })

    buffer_start = _format_clock(cursor)
    buffer_end = _format_clock(cursor + buffer_minutes)
    agenda: dict[str, Any] = {
        "title": title.strip(),
        "start_time": start_time,
        "scheduled_end": buffer_end,
        "target_end": _format_clock(_parse_clock(start_time) + total_minutes),
        "total_minutes": total_minutes,
        "buffer_minutes": buffer_minutes,
        "buffer_slot": {"start": buffer_start, "end": buffer_end, "label": "Wrap-up & Action Recap"},
        "attendees": list(attendees) if attendees else [],
        "topics": scheduled,
    }
    agenda["validation"] = validate_agenda_invariants(agenda)
    return agenda


def rebalance_agenda_slots(
    topics: list[dict[str, Any]],
    total_minutes: int,
    buffer_minutes: int = 5,
    min_slot_minutes: int = 3,
) -> dict[str, Any]:
    """Rebalance flexible topic durations to fit strictly within usable meeting time."""
    raw_topics = _validate_topics(topics)
    if total_minutes <= 0:
        raise ValueError("total_minutes must be positive")
    if buffer_minutes < 0 or buffer_minutes >= total_minutes:
        raise ValueError("buffer_minutes must be >= 0 and < total_minutes")
    if min_slot_minutes < 1:
        raise ValueError("min_slot_minutes must be >= 1")

    usable = total_minutes - buffer_minutes
    locked = [t for t in raw_topics if bool(t.get("locked", False))]
    flexible = [t for t in raw_topics if not bool(t.get("locked", False))]
    locked_sum = sum(max(1, int(t.get("minutes", 0))) for t in locked)
    remaining = max(0, usable - locked_sum)

    deferred: list[dict[str, Any]] = []
    active_flex = sorted(
        flexible,
        key=lambda t: (-_PRIORITY_WEIGHTS.get(str(t.get("priority", "medium")).lower(), 1.0), -int(t.get("minutes", 0))),
    )
    while active_flex and len(active_flex) * min_slot_minutes > remaining:
        dropped = active_flex.pop()
        deferred.append({"title": dropped["title"], "original_minutes": int(dropped.get("minutes", 0)), "reason": "insufficient_budget"})

    flex_results: dict[str, int] = {}
    if active_flex and remaining > 0:
        weighted = [
            (t, max(1, int(t.get("minutes", 0))) * _PRIORITY_WEIGHTS.get(str(t.get("priority", "medium")).lower(), 1.0))
            for t in active_flex
        ]
        total_weight = sum(w for _, w in weighted)
        allocs: list[tuple[dict[str, Any], int]] = []
        for t, w in weighted:
            share = max(min_slot_minutes, int(math.floor((w / total_weight) * remaining)))
            allocs.append((t, share))

        current_sum = sum(m for _, m in allocs)
        idx = 0
        while current_sum > remaining and any(m > min_slot_minutes for _, m in allocs):
            t, m = allocs[idx % len(allocs)]
            if m > min_slot_minutes:
                allocs[idx % len(allocs)] = (t, m - 1)
                current_sum -= 1
            idx += 1
        idx = 0
        while current_sum < remaining:
            t, m = allocs[idx % len(allocs)]
            allocs[idx % len(allocs)] = (t, m + 1)
            current_sum += 1
            idx += 1
        for t, m in allocs:
            flex_results[str(t["title"])] = m

    deferred_titles = {d["title"] for d in deferred}
    rebalanced: list[dict[str, Any]] = []
    for t in raw_topics:
        title = str(t["title"])
        if title in deferred_titles:
            continue
        orig = int(t.get("minutes", 0))
        new_m = max(1, orig) if bool(t.get("locked", False)) else flex_results.get(title, min_slot_minutes)
        rebalanced.append({**t, "minutes": new_m, "original_minutes": orig, "delta_minutes": new_m - orig})

    allocated = sum(t["minutes"] for t in rebalanced)
    return {
        "total_minutes": total_minutes,
        "buffer_minutes": buffer_minutes,
        "usable_minutes": usable,
        "allocated_minutes": allocated,
        "fits_budget": allocated <= usable,
        "topics": rebalanced,
        "deferred_topics": deferred,
    }


def simulate_meeting_overrun(
    agenda: dict[str, Any],
    variance_factor: float = 0.2,
    trials: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Run a seeded deterministic simulation to estimate meeting overrun risk."""
    if not isinstance(agenda, dict):
        raise ValueError("agenda must be an object")
    if not (0.0 <= variance_factor <= 1.0):
        raise ValueError("variance_factor must be between 0.0 and 1.0")
    if trials < 10 or trials > 5000:
        raise ValueError("trials must be between 10 and 5000")

    topics = agenda.get("topics", [])
    total_budget = int(agenda.get("total_minutes", 0))
    buffer_min = int(agenda.get("buffer_minutes", 0))
    attendee_count = len(agenda.get("attendees", []))
    rng = random.Random(seed)

    risk_items: list[dict[str, Any]] = []
    for t in topics:
        base = max(1, int(t.get("minutes", 1)))
        bias = 0.0
        reasons: list[str] = []
        if not str(t.get("owner", "")).strip():
            bias += 0.12
            reasons.append("missing_owner")
        if not str(t.get("goal", "")).strip():
            bias += 0.10
            reasons.append("unclear_goal")
        if base > 10 and not str(t.get("pre_read", "")).strip():
            bias += 0.14
            reasons.append("missing_pre_read")
        if str(t.get("kind", "discussion")).lower() in ("discussion", "brainstorm", "debate"):
            bias += 0.08
            reasons.append("open_ended_format")
        if attendee_count >= 8:
            bias += 0.06
            reasons.append("large_group")
        risk_items.append({"title": t.get("title", "Topic"), "base": base, "bias": bias, "reasons": reasons})

    totals: list[float] = []
    overrun_hits = 0
    for _ in range(trials):
        elapsed = float(buffer_min)
        for item in risk_items:
            spread = item["base"] * variance_factor
            delta = rng.uniform(-spread * 0.35, spread * (1.0 + item["bias"] * 2.0))
            elapsed += max(1.0, item["base"] * (1.0 + item["bias"] * 0.5) + delta)
        totals.append(elapsed)
        if elapsed > total_budget:
            overrun_hits += 1

    totals.sort()
    p50 = round(totals[len(totals) // 2], 1)
    p90 = round(totals[int(len(totals) * 0.9)], 1)
    prob = round(overrun_hits / trials, 3)
    start_min = _parse_clock(str(agenda.get("start_time", "09:00")))
    high_risk = [
        {"title": r["title"], "risk_bias": round(r["bias"], 2), "reasons": r["reasons"]}
        for r in sorted(risk_items, key=lambda x: -x["bias"])
        if r["bias"] >= 0.15
    ]
    return {
        "trials": trials,
        "total_budget_minutes": total_budget,
        "overrun_probability": prob,
        "p50_duration_minutes": p50,
        "p90_duration_minutes": p90,
        "projected_p90_end": _format_clock(start_min + int(math.ceil(p90))),
        "risk_level": "high" if prob >= 0.6 else "medium" if prob >= 0.25 else "low",
        "high_risk_topics": high_risk,
    }


def export_agenda_markdown(agenda: dict[str, Any], include_followup_stub: bool = True) -> dict[str, Any]:
    """Render a meeting agenda object to Markdown with optional follow-up notes stub."""
    if not isinstance(agenda, dict):
        raise ValueError("agenda must be an object")
    val = agenda.get("validation") or validate_agenda_invariants(agenda)
    lines = [
        f"# {agenda.get('title', 'Meeting Agenda')}",
        f"- **Window**: {agenda.get('start_time', '09:00')} – {agenda.get('target_end', '')} ({agenda.get('total_minutes', 0)} min, buffer {agenda.get('buffer_minutes', 0)} min)",
        f"- **Readiness Score**: {val['readiness_score']}/100 | **Overrun**: {val['overrun_minutes']} min",
    ]
    if agenda.get("attendees"):
        lines.append(f"- **Attendees**: {', '.join(str(a) for a in agenda['attendees'])}")
    lines.append("")
    lines.append("## Schedule")
    lines.append("| Time | Topic | Owner | Goal | Pre-read |")
    lines.append("| --- | --- | --- | --- | --- |")
    for t in agenda.get("topics", []):
        time_rng = f"{t.get('start', '')}–{t.get('end', '')} ({t.get('minutes', 0)}m)"
        lines.append(
            f"| {time_rng} | {t.get('title', '')} | {t.get('owner') or 'TBD'} | {t.get('goal') or 'TBD'} | {t.get('pre_read') or '—'} |"
        )
    buf = agenda.get("buffer_slot")
    if isinstance(buf, dict):
        lines.append(f"| {buf.get('start', '')}–{buf.get('end', '')} ({agenda.get('buffer_minutes', 0)}m) | {buf.get('label', 'Wrap-up')} | Facilitator | Confirm actions | — |")

    if include_followup_stub:
        lines.extend([
            "",
            "## Decisions",
            "- ",
            "",
            "## Action Items",
            "- [ ] Task — @owner (due: YYYY-MM-DD)",
            "",
            "## Parking Lot",
            "- ",
        ])
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "build_meeting_agenda":
            result = build_meeting_agenda(
                title=payload["title"],
                total_minutes=int(payload["total_minutes"]),
                topics=payload["topics"],
                start_time=str(payload.get("start_time", "09:00")),
                buffer_minutes=int(payload.get("buffer_minutes", 5)),
                attendees=payload.get("attendees"),
            )
        elif name == "validate_agenda_invariants":
            result = validate_agenda_invariants(payload["agenda"])
        elif name == "rebalance_agenda_slots":
            result = rebalance_agenda_slots(
                topics=payload["topics"],
                total_minutes=int(payload["total_minutes"]),
                buffer_minutes=int(payload.get("buffer_minutes", 5)),
                min_slot_minutes=int(payload.get("min_slot_minutes", 3)),
            )
        elif name == "simulate_meeting_overrun":
            result = simulate_meeting_overrun(
                agenda=payload["agenda"],
                variance_factor=float(payload.get("variance_factor", 0.2)),
                trials=int(payload.get("trials", 200)),
                seed=int(payload.get("seed", 42)),
            )
        elif name == "export_agenda_markdown":
            result = export_agenda_markdown(
                agenda=payload["agenda"],
                include_followup_stub=bool(payload.get("include_followup_stub", True)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Meeting agenda builder and overrun simulator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
