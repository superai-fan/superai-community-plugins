"""Milestone & Dependency Gantt SVG Renderer (项目里程碑与甘特图纯 SVG 渲染器).

Pure Python 3.12 standard-library plugin providing:
- Task DAG validation (duplicate IDs, negative durations, dangling deps, cycles)
- Critical Path Method (CPM) scheduling with ES/EF/LS/LF and total slack
- Zero-CDN pure-SVG Gantt chart rendering with milestones, progress, and light/dark themes
- Mermaid gantt chart markup generation
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from datetime import date, timedelta
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-gantt-timeline-svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "grid": "#e2e8f0",
        "bar": "#2563eb",
        "bar_prog": "#1d4ed8",
        "critical": "#dc2626",
        "critical_prog": "#991b1b",
        "milestone": "#0f766e",
        "link": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "grid": "#1e293b",
        "bar": "#38bdf8",
        "bar_prog": "#0284c7",
        "critical": "#f87171",
        "critical_prog": "#ef4444",
        "milestone": "#2dd4bf",
        "link": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_project_plan",
        "description": "Validate task IDs, durations, dependencies, and cycles in a project plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "compute_cpm_schedule",
        "description": "Compute Critical Path Method (CPM) start/finish, slack, and critical path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "render_gantt_svg",
        "description": "Render a zero-CDN pure-SVG Gantt chart with dependencies and milestones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Project Timeline"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "width": {"type": "integer", "default": 860},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "render_gantt_mermaid",
        "description": "Render a Mermaid gantt diagram from task schedules and a start date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Project Timeline"},
                "start_date": {"type": "string", "default": "2026-12-26"},
            },
            "required": ["tasks"],
        },
    },
]


def _topo_sort(task_ids: list[str], deps_map: dict[str, list[str]]) -> tuple[list[str], bool]:
    indeg: dict[str, int] = {tid: 0 for tid in task_ids}
    adj: dict[str, list[str]] = defaultdict(list)
    valid_set = set(task_ids)
    for tid in task_ids:
        for d in deps_map.get(tid, []):
            if d in valid_set:
                adj[d].append(tid)
                indeg[tid] += 1

    q = deque(tid for tid in task_ids if indeg[tid] == 0)
    order: list[str] = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in adj.get(u, []):
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return order, len(order) != len(task_ids)


def validate_project_plan(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate task list for duplicate IDs, negative durations, dangling deps, and cycles."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")

    errors: list[str] = []
    seen: set[str] = set()
    deps_map: dict[str, list[str]] = {}
    task_ids: list[str] = []

    for idx, t in enumerate(tasks, start=1):
        tid = str(t.get("id", "")).strip()
        if not tid:
            errors.append(f"Task #{idx} is missing 'id'.")
            continue
        if tid in seen:
            errors.append(f"Duplicate task id '{tid}'.")
            continue
        seen.add(tid)
        task_ids.append(tid)
        dur = float(t.get("duration_days", 0.0 if t.get("milestone") else 1.0))
        if dur < 0:
            errors.append(f"Task '{tid}' has negative duration {dur}.")
        deps_map[tid] = [str(d).strip() for d in (t.get("depends_on") or []) if str(d).strip()]

    for tid in task_ids:
        for d in deps_map[tid]:
            if d == tid:
                errors.append(f"Task '{tid}' depends on itself.")
            elif d not in seen:
                errors.append(f"Task '{tid}' depends on unknown task '{d}'.")

    _, has_cycle = _topo_sort(task_ids, deps_map)
    if has_cycle:
        errors.append("Dependency graph contains a cycle.")

    return {
        "valid": len(errors) == 0,
        "task_count": len(task_ids),
        "has_cycle": has_cycle,
        "error_count": len(errors),
        "errors": errors,
    }


def compute_cpm_schedule(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Critical Path Method (CPM) schedule, slack, and critical-path tasks."""
    validation = validate_project_plan(tasks)
    if not validation["valid"]:
        raise ValueError("Invalid project plan: " + "; ".join(validation["errors"]))

    by_id: dict[str, dict[str, Any]] = {}
    deps_map: dict[str, list[str]] = {}
    succ_map: dict[str, list[str]] = defaultdict(list)
    task_ids: list[str] = []

    for t in tasks:
        tid = str(t["id"]).strip()
        is_ms = bool(t.get("milestone", False))
        dur = 0.0 if is_ms else float(t.get("duration_days", 1.0))
        deps = [str(d).strip() for d in (t.get("depends_on") or []) if str(d).strip()]
        by_id[tid] = {
            "id": tid,
            "name": str(t.get("name", tid)).strip(),
            "duration_days": dur,
            "milestone": is_ms,
            "owner": str(t.get("owner", "")).strip(),
            "progress": max(0.0, min(100.0, float(t.get("progress", 0.0)))),
            "depends_on": deps,
        }
        deps_map[tid] = deps
        task_ids.append(tid)
        for d in deps:
            succ_map[d].append(tid)

    order, _ = _topo_sort(task_ids, deps_map)
    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    for tid in order:
        start = max((ef[d] for d in deps_map[tid]), default=0.0)
        es[tid] = start
        ef[tid] = start + by_id[tid]["duration_days"]

    total_days = max(ef.values()) if ef else 0.0
    ls: dict[str, float] = {}
    lf: dict[str, float] = {}
    for tid in reversed(order):
        finish = min((ls[s] for s in succ_map.get(tid, [])), default=total_days)
        lf[tid] = finish
        ls[tid] = finish - by_id[tid]["duration_days"]

    scheduled: list[dict[str, Any]] = []
    critical_path: list[str] = []
    for tid in order:
        slack = round(ls[tid] - es[tid], 4)
        is_crit = abs(slack) < 1e-6
        if is_crit:
            critical_path.append(tid)
        entry = dict(by_id[tid])
        entry.update(
            {
                "earliest_start": round(es[tid], 2),
                "earliest_finish": round(ef[tid], 2),
                "latest_start": round(ls[tid], 2),
                "latest_finish": round(lf[tid], 2),
                "slack_days": round(slack, 2),
                "critical": is_crit,
            }
        )
        scheduled.append(entry)

    return {
        "task_count": len(scheduled),
        "total_duration_days": round(total_days, 2),
        "critical_path": critical_path,
        "schedule": scheduled,
    }


