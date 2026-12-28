"""Postmortem Action-Item Tracking & SLA QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-incident-action-qa"

VALID_STATUSES = ("open", "in_progress", "blocked", "closed", "wont_fix")
DEFAULT_PRIORITY_SLA_DAYS = {
    "p0": 7,
    "p1": 14,
    "p2": 30,
    "p3": 60,
}


def _parse_date(val: str | None) -> date | None:
    text = str(val or "").strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def _norm_priority(val: str | None) -> str:
    text = str(val or "p2").strip().lower()
    if text in ("sev0", "sev1", "critical"):
        return "p0"
    if text in ("sev2", "high"):
        return "p1"
    if text in ("sev3", "medium"):
        return "p2"
    if text in ("sev4", "low"):
        return "p3"
    if text in DEFAULT_PRIORITY_SLA_DAYS:
        return text
    return "p2"


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"Action item {idx} must be an object.")
        aid = str(raw.get("id", f"AI-{idx + 1}")).strip()
        if aid in seen:
            raise ValueError(f"Duplicate action item id: {aid}")
        seen.add(aid)
        status = str(raw.get("status", "open")).strip().lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Action item '{aid}' has invalid status '{status}'.")
        priority = _norm_priority(raw.get("priority"))
        tags_raw = raw.get("root_cause_tags", [])
        tags = [str(t).strip().lower() for t in tags_raw if str(t).strip()] if isinstance(tags_raw, list) else []
        normalized.append(
            {
                "id": aid,
                "incident_id": str(raw.get("incident_id", "")).strip(),
                "title": str(raw.get("title", aid)).strip(),
                "priority": priority,
                "status": status,
                "owner": str(raw.get("owner", "")).strip(),
                "created_date": _parse_date(raw.get("created_date")),
                "due_date": _parse_date(raw.get("due_date")),
                "closed_date": _parse_date(raw.get("closed_date")),
                "root_cause_tags": tags,
            }
        )
    return normalized


def audit_action_ledger(
    items: list[dict[str, Any]],
    as_of_date: str,
    priority_sla_days: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Audit a postmortem action ledger for overdue items, missing owners, and SLA breaches."""
    as_of = _parse_date(as_of_date)
    if as_of is None:
        raise ValueError("as_of_date must be an ISO YYYY-MM-DD date string.")
    sla_map = {**DEFAULT_PRIORITY_SLA_DAYS, **(priority_sla_days or {})}
    ledger = _normalize_items(items)

    missing_owners: list[str] = []
    missing_due_dates: list[str] = []
    overdue_open: list[dict[str, Any]] = []
    overdue_critical: list[str] = []
    closed_late: list[dict[str, Any]] = []
    sla_exceeded_open: list[str] = []

    for item in ledger:
        is_done = item["status"] in ("closed", "wont_fix")
        if not item["owner"]:
            missing_owners.append(item["id"])
        if item["due_date"] is None:
            missing_due_dates.append(item["id"])
        if not is_done and item["due_date"] is not None and as_of > item["due_date"]:
            days_late = (as_of - item["due_date"]).days
            overdue_open.append(
                {
                    "id": item["id"],
                    "priority": item["priority"],
                    "owner": item["owner"] or "UNASSIGNED",
                    "days_overdue": days_late,
                }
            )
            if item["priority"] in ("p0", "p1"):
                overdue_critical.append(item["id"])
        if not is_done and item["created_date"] is not None:
            age_days = (as_of - item["created_date"]).days
            if age_days > sla_map[item["priority"]]:
                sla_exceeded_open.append(item["id"])
        if item["status"] == "closed" and item["closed_date"] and item["due_date"]:
            if item["closed_date"] > item["due_date"]:
                closed_late.append(
                    {
                        "id": item["id"],
                        "priority": item["priority"],
                        "days_late": (item["closed_date"] - item["due_date"]).days,
                    }
                )

    penalty = (
        len(missing_owners) * 8
        + len(missing_due_dates) * 5
        + len(overdue_critical) * 18
        + (len(overdue_open) - len(overdue_critical)) * 8
        + len(closed_late) * 4
    )
    health_score = max(0, 100 - penalty)
    return {
        "as_of_date": as_of.isoformat(),
        "total_items": len(ledger),
        "health_score": health_score,
        "missing_owners": missing_owners,
        "missing_due_dates": missing_due_dates,
        "overdue_open": overdue_open,
        "overdue_critical": overdue_critical,
        "sla_exceeded_open": sla_exceeded_open,
        "closed_late": closed_late,
    }


