"""Pure-stdlib project timeline validator and accessible SVG Gantt generator."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-timeline-gantt-svg"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "panel": "#f8fafc",
        "grid": "#e2e8f0",
        "border": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#64748b",
        "edge": "#64748b",
        "today": "#dc2626",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "panel": "#1e293b",
        "grid": "#334155",
        "border": "#475569",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "edge": "#94a3b8",
        "today": "#f87171",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_schedule",
        "description": "Validate task dates, missing dependencies, dependency violations, and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "check_group_overlaps": {"type": "boolean"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "compute_summary",
        "description": "Compute total span, weighted progress, milestones, and group duration totals.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array", "items": {"type": "object"}}},
            "required": ["tasks"],
        },
    },
    {
        "name": "render_gantt_svg",
        "description": "Render an accessible dark/light SVG Gantt chart with progress bars, dependencies, and today line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "today": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "shift_schedule",
        "description": "Shift all or selected tasks by delta_days and return updated schedule validation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "delta_days": {"type": "integer"},
                "task_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tasks", "delta_days"],
        },
    },
    {
        "name": "export_schedule_csv",
        "description": "Export normalized schedule tasks, durations, and dependency lists as CSV.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array", "items": {"type": "object"}}},
            "required": ["tasks"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _parse_date(val: Any, field: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(val).strip()[:10])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid ISO date for {field}: {val!r}") from exc


def _normalize_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(tasks):
        if not isinstance(raw, dict):
            raise ValueError(f"tasks[{idx}] must be an object")
        tid = str(raw.get("id") or f"t{idx + 1}").strip()
        if tid in seen:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen.add(tid)
        name = str(raw.get("name") or tid).strip()
        start = _parse_date(raw.get("start"), f"tasks[{idx}].start")
        milestone = bool(raw.get("milestone", False))
        end = start if milestone else _parse_date(raw.get("end", raw.get("start")), f"tasks[{idx}].end")
        if end < start:
            raise ValueError(f"Task {tid!r}: end ({end}) cannot precede start ({start})")
        progress = max(0.0, min(100.0, float(raw.get("progress", 0.0))))
        group = str(raw.get("group") or "Default").strip()
        deps = [str(d).strip() for d in (raw.get("depends_on") or []) if str(d).strip()]
        dur_days = 0 if milestone else max(1, (end - start).days + 1)
        out.append({
            "id": tid,
            "name": name,
            "start": start,
            "end": end,
            "duration_days": dur_days,
            "group": group,
            "depends_on": deps,
            "progress": progress,
            "milestone": milestone,
        })
    return out


def _serialize_task(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": t["id"],
        "name": t["name"],
        "start": t["start"].isoformat(),
        "end": t["end"].isoformat(),
        "duration_days": t["duration_days"],
        "group": t["group"],
        "depends_on": list(t["depends_on"]),
        "progress": t["progress"],
        "milestone": t["milestone"],
    }


def validate_schedule(tasks: list[dict[str, Any]], check_group_overlaps: bool = True) -> dict[str, Any]:
    """Validate dates, dependencies, and optional same-group overlaps."""
    norm = _normalize_tasks(tasks)
    tmap = {t["id"]: t for t in norm}
    issues: list[dict[str, Any]] = []

    for t in norm:
        for dep_id in t["depends_on"]:
            if dep_id == t["id"]:
                issues.append({"severity": "error", "code": "self_dependency", "task_id": t["id"], "message": f"Task {t['id']} depends on itself."})
            elif dep_id not in tmap:
                issues.append({"severity": "error", "code": "missing_dependency", "task_id": t["id"], "depends_on": dep_id, "message": f"Task {t['id']} depends on unknown task {dep_id}."})
            else:
                dep = tmap[dep_id]
                if t["start"] < dep["end"]:
                    issues.append({
                        "severity": "error",
                        "code": "dependency_violation",
                        "task_id": t["id"],
                        "depends_on": dep_id,
                        "message": f"Task {t['id']} starts {t['start']} before dependency {dep_id} finishes {dep['end']}.",
                    })

    if check_group_overlaps:
        by_group: dict[str, list[dict[str, Any]]] = {}
        for t in norm:
            if not t["milestone"]:
                by_group.setdefault(t["group"], []).append(t)
        for grp, items in by_group.items():
            ordered = sorted(items, key=lambda x: (x["start"], x["end"]))
            for i in range(len(ordered)):
                for j in range(i + 1, len(ordered)):
                    a, b = ordered[i], ordered[j]
                    if b["start"] <= a["end"]:
                        issues.append({
                            "severity": "warning",
                            "code": "group_overlap",
                            "group": grp,
                            "tasks": [a["id"], b["id"]],
                            "message": f"Tasks {a['id']} and {b['id']} overlap within group '{grp}'.",
                        })

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "task_count": len(norm),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def compute_summary(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall span, weighted completion, milestones, and group totals."""
    norm = _normalize_tasks(tasks)
    start_min = min(t["start"] for t in norm)
    end_max = max(t["end"] for t in norm)
    span_days = (end_max - start_min).days + 1
    weighted_sum = sum(t["duration_days"] * t["progress"] for t in norm)
    total_dur = sum(t["duration_days"] for t in norm)
    avg_progress = round(weighted_sum / total_dur, 2) if total_dur > 0 else round(sum(t["progress"] for t in norm) / len(norm), 2)

    groups: dict[str, dict[str, Any]] = {}
    for t in norm:
        g = groups.setdefault(t["group"], {"task_count": 0, "total_task_days": 0})
        g["task_count"] += 1
        g["total_task_days"] += t["duration_days"]
    milestones = [{"id": t["id"], "name": t["name"], "date": t["start"].isoformat()} for t in norm if t["milestone"]]
    return {
        "task_count": len(norm),
        "start": start_min.isoformat(),
        "end": end_max.isoformat(),
        "span_days": span_days,
        "weighted_progress": avg_progress,
        "milestone_count": len(milestones),
        "milestones": milestones,
        "groups": groups,
    }


