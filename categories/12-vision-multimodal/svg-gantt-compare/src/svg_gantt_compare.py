"""Pure-stdlib baseline-vs-actual comparative schedule Gantt SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import date
from typing import Any

PLUGIN_ID = "superai-svg-gantt-compare"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "baseline": "#cbd5e1",
        "on_time": "#2563eb",
        "ahead": "#059669",
        "slipped": "#dc2626",
        "crit": "#d97706",
        "milestone": "#7c3aed",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "baseline": "#475569",
        "on_time": "#60a5fa",
        "ahead": "#34d399",
        "slipped": "#f87171",
        "crit": "#fbbf24",
        "milestone": "#c084fc",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_schedule_variance",
        "description": "Compare planned baseline vs actual task dates and compute slip deltas and status.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
    {
        "name": "detect_critical_slip",
        "description": "Identify critical-path tasks across depends_on links and cumulative slip risk.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
    {
        "name": "summarize_schedule_health",
        "description": "Compute adherence %, max slip, ahead/slipped counts, and schedule ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
    {
        "name": "render_gantt_compare_svg",
        "description": "Render an accessible dark/light baseline-vs-actual Gantt SVG with milestones and critical markers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "export_variance_markdown",
        "description": "Export schedule variance analysis as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _parse_pos(val: Any) -> tuple[float, bool]:
    """Parse numeric day offset or ISO YYYY-MM-DD date."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val), False
    if isinstance(val, str):
        s = val.strip()
        try:
            d = date.fromisoformat(s)
            return float(d.toordinal()), True
        except ValueError:
            return float(s), False
    raise ValueError(f"Invalid schedule coordinate: {val!r}")


def _normalize_tasks(tasks: list[Any]) -> tuple[list[dict[str, Any]], bool, float]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    raw_parsed: list[dict[str, Any]] = []
    any_date = False
    seen: set[str] = set()
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict):
            raise ValueError(f"tasks[{idx}] must be an object")
        tid = str(t.get("id") or f"T{idx + 1}").strip()
        if tid in seen:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen.add(tid)
        name = str(t.get("name") or tid).strip()
        ps, d1 = _parse_pos(t["plan_start"])
        pe, d2 = _parse_pos(t["plan_end"])
        as_, d3 = _parse_pos(t.get("actual_start", t["plan_start"]))
        ae, d4 = _parse_pos(t.get("actual_end", t["plan_end"]))
        any_date = any_date or d1 or d2 or d3 or d4
        if pe < ps or ae < as_:
            raise ValueError(f"Task {tid!r} end precedes start")
        deps = [str(x).strip() for x in (t.get("depends_on") or []) if str(x).strip()]
        is_ms = bool(t.get("milestone", pe == ps and ae == as_))
        raw_parsed.append({
            "id": tid,
            "name": name,
            "ps": ps,
            "pe": pe,
            "as": as_,
            "ae": ae,
            "deps": deps,
            "milestone": is_ms,
        })
    origin = min(min(x["ps"], x["as"]) for x in raw_parsed) if any_date else 0.0
    for x in raw_parsed:
        x["ps"] -= origin
        x["pe"] -= origin
        x["as"] -= origin
        x["ae"] -= origin
    return raw_parsed, any_date, origin


def compute_schedule_variance(tasks: list[Any]) -> dict[str, Any]:
    """Compare planned baseline vs actual task intervals and compute slip deltas."""
    norm, is_date, origin = _normalize_tasks(tasks)
    rows = []
    for x in norm:
        start_slip = x["as"] - x["ps"]
        finish_slip = x["ae"] - x["pe"]
        plan_dur = x["pe"] - x["ps"]
        actual_dur = x["ae"] - x["as"]
        if finish_slip > 0:
            status = "slipped"
        elif finish_slip < 0:
            status = "ahead"
        else:
            status = "on_time"
        rows.append({
            "id": x["id"],
            "name": x["name"],
            "plan_start": round(x["ps"], 2),
            "plan_end": round(x["pe"], 2),
            "actual_start": round(x["as"], 2),
            "actual_end": round(x["ae"], 2),
            "plan_duration": round(plan_dur, 2),
            "actual_duration": round(actual_dur, 2),
            "start_slip": round(start_slip, 2),
            "finish_slip": round(finish_slip, 2),
            "duration_delta": round(actual_dur - plan_dur, 2),
            "milestone": x["milestone"],
            "status": status,
            "depends_on": x["deps"],
        })
    return {"task_count": len(rows), "uses_dates": is_date, "origin_ordinal": int(origin), "tasks": rows}


