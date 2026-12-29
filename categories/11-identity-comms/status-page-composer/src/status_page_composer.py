"""Pure-stdlib incident status-page composer, SLA calculator, and snapshot renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-status-page-composer"

STAGES = ("investigating", "identified", "monitoring", "resolved", "scheduled")
STAGE_ORDER = {"scheduled": 0, "investigating": 1, "identified": 2, "monitoring": 3, "resolved": 4}
IMPACTS = ("none", "minor", "major", "critical", "maintenance")
COMPONENT_STATUSES = (
    "operational",
    "degraded_performance",
    "partial_outage",
    "major_outage",
    "under_maintenance",
)
_IMPACT_TO_STATUS = {
    "none": "operational",
    "maintenance": "under_maintenance",
    "minor": "degraded_performance",
    "major": "partial_outage",
    "critical": "major_outage",
}
_STATUS_RANK = {
    "operational": 0,
    "under_maintenance": 1,
    "degraded_performance": 2,
    "partial_outage": 3,
    "major_outage": 4,
}
_STATUS_LABELS = {
    "operational": "All Systems Operational",
    "under_maintenance": "Scheduled Maintenance Active",
    "degraded_performance": "Degraded System Performance",
    "partial_outage": "Partial System Outage",
    "major_outage": "Major System Outage",
}
_STATUS_COLORS = {
    "operational": "#15803d",
    "under_maintenance": "#1d4ed8",
    "degraded_performance": "#b45309",
    "partial_outage": "#c2410c",
    "major_outage": "#b91c1c",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compose_incident_update",
        "description": "Compose a structured multi-stage incident status update and validate stage transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "title": {"type": "string"},
                "stage": {"type": "string", "enum": list(STAGES)},
                "impact": {"type": "string", "enum": list(IMPACTS)},
                "affected_components": {"type": "array", "items": {"type": "string"}},
                "message": {"type": "string"},
                "timestamp": {"type": "string"},
                "next_update_minutes": {"type": "integer"},
                "history": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["incident_id", "title", "stage", "impact", "message"],
        },
    },
    {
        "name": "calculate_sla_uptime",
        "description": "Calculate SLA availability percentage, achieved nines, downtime, and error budget burn.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "downtime_minutes": {"type": "number"},
                "window_days": {"type": "number"},
                "target_sla_pct": {"type": "number"},
                "incidents": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["downtime_minutes"],
        },
    },
    {
        "name": "compute_component_health",
        "description": "Compute per-component and overall service health from active incident payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array"},
                "incidents": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components"],
        },
    },
    {
        "name": "render_status_markdown",
        "description": "Render a clean Markdown status-page snapshot with components and incident timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_title": {"type": "string"},
                "components": {"type": "array"},
                "incidents": {"type": "array", "items": {"type": "object"}},
                "updated_at": {"type": "string"},
                "sla_summary": {"type": "object"},
            },
            "required": ["page_title", "components"],
        },
    },
    {
        "name": "render_status_html",
        "description": "Render a self-contained static HTML5 status-page snapshot with no external assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_title": {"type": "string"},
                "components": {"type": "array"},
                "incidents": {"type": "array", "items": {"type": "object"}},
                "updated_at": {"type": "string"},
                "sla_summary": {"type": "object"},
            },
            "required": ["page_title", "components"],
        },
    },
]


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts: str) -> datetime:
    cleaned = ts.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def compose_incident_update(
    incident_id: str,
    title: str,
    stage: str,
    impact: str,
    message: str,
    affected_components: list[str] | None = None,
    timestamp: str | None = None,
    next_update_minutes: int | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compose a multi-stage incident update and validate transition hygiene."""
    inc_id = (incident_id or "").strip()
    inc_title = (title or "").strip()
    body = (message or "").strip()
    stg = (stage or "").strip().lower()
    imp = (impact or "").strip().lower()

    if not inc_id or not inc_title or not body:
        raise ValueError("incident_id, title, and message must be non-empty strings")
    if stg not in STAGES:
        raise ValueError(f"Invalid stage '{stage}'; expected one of {STAGES}")
    if imp not in IMPACTS:
        raise ValueError(f"Invalid impact '{impact}'; expected one of {IMPACTS}")

    ts_str = _iso_now() if timestamp is None else timestamp.strip()
    ts_dt = _parse_iso(ts_str)
    ts_norm = ts_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    warnings: list[str] = []
    timeline: list[dict[str, Any]] = list(history) if isinstance(history, list) else []
    if timeline:
        prev_stage = str(timeline[-1].get("stage", "")).lower()
        if prev_stage in STAGE_ORDER and STAGE_ORDER[stg] < STAGE_ORDER[prev_stage]:
            warnings.append(f"Stage moved backward from '{prev_stage}' to '{stg}' (consider reopening note)")
        if prev_stage == "resolved" and stg == "resolved":
            warnings.append("Incident was already marked resolved")

    next_update_at: str | None = None
    if next_update_minutes is not None:
        if int(next_update_minutes) <= 0:
            raise ValueError("next_update_minutes must be positive")
        next_update_at = (ts_dt + timedelta(minutes=int(next_update_minutes))).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif stg != "resolved":
        warnings.append("Consider specifying next_update_minutes for active incident communication")

    components = [str(c).strip() for c in (affected_components or []) if str(c).strip()]
    update_entry = {
        "stage": stg,
        "timestamp": ts_norm,
        "message": body,
        "next_update_at": next_update_at,
    }
    timeline.append(update_entry)

    lines = [
        f"### [{imp.upper()}] {inc_title} (`{inc_id}`)",
        f"- **Status**: `{stg}` | **Updated**: `{ts_norm}`",
    ]
    if components:
        lines.append(f"- **Affected**: {', '.join(components)}")
    lines.append(f"\n{body}")
    if next_update_at:
        lines.append(f"\n_Next update expected by `{next_update_at}`._")

    return {
        "incident": {
            "id": inc_id,
            "title": inc_title,
            "stage": stg,
            "impact": imp,
            "affected_components": components,
            "updated_at": ts_norm,
            "next_update_at": next_update_at,
            "updates": timeline,
        },
        "latest_update": update_entry,
        "markdown": "\n".join(lines),
        "warnings": warnings,
    }


