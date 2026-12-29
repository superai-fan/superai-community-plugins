"""Async Standup & OKR Pulse Sync (superai-standup-pulse-sync).

Pure Python 3.12 standard-library module for parsing multi-member async
standup updates, detecting recurring blockers, scoring team velocity and
delivery risk, cross-linking tickets/OKRs, and generating weekly rollup reports.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-standup-pulse-sync"
DEFAULT_TRACKER_BASE = "https://tracker.example.test/issues"

NO_BLOCKER_MARKERS = frozenset({"none", "n/a", "na", "nil", "no", "nothing", "无", "暂无", "没有", "-"})

STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "are", "was", "have",
        "has", "into", "still", "on", "in", "of", "to", "a", "an", "is", "by", "at",
        "be", "waiting", "blocked", "blocker", "pending", "issue", "need", "needs",
    }
)

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "yesterday": ("yesterday", "done", "completed", "prev", "昨日", "昨天", "已完成"),
    "today": ("today", "plan", "next", "doing", "今日", "今天", "计划", "进行中"),
    "blockers": ("blocker", "blockers", "risk", "risks", "impediment", "阻塞", "风险", "卡点"),
    "mood": ("mood", "pulse", "status", "状态", "情绪"),
    "okr": ("okr", "goal", "objective", "目标"),
}

MOOD_SCORES: dict[str, int] = {
    "green": 5,
    "great": 5,
    "good": 4,
    "on_track": 4,
    "steady": 4,
    "amber": 3,
    "yellow": 3,
    "neutral": 3,
    "at_risk": 2,
    "stressed": 2,
    "red": 1,
    "blocked": 1,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_standup_updates",
        "description": "Parse structured or free-form bilingual standup updates and extract tickets, OKR refs, mood, and blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["updates"],
        },
    },
    {
        "name": "detect_recurring_blockers",
        "description": "Cluster blockers across members and dates using token similarity to flag recurring or cross-team impediments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "minimum": 0.1, "maximum": 1.0, "default": 0.45},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "score_team_velocity_and_risk",
        "description": "Score team velocity, carry-over ratio, blocker density, mood trend, and delivery risk level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "items": {"type": "object"}},
                "planned_tickets": {"type": "integer", "minimum": 0, "default": 0},
                "completed_tickets": {"type": "integer", "minimum": 0, "default": 0},
                "carried_over_tickets": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "generate_weekly_rollup",
        "description": "Cross-link tickets and OKR objectives and generate a weekly standup rollup Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team_name": {"type": "string", "default": "Core Engineering"},
                "week_label": {"type": "string", "default": "2026-W24"},
                "updates": {"type": "array", "items": {"type": "object"}},
                "planned_tickets": {"type": "integer", "minimum": 0, "default": 0},
                "completed_tickets": {"type": "integer", "minimum": 0, "default": 0},
                "carried_over_tickets": {"type": "integer", "minimum": 0, "default": 0},
                "tracker_base_url": {"type": "string", "default": DEFAULT_TRACKER_BASE},
            },
            "required": ["updates"],
        },
    },
]


def _extract_tickets(text: str) -> list[str]:
    found = re.findall(r"\b([A-Z]{2,8}-\d{1,6})\b", text)
    issue_nums = [f"ISSUE-{m}" for m in re.findall(r"(?<!\w)#(\d{1,6})\b", text)]
    ordered: list[str] = []
    for item in found + issue_nums:
        if item not in ordered:
            ordered.append(item)
    return ordered


def _extract_okrs(text: str) -> list[str]:
    found = re.findall(r"\b(O\d+(?:-KR\d+)?)\b", text.upper())
    ordered: list[str] = []
    for item in found:
        if item not in ordered:
            ordered.append(item)
    return ordered


def _clean_items(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        items = [str(x).strip(" -*•\t") for x in raw]
    else:
        text = str(raw).strip()
        if not text:
            return []
        items = [part.strip(" -*•\t") for part in re.split(r"[;\n；]+", text)]
    return [item for item in items if item and item.lower() not in NO_BLOCKER_MARKERS]


def _match_header(line: str) -> tuple[str | None, str]:
    match = re.match(r"^\s*([A-Za-z\u4e00-\u9fff ]{2,20})\s*[:：]\s*(.*)$", line)
    if not match:
        return None, line
    key_raw = match.group(1).strip().lower()
    rest = match.group(2).strip()
    for canonical, aliases in HEADER_ALIASES.items():
        if key_raw in aliases:
            return canonical, rest
    return None, line


def _parse_freeform_text(text: str) -> dict[str, Any]:
    buckets: dict[str, list[str]] = {"yesterday": [], "today": [], "blockers": [], "okr": []}
    mood = "neutral"
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        header, rest = _match_header(line)
        if header is not None:
            current = header
            if header == "mood" and rest:
                mood = rest.lower().strip()
                current = None
            elif rest:
                buckets[header].append(rest)
            continue
        if current in buckets:
            buckets[current].append(line.lstrip("-*• "))
    return {
        "yesterday": _clean_items(buckets["yesterday"]),
        "today": _clean_items(buckets["today"]),
        "blockers": _clean_items(buckets["blockers"]),
        "okr_refs": _extract_okrs(" ".join(buckets["okr"]) + " " + text),
        "mood": mood,
    }


def _normalize_date(raw: str | None) -> str:
    if not raw or not str(raw).strip():
        return "unspecified"
    text = str(raw).strip()[:10]
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid standup date: {raw!r}; expected YYYY-MM-DD") from exc
    return parsed.isoformat()


def _normalize_mood(raw: str | None) -> tuple[str, int]:
    cleaned = str(raw or "neutral").strip().lower().replace(" ", "_")
    score = MOOD_SCORES.get(cleaned, 3)
    label = cleaned if cleaned in MOOD_SCORES else "neutral"
    return label, score


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9\u4e00-\u9fff]{2,}", text.lower())
    return {tok for tok in tokens if tok not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    if union == 0:
        return 0.0
    return len(a & b) / union


def parse_standup_updates(updates: list[dict[str, Any]]) -> dict[str, Any]:
    """Parse structured or free-form standup updates and extract metadata."""
    if not isinstance(updates, list):
        raise ValueError("updates must be a list")

    parsed_entries: list[dict[str, Any]] = []
    members: list[str] = []
    all_tickets: list[str] = []
    all_okrs: list[str] = []

    for idx, raw in enumerate(updates):
        if not isinstance(raw, dict):
            raise ValueError(f"updates[{idx}] must be an object")
        member = str(raw.get("member", raw.get("author", ""))).strip()
        if not member:
            raise ValueError(f"updates[{idx}] missing member name")
        entry_date = _normalize_date(raw.get("date"))

        free_text = str(raw.get("text", "")).strip()
        if free_text:
            extracted = _parse_freeform_text(free_text)
            yesterday = _clean_items(raw.get("yesterday")) or extracted["yesterday"]
            today = _clean_items(raw.get("today")) or extracted["today"]
            blockers = _clean_items(raw.get("blockers")) or extracted["blockers"]
            mood_raw = raw.get("mood") or extracted["mood"]
            okr_seed = list(extracted["okr_refs"])
        else:
            yesterday = _clean_items(raw.get("yesterday"))
            today = _clean_items(raw.get("today"))
            blockers = _clean_items(raw.get("blockers"))
            mood_raw = raw.get("mood", "neutral")
            okr_seed = []

        mood_label, mood_score = _normalize_mood(mood_raw)
        combined = " ".join(yesterday + today + blockers + [str(raw.get("okr", ""))])
        tickets = _extract_tickets(combined + " " + free_text)
        explicit_okrs = _clean_items(raw.get("okrs"))
        okrs: list[str] = []
        for item in explicit_okrs + okr_seed + _extract_okrs(combined):
            upper = item.upper()
            if upper not in okrs:
                okrs.append(upper)

        if member not in members:
            members.append(member)
        for t in tickets:
            if t not in all_tickets:
                all_tickets.append(t)
        for o in okrs:
            if o not in all_okrs:
                all_okrs.append(o)

        parsed_entries.append(
            {
                "member": member,
                "date": entry_date,
                "yesterday": yesterday,
                "today": today,
                "blockers": blockers,
                "mood": mood_label,
                "mood_score": mood_score,
                "tickets": tickets,
                "okrs": okrs,
            }
        )

    return {
        "entry_count": len(parsed_entries),
        "member_count": len(members),
        "members": members,
        "unique_tickets": all_tickets,
        "unique_okrs": all_okrs,
        "total_blockers": sum(len(e["blockers"]) for e in parsed_entries),
        "entries": parsed_entries,
    }


def detect_recurring_blockers(
    updates: list[dict[str, Any]],
    similarity_threshold: float = 0.45,
) -> dict[str, Any]:
    """Group similar blockers across members and dates to surface recurring risks."""
    threshold = float(similarity_threshold)
    if threshold < 0.1 or threshold > 1.0:
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    parsed = parse_standup_updates(updates)
    clusters: list[dict[str, Any]] = []

    for entry in parsed["entries"]:
        for blocker in entry["blockers"]:
            tokens = _tokenize(blocker)
            matched_cluster: dict[str, Any] | None = None
            best_sim = 0.0
            for cluster in clusters:
                sim = _jaccard(tokens, cluster["tokens"])
                if sim >= threshold and sim > best_sim:
                    best_sim = sim
                    matched_cluster = cluster
            if matched_cluster is None:
                clusters.append(
                    {
                        "label": blocker,
                        "tokens": set(tokens),
                        "occurrences": 1,
                        "members": [entry["member"]],
                        "dates": [entry["date"]],
                        "samples": [blocker],
                        "tickets": list(_extract_tickets(blocker)),
                    }
                )
            else:
                matched_cluster["occurrences"] += 1
                matched_cluster["tokens"] |= tokens
                if entry["member"] not in matched_cluster["members"]:
                    matched_cluster["members"].append(entry["member"])
                if entry["date"] not in matched_cluster["dates"]:
                    matched_cluster["dates"].append(entry["date"])
                if blocker not in matched_cluster["samples"]:
                    matched_cluster["samples"].append(blocker)
                for ticket in _extract_tickets(blocker):
                    if ticket not in matched_cluster["tickets"]:
                        matched_cluster["tickets"].append(ticket)

    output_clusters: list[dict[str, Any]] = []
    recurring_count = 0
    for idx, cluster in enumerate(clusters, start=1):
        dates = sorted(cluster["dates"])
        is_recurring = cluster["occurrences"] >= 2 or len(cluster["members"]) >= 2
        if is_recurring:
            recurring_count += 1
        if cluster["occurrences"] >= 3 or len(cluster["members"]) >= 3:
            severity = "high"
            escalation = "engineering-manager"
        elif is_recurring:
            severity = "medium"
            escalation = "tech-lead"
        else:
            severity = "low"
            escalation = "owner"
        output_clusters.append(
            {
                "cluster_id": f"BLK-{idx:02d}",
                "summary": cluster["label"],
                "occurrences": cluster["occurrences"],
                "is_recurring": is_recurring,
                "severity": severity,
                "escalation_role": escalation,
                "members": sorted(cluster["members"]),
                "dates": dates,
                "tickets": cluster["tickets"],
                "samples": cluster["samples"],
            }
        )

    output_clusters.sort(key=lambda c: (-c["occurrences"], -len(c["members"]), c["cluster_id"]))
    return {
        "total_blocker_mentions": sum(c["occurrences"] for c in output_clusters),
        "cluster_count": len(output_clusters),
        "recurring_count": recurring_count,
        "clusters": output_clusters,
    }


def score_team_velocity_and_risk(
    updates: list[dict[str, Any]],
    planned_tickets: int = 0,
    completed_tickets: int = 0,
    carried_over_tickets: int = 0,
) -> dict[str, Any]:
    """Compute velocity, carry-over ratio, mood health, and delivery risk score."""
    if planned_tickets < 0 or completed_tickets < 0 or carried_over_tickets < 0:
        raise ValueError("ticket counts cannot be negative")

    parsed = parse_standup_updates(updates)
    blockers = detect_recurring_blockers(updates)
    entry_count = max(1, parsed["entry_count"])

    effective_completed = completed_tickets if completed_tickets > 0 else len(parsed["unique_tickets"])
    effective_planned = max(planned_tickets, effective_completed + carried_over_tickets, 1)

    completion_rate = round(min(1.0, effective_completed / effective_planned) * 100.0, 1)
    carry_over_rate = round(min(1.0, carried_over_tickets / effective_planned) * 100.0, 1)
    blocker_density = round(parsed["total_blockers"] / entry_count, 2)
    avg_mood = round(
        sum(e["mood_score"] for e in parsed["entries"]) / entry_count if parsed["entries"] else 3.0,
        2,
    )
    okr_coverage_pct = round(
        (sum(1 for e in parsed["entries"] if e["okrs"]) / entry_count * 100.0) if parsed["entries"] else 0.0,
        1,
    )

    risk_points = 0
    signals: list[str] = []
    if completion_rate < 60:
        risk_points += 35
        signals.append(f"low completion rate ({completion_rate}%)")
    elif completion_rate < 80:
        risk_points += 18
        signals.append(f"moderate completion rate ({completion_rate}%)")

    if carry_over_rate >= 30:
        risk_points += 25
        signals.append(f"high carry-over ratio ({carry_over_rate}%)")
    elif carry_over_rate >= 15:
        risk_points += 12
        signals.append(f"elevated carry-over ratio ({carry_over_rate}%)")

    if blockers["recurring_count"] >= 2:
        risk_points += 25
        signals.append(f"{blockers['recurring_count']} recurring blocker clusters")
    elif blockers["recurring_count"] == 1:
        risk_points += 12
        signals.append("1 recurring blocker cluster")

    if blocker_density >= 1.0:
        risk_points += 10
        signals.append(f"high blocker density ({blocker_density}/update)")
    if avg_mood < 2.6:
        risk_points += 15
        signals.append(f"low team pulse mood ({avg_mood}/5.0)")
    elif avg_mood < 3.4:
        risk_points += 6
        signals.append(f"mixed team pulse mood ({avg_mood}/5.0)")

    risk_score = min(100, risk_points)
    if risk_score >= 60:
        health_status = "red"
    elif risk_score >= 30:
        health_status = "amber"
    else:
        health_status = "green"

    return {
        "health_status": health_status,
        "risk_score": risk_score,
        "velocity_index": round(completion_rate * 0.7 + okr_coverage_pct * 0.3, 1),
        "completion_rate_pct": completion_rate,
        "carry_over_rate_pct": carry_over_rate,
        "blocker_density": blocker_density,
        "recurring_blockers": blockers["recurring_count"],
        "average_mood_score": avg_mood,
        "okr_coverage_pct": okr_coverage_pct,
        "signals": signals or ["execution steady with no elevated risk signals"],
    }


def generate_weekly_rollup(
    updates: list[dict[str, Any]],
    team_name: str = "Core Engineering",
    week_label: str = "2026-W24",
    planned_tickets: int = 0,
    completed_tickets: int = 0,
    carried_over_tickets: int = 0,
    tracker_base_url: str = DEFAULT_TRACKER_BASE,
) -> dict[str, Any]:
    """Cross-link tickets and OKRs and build a weekly rollup Markdown report."""
    parsed = parse_standup_updates(updates)
    blockers = detect_recurring_blockers(updates)
    scoring = score_team_velocity_and_risk(
        updates,
        planned_tickets=planned_tickets,
        completed_tickets=completed_tickets,
        carried_over_tickets=carried_over_tickets,
    )

    base = tracker_base_url.rstrip("/")
    ticket_links = {ticket: f"{base}/{ticket}" for ticket in parsed["unique_tickets"]}

    okr_map: dict[str, list[str]] = {}
    for entry in parsed["entries"]:
        for okr in entry["okrs"]:
            bucket = okr_map.setdefault(okr, [])
            for ticket in entry["tickets"]:
                if ticket not in bucket:
                    bucket.append(ticket)

    lines: list[str] = [
        f"# Weekly Pulse Rollup: {team_name} ({week_label})",
        "",
        f"- **Health Status**: {scoring['health_status'].upper()} (Risk Score: {scoring['risk_score']}/100)",
        f"- **Participants**: {parsed['member_count']} ({', '.join(parsed['members']) or 'none'})",
        f"- **Updates Parsed**: {parsed['entry_count']}",
        f"- **Velocity Index**: {scoring['velocity_index']} | **Completion**: {scoring['completion_rate_pct']}% | **Carry-Over**: {scoring['carry_over_rate_pct']}%",
        f"- **Avg Mood**: {scoring['average_mood_score']}/5.0 | **OKR Coverage**: {scoring['okr_coverage_pct']}%",
        "",
        "## Risk Signals",
    ]
    lines.extend(f"- {sig}" for sig in scoring["signals"])

    lines.extend(["", "## Recurring & Active Blockers"])
    if blockers["clusters"]:
        lines.append("| ID | Severity | Occurrences | Members | Summary | Escalation |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for c in blockers["clusters"]:
            safe_sum = c["summary"].replace("|", "/")
            lines.append(
                f"| {c['cluster_id']} | {c['severity'].upper()} | {c['occurrences']} | "
                f"{', '.join(c['members'])} | {safe_sum} | {c['escalation_role']} |"
            )
    else:
        lines.append("- No blockers reported this week.")

    lines.extend(["", "## OKR & Ticket Cross-Links"])
    if okr_map:
        for okr, tickets in sorted(okr_map.items()):
            if tickets:
                rendered = ", ".join(f"[{t}]({ticket_links[t]})" for t in tickets)
            else:
                rendered = "No linked tickets"
            lines.append(f"- **{okr}**: {rendered}")
    elif ticket_links:
        rendered = ", ".join(f"[{t}]({url})" for t, url in ticket_links.items())
        lines.append(f"- **Unassigned OKR**: {rendered}")
    else:
        lines.append("- No OKR or ticket references detected.")

    return {
        "team_name": team_name,
        "week_label": week_label,
        "health_status": scoring["health_status"],
        "risk_score": scoring["risk_score"],
        "ticket_links": ticket_links,
        "okr_ticket_map": okr_map,
        "recurring_blockers": blockers["recurring_count"],
        "markdown_report": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "parse_standup_updates": parse_standup_updates,
    "detect_recurring_blockers": detect_recurring_blockers,
    "score_team_velocity_and_risk": score_team_velocity_and_risk,
    "generate_weekly_rollup": generate_weekly_rollup,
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
    parser = argparse.ArgumentParser(description="Async Standup & OKR Pulse Sync CLI")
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