def detect_critical_slip(tasks: list[Any]) -> dict[str, Any]:
    """Identify critical-path tasks using longest planned finish chain and slip impact."""
    var = compute_schedule_variance(tasks)
    tmap = {r["id"]: r for r in var["tasks"]}
    # Longest path ending at each task (break ties by downstream hop count so terminal milestones stay on the path)
    dp_len: dict[str, float] = {}
    dp_hops: dict[str, int] = {}
    pred: dict[str, str | None] = {}

    def _longest(tid: str, visiting: set[str]) -> tuple[float, int]:
        if tid in dp_len:
            return dp_len[tid], dp_hops[tid]
        if tid in visiting:
            raise ValueError(f"Cycle detected in depends_on involving {tid!r}")
        visiting.add(tid)
        task = tmap[tid]
        dur = max(0.0, task["plan_duration"])
        best_score = (0.0, 0)
        best_pid: str | None = None
        for dep in task["depends_on"]:
            if dep not in tmap:
                continue
            cand = _longest(dep, visiting)
            if cand >= best_score:
                best_score = cand
                best_pid = dep
        visiting.remove(tid)
        dp_len[tid] = best_score[0] + dur
        dp_hops[tid] = best_score[1] + 1
        pred[tid] = best_pid
        return dp_len[tid], dp_hops[tid]

    for tid in tmap:
        _longest(tid, set())

    end_node = max(tmap.keys(), key=lambda k: (dp_len[k], dp_hops[k], tmap[k]["actual_end"]))
    chain: list[str] = []
    cur: str | None = end_node
    while cur is not None:
        chain.append(cur)
        cur = pred[cur]
    chain.reverse()
    crit_set = set(chain)
    crit_slip = sum(max(0.0, tmap[tid]["finish_slip"]) for tid in chain)
    return {
        "critical_path": chain,
        "critical_count": len(chain),
        "critical_duration": round(dp_len[end_node], 2),
        "critical_slipped_tasks": [tid for tid in chain if tmap[tid]["finish_slip"] > 0],
        "cumulative_positive_slip": round(crit_slip, 2),
        "critical_set": sorted(crit_set),
    }


def summarize_schedule_health(tasks: list[Any]) -> dict[str, Any]:
    """Compute adherence %, max slip, status counts, and schedule ratio."""
    var = compute_schedule_variance(tasks)
    rows = var["tasks"]
    slipped = sum(1 for r in rows if r["status"] == "slipped")
    ahead = sum(1 for r in rows if r["status"] == "ahead")
    on_time = sum(1 for r in rows if r["status"] == "on_time")
    ms = [r for r in rows if r["milestone"]]
    ms_on_time = sum(1 for r in ms if r["finish_slip"] <= 0)
    plan_span = max(r["plan_end"] for r in rows) - min(r["plan_start"] for r in rows)
    act_span = max(r["actual_end"] for r in rows) - min(r["actual_start"] for r in rows)
    spi = round((plan_span / act_span), 4) if act_span > 0 else 1.0
    max_slip = max(r["finish_slip"] for r in rows)
    return {
        "task_count": len(rows),
        "on_time_count": on_time,
        "ahead_count": ahead,
        "slipped_count": slipped,
        "adherence_pct": round(((on_time + ahead) / len(rows)) * 100.0, 2),
        "milestone_count": len(ms),
        "milestone_adherence_pct": round((ms_on_time / len(ms)) * 100.0, 2) if ms else 100.0,
        "max_finish_slip": round(max_slip, 2),
        "plan_span": round(plan_span, 2),
        "actual_span": round(act_span, 2),
        "schedule_ratio": spi,
    }


def export_variance_markdown(tasks: list[Any]) -> dict[str, Any]:
    """Export schedule variance rows as a Markdown table."""
    var = compute_schedule_variance(tasks)
    crit = set(detect_critical_slip(tasks)["critical_path"])
    lines = ["| Task | Plan | Actual | Slip | Status | Critical |", "| --- | --- | --- | ---: | --- | --- |"]
    for r in var["tasks"]:
        slip_s = f"+{r['finish_slip']:g}" if r["finish_slip"] > 0 else f"{r['finish_slip']:g}"
        c_flag = "yes" if r["id"] in crit else "no"
        lines.append(f"| {r['name']} | {r['plan_start']:g}–{r['plan_end']:g} | {r['actual_start']:g}–{r['actual_end']:g} | {slip_s} | {r['status']} | {c_flag} |")
    return {"task_count": var["task_count"], "markdown": "\n".join(lines)}


