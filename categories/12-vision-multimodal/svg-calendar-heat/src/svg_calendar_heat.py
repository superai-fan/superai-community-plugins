"""Pure-stdlib contribution-grid activity calendar heatmap SVG generator."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-calendar-heat"
_SVG_NS = "http://www.w3.org/2000/svg"
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

_RAMPS: dict[str, dict[str, list[str]]] = {
    "green": {
        "light": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "dark": ["#1e293b", "#064e3b", "#047857", "#10b981", "#6ee7b7"],
    },
    "blue": {
        "light": ["#ebedf0", "#bfdbfe", "#60a5fa", "#2563eb", "#1e3a8a"],
        "dark": ["#1e293b", "#1e3a8a", "#1d4ed8", "#3b82f6", "#93c5fd"],
    },
    "amber": {
        "light": ["#ebedf0", "#fde68a", "#fbbf24", "#d97706", "#92400e"],
        "dark": ["#1e293b", "#78350f", "#b45309", "#f59e0b", "#fcd34d"],
    },
    "purple": {
        "light": ["#ebedf0", "#ddd6fe", "#a78bfa", "#7c3aed", "#4c1d95"],
        "dark": ["#1e293b", "#4c1d95", "#6d28d9", "#8b5cf6", "#c4b5fd"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_activity_stats",
        "description": "Compute total count, active days, longest/current streaks, busiest date, and weekday averages.",
        "inputSchema": {
            "type": "object",
            "properties": {"data": {"type": "object"}},
            "required": ["data"],
        },
    },
    {
        "name": "bucket_activity_levels",
        "description": "Bin daily counts into discrete intensity levels 0-4 via quantile or linear method.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "object"},
                "method": {"type": "string", "enum": ["quantile", "linear"]},
            },
            "required": ["data"],
        },
    },
    {
        "name": "render_calendar_svg",
        "description": "Render an accessible dark/light contribution-grid calendar heatmap SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "object"},
                "title": {"type": "string"},
                "palette": {"type": "string", "enum": list(_RAMPS)},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "cell_size": {"type": "integer"},
                "method": {"type": "string", "enum": ["quantile", "linear"]},
            },
            "required": ["data"],
        },
    },
    {
        "name": "compare_periods",
        "description": "Compare two activity date maps for volume, active days, and streak deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "period_a": {"type": "object"},
                "period_b": {"type": "object"},
            },
            "required": ["period_a", "period_b"],
        },
    },
    {
        "name": "find_peak_weeks",
        "description": "Rank top-K highest-activity ISO weeks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "object"},
                "top_k": {"type": "integer"},
            },
            "required": ["data"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _parse_data(data: dict[str, Any]) -> dict[dt.date, int]:
    if not isinstance(data, dict) or not data:
        raise ValueError("data must be a non-empty object mapping ISO date -> non-negative count")
    out: dict[dt.date, int] = {}
    for k, v in data.items():
        try:
            d = dt.date.fromisoformat(str(k).strip()[:10])
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date key: {k!r}") from exc
        if isinstance(v, bool):
            raise ValueError(f"Count for {k!r} must be numeric")
        cnt = int(v)
        if cnt < 0:
            raise ValueError(f"Count for {k!r} must be non-negative")
        out[d] = out.get(d, 0) + cnt
    return out


def compute_activity_stats(data: dict[str, Any]) -> dict[str, Any]:
    """Compute activity totals, streaks, busiest day, and weekday averages."""
    parsed = _parse_data(data)
    dates = sorted(parsed)
    start, end = dates[0], dates[-1]
    total = sum(parsed.values())
    active_days = sum(1 for v in parsed.values() if v > 0)
    longest = 0
    current = 0
    cur_date = start
    wd_totals = [0] * 7
    wd_counts = [0] * 7
    while cur_date <= end:
        val = parsed.get(cur_date, 0)
        wd = cur_date.weekday()
        wd_totals[wd] += val
        wd_counts[wd] += 1
        if val > 0:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
        cur_date += dt.timedelta(days=1)

    busiest_d, busiest_v = max(parsed.items(), key=lambda kv: (kv[1], kv[0]))
    wd_avg = {
        _WEEKDAYS[i]: round(wd_totals[i] / max(1, wd_counts[i]), 3)
        for i in range(7)
    }
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "span_days": (end - start).days + 1,
        "total_count": total,
        "active_days": active_days,
        "longest_streak": longest,
        "current_streak": current,
        "busiest_date": busiest_d.isoformat(),
        "busiest_count": busiest_v,
        "weekday_avg": wd_avg,
    }


def bucket_activity_levels(data: dict[str, Any], method: str = "quantile") -> dict[str, Any]:
    """Bin daily counts into discrete intensity levels 0-4."""
    if method not in ("quantile", "linear"):
        raise ValueError("method must be 'quantile' or 'linear'")
    parsed = _parse_data(data)
    positives = sorted(v for v in parsed.values() if v > 0)
    if not positives:
        return {"method": method, "thresholds": [0, 0, 0], "levels": {d.isoformat(): 0 for d in sorted(parsed)}}

    if method == "quantile":
        def q(f: float) -> int:
            idx = min(len(positives) - 1, int(math.floor(f * (len(positives) - 1))))
            return positives[idx]
        t1, t2, t3 = q(0.25), q(0.50), q(0.75)
    else:
        mx = positives[-1]
        t1, t2, t3 = mx * 0.25, mx * 0.50, mx * 0.75

    levels: dict[str, int] = {}
    for d in sorted(parsed):
        v = parsed[d]
        if v <= 0:
            lvl = 0
        elif v <= t1:
            lvl = 1
        elif v <= t2:
            lvl = 2
        elif v <= t3:
            lvl = 3
        else:
            lvl = 4
        levels[d.isoformat()] = lvl
    return {"method": method, "thresholds": [round(t1, 2), round(t2, 2), round(t3, 2)], "levels": levels}


def compare_periods(period_a: dict[str, Any], period_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two activity date maps."""
    sa = compute_activity_stats(period_a)
    sb = compute_activity_stats(period_b)
    delta = sb["total_count"] - sa["total_count"]
    delta_pct = round((delta / max(1, sa["total_count"])) * 100.0, 2) if sa["total_count"] > 0 else 0.0
    return {
        "period_a_total": sa["total_count"],
        "period_b_total": sb["total_count"],
        "delta_count": delta,
        "delta_pct": delta_pct,
        "active_days_delta": sb["active_days"] - sa["active_days"],
        "longest_streak_delta": sb["longest_streak"] - sa["longest_streak"],
    }