def calculate_sla_uptime(
    downtime_minutes: float,
    window_days: float = 30.0,
    target_sla_pct: float = 99.9,
    incidents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Calculate availability, nines, error budget, and burn rate for an SLA window."""
    if window_days <= 0:
        raise ValueError("window_days must be positive")
    if not (0 < target_sla_pct < 100):
        raise ValueError("target_sla_pct must be strictly between 0 and 100")

    down = float(downtime_minutes)
    if down < 0:
        raise ValueError("downtime_minutes cannot be negative")

    incident_sum = 0.0
    breakdown: list[dict[str, Any]] = []
    if incidents:
        for item in incidents:
            if not isinstance(item, dict):
                continue
            mins = float(item.get("downtime_minutes", 0.0))
            if mins < 0:
                raise ValueError("Incident downtime_minutes cannot be negative")
            incident_sum += mins
            breakdown.append({"id": str(item.get("id", "unknown")), "downtime_minutes": round(mins, 2)})
        if down == 0.0 and incident_sum > 0.0:
            down = incident_sum

    total_minutes = float(window_days) * 1440.0
    effective_down = min(down, total_minutes)
    uptime_minutes = total_minutes - effective_down
    availability_pct = (uptime_minutes / total_minutes) * 100.0
    unavailability_frac = effective_down / total_minutes
    nines = 6.0 if unavailability_frac == 0 else min(6.0, -math.log10(unavailability_frac))

    error_budget_total = total_minutes * (1.0 - target_sla_pct / 100.0)
    error_budget_remaining = error_budget_total - effective_down
    budget_consumed_pct = (effective_down / error_budget_total * 100.0) if error_budget_total > 0 else 0.0
    burn_rate = budget_consumed_pct / 100.0
    sla_met = availability_pct >= target_sla_pct

    if burn_rate >= 1.0:
        health = "exhausted"
    elif burn_rate >= 0.75:
        health = "critical"
    elif burn_rate >= 0.40:
        health = "warning"
    else:
        health = "healthy"

    return {
        "window_days": window_days,
        "window_minutes": round(total_minutes, 2),
        "downtime_minutes": round(effective_down, 2),
        "uptime_minutes": round(uptime_minutes, 2),
        "availability_pct": round(availability_pct, 5),
        "achieved_nines": round(nines, 2),
        "target_sla_pct": target_sla_pct,
        "sla_met": sla_met,
        "error_budget_total_minutes": round(error_budget_total, 2),
        "error_budget_remaining_minutes": round(error_budget_remaining, 2),
        "error_budget_consumed_pct": round(budget_consumed_pct, 2),
        "burn_rate": round(burn_rate, 3),
        "budget_health": health,
        "incident_breakdown": breakdown,
    }


def compute_component_health(
    components: list[Any],
    incidents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Derive per-component and overall service health from active incidents."""
    if not isinstance(components, list) or not components:
        raise ValueError("components must be a non-empty list")

    comp_map: dict[str, dict[str, Any]] = {}
    for entry in components:
        if isinstance(entry, str):
            name = entry.strip()
            base_status = "operational"
            group = "Core"
        elif isinstance(entry, dict) and str(entry.get("name", "")).strip():
            name = str(entry["name"]).strip()
            base_status = str(entry.get("status", "operational")).strip().lower()
            if base_status not in COMPONENT_STATUSES:
                raise ValueError(f"Invalid status '{base_status}' for component '{name}'")
            group = str(entry.get("group", "Core")).strip() or "Core"
        else:
            raise ValueError(f"Invalid component entry: {entry!r}")
        comp_map[name] = {"name": name, "group": group, "status": base_status, "active_incidents": []}

    active_count = 0
    for inc in incidents or []:
        if not isinstance(inc, dict):
            continue
        stage = str(inc.get("stage", "investigating")).lower()
        if stage == "resolved":
            continue
        active_count += 1
        impact = str(inc.get("impact", "minor")).lower()
        mapped = _IMPACT_TO_STATUS.get(impact, "degraded_performance")
        inc_id = str(inc.get("id", "inc"))
        for target_name in inc.get("affected_components", []) or []:
            key = str(target_name).strip()
            if key in comp_map:
                cur_status = comp_map[key]["status"]
                if _STATUS_RANK[mapped] > _STATUS_RANK[cur_status]:
                    comp_map[key]["status"] = mapped
                comp_map[key]["active_incidents"].append(inc_id)

    overall = "operational"
    for info in comp_map.values():
        if _STATUS_RANK[info["status"]] > _STATUS_RANK[overall]:
            overall = info["status"]

    return {
        "overall_status": overall,
        "overall_label": _STATUS_LABELS[overall],
        "active_incident_count": active_count,
        "components": list(comp_map.values()),
    }


def render_status_markdown(
    page_title: str,
    components: list[Any],
    incidents: list[dict[str, Any]] | None = None,
    updated_at: str | None = None,
    sla_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown status-page snapshot."""
    title = (page_title or "").strip()
    if not title:
        raise ValueError("page_title must be a non-empty string")
    stamp = updated_at or _iso_now()
    health = compute_component_health(components, incidents)
    all_inc = list(incidents or [])
    active = [i for i in all_inc if str(i.get("stage", "")).lower() != "resolved"]
    resolved = [i for i in all_inc if str(i.get("stage", "")).lower() == "resolved"]

    lines = [
        f"# {title}",
        "",
        f"> **Overall Status**: {health['overall_label']} (`{health['overall_status']}`) — Updated `{stamp}`",
        "",
        "## Components",
        "",
        "| Component | Group | Status | Active Incidents |",
        "| --- | --- | --- | --- |",
    ]
    for comp in health["components"]:
        inc_txt = ", ".join(comp["active_incidents"]) if comp["active_incidents"] else "-"
        lines.append(f"| {comp['name']} | {comp['group']} | `{comp['status']}` | {inc_txt} |")

    lines.extend(["", "## Active Incidents", ""])
    if not active:
        lines.append("No active incidents reported.")
    else:
        for inc in active:
            lines.append(f"### [{str(inc.get('impact', 'minor')).upper()}] {inc.get('title', 'Untitled')} (`{inc.get('id', 'inc')}`)")
            lines.append(f"Status: `{inc.get('stage', 'investigating')}`")
            for upd in inc.get("updates", []):
                lines.append(f"- `{upd.get('timestamp', '')}` **{upd.get('stage', '')}**: {upd.get('message', '')}")
            lines.append("")

    if resolved:
        lines.extend(["## Recently Resolved", ""])
        for inc in resolved:
            lines.append(f"- **{inc.get('title', 'Untitled')}** (`{inc.get('id', 'inc')}`) — resolved `{inc.get('updated_at', '')}`")

    if sla_summary:
        lines.extend([
            "",
            "## SLA Snapshot",
            "",
            f"- Availability: **{sla_summary.get('availability_pct')}%** ({sla_summary.get('achieved_nines')} nines)",
            f"- Target SLA: `{sla_summary.get('target_sla_pct')}%` | Met: `{sla_summary.get('sla_met')}`",
            f"- Remaining Error Budget: `{sla_summary.get('error_budget_remaining_minutes')} min`",
        ])

    return {"format": "markdown", "overall_status": health["overall_status"], "content": "\n".join(lines).strip() + "\n"}


def render_status_html(
    page_title: str,
    components: list[Any],
    incidents: list[dict[str, Any]] | None = None,
    updated_at: str | None = None,
    sla_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a self-contained static HTML5 status-page snapshot with zero external assets."""
    title = (page_title or "").strip()
    if not title:
        raise ValueError("page_title must be a non-empty string")
    stamp = updated_at or _iso_now()
    health = compute_component_health(components, incidents)
    banner_color = _STATUS_COLORS[health["overall_status"]]
    all_inc = list(incidents or [])
    active = [i for i in all_inc if str(i.get("stage", "")).lower() != "resolved"]

    comp_rows = []
    for comp in health["components"]:
        badge_color = _STATUS_COLORS[comp["status"]]
        comp_rows.append(
            "<tr>"
            f"<td>{html.escape(comp['name'])}</td>"
            f"<td>{html.escape(comp['group'])}</td>"
            f"<td><span class='badge' style='background:{badge_color}'>{html.escape(comp['status'])}</span></td>"
            "</tr>"
        )

    inc_blocks = []
    if not active:
        inc_blocks.append("<p class='muted'>No active incidents reported.</p>")
    else:
        for inc in active:
            updates_html = "".join(
                f"<li><strong>{html.escape(str(u.get('stage', '')))}</strong> "
                f"<span class='muted'>({html.escape(str(u.get('timestamp', '')))})</span>: "
                f"{html.escape(str(u.get('message', '')))}</li>"
                for u in inc.get("updates", [])
            )
            inc_blocks.append(
                "<article class='card'>"
                f"<h3>{html.escape(str(inc.get('title', 'Untitled')))}</h3>"
                f"<p class='muted'>ID: {html.escape(str(inc.get('id', 'inc')))} | Impact: {html.escape(str(inc.get('impact', 'minor')))} | Stage: {html.escape(str(inc.get('stage', 'investigating')))}</p>"
                f"<ul>{updates_html}</ul>"
                "</article>"
            )

    sla_block = ""
    if sla_summary:
        sla_block = (
            "<section class='card'><h2>SLA Summary</h2>"
            f"<p>Availability: <strong>{html.escape(str(sla_summary.get('availability_pct')))}%</strong> "
            f"({html.escape(str(sla_summary.get('achieved_nines')))} nines) | "
            f"Remaining budget: {html.escape(str(sla_summary.get('error_budget_remaining_minutes')))} min</p>"
            "</section>"
        )

    doc = (
        "<!DOCTYPE html>\n<html lang='en'>\n<head>\n<meta charset='utf-8'>\n"
        f"<title>{html.escape(title)}</title>\n"
        "<style>"
        "body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#111827;background:#f9fafb}"
        ".banner{color:#fff;padding:1rem 1.25rem;border-radius:8px;margin-bottom:1.5rem}"
        "table{width:100%;border-collapse:collapse;background:#fff;border-radius:8px;overflow:hidden}"
        "th,td{padding:.75rem;border-bottom:1px solid #e5e7eb;text-align:left}"
        ".badge{color:#fff;padding:.2rem .55rem;border-radius:999px;font-size:.82rem}"
        ".card{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:1rem;margin-top:1rem}"
        ".muted{color:#6b7280;font-size:.9rem}"
        "</style>\n</head>\n<body>\n"
        f"<header><h1>{html.escape(title)}</h1>"
        f"<div class='banner' style='background:{banner_color}'><strong>{html.escape(health['overall_label'])}</strong> "
        f"&mdash; Updated {html.escape(stamp)}</div></header>\n"
        "<section><h2>Components</h2><table><thead><tr><th>Component</th><th>Group</th><th>Status</th></tr></thead>"
        f"<tbody>{''.join(comp_rows)}</tbody></table></section>\n"
        f"<section><h2>Active Incidents</h2>{''.join(inc_blocks)}</section>\n"
        f"{sla_block}\n</body>\n</html>\n"
    )
    return {"format": "html", "overall_status": health["overall_status"], "content": doc}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "compose_incident_update":
            res = compose_incident_update(
                incident_id=args["incident_id"],
                title=args["title"],
                stage=args["stage"],
                impact=args["impact"],
                message=args["message"],
                affected_components=args.get("affected_components"),
                timestamp=args.get("timestamp"),
                next_update_minutes=args.get("next_update_minutes"),
                history=args.get("history"),
            )
        elif tool_name == "calculate_sla_uptime":
            res = calculate_sla_uptime(
                downtime_minutes=args["downtime_minutes"],
                window_days=float(args.get("window_days", 30.0)),
                target_sla_pct=float(args.get("target_sla_pct", 99.9)),
                incidents=args.get("incidents"),
            )
        elif tool_name == "compute_component_health":
            res = compute_component_health(args["components"], args.get("incidents"))
        elif tool_name == "render_status_markdown":
            res = render_status_markdown(
                page_title=args["page_title"],
                components=args["components"],
                incidents=args.get("incidents"),
                updated_at=args.get("updated_at"),
                sla_summary=args.get("sla_summary"),
            )
        elif tool_name == "render_status_html":
            res = render_status_html(
                page_title=args["page_title"],
                components=args["components"],
                incidents=args.get("incidents"),
                updated_at=args.get("updated_at"),
                sla_summary=args.get("sla_summary"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Status page composer and SLA calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