def render_gantt_svg(
    tasks: list[dict[str, Any]],
    title: str = "Project Timeline",
    theme: str = "light",
    width: int = 860,
) -> dict[str, Any]:
    """Render a zero-CDN pure-SVG Gantt chart with milestones and dependency lines."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    cpm = compute_cpm_schedule(tasks)
    sched = cpm["schedule"]
    total_days = max(1.0, cpm["total_duration_days"])

    pad_left = 200
    pad_right = 34
    pad_top = 74
    row_h = 34
    pad_bottom = 44
    chart_w = max(200, width - pad_left - pad_right)
    svg_h = pad_top + len(sched) * row_h + pad_bottom
    day_px = chart_w / total_days

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {svg_h}" width="{width}" height="{svg_h}" '
        f'role="img" aria-label="{html.escape(title)}" font-family="Segoe UI, PingFang SC, sans-serif">',
        f"<title>{html.escape(title)}</title>",
        f'<rect width="{width}" height="{svg_h}" rx="8" fill="{pal["bg"]}"/>',
        f'<text x="20" y="34" font-size="18" font-weight="700" fill="{pal["text"]}">{html.escape(title)}</text>',
        f'<text x="20" y="54" font-size="11.5" fill="{pal["muted"]}">Total: {cpm["total_duration_days"]:g} days · Critical Path: {len(cpm["critical_path"])} tasks</text>',
    ]

    # Timeline grid ticks
    step = 1
    if total_days > 40:
        step = 10
    elif total_days > 20:
        step = 5
    elif total_days > 10:
        step = 2

    d = 0
    while d <= int(total_days) + 1:
        if d > total_days + 0.01:
            break
        gx = pad_left + d * day_px
        parts.append(f'<line x1="{gx:.1f}" y1="{pad_top - 6}" x2="{gx:.1f}" y2="{pad_top + len(sched) * row_h}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{gx:.1f}" y="{pad_top - 12}" text-anchor="middle" font-size="10" fill="{pal["muted"]}">D{d}</text>')
        d += step

    row_pos: dict[str, tuple[float, float, float]] = {}
    for idx, t in enumerate(sched):
        cy = pad_top + idx * row_h + row_h / 2
        x1 = pad_left + t["earliest_start"] * day_px
        x2 = pad_left + t["earliest_finish"] * day_px
        row_pos[t["id"]] = (x1, x2, cy)

    # Dependency connectors
    for t in sched:
        tx1, _, ty = row_pos[t["id"]]
        for dep_id in t["depends_on"]:
            if dep_id not in row_pos:
                continue
            _, dx2, dy = row_pos[dep_id]
            parts.append(
                f'<path d="M {dx2:.1f} {dy:.1f} L {tx1 - 6:.1f} {dy:.1f} L {tx1 - 6:.1f} {ty:.1f} L {tx1:.1f} {ty:.1f}" '
                f'fill="none" stroke="{pal["link"]}" stroke-width="1.2" opacity="0.65"/>'
            )

    for idx, t in enumerate(sched):
        x1, x2, cy = row_pos[t["id"]]
        parts.append(f'<text x="{pad_left - 12}" y="{cy + 4:.1f}" text-anchor="end" font-size="11.5" fill="{pal["text"]}">{html.escape(t["name"][:24])}</text>')
        if t["milestone"]:
            parts.append(
                f'<polygon points="{x1:.1f},{cy - 9:.1f} {x1 + 9:.1f},{cy:.1f} {x1:.1f},{cy + 9:.1f} {x1 - 9:.1f},{cy:.1f}" '
                f'fill="{pal["milestone"]}"/>'
            )
        else:
            bw = max(6.0, x2 - x1)
            fill = pal["critical"] if t["critical"] else pal["bar"]
            prog_fill = pal["critical_prog"] if t["critical"] else pal["bar_prog"]
            parts.append(f'<rect x="{x1:.1f}" y="{cy - 9:.1f}" width="{bw:.1f}" height="18" rx="4" fill="{fill}" fill-opacity="0.82"/>')
            if t["progress"] > 0:
                pw = bw * (t["progress"] / 100.0)
                parts.append(f'<rect x="{x1:.1f}" y="{cy - 9:.1f}" width="{pw:.1f}" height="18" rx="4" fill="{prog_fill}"/>')
            parts.append(f'<text x="{x1 + bw + 5:.1f}" y="{cy + 3.5:.1f}" font-size="9.5" fill="{pal["muted"]}">{t["duration_days"]:g}d</text>')

    # Legend
    ly = svg_h - 16
    parts.append(f'<rect x="{pad_left}" y="{ly - 9}" width="12" height="10" rx="2" fill="{pal["bar"]}"/>')
    parts.append(f'<text x="{pad_left + 16}" y="{ly}" font-size="10.5" fill="{pal["muted"]}">Standard</text>')
    parts.append(f'<rect x="{pad_left + 86}" y="{ly - 9}" width="12" height="10" rx="2" fill="{pal["critical"]}"/>')
    parts.append(f'<text x="{pad_left + 102}" y="{ly}" font-size="10.5" fill="{pal["muted"]}">Critical Path</text>')
    parts.append(f'<polygon points="{pad_left + 196},{ly - 10} {pad_left + 202},{ly - 4} {pad_left + 196},{ly + 2} {pad_left + 190},{ly - 4}" fill="{pal["milestone"]}"/>')
    parts.append(f'<text x="{pad_left + 208}" y="{ly}" font-size="10.5" fill="{pal["muted"]}">Milestone</text>')
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "theme": theme,
        "total_duration_days": cpm["total_duration_days"],
        "critical_path": cpm["critical_path"],
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def render_gantt_mermaid(
    tasks: list[dict[str, Any]],
    title: str = "Project Timeline",
    start_date: str = "2026-12-26",
) -> dict[str, Any]:
    """Render scheduled tasks as a Mermaid gantt chart."""
    cpm = compute_cpm_schedule(tasks)
    base_d = date.fromisoformat(start_date)
    lines = ["gantt", f"  title {title}", "  dateFormat YYYY-MM-DD", "  section Schedule"]
    for t in cpm["schedule"]:
        s_date = base_d + timedelta(days=int(round(t["earliest_start"])))
        tag = "milestone, " if t["milestone"] else ("crit, " if t["critical"] else "")
        dur = "0d" if t["milestone"] else f"{max(1, int(round(t['duration_days'])))}d"
        lines.append(f"  {t['name']} :{tag}{t['id']}, {s_date.isoformat()}, {dur}")
    return {"total_duration_days": cpm["total_duration_days"], "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_project_plan":
        return validate_project_plan(tasks=args.get("tasks", []))
    if name == "compute_cpm_schedule":
        return compute_cpm_schedule(tasks=args.get("tasks", []))
    if name == "render_gantt_svg":
        return render_gantt_svg(
            tasks=args.get("tasks", []),
            title=args.get("title", "Project Timeline"),
            theme=args.get("theme", "light"),
            width=int(args.get("width", 860)),
        )
    if name == "render_gantt_mermaid":
        return render_gantt_mermaid(
            tasks=args.get("tasks", []),
            title=args.get("title", "Project Timeline"),
            start_date=args.get("start_date", "2026-12-26"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Milestone & Dependency Gantt SVG Renderer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