def render_gantt_compare_svg(
    tasks: list[Any],
    title: str = "Schedule Baseline vs Actual",
    theme: str = "light",
    width: int = 760,
    height: int = 400,
) -> dict[str, Any]:
    """Render an accessible dark/light baseline-vs-actual comparative Gantt SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    var = compute_schedule_variance(tasks)
    crit = set(detect_critical_slip(tasks)["critical_path"])
    health = summarize_schedule_health(tasks)
    rows = var["tasks"]

    w = max(480, int(width))
    left, right, top, bottom = 148.0, 68.0, 68.0, 48.0
    row_h = max(30.0, min(46.0, (max(260, int(height)) - top - bottom) / len(rows)))
    h = int(top + row_h * len(rows) + bottom)
    plot_w = w - left - right

    min_t = min(min(r["plan_start"], r["actual_start"]) for r in rows)
    max_t = max(max(r["plan_end"], r["actual_end"]) for r in rows)
    span = max(1.0, max_t - min_t)

    def tx(v: float) -> float:
        return left + ((v - min_t) / span) * plot_w

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="gc-title gc-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="gc-title">{_esc(title)}</title>',
        f'<desc id="gc-desc">Baseline vs actual Gantt for {len(rows)} tasks; adherence {health["adherence_pct"]}%, max slip {health["max_finish_slip"]}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{len(rows)} tasks | adherence: {health["adherence_pct"]:.1f}% | slipped: {health["slipped_count"]} | max slip: {health["max_finish_slip"]:+g}</text>',
    ]

    # Time axis gridlines
    for ti in range(6):
        tv = min_t + (ti / 5.0) * span
        gx = tx(tv)
        parts.append(f'<line x1="{gx:.1f}" y1="{top - 8:.1f}" x2="{gx:.1f}" y2="{top + row_h * len(rows):.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{top - 13:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">D{tv:g}</text>')

    for idx, r in enumerate(rows):
        yc = top + (idx + 0.5) * row_h
        is_crit = r["id"] in crit
        bar_col = th[r["status"]]
        name_lbl = r["name"] if len(r["name"]) <= 18 else r["name"][:17] + "…"
        prefix = "★ " if is_crit else ""
        parts.append(f'<text x="{left - 10:.1f}" y="{yc + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="{"700" if is_crit else "500"}">{_esc(prefix + name_lbl)}</text>')

        if r["milestone"]:
            px_m, ax_m = tx(r["plan_end"]), tx(r["actual_end"])
            tip = f"{r['name']} milestone: plan D{r['plan_end']:g}, actual D{r['actual_end']:g} (slip {r['finish_slip']:+g})"
            parts.append(f'<polygon points="{px_m:.1f},{yc - 8:.1f} {px_m + 8:.1f},{yc:.1f} {px_m:.1f},{yc + 8:.1f} {px_m - 8:.1f},{yc:.1f}" fill="{th["baseline"]}" fill-opacity="0.7"/>')
            parts.append(f'<polygon points="{ax_m:.1f},{yc - 7:.1f} {ax_m + 7:.1f},{yc:.1f} {ax_m:.1f},{yc + 7:.1f} {ax_m - 7:.1f},{yc:.1f}" fill="{th["milestone"]}" stroke="{th["crit"] if is_crit else th["bg"]}" stroke-width="1.4"><title>{_esc(tip)}</title></polygon>')
            end_x = max(px_m, ax_m) + 10
        else:
            bx1, bx2 = tx(r["plan_start"]), tx(r["plan_end"])
            ax1, ax2 = tx(r["actual_start"]), tx(r["actual_end"])
            bw = max(4.0, bx2 - bx1)
            aw = max(4.0, ax2 - ax1)
            tip = f"{r['name']}: plan {r['plan_start']:g}–{r['plan_end']:g}, actual {r['actual_start']:g}–{r['actual_end']:g} (slip {r['finish_slip']:+g})"
            parts.append(f'<rect x="{bx1:.1f}" y="{yc - 10:.1f}" width="{bw:.1f}" height="8" rx="2" fill="{th["baseline"]}"><title>Baseline: {_esc(r["name"])}</title></rect>')
            stroke_attr = f' stroke="{th["crit"]}" stroke-width="1.5"' if is_crit else ""
            parts.append(f'<rect x="{ax1:.1f}" y="{yc + 1:.1f}" width="{aw:.1f}" height="10" rx="2" fill="{bar_col}"{stroke_attr}><title>{_esc(tip)}</title></rect>')
            end_x = max(bx2, ax2) + 6

        if r["finish_slip"] != 0:
            s_lbl = f"{r['finish_slip']:+g}d"
            s_col = th["slipped"] if r["finish_slip"] > 0 else th["ahead"]
            parts.append(f'<text x="{end_x:.1f}" y="{yc + 8:.1f}" fill="{s_col}" font-size="9.5" font-weight="600">{_esc(s_lbl)}</text>')

    # Legend
    ly = h - 18.0
    for lx, col, txt in ((20, th["baseline"], "Baseline"), (96, th["on_time"], "On time"), (168, th["ahead"], "Ahead"), (230, th["slipped"], "Slipped"), (298, th["crit"], "Critical ★")):
        parts.append(f'<rect x="{lx}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 14}" y="{ly:.1f}" fill="{th["text"]}" font-size="9.5">{txt}</text>')
    parts.append("</svg>")
    return {
        "task_count": len(rows),
        "critical_count": len(crit),
        "adherence_pct": health["adherence_pct"],
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_schedule_variance":
            res = compute_schedule_variance(payload["tasks"])
        elif name == "detect_critical_slip":
            res = detect_critical_slip(payload["tasks"])
        elif name == "summarize_schedule_health":
            res = summarize_schedule_health(payload["tasks"])
        elif name == "render_gantt_compare_svg":
            res = render_gantt_compare_svg(
                payload["tasks"],
                title=str(payload.get("title", "Schedule Baseline vs Actual")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)), height=int(payload.get("height", 400)),
            )
        elif name == "export_variance_markdown":
            res = export_variance_markdown(payload["tasks"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Baseline vs actual Gantt SVG generator")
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
