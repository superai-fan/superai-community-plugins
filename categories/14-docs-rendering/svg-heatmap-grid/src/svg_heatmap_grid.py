"""Pure-SVG contribution calendar heatmap and matrix activity grid renderer."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-heatmap-grid"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "stroke": "#e2e8f0",
        "ramp": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "stroke": "#1e293b",
        "ramp": ["#1e293b", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
}

_DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_activity_stats",
        "description": "Compute total count, active days, busiest day, and longest streak from date-count maps.",
        "inputSchema": {
            "type": "object",
            "properties": {"counts": {"type": "object"}},
            "required": ["counts"],
        },
    },
    {
        "name": "render_calendar_heatmap_svg",
        "description": "Render a zero-CDN week-column contribution calendar heatmap SVG with tooltips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "counts": {"type": "object"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["counts"],
        },
    },
    {
        "name": "render_matrix_heatmap_svg",
        "description": "Render a row-by-column numeric intensity matrix as a standalone pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "row_labels": {"type": "array", "items": {"type": "string"}},
                "col_labels": {"type": "array", "items": {"type": "string"}},
                "values": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["row_labels", "col_labels", "values"],
        },
    },
    {
        "name": "summarize_matrix_hotspots",
        "description": "Rank top hotspot cells and compute row/column sums for a numeric matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "row_labels": {"type": "array", "items": {"type": "string"}},
                "col_labels": {"type": "array", "items": {"type": "string"}},
                "values": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "top_k": {"type": "integer"},
            },
            "required": ["row_labels", "col_labels", "values"],
        },
    },
]


def _parse_iso_counts(counts: dict[str, Any]) -> dict[date, int]:
    if not isinstance(counts, dict):
        raise ValueError("counts must be a dict")
    parsed: dict[date, int] = {}
    for k, v in counts.items():
        d = date.fromisoformat(str(k).strip())
        val = int(v)
        if val < 0:
            raise ValueError(f"negative count for {k}")
        parsed[d] = val
    return parsed


def _bucket_level(value: float, max_val: float) -> int:
    if value <= 0 or max_val <= 0:
        return 0
    ratio = value / max_val
    if ratio <= 0.25:
        return 1
    if ratio <= 0.50:
        return 2
    if ratio <= 0.75:
        return 3
    return 4


def compute_activity_stats(counts: dict[str, Any]) -> dict[str, Any]:
    """Compute activity totals, busiest day, and longest streak."""
    parsed = _parse_iso_counts(counts)
    if not parsed:
        return {
            "total": 0,
            "active_days": 0,
            "busiest_day": None,
            "busiest_count": 0,
            "longest_streak": 0,
        }
    active = sorted(d for d, v in parsed.items() if v > 0)
    total = sum(parsed.values())
    busiest_d = max(parsed.items(), key=lambda kv: (kv[1], kv[0]))
    longest = 0
    cur = 0
    prev: date | None = None
    for d in active:
        if prev is not None and d == prev + timedelta(days=1):
            cur += 1
        else:
            cur = 1
        longest = max(longest, cur)
        prev = d
    return {
        "total": total,
        "active_days": len(active),
        "busiest_day": busiest_d[0].isoformat(),
        "busiest_count": busiest_d[1],
        "longest_streak": longest,
    }


def render_calendar_heatmap_svg(
    counts: dict[str, Any],
    start_date: str | None = None,
    end_date: str | None = None,
    title: str = "Activity Heatmap",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a GitHub-style weekly contribution heatmap as pure zero-CDN SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    parsed = _parse_iso_counts(counts)
    if start_date and end_date:
        s_day = date.fromisoformat(start_date)
        e_day = date.fromisoformat(end_date)
    elif parsed:
        s_day = min(parsed.keys())
        e_day = max(parsed.keys())
    else:
        e_day = date(2026, 12, 26)
        s_day = e_day - timedelta(days=27)
    if e_day < s_day:
        raise ValueError("end_date must be >= start_date")

    # Align start to Monday for clean week columns.
    grid_start = s_day - timedelta(days=s_day.weekday())
    total_days = (e_day - grid_start).days + 1
    weeks = (total_days + 6) // 7
    max_val = max(parsed.values(), default=0)
    pal = _THEMES[theme]
    ramp = pal["ramp"]
    esc = html.escape

    cell = 13
    gap = 3
    left_pad = 44
    top_pad = 60
    width = max(300, left_pad + weeks * (cell + gap) + 24)
    height = top_pad + 7 * (cell + gap) + 36
    stats = compute_activity_stats(counts)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{pal["bg"]}"/>',
        f'<text x="16" y="28" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
        f'<text x="16" y="45" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">'
        f'Total: {stats["total"]} · Active days: {stats["active_days"]} · Best streak: {stats["longest_streak"]}d</text>',
    ]

    for row in (0, 2, 4, 6):
        ly = top_pad + row * (cell + gap) + 10
        parts.append(
            f'<text x="14" y="{ly}" font-family="system-ui, sans-serif" font-size="10" fill="{pal["muted"]}">{_DAY_LABELS[row]}</text>'
        )

    for w in range(weeks):
        for r in range(7):
            cur = grid_start + timedelta(days=w * 7 + r)
            if cur > e_day:
                continue
            val = parsed.get(cur, 0)
            lvl = _bucket_level(float(val), float(max_val))
            x = left_pad + w * (cell + gap)
            y = top_pad + r * (cell + gap)
            tip = f"{cur.isoformat()}: {val}"
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{ramp[lvl]}" '
                f'stroke="{pal["stroke"]}" stroke-width="0.6"><title>{esc(tip)}</title></rect>'
            )

    ly = top_pad + 7 * (cell + gap) + 16
    lx = left_pad
    parts.append(f'<text x="{lx}" y="{ly + 10}" font-family="system-ui, sans-serif" font-size="10" fill="{pal["muted"]}">Less</text>')
    lx += 28
    for color in ramp:
        parts.append(f'<rect x="{lx}" y="{ly}" width="11" height="11" rx="2" fill="{color}"/>')
        lx += 14
    parts.append(f'<text x="{lx + 2}" y="{ly + 10}" font-family="system-ui, sans-serif" font-size="10" fill="{pal["muted"]}">More</text>')
    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "weeks": weeks,
        "total": stats["total"],
        "svg": "\n".join(parts),
    }


def _validate_matrix(row_labels: list[str], col_labels: list[str], values: list[list[float]]) -> None:
    if not row_labels or not col_labels or not isinstance(values, list):
        raise ValueError("row_labels, col_labels, and values must be non-empty")
    if len(values) != len(row_labels):
        raise ValueError("values row count must match row_labels length")
    for r in values:
        if not isinstance(r, list) or len(r) != len(col_labels):
            raise ValueError("each matrix row must match col_labels length")


def render_matrix_heatmap_svg(
    row_labels: list[str],
    col_labels: list[str],
    values: list[list[float]],
    title: str = "Matrix Heatmap",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a labeled numeric matrix heatmap as standalone zero-CDN SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    _validate_matrix(row_labels, col_labels, values)
    pal = _THEMES[theme]
    ramp = pal["ramp"]
    esc = html.escape
    flat = [float(v) for row in values for v in row]
    max_val = max(flat, default=0.0)

    cell_w, cell_h = 56, 34
    left_pad = 120
    top_pad = 72
    width = left_pad + len(col_labels) * cell_w + 24
    height = top_pad + len(row_labels) * cell_h + 24
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{pal["bg"]}"/>',
        f'<text x="20" y="30" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
    ]
    for ci, cl in enumerate(col_labels):
        cx = left_pad + ci * cell_w + cell_w / 2
        parts.append(
            f'<text x="{cx:.0f}" y="{top_pad - 12}" text-anchor="middle" font-family="system-ui, sans-serif" '
            f'font-size="11" font-weight="600" fill="{pal["muted"]}">{esc(str(cl)[:8])}</text>'
        )
    for ri, rl in enumerate(row_labels):
        ry = top_pad + ri * cell_h
        parts.append(
            f'<text x="{left_pad - 10}" y="{ry + 21}" text-anchor="end" font-family="system-ui, sans-serif" '
            f'font-size="11" font-weight="600" fill="{pal["text"]}">{esc(str(rl)[:14])}</text>'
        )
        for ci, val in enumerate(values[ri]):
            fval = float(val)
            lvl = _bucket_level(fval, max_val)
            x = left_pad + ci * cell_w
            tcolor = "#ffffff" if lvl >= 3 else pal["text"]
            tip = f"{rl} / {col_labels[ci]}: {fval:g}"
            parts.append(
                f'<rect x="{x + 2}" y="{ry + 2}" width="{cell_w - 4}" height="{cell_h - 4}" rx="4" '
                f'fill="{ramp[lvl]}"><title>{esc(tip)}</title></rect>'
            )
            parts.append(
                f'<text x="{x + cell_w / 2:.0f}" y="{ry + 21}" text-anchor="middle" font-family="monospace" '
                f'font-size="11" font-weight="600" fill="{tcolor}">{fval:g}</text>'
            )
    parts.append("</svg>")
    return {"width": width, "height": height, "max_value": max_val, "svg": "\n".join(parts)}


def summarize_matrix_hotspots(
    row_labels: list[str],
    col_labels: list[str],
    values: list[list[float]],
    top_k: int = 5,
) -> dict[str, Any]:
    """Rank highest matrix cells and return row/column totals."""
    _validate_matrix(row_labels, col_labels, values)
    cells: list[dict[str, Any]] = []
    row_sums: dict[str, float] = {}
    col_sums = [0.0] * len(col_labels)
    for ri, rl in enumerate(row_labels):
        rsum = 0.0
        for ci, val in enumerate(values[ri]):
            fv = float(val)
            rsum += fv
            col_sums[ci] += fv
            cells.append({"row": rl, "col": col_labels[ci], "value": fv})
        row_sums[rl] = round(rsum, 2)
    cells.sort(key=lambda c: c["value"], reverse=True)
    return {
        "top_hotspots": cells[: max(1, top_k)],
        "row_totals": row_sums,
        "col_totals": {col_labels[i]: round(col_sums[i], 2) for i in range(len(col_labels))},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "compute_activity_stats":
        return compute_activity_stats(args.get("counts", {}))
    if name == "render_calendar_heatmap_svg":
        return render_calendar_heatmap_svg(
            args.get("counts", {}),
            start_date=args.get("start_date"),
            end_date=args.get("end_date"),
            title=str(args.get("title", "Activity Heatmap")),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_matrix_heatmap_svg":
        return render_matrix_heatmap_svg(
            args.get("row_labels", []),
            args.get("col_labels", []),
            args.get("values", []),
            title=str(args.get("title", "Matrix Heatmap")),
            theme=str(args.get("theme", "light")),
        )
    if name == "summarize_matrix_hotspots":
        return summarize_matrix_hotspots(
            args.get("row_labels", []),
            args.get("col_labels", []),
            args.get("values", []),
            top_k=int(args.get("top_k", 5)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SVG heatmap grid generator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
