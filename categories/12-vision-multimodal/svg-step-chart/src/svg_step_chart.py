"""Pure-stdlib step-line / stairstep KPI and SLA state-transition SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-step-chart"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "line": "#2563eb",
        "area": "#2563eb",
        "threshold": "#d97706",
        "outage": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "line": "#60a5fa",
        "area": "#60a5fa",
        "threshold": "#fbbf24",
        "outage": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_step_segments",
        "description": "Convert (t, value) points into stairstep segments for after, before, or mid modes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "mode": {"type": "string", "enum": ["after", "before", "mid"]},
            },
            "required": ["points"],
        },
    },
    {
        "name": "detect_threshold_breaches",
        "description": "Find contiguous SLA breach intervals below (or above) a threshold and availability %.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "threshold": {"type": "number"},
                "breach_below": {"type": "boolean"},
            },
            "required": ["points", "threshold"],
        },
    },
    {
        "name": "summarize_state_durations",
        "description": "Compute time spent in each discrete state level and transition count.",
        "inputSchema": {
            "type": "object",
            "properties": {"points": {"type": "array"}},
            "required": ["points"],
        },
    },
    {
        "name": "render_step_svg",
        "description": "Render an accessible dark/light step-line SVG with threshold line and outage shading.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "mode": {"type": "string", "enum": ["after", "before", "mid"]},
                "threshold": {"type": "number"},
                "breach_below": {"type": "boolean"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "export_step_markdown",
        "description": "Export state duration distribution as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"points": {"type": "array"}},
            "required": ["points"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_points(points: list[Any]) -> list[tuple[float, float, str]]:
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("points must contain at least 2 [t, value] entries")
    out: list[tuple[float, float, str]] = []
    for idx, raw in enumerate(points):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            t, v = float(raw[0]), float(raw[1])
            lbl = str(raw[2]) if len(raw) >= 3 else f"t={_fmt_num(t)}"
        elif isinstance(raw, dict) and "t" in raw and "value" in raw:
            t, v = float(raw["t"]), float(raw["value"])
            lbl = str(raw.get("label") or f"t={_fmt_num(t)}")
        else:
            raise ValueError(f"points[{idx}] must be [t, value] or object with t/value")
        if not (math.isfinite(t) and math.isfinite(v)):
            raise ValueError(f"points[{idx}] contains non-finite values")
        out.append((t, v, lbl))
    out.sort(key=lambda item: item[0])
    if out[-1][0] <= out[0][0]:
        raise ValueError("points must span a positive time interval")
    return out


def compute_step_segments(points: list[Any], mode: str = "after") -> dict[str, Any]:
    """Build stairstep path vertices and time-weighted summary stats."""
    m_key = (mode or "after").strip().lower()
    if m_key not in {"after", "before", "mid"}:
        raise ValueError("mode must be 'after', 'before', or 'mid'")
    pts = _normalize_points(points)
    verts: list[dict[str, float]] = [{"t": pts[0][0], "v": pts[0][1]}]
    weighted_sum = 0.0
    total_dt = 0.0
    total_var = 0.0

    for i in range(len(pts) - 1):
        t0, v0, _ = pts[i]
        t1, v1, _ = pts[i + 1]
        dt = t1 - t0
        total_dt += dt
        total_var += abs(v1 - v0)
        if m_key == "after":
            verts.append({"t": t1, "v": v0})
            verts.append({"t": t1, "v": v1})
            weighted_sum += v0 * dt
        elif m_key == "before":
            verts.append({"t": t0, "v": v1})
            verts.append({"t": t1, "v": v1})
            weighted_sum += v1 * dt
        else:
            tm = 0.5 * (t0 + t1)
            verts.append({"t": tm, "v": v0})
            verts.append({"t": tm, "v": v1})
            verts.append({"t": t1, "v": v1})
            weighted_sum += 0.5 * (v0 + v1) * dt

    tw_mean = weighted_sum / total_dt if total_dt > 0 else pts[0][1]
    return {
        "mode": m_key,
        "point_count": len(pts),
        "total_duration": round(total_dt, 4),
        "time_weighted_mean": round(tw_mean, 4),
        "total_variation": round(total_var, 4),
        "vertices": verts,
    }


def detect_threshold_breaches(
    points: list[Any],
    threshold: float,
    breach_below: bool = True,
) -> dict[str, Any]:
    """Identify contiguous intervals violating threshold and availability %."""
    pts = _normalize_points(points)
    th = float(threshold)
    total_dt = pts[-1][0] - pts[0][0]
    intervals: list[dict[str, Any]] = []
    breach_total = 0.0

    for i in range(len(pts) - 1):
        t0, v0, _ = pts[i]
        t1, _v1, _ = pts[i + 1]
        dt = t1 - t0
        if dt <= 0:
            continue
        is_bad = (v0 < th) if breach_below else (v0 > th)
        if is_bad:
            breach_total += dt
            if intervals and abs(intervals[-1]["end"] - t0) < 1e-9:
                intervals[-1]["end"] = round(t1, 4)
                intervals[-1]["duration"] = round(intervals[-1]["end"] - intervals[-1]["start"], 4)
                intervals[-1]["worst_value"] = round(
                    min(intervals[-1]["worst_value"], v0) if breach_below else max(intervals[-1]["worst_value"], v0), 4
                )
            else:
                intervals.append({"start": round(t0, 4), "end": round(t1, 4), "duration": round(dt, 4), "worst_value": round(v0, 4)})

    longest = max((iv["duration"] for iv in intervals), default=0.0)
    avail = max(0.0, min(100.0, ((total_dt - breach_total) / total_dt) * 100.0))
    return {
        "threshold": th,
        "breach_below": bool(breach_below),
        "breach_count": len(intervals),
        "total_breach_duration": round(breach_total, 4),
        "longest_breach": round(longest, 4),
        "availability_pct": round(avail, 2),
        "intervals": intervals,
    }


def summarize_state_durations(points: list[Any]) -> dict[str, Any]:
    """Compute time spent per discrete value state and transition count."""
    pts = _normalize_points(points)
    total_dt = pts[-1][0] - pts[0][0]
    dur_map: dict[float, float] = {}
    transitions = 0
    for i in range(len(pts) - 1):
        t0, v0, _ = pts[i]
        t1, v1, _ = pts[i + 1]
        dur_map[v0] = dur_map.get(v0, 0.0) + (t1 - t0)
        if v1 != v0:
            transitions += 1
    states = [
        {"value": round(val, 4), "duration": round(dur, 4), "share_pct": round((dur / total_dt) * 100.0, 2)}
        for val, dur in sorted(dur_map.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return {"total_duration": round(total_dt, 4), "transition_count": transitions, "states": states}


def export_step_markdown(points: list[Any]) -> dict[str, Any]:
    """Export state duration rollup as Markdown table."""
    sm = summarize_state_durations(points)
    md = ["| State Value | Duration | Share |", "| ---: | ---: | ---: |"]
    for s in sm["states"]:
        md.append(f"| {_fmt_num(s['value'])} | {_fmt_num(s['duration'])} | {s['share_pct']:.2f}% |")
    return {"transition_count": sm["transition_count"], "markdown": "\n".join(md)}


def render_step_svg(
    points: list[Any],
    mode: str = "after",
    threshold: float | None = None,
    breach_below: bool = True,
    title: str = "Step-Line SLA Chart",
    theme: str = "light",
    width: int = 740,
    height: int = 380,
) -> dict[str, Any]:
    """Render an accessible dark/light stairstep SVG with optional outage shading."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    pts = _normalize_points(points)
    seg = compute_step_segments(points, mode=mode)
    breach = detect_threshold_breaches(points, float(threshold), breach_below=breach_below) if threshold is not None else None

    t_min, t_max = pts[0][0], pts[-1][0]
    ys = [p[1] for p in pts]
    if threshold is not None:
        ys.append(float(threshold))
    y_lo, y_hi = min(ys), max(ys)
    span_y = max(1e-3, y_hi - y_lo)
    y_lo -= span_y * 0.1
    y_hi += span_y * 0.1

    w, h = max(440, int(width)), max(280, int(height))
    left, right, top, bottom = 58.0, 28.0, 62.0, 44.0
    plot_w = w - left - right
    plot_h = h - top - bottom

    def sx(t: float) -> float:
        return left + ((t - t_min) / (t_max - t_min)) * plot_w

    def sy(v: float) -> float:
        return top + (y_hi - v) / (y_hi - y_lo) * plot_h

    sub = f"{len(pts)} samples | mode: {seg['mode']} | tw-mean: {_fmt_num(seg['time_weighted_mean'])}"
    if breach is not None:
        sub += f" | availability: {breach['availability_pct']:.2f}%"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="sp-title sp-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="sp-title">{_esc(title)}</title>',
        f'<desc id="sp-desc">{_esc(sub)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>',
    ]

    # Outage/breach shaded vertical spans
    if breach:
        for iv in breach["intervals"]:
            bx = sx(iv["start"])
            bw = max(2.0, sx(iv["end"]) - bx)
            parts.append(f'<rect x="{bx:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{plot_h:.1f}" fill="{th["outage"]}" fill-opacity="0.14"><title>Breach {iv["start"]:g}–{iv["end"]:g} (worst {iv["worst_value"]:g})</title></rect>')

    # Horizontal gridlines
    for ti in range(5):
        yv = y_lo + (ti / 4.0) * (y_hi - y_lo)
        gy = sy(yv)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{_fmt_num(yv)}</text>')

    # Threshold line
    if threshold is not None:
        ty = sy(float(threshold))
        parts.append(f'<line x1="{left:.1f}" y1="{ty:.1f}" x2="{left + plot_w:.1f}" y2="{ty:.1f}" stroke="{th["threshold"]}" stroke-width="1.5" stroke-dasharray="5 4"/>')
        parts.append(f'<text x="{left + plot_w - 4:.1f}" y="{ty - 5:.1f}" text-anchor="end" fill="{th["threshold"]}" font-size="9.5" font-weight="600">target {_fmt_num(float(threshold))}</text>')

    # Soft area under step curve + crisp step polyline
    verts = seg["vertices"]
    line_pts = " ".join(f"{sx(vt['t']):.1f},{sy(vt['v']):.1f}" for vt in verts)
    area_pts = f"{sx(verts[0]['t']):.1f},{top + plot_h:.1f} {line_pts} {sx(verts[-1]['t']):.1f},{top + plot_h:.1f}"
    parts.append(f'<polygon points="{area_pts}" fill="{th["area"]}" fill-opacity="0.10"/>')
    parts.append(f'<polyline points="{line_pts}" fill="none" stroke="{th["line"]}" stroke-width="2.4" stroke-linejoin="round"/>')

    for t, v, lbl in pts:
        cx, cy = sx(t), sy(v)
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.4" fill="{th["line"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(lbl)}: {_fmt_num(v)}</title></circle>')

    # X axis labels
    for ti in range(5):
        tv = t_min + (ti / 4.0) * (t_max - t_min)
        tx = sx(tv)
        parts.append(f'<text x="{tx:.1f}" y="{top + plot_h + 18:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt_num(tv)}</text>')

    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append("</svg>")
    return {
        "mode": seg["mode"],
        "point_count": len(pts),
        "availability_pct": breach["availability_pct"] if breach else None,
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
        if name == "compute_step_segments":
            res = compute_step_segments(payload["points"], mode=str(payload.get("mode", "after")))
        elif name == "detect_threshold_breaches":
            res = detect_threshold_breaches(
                payload["points"], payload["threshold"], breach_below=bool(payload.get("breach_below", True))
            )
        elif name == "summarize_state_durations":
            res = summarize_state_durations(payload["points"])
        elif name == "render_step_svg":
            res = render_step_svg(
                payload["points"],
                mode=str(payload.get("mode", "after")),
                threshold=payload.get("threshold"),
                breach_below=bool(payload.get("breach_below", True)),
                title=str(payload.get("title", "Step-Line SLA Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 740)), height=int(payload.get("height", 380)),
            )
        elif name == "export_step_markdown":
            res = export_step_markdown(payload["points"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Step-line SLA chart SVG generator")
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