def find_peak_weeks(data: dict[str, Any], top_k: int = 5) -> dict[str, Any]:
    """Rank top-K highest-activity ISO weeks."""
    parsed = _parse_data(data)
    by_week: dict[str, int] = {}
    for d, cnt in parsed.items():
        iso_y, iso_w, _ = d.isocalendar()
        wk = f"{iso_y}-W{iso_w:02d}"
        by_week[wk] = by_week.get(wk, 0) + cnt
    ranked = sorted(by_week.items(), key=lambda kv: (-kv[1], kv[0]))[:max(1, int(top_k))]
    return {"week_count": len(by_week), "peak_weeks": [{"week": w, "count": c} for w, c in ranked]}


def render_calendar_svg(
    data: dict[str, Any],
    title: str = "Activity Heatmap",
    palette: str = "green",
    theme: str = "light",
    cell_size: int = 14,
    method: str = "quantile",
) -> dict[str, Any]:
    """Render an accessible dark/light contribution-grid calendar heatmap SVG."""
    if palette not in _RAMPS:
        raise ValueError(f"palette must be one of {list(_RAMPS)}")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    parsed = _parse_data(data)
    stats = compute_activity_stats(data)
    binned = bucket_activity_levels(data, method=method)["levels"]
    ramp = _RAMPS[palette][theme]

    start_d = min(parsed)
    end_d = max(parsed)
    grid_start = start_d - dt.timedelta(days=start_d.weekday())
    grid_end = end_d + dt.timedelta(days=(6 - end_d.weekday()))
    weeks = ((grid_end - grid_start).days // 7) + 1

    cs = max(8, min(28, int(cell_size)))
    gap = 3
    step = cs + gap
    left, top = 42, 62
    w = left + weeks * step + 24
    h = top + 7 * step + 34
    bg = "#ffffff" if theme == "light" else "#0f172a"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ch-title ch-desc" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title id="ch-title">{_esc(title)}</title>',
        f'<desc id="ch-desc">{stats["total_count"]} total events across {stats["active_days"]} active days.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="16" y="26" fill="{txt}" font-size="15" font-weight="700">{_esc(title)}</text>',
        f'<text x="16" y="42" fill="{muted}" font-size="10.5">{stats["total_count"]} events | {stats["active_days"]} active days | max streak {stats["longest_streak"]}d</text>',
    ]
    for r_i, wlbl in enumerate(("Mon", "", "Wed", "", "Fri", "", "Sun")):
        if wlbl:
            parts.append(f'<text x="{left - 6}" y="{top + r_i * step + cs - 2}" text-anchor="end" fill="{muted}" font-size="9.5">{wlbl}</text>')

    prev_month = -1
    for wi in range(weeks):
        col_d = grid_start + dt.timedelta(days=wi * 7)
        if col_d.month != prev_month and col_d >= start_d - dt.timedelta(days=6):
            prev_month = col_d.month
            parts.append(f'<text x="{left + wi * step}" y="{top - 6}" fill="{muted}" font-size="9.5">{col_d.strftime("%b")}</text>')
        for di in range(7):
            d = col_d + dt.timedelta(days=di)
            iso = d.isoformat()
            cnt = parsed.get(d, 0)
            lvl = binned.get(iso, 0)
            x = left + wi * step
            y = top + di * step
            tip = f"{iso}: {cnt}"
            parts.append(f'<rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="2.5" fill="{ramp[lvl]}"><title>{_esc(tip)}</title></rect>')

    ly = top + 7 * step + 12
    lx = w - 24 - 5 * (cs + 2) - 56
    parts.append(f'<text x="{lx}" y="{ly + cs - 2}" fill="{muted}" font-size="9.5">Less</text>')
    lx += 28
    for lvl in range(5):
        parts.append(f'<rect x="{lx + lvl * (cs + 2)}" y="{ly}" width="{cs}" height="{cs}" rx="2" fill="{ramp[lvl]}"/>')
    parts.append(f'<text x="{lx + 5 * (cs + 2) + 4}" y="{ly + cs - 2}" fill="{muted}" font-size="9.5">More</text>')
    parts.append("</svg>")
    return {
        "weeks": weeks,
        "total_count": stats["total_count"],
        "active_days": stats["active_days"],
        "width": w,
        "height": h,
        "theme": theme,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_activity_stats":
            res = compute_activity_stats(payload["data"])
        elif name == "bucket_activity_levels":
            res = bucket_activity_levels(payload["data"], method=str(payload.get("method", "quantile")))
        elif name == "render_calendar_svg":
            res = render_calendar_svg(
                payload["data"],
                title=str(payload.get("title", "Activity Heatmap")),
                palette=str(payload.get("palette", "green")),
                theme=str(payload.get("theme", "light")),
                cell_size=int(payload.get("cell_size", 14)),
                method=str(payload.get("method", "quantile")),
            )
        elif name == "compare_periods":
            res = compare_periods(payload["period_a"], payload["period_b"])
        elif name == "find_peak_weeks":
            res = find_peak_weeks(payload["data"], top_k=int(payload.get("top_k", 5)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Activity calendar heatmap SVG generator")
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
