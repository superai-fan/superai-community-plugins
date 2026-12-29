"""Incident Status Page & RSS Builder (superai-status-page-gen).

Pure Python 3.12 standard-library generator for zero-CDN HTML status pages,
canonical JSON health summaries, RSS 2.0 / Atom 1.0 incident feeds, and
30/90-day SLA availability nines reports.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-status-page-gen"
DEFAULT_BASE_URL = "https://status.example.test"

COMPONENT_STATES: dict[str, dict[str, Any]] = {
    "operational": {"rank": 0, "label": "Operational", "color": "#16a34a", "bg": "#dcfce7"},
    "degraded": {"rank": 1, "label": "Degraded Performance", "color": "#ca8a04", "bg": "#fef9c3"},
    "partial_outage": {"rank": 2, "label": "Partial Outage", "color": "#ea580c", "bg": "#ffedd5"},
    "major_outage": {"rank": 3, "label": "Major Outage", "color": "#dc2626", "bg": "#fee2e2"},
    "maintenance": {"rank": 1, "label": "Under Maintenance", "color": "#2563eb", "bg": "#dbeafe"},
}

OVERALL_INDICATORS: dict[str, str] = {
    "operational": "All Systems Operational",
    "maintenance": "Scheduled Maintenance In Progress",
    "degraded": "Minor Service Degradation",
    "partial_outage": "Partial System Outage",
    "major_outage": "Major System Outage",
}

SLA_TIERS = (
    ("five_nines", 99.999),
    ("four_nines", 99.99),
    ("three_nines_five", 99.95),
    ("three_nines", 99.9),
    ("two_nines_five", 99.5),
    ("two_nines", 99.0),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_sla_uptime",
        "description": "Compute 30-day and 90-day SLA availability percentages, nines tier, and remaining error budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "target_sla_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 99.9},
            },
            "required": ["components"],
        },
    },
    {
        "name": "build_status_summary_json",
        "description": "Aggregate component health states, active incidents, and SLA rollups into a canonical status JSON payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_title": {"type": "string", "default": "Example Cloud Platform"},
                "base_url": {"type": "string", "default": DEFAULT_BASE_URL},
                "updated_at": {"type": "string", "default": "2026-06-22T12:00:00Z"},
                "components": {"type": "array", "items": {"type": "object"}, "default": []},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "target_sla_pct": {"type": "number", "default": 99.9},
            },
        },
    },
    {
        "name": "render_status_html",
        "description": "Render a standalone zero-CDN HTML status page with inline responsive CSS and SLA summary cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_title": {"type": "string", "default": "Example Cloud Platform"},
                "base_url": {"type": "string", "default": DEFAULT_BASE_URL},
                "updated_at": {"type": "string", "default": "2026-06-22T12:00:00Z"},
                "components": {"type": "array", "items": {"type": "object"}, "default": []},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "target_sla_pct": {"type": "number", "default": 99.9},
            },
        },
    },
    {
        "name": "render_status_feeds",
        "description": "Generate valid RSS 2.0 and Atom 1.0 XML incident feeds with RFC 2606 links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_title": {"type": "string", "default": "Example Cloud Platform"},
                "base_url": {"type": "string", "default": DEFAULT_BASE_URL},
                "updated_at": {"type": "string", "default": "2026-06-22T12:00:00Z"},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "max_items": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
        },
    },
]


def _validate_base_url(raw: str) -> str:
    url = str(raw or DEFAULT_BASE_URL).strip().rstrip("/")
    lowered = url.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        raise ValueError(f"Unsupported base_url scheme: {raw!r}; only https:// or http:// allowed")
    return url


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


def _format_rfc2822(dt: datetime) -> str:
    return dt.strftime("%a, %d %b %Y %H:%M:%S +0000")


def _nines_tier(uptime_pct: float) -> str:
    for label, threshold in SLA_TIERS:
        if uptime_pct >= threshold:
            return label
    return "below_two_nines"


def _normalize_component(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"components[{idx}] must be an object")
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ValueError(f"components[{idx}].name must be non-empty")
    state = str(raw.get("status", "operational")).strip().lower()
    if state not in COMPONENT_STATES:
        raise ValueError(f"Unsupported component status: {state!r}")
    down_30 = float(raw.get("downtime_30d_minutes", 0.0))
    down_90 = float(raw.get("downtime_90d_minutes", down_30))
    if down_30 < 0 or down_90 < 0:
        raise ValueError(f"components[{idx}] downtime minutes cannot be negative")
    return {
        "name": name,
        "group": str(raw.get("group", "Core")).strip() or "Core",
        "status": state,
        "description": str(raw.get("description", "")).strip(),
        "downtime_30d_minutes": round(down_30, 2),
        "downtime_90d_minutes": round(down_90, 2),
    }


def _normalize_incident(raw: dict[str, Any], idx: int, base_url: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"incidents[{idx}] must be an object")
    inc_id = str(raw.get("id", f"inc-{idx + 1:03d}")).strip()
    title = str(raw.get("title", "")).strip()
    if not title:
        raise ValueError(f"incidents[{idx}].title must be non-empty")
    dt = _parse_iso_utc(raw.get("timestamp", "2026-06-22T12:00:00Z"), f"incidents[{idx}].timestamp")
    status = str(raw.get("status", "resolved")).strip().lower()
    severity = str(raw.get("severity", "minor")).strip().lower()
    summary = str(raw.get("summary", title)).strip()
    return {
        "id": inc_id,
        "title": title,
        "status": status,
        "severity": severity,
        "summary": summary,
        "timestamp": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dt": dt,
        "url": f"{base_url}/incidents/{inc_id.lower()}",
        "components": [str(c).strip() for c in (raw.get("components") or []) if str(c).strip()],
    }


def compute_sla_uptime(
    components: list[dict[str, Any]],
    target_sla_pct: float = 99.9,
) -> dict[str, Any]:
    """Compute 30-day and 90-day SLA availability percentages and budgets."""
    if not isinstance(components, list):
        raise ValueError("components must be a list")
    target = float(target_sla_pct)
    if target <= 0.0 or target > 100.0:
        raise ValueError("target_sla_pct must be in (0, 100]")

    win_30 = 30.0 * 1440.0
    win_90 = 90.0 * 1440.0
    budget_30 = round(win_30 * (100.0 - target) / 100.0, 2)
    budget_90 = round(win_90 * (100.0 - target) / 100.0, 2)

    rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(components):
        comp = _normalize_component(raw, idx)
        up_30 = round(max(0.0, (win_30 - comp["downtime_30d_minutes"]) / win_30 * 100.0), 4)
        up_90 = round(max(0.0, (win_90 - comp["downtime_90d_minutes"]) / win_90 * 100.0), 4)
        rows.append(
            {
                "name": comp["name"],
                "group": comp["group"],
                "downtime_30d_minutes": comp["downtime_30d_minutes"],
                "uptime_30d_pct": up_30,
                "nines_30d": _nines_tier(up_30),
                "budget_30d_remaining_minutes": round(budget_30 - comp["downtime_30d_minutes"], 2),
                "sla_30d_met": up_30 >= target,
                "downtime_90d_minutes": comp["downtime_90d_minutes"],
                "uptime_90d_pct": up_90,
                "nines_90d": _nines_tier(up_90),
                "budget_90d_remaining_minutes": round(budget_90 - comp["downtime_90d_minutes"], 2),
                "sla_90d_met": up_90 >= target,
            }
        )

    avg_30 = round(sum(r["uptime_30d_pct"] for r in rows) / len(rows), 4) if rows else 100.0
    avg_90 = round(sum(r["uptime_90d_pct"] for r in rows) / len(rows), 4) if rows else 100.0
    return {
        "target_sla_pct": target,
        "allowed_downtime_30d_minutes": budget_30,
        "allowed_downtime_90d_minutes": budget_90,
        "average_uptime_30d_pct": avg_30,
        "average_uptime_90d_pct": avg_90,
        "overall_nines_30d": _nines_tier(avg_30),
        "overall_nines_90d": _nines_tier(avg_90),
        "all_meeting_target_30d": all(r["sla_30d_met"] for r in rows),
        "all_meeting_target_90d": all(r["sla_90d_met"] for r in rows),
        "components": rows,
    }


def build_status_summary_json(
    service_title: str = "Example Cloud Platform",
    base_url: str = DEFAULT_BASE_URL,
    updated_at: str = "2026-06-22T12:00:00Z",
    components: list[dict[str, Any]] | None = None,
    incidents: list[dict[str, Any]] | None = None,
    target_sla_pct: float = 99.9,
) -> dict[str, Any]:
    """Aggregate components, incidents, and SLA metrics into a status JSON payload."""
    base = _validate_base_url(base_url)
    upd_dt = _parse_iso_utc(updated_at, "updated_at")
    comp_list = [_normalize_component(c, idx) for idx, c in enumerate(components or [])]
    inc_list = [_normalize_incident(i, idx, base) for idx, i in enumerate(incidents or [])]
    inc_list.sort(key=lambda item: item["dt"], reverse=True)

    worst_state = "operational"
    worst_rank = -1
    for comp in comp_list:
        rank = COMPONENT_STATES[comp["status"]]["rank"]
        if rank > worst_rank or (rank == worst_rank and comp["status"] == "degraded"):
            worst_rank = rank
            worst_state = comp["status"]

    sla = compute_sla_uptime(components or [], target_sla_pct=target_sla_pct)
    active_incidents = [
        {k: v for k, v in inc.items() if k != "dt"}
        for inc in inc_list
        if inc["status"] not in {"resolved", "completed"}
    ]
    recent_incidents = [{k: v for k, v in inc.items() if k != "dt"} for inc in inc_list]

    return {
        "schema_version": "1.0",
        "service_title": str(service_title).strip() or "Example Cloud Platform",
        "base_url": base,
        "updated_at": upd_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": worst_state,
        "overall_label": OVERALL_INDICATORS[worst_state],
        "component_count": len(comp_list),
        "active_incident_count": len(active_incidents),
        "components": comp_list,
        "active_incidents": active_incidents,
        "incidents": recent_incidents,
        "sla": sla,
        "feeds": {
            "rss_url": f"{base}/feed.rss",
            "atom_url": f"{base}/feed.atom",
            "json_url": f"{base}/summary.json",
        },
    }


def render_status_html(
    service_title: str = "Example Cloud Platform",
    base_url: str = DEFAULT_BASE_URL,
    updated_at: str = "2026-06-22T12:00:00Z",
    components: list[dict[str, Any]] | None = None,
    incidents: list[dict[str, Any]] | None = None,
    target_sla_pct: float = 99.9,
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML status page with inline styles."""
    summary = build_status_summary_json(
        service_title=service_title,
        base_url=base_url,
        updated_at=updated_at,
        components=components,
        incidents=incidents,
        target_sla_pct=target_sla_pct,
    )
    esc = html.escape
    banner_style = COMPONENT_STATES[summary["overall_status"]]
    sla_by_name = {c["name"]: c for c in summary["sla"]["components"]}

    comp_rows: list[str] = []
    for comp in summary["components"]:
        meta = COMPONENT_STATES[comp["status"]]
        s_row = sla_by_name.get(comp["name"], {})
        up30 = s_row.get("uptime_30d_pct", 100.0)
        up90 = s_row.get("uptime_90d_pct", 100.0)
        comp_rows.append(
            f"<tr>"
            f"<td><strong>{esc(comp['name'])}</strong><div class='muted'>{esc(comp['group'])}</div></td>"
            f"<td><span class='badge' style='color:{meta['color']};background:{meta['bg']}'>{esc(meta['label'])}</span></td>"
            f"<td>{up30:.3f}%</td>"
            f"<td>{up90:.3f}%</td>"
            f"</tr>"
        )

    inc_cards: list[str] = []
    for inc in summary["incidents"]:
        inc_cards.append(
            f"<article class='card'>"
            f"<div class='card-head'><strong>{esc(inc['title'])}</strong>"
            f"<span class='tag'>{esc(inc['status'].upper())}</span></div>"
            f"<p>{esc(inc['summary'])}</p>"
            f"<div class='muted'>{esc(inc['timestamp'])} &middot; "
            f"<a href='{esc(inc['url'])}'>{esc(inc['id'])}</a></div>"
            f"</article>"
        )

    html_doc = "\n".join(
        [
            "<!DOCTYPE html>",
            "<html lang='en'>",
            "<head>",
            "<meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            f"<title>{esc(summary['service_title'])} — Status</title>",
            "<style>",
            "body{font-family:system-ui,-apple-system,sans-serif;max-width:860px;margin:0 auto;padding:24px;background:#f8fafc;color:#0f172a}",
            ".banner{padding:16px 20px;border-radius:10px;font-weight:600;margin-bottom:20px}",
            "table{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;margin-bottom:24px}",
            "th,td{text-align:left;padding:12px 14px;border-bottom:1px solid #e2e8f0}",
            ".badge{padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600}",
            ".card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin-bottom:12px}",
            ".card-head{display:flex;justify-content:space-between;align-items:center;gap:8px}",
            ".tag{font-size:11px;font-weight:700;color:#334155;background:#e2e8f0;padding:2px 8px;border-radius:6px}",
            ".muted{color:#64748b;font-size:12px}",
            "a{color:#2563eb;text-decoration:none}",
            "</style>",
            "</head>",
            "<body>",
            f"<h1>{esc(summary['service_title'])}</h1>",
            f"<div class='banner' style='color:{banner_style['color']};background:{banner_style['bg']}'>"
            f"{esc(summary['overall_label'])} &mdash; Updated {esc(summary['updated_at'])}</div>",
            f"<p class='muted'>30d Avg Uptime: {summary['sla']['average_uptime_30d_pct']:.3f}% | "
            f"90d Avg Uptime: {summary['sla']['average_uptime_90d_pct']:.3f}% | "
            f"<a href='{esc(summary['feeds']['rss_url'])}'>RSS</a> &middot; "
            f"<a href='{esc(summary['feeds']['atom_url'])}'>Atom</a></p>",
            "<h2>Components</h2>",
            "<table><thead><tr><th>Service</th><th>Status</th><th>30d Uptime</th><th>90d Uptime</th></tr></thead><tbody>",
            *(comp_rows or ["<tr><td colspan='4' class='muted'>No components registered.</td></tr>"]),
            "</tbody></table>",
            "<h2>Recent Incidents</h2>",
            *(inc_cards or ["<p class='muted'>No incidents reported.</p>"]),
            "</body>",
            "</html>",
        ]
    )

    return {
        "overall_status": summary["overall_status"],
        "html_bytes": len(html_doc.encode("utf-8")),
        "zero_cdn": True,
        "html": html_doc,
    }