def compute_closure_kpis(
    items: list[dict[str, Any]],
    as_of_date: str,
) -> dict[str, Any]:
    """Compute closure rate, on-time completion rate, and cycle-time statistics."""
    as_of = _parse_date(as_of_date)
    if as_of is None:
        raise ValueError("as_of_date must be an ISO YYYY-MM-DD date string.")
    ledger = _normalize_items(items)

    closed_items = [i for i in ledger if i["status"] == "closed"]
    wont_fix_count = sum(1 for i in ledger if i["status"] == "wont_fix")
    open_items = [i for i in ledger if i["status"] not in ("closed", "wont_fix")]

    effective_total = len(ledger) - wont_fix_count
    closure_rate_pct = (
        round((len(closed_items) / effective_total) * 100.0, 2) if effective_total > 0 else 100.0
    )

    on_time_eligible = [i for i in closed_items if i["closed_date"] and i["due_date"]]
    on_time_hits = sum(1 for i in on_time_eligible if i["closed_date"] <= i["due_date"])
    on_time_rate_pct = (
        round((on_time_hits / len(on_time_eligible)) * 100.0, 2) if on_time_eligible else 100.0
    )

    cycle_days = [
        (i["closed_date"] - i["created_date"]).days
        for i in closed_items
        if i["closed_date"] and i["created_date"] and i["closed_date"] >= i["created_date"]
    ]
    median_cycle_days = round(float(statistics.median(cycle_days)), 2) if cycle_days else None

    by_priority: dict[str, dict[str, Any]] = {}
    for pri in ("p0", "p1", "p2", "p3"):
        subset = [i for i in ledger if i["priority"] == pri]
        if not subset:
            continue
        c_cnt = sum(1 for i in subset if i["status"] == "closed")
        by_priority[pri] = {
            "total": len(subset),
            "closed": c_cnt,
            "open": sum(1 for i in subset if i["status"] not in ("closed", "wont_fix")),
            "closure_rate_pct": round((c_cnt / len(subset)) * 100.0, 2),
        }

    return {
        "as_of_date": as_of.isoformat(),
        "total_items": len(ledger),
        "closed_count": len(closed_items),
        "open_count": len(open_items),
        "wont_fix_count": wont_fix_count,
        "closure_rate_pct": closure_rate_pct,
        "on_time_rate_pct": on_time_rate_pct,
        "median_cycle_days": median_cycle_days,
        "by_priority": by_priority,
    }


def detect_repeat_root_causes(
    items: list[dict[str, Any]],
    min_occurrences: int = 2,
) -> dict[str, Any]:
    """Identify recurring root-cause tags across incidents and remaining open debt."""
    if min_occurrences < 2:
        raise ValueError("min_occurrences must be at least 2.")
    ledger = _normalize_items(items)
    tag_counter: Counter[str] = Counter()
    tag_incidents: dict[str, set[str]] = {}
    tag_open: Counter[str] = Counter()

    for item in ledger:
        for tag in set(item["root_cause_tags"]):
            tag_counter[tag] += 1
            if item["incident_id"]:
                tag_incidents.setdefault(tag, set()).add(item["incident_id"])
            if item["status"] not in ("closed", "wont_fix"):
                tag_open[tag] += 1

    recurring: list[dict[str, Any]] = []
    for tag, count in sorted(tag_counter.items(), key=lambda kv: (-kv[1], kv[0])):
        if count >= min_occurrences:
            recurring.append(
                {
                    "tag": tag,
                    "action_count": count,
                    "incident_count": len(tag_incidents.get(tag, set())),
                    "open_action_count": tag_open[tag],
                    "incidents": sorted(tag_incidents.get(tag, set())),
                }
            )

    return {
        "recurring_tag_count": len(recurring),
        "recurring_themes": recurring,
    }


def render_action_review_md(
    items: list[dict[str, Any]],
    as_of_date: str,
    title: str = "Postmortem Action-Item Review",
) -> dict[str, Any]:
    """Generate a Markdown postmortem action-item health digest."""
    audit = audit_action_ledger(items, as_of_date)
    kpis = compute_closure_kpis(items, as_of_date)
    repeats = detect_repeat_root_causes(items)

    lines = [
        f"# {title}",
        "",
        f"- **As Of**: `{audit['as_of_date']}`",
        f"- **Health Score**: {audit['health_score']}/100",
        f"- **Closure Rate**: {kpis['closure_rate_pct']}% ({kpis['closed_count']}/{kpis['total_items'] - kpis['wont_fix_count']})",
        f"- **On-Time Rate**: {kpis['on_time_rate_pct']}%",
        f"- **Overdue Open (P0/P1)**: {len(audit['overdue_open'])} ({len(audit['overdue_critical'])} critical)",
        f"- **Missing Owners**: {', '.join(audit['missing_owners']) or 'none'}",
        "",
        "## Priority Breakdown",
        "",
        "| Priority | Total | Closed | Open | Closure Rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for pri, stats in kpis["by_priority"].items():
        lines.append(
            f"| {pri.upper()} | {stats['total']} | {stats['closed']} | {stats['open']} | {stats['closure_rate_pct']}% |"
        )

    lines.extend(["", "## Recurring Root-Cause Themes", ""])
    if repeats["recurring_themes"]:
        for theme in repeats["recurring_themes"]:
            lines.append(
                f"- `{theme['tag']}`: {theme['action_count']} actions across {theme['incident_count']} incidents ({theme['open_action_count']} still open)"
            )
    else:
        lines.append("- No recurring root-cause tags above threshold.")

    return {
        "title": title,
        "health_score": audit["health_score"],
        "closure_rate_pct": kpis["closure_rate_pct"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_action_ledger",
        "description": "Audit postmortem follow-up action items for missing owners, overdue tasks, and SLA breaches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "priority_sla_days": {"type": "object"},
            },
            "required": ["items", "as_of_date"],
        },
    },
    {
        "name": "compute_closure_kpis",
        "description": "Compute closure rate, on-time rate, median cycle days, and priority breakdowns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["items", "as_of_date"],
        },
    },
    {
        "name": "detect_repeat_root_causes",
        "description": "Identify recurring root-cause tags across incidents and open remediation debt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "min_occurrences": {"type": "integer", "default": 2},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_action_review_md",
        "description": "Render a Markdown postmortem action-item health digest for SRE reviews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "title": {"type": "string", "default": "Postmortem Action-Item Review"},
            },
            "required": ["items", "as_of_date"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_action_ledger": audit_action_ledger,
    "compute_closure_kpis": compute_closure_kpis,
    "detect_repeat_root_causes": detect_repeat_root_causes,
    "render_action_review_md": render_action_review_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Postmortem Action-Item Tracking & SLA QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