def render_gantt_svg(
    tasks: list[dict[str, Any]],
    title: str = "Project Timeline",
    today: str | None = None,
    theme: str = "light",
    width: int = 860,
) -> dict[str, Any]:
    """Render an accessible dark/light SVG Gantt chart."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    w = max(480, min(2400, int(width)))
    norm = _normalize_tasks(tasks)
    start_min = min(t["start"] for t in norm)
    end_max = max(t["end"] for t in norm)
    total_days = max(1, (end_max - start_min).days + 1)

    groups: list[str] = []
    for t in norm:
        if t["group"] not in groups:
            groups.append(t["group"])
    group_colors = {g: th["palette"][i % len(th["palette"])] for i, g in enumerate(groups)}

    label_w = max(150, min(240, max(len(t["name"]) for t in norm) * 8 + 30))
    right_pad = 36
    top = 74
    row_h = 34
    chart_w = w - label_w - right_pad
    chart_h = len(norm) * row_h + 16
    h = top + chart_h + 32

    def x_for_day(day_offset: float) -> float:
        return label_w + (day_offset / total_days) * chart_w

    desc = f"Gantt chart with {len(norm)} tasks spanning {start_min.isoformat()} to {end_max.isoformat()}."
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-labelledby="gantt-title gantt-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="gantt-title">{_esc(title)}</title>',
        f'<desc id="gantt-desc">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="17" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="48" fill="{th["muted"]}" font-size="11.5">{start_min.isoformat()} -> {end_max.isoformat()} ({total_days} days)</text>',
        f'<rect x="{label_w}" y="{top}" width="{chart_w}" height="{chart_h}" fill="{th["panel"]}" stroke="{th["border"]}" stroke-width="1"/>',
    ]

    tick_count = min(total_days, 7)
    step = max(1, round(total_days / max(1, tick_count)))
    for d in range(0, total_days + 1, step):
        tx = x_for_day(min(d, total_days))
        parts.append(f'<line x1="{tx:.1f}" y1="{top}" x2="{tx:.1f}" y2="{top + chart_h}" stroke="{th["grid"]}" stroke-width="1"/>')
        lbl_date = (start_min + dt.timedelta(days=d)).strftime("%m-%d")
        parts.append(f'<text x="{tx:.1f}" y="{top - 8}" text-anchor="middle" fill="{th["muted"]}" font-size="10.5">{lbl_date}</text>')

    bar_anchors: dict[str, tuple[float, float, float]] = {}
    for idx, t in enumerate(norm):
        ry = top + 8 + idx * row_h
        cy = ry + row_h / 2.0
        parts.append(f'<text x="{label_w - 10}" y="{cy + 4:.1f}" text-anchor="end" fill="{th["text"]}" font-size="11.5">{_esc(t["name"])}</text>')
        col = group_colors[t["group"]]
        if t["milestone"]:
            mx = x_for_day((t["start"] - start_min).days + 0.5)
            bar_anchors[t["id"]] = (mx, mx, cy)
            tip = f"{t['name']} [Milestone] {t['start'].isoformat()}"
            pts = f"{mx:.1f},{cy - 8:.1f} {mx + 8:.1f},{cy:.1f} {mx:.1f},{cy + 8:.1f} {mx - 8:.1f},{cy:.1f}"
            parts.append(f'<polygon points="{pts}" fill="{col}" stroke="{th["bg"]}" stroke-width="1.2"><title>{_esc(tip)}</title></polygon>')
        else:
            x1 = x_for_day((t["start"] - start_min).days)
            x2 = x_for_day((t["end"] - start_min).days + 1)
            bw = max(6.0, x2 - x1)
            bh = 18.0
            by = cy - bh / 2.0
            bar_anchors[t["id"]] = (x1, x1 + bw, cy)
            tip = f"{t['name']} ({t['group']}): {t['start']} to {t['end']} | {t['progress']:.0f}%"
            parts.append(f'<rect x="{x1:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" fill="{col}" fill-opacity="0.32" stroke="{col}" stroke-width="1"><title>{_esc(tip)}</title></rect>')
            if t["progress"] > 0:
                pw = bw * (t["progress"] / 100.0)
                parts.append(f'<rect x="{x1:.1f}" y="{by:.1f}" width="{pw:.1f}" height="{bh:.1f}" rx="4" fill="{col}"/>')

    for t in norm:
        sx, _, sy = bar_anchors[t["id"]]
        for dep_id in t["depends_on"]:
            if dep_id in bar_anchors:
                _, dx, dy = bar_anchors[dep_id]
                mid_x = max(dx + 6.0, sx - 6.0)
                d = f"M {dx:.1f} {dy:.1f} L {mid_x:.1f} {dy:.1f} L {mid_x:.1f} {sy:.1f} L {sx:.1f} {sy:.1f}"
                parts.append(f'<path d="{d}" fill="none" stroke="{th["edge"]}" stroke-width="1.1" stroke-dasharray="3,2"/>')

    if today:
        td = _parse_date(today, "today")
        if start_min <= td <= end_max:
            tx = x_for_day((td - start_min).days + 0.5)
            parts.append(f'<line x1="{tx:.1f}" y1="{top - 4}" x2="{tx:.1f}" y2="{top + chart_h + 4}" stroke="{th["today"]}" stroke-width="1.6" stroke-dasharray="4,3"/>')
            parts.append(f'<text x="{tx:.1f}" y="{top + chart_h + 18}" text-anchor="middle" fill="{th["today"]}" font-size="10.5" font-weight="600">Today</text>')

    parts.append("</svg>")
    return {
        "width": w,
        "height": h,
        "theme": t_key,
        "task_count": len(norm),
        "span_days": total_days,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def shift_schedule(
    tasks: list[dict[str, Any]],
    delta_days: int,
    task_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Shift all or selected tasks by delta_days and return re-validation."""
    norm = _normalize_tasks(tasks)
    target = set(str(i) for i in task_ids) if task_ids else None
    delta = dt.timedelta(days=int(delta_days))
    shifted: list[dict[str, Any]] = []
    for t in norm:
        item = dict(t)
        if target is None or t["id"] in target:
            item["start"] = t["start"] + delta
            item["end"] = t["end"] + delta
        shifted.append(_serialize_task(item))
    return {
        "delta_days": int(delta_days),
        "tasks": shifted,
        "validation": validate_schedule(shifted),
    }


def export_schedule_csv(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Export schedule tasks as CSV text."""
    norm = _normalize_tasks(tasks)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "name", "group", "start", "end", "duration_days", "progress", "milestone", "depends_on"])
    for t in norm:
        writer.writerow([
            t["id"], t["name"], t["group"], t["start"].isoformat(), t["end"].isoformat(),
            t["duration_days"], f"{t['progress']:.0f}", t["milestone"], ";".join(t["depends_on"]),
        ])
    return {"row_count": len(norm), "csv": buf.getvalue()}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_schedule":
            res = validate_schedule(payload["tasks"], check_group_overlaps=bool(payload.get("check_group_overlaps", True)))
        elif name == "compute_summary":
            res = compute_summary(payload["tasks"])
        elif name == "render_gantt_svg":
            res = render_gantt_svg(
                payload["tasks"],
                title=str(payload.get("title", "Project Timeline")),
                today=payload.get("today"),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 860)),
            )
        elif name == "shift_schedule":
            res = shift_schedule(payload["tasks"], int(payload["delta_days"]), task_ids=payload.get("task_ids"))
        elif name == "export_schedule_csv":
            res = export_schedule_csv(payload["tasks"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Project timeline and Gantt SVG generator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
