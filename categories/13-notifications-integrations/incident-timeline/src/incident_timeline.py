"""Multi-Source Incident Timeline Correlator (superai-incident-timeline).

Pure Python 3.12 standard-library module correlating deploy, alert, chat, and
status-update logs chronologically, extracting milestone gaps, and rendering
Markdown and zero-CDN SVG timelines.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-incident-timeline"

SOURCE_COLORS: dict[str, str] = {
    "deploy": "#2563eb",
    "alert": "#dc2626",
    "chat": "#7c3aed",
    "status": "#d97706",
    "action": "#16a34a",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "correlate_timeline_logs",
        "description": "Merge, normalize, and deduplicate deploy, alert, chat, and status-page log entries into one UTC timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
                "silence_threshold_minutes": {"type": "number", "exclusiveMinimum": 0, "default": 15.0},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "extract_milestone_gaps",
        "description": "Identify first deploy, alert, mitigation, and resolution milestones and compute durations between them.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "render_timeline_markdown",
        "description": "Render a structured Markdown table summarizing the correlated multi-source incident timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string", "default": "INC-001"},
                "logs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "render_timeline_svg",
        "description": "Render a standalone zero-CDN SVG horizontal timeline diagram color-coded by log source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string", "default": "INC-001"},
                "logs": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "integer", "minimum": 400, "maximum": 1600, "default": 820},
            },
            "required": ["logs"],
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


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def correlate_timeline_logs(
    logs: list[dict[str, Any]],
    silence_threshold_minutes: float = 15.0,
) -> dict[str, Any]:
    """Merge, sort, deduplicate, and annotate multi-source incident logs."""
    if not isinstance(logs, list):
        raise ValueError("logs must be a list")
    thresh = float(silence_threshold_minutes)
    if thresh <= 0:
        raise ValueError("silence_threshold_minutes must be positive")

    parsed: list[tuple[datetime, dict[str, Any]]] = []
    seen: set[tuple[str, str, str]] = set()
    dups = 0

    for idx, raw in enumerate(logs):
        if not isinstance(raw, dict):
            raise ValueError(f"logs[{idx}] must be an object")
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"logs[{idx}].timestamp")
        src = str(raw.get("source", "chat")).strip().lower() or "chat"
        msg = str(raw.get("message", "")).strip()
        if not msg:
            raise ValueError(f"logs[{idx}].message must be non-empty")
        actor = str(raw.get("actor", "system")).strip() or "system"
        key = (_fmt_utc(dt), src, msg.lower())
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        parsed.append((dt, {"timestamp": _fmt_utc(dt), "source": src, "actor": actor, "message": msg}))

    parsed.sort(key=lambda p: (p[0], p[1]["source"], p[1]["message"]))
    events: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}
    silence_gaps: list[dict[str, Any]] = []

    start_dt = parsed[0][0] if parsed else None
    prev_dt: datetime | None = None
    for seq, (dt, rec) in enumerate(parsed, start=1):
        elapsed = round((dt - start_dt).total_seconds() / 60.0, 2) if start_dt else 0.0
        gap = round((dt - prev_dt).total_seconds() / 60.0, 2) if prev_dt else 0.0
        if prev_dt is not None and gap > thresh:
            silence_gaps.append({"from": _fmt_utc(prev_dt), "to": _fmt_utc(dt), "gap_minutes": gap})
        source_counts[rec["source"]] = source_counts.get(rec["source"], 0) + 1
        events.append({"seq": seq, **rec, "elapsed_minutes": elapsed, "gap_minutes": gap})
        prev_dt = dt

    span = round((parsed[-1][0] - parsed[0][0]).total_seconds() / 60.0, 2) if len(parsed) >= 2 else 0.0
    return {
        "event_count": len(events),
        "duplicates_removed": dups,
        "span_minutes": span,
        "source_counts": source_counts,
        "silence_gaps": silence_gaps,
        "events": events,
    }


def extract_milestone_gaps(logs: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract deploy/alert/mitigation/resolution milestones and intervals."""
    tl = correlate_timeline_logs(logs)
    milestones: dict[str, str] = {}
    milestone_dt: dict[str, datetime] = {}

    for ev in tl["events"]:
        low = ev["message"].lower()
        dt = _parse_iso_utc(ev["timestamp"])
        if "first_deploy" not in milestones and ev["source"] == "deploy":
            milestones["first_deploy"] = ev["timestamp"]
            milestone_dt["first_deploy"] = dt
        if "first_alert" not in milestones and (ev["source"] == "alert" or "alert" in low or "spike" in low):
            milestones["first_alert"] = ev["timestamp"]
            milestone_dt["first_alert"] = dt
        if "mitigation" not in milestones and any(w in low for w in ("rollback", "mitigat", "failover", "scale")):
            milestones["mitigation"] = ev["timestamp"]
            milestone_dt["mitigation"] = dt
        if "resolved" not in milestones and any(w in low for w in ("resolv", "recover", "restored", "closed")):
            milestones["resolved"] = ev["timestamp"]
            milestone_dt["resolved"] = dt

    def _gap(a: str, b: str) -> float | None:
        if a in milestone_dt and b in milestone_dt:
            return round((milestone_dt[b] - milestone_dt[a]).total_seconds() / 60.0, 2)
        return None

    return {
        "milestones": milestones,
        "durations_minutes": {
            "deploy_to_alert": _gap("first_deploy", "first_alert"),
            "alert_to_mitigation": _gap("first_alert", "mitigation"),
            "mitigation_to_resolved": _gap("mitigation", "resolved"),
            "alert_to_resolved": _gap("first_alert", "resolved"),
        },
    }