def render_status_feeds(
    service_title: str = "Example Cloud Platform",
    base_url: str = DEFAULT_BASE_URL,
    updated_at: str = "2026-06-22T12:00:00Z",
    incidents: list[dict[str, Any]] | None = None,
    max_items: int = 20,
) -> dict[str, Any]:
    """Build valid RSS 2.0 and Atom 1.0 XML incident feeds."""
    base = _validate_base_url(base_url)
    upd_dt = _parse_iso_utc(updated_at, "updated_at")
    limit = int(max_items)
    if limit < 1 or limit > 100:
        raise ValueError("max_items must be between 1 and 100")

    items = [_normalize_incident(i, idx, base) for idx, i in enumerate(incidents or [])]
    items.sort(key=lambda item: item["dt"], reverse=True)
    items = items[:limit]

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = f"{service_title} Status"
    ET.SubElement(channel, "link").text = base
    ET.SubElement(channel, "description").text = f"Service status and incident updates for {service_title}."
    ET.SubElement(channel, "lastBuildDate").text = _format_rfc2822(upd_dt)
    for inc in items:
        el = ET.SubElement(channel, "item")
        ET.SubElement(el, "title").text = f"[{inc['status'].upper()}] {inc['title']}"
        ET.SubElement(el, "link").text = inc["url"]
        ET.SubElement(el, "guid", {"isPermaLink": "false"}).text = f"{inc['id']}@{inc['timestamp']}"
        ET.SubElement(el, "pubDate").text = _format_rfc2822(inc["dt"])
        ET.SubElement(el, "description").text = inc["summary"]
    rss_xml = ET.tostring(rss, encoding="unicode", xml_declaration=True)

    atom = ET.Element("feed", {"xmlns": "http://www.w3.org/2005/Atom"})
    ET.SubElement(atom, "title").text = f"{service_title} Status"
    ET.SubElement(atom, "id").text = f"{base}/feed.atom"
    ET.SubElement(atom, "updated").text = upd_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ET.SubElement(atom, "link", {"href": base, "rel": "alternate"})
    ET.SubElement(atom, "link", {"href": f"{base}/feed.atom", "rel": "self"})
    for inc in items:
        entry = ET.SubElement(atom, "entry")
        ET.SubElement(entry, "title").text = f"[{inc['status'].upper()}] {inc['title']}"
        ET.SubElement(entry, "id").text = inc["url"]
        ET.SubElement(entry, "updated").text = inc["timestamp"]
        ET.SubElement(entry, "link", {"href": inc["url"]})
        ET.SubElement(entry, "summary").text = inc["summary"]
    atom_xml = ET.tostring(atom, encoding="unicode", xml_declaration=True)

    return {
        "item_count": len(items),
        "rss_xml": rss_xml,
        "atom_xml": atom_xml,
    }


TOOL_HANDLERS = {
    "compute_sla_uptime": compute_sla_uptime,
    "build_status_summary_json": build_status_summary_json,
    "render_status_html": render_status_html,
    "render_status_feeds": render_status_feeds,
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
    parser = argparse.ArgumentParser(description="Incident Status Page & RSS Builder CLI")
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