def render_timeline_markdown(
    logs: list[dict[str, Any]],
    incident_id: str = "INC-001",
) -> dict[str, Any]:
    """Render correlated incident timeline as Markdown."""
    tl = correlate_timeline_logs(logs)
    ms = extract_milestone_gaps(logs)
    lines = [
        f"# Incident Timeline: {incident_id}",
        "",
        f"- **Events**: {tl['event_count']} | **Span**: {tl['span_minutes']}m | **Alert->Resolved**: {ms['durations_minutes']['alert_to_resolved']}m",
        "",
        "| # | UTC | Source | Actor | Message | +Gap(m) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for ev in tl["events"]:
        safe = ev["message"].replace("|", "/")
        lines.append(f"| {ev['seq']} | {ev['timestamp']} | {ev['source']} | {ev['actor']} | {safe} | {ev['gap_minutes']:.1f} |")
    return {"incident_id": incident_id, "event_count": tl["event_count"], "markdown": "\n".join(lines)}


def render_timeline_svg(
    logs: list[dict[str, Any]],
    incident_id: str = "INC-001",
    width: int = 820,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG horizontal timeline diagram."""
    w = int(width)
    if w < 400 or w > 1600:
        raise ValueError("width must be between 400 and 1600")
    tl = correlate_timeline_logs(logs)
    esc = html.escape
    events = tl["events"]
    h = 220
    pad_x = 50
    axis_y = 115

    svg = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' width='{w}' height='{h}' role='img' aria-label='Incident Timeline {esc(incident_id)}'>",
        f"<rect width='{w}' height='{h}' fill='#f8fafc' rx='10'/>",
        f"<text x='24' y='32' font-family='system-ui,sans-serif' font-size='15' font-weight='700' fill='#0f172a'>{esc(incident_id)} Timeline ({tl['span_minutes']:.1f}m)</text>",
        f"<line x1='{pad_x}' y1='{axis_y}' x2='{w - pad_x}' y2='{axis_y}' stroke='#cbd5e1' stroke-width='3'/>",
    ]

    span = max(tl["span_minutes"], 1.0)
    usable_w = w - 2 * pad_x
    for idx, ev in enumerate(events):
        x = pad_x + (ev["elapsed_minutes"] / span) * usable_w if len(events) > 1 else w / 2.0
        color = SOURCE_COLORS.get(ev["source"], "#475569")
        above = idx % 2 == 0
        ly = axis_y - 32 if above else axis_y + 38
        label_short = ev["message"][:22] + ("..." if len(ev["message"]) > 22 else "")
        svg.append(f"<line x1='{x:.1f}' y1='{axis_y}' x2='{x:.1f}' y2='{ly + (10 if above else -12)}' stroke='{color}' stroke-width='1.5'/>")
        svg.append(f"<circle cx='{x:.1f}' cy='{axis_y}' r='6' fill='{color}'/>")
        svg.append(
            f"<text x='{x:.1f}' y='{ly}' text-anchor='middle' font-family='system-ui,sans-serif' font-size='10' fill='#1e293b'>"
            f"{esc(ev['source'].upper())}: {esc(label_short)}</text>"
        )

    svg.append("</svg>")
    return {"incident_id": incident_id, "event_count": len(events), "zero_cdn": True, "svg": "\n".join(svg)}


TOOL_HANDLERS = {
    "correlate_timeline_logs": correlate_timeline_logs,
    "extract_milestone_gaps": extract_milestone_gaps,
    "render_timeline_markdown": render_timeline_markdown,
    "render_timeline_svg": render_timeline_svg,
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
    parser = argparse.ArgumentParser(description="Multi-Source Incident Timeline Correlator CLI")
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
