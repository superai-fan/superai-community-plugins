"""Data Table with Inline SVG Sparklines plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-table-spark-html"

VALID_VARIANTS = {"line", "area", "bar"}
TONE_STYLES = {
    "ok": ("#dcfce7", "#166534"),
    "warn": ("#fef3c7", "#92400e"),
    "danger": ("#fee2e2", "#991b1b"),
    "info": ("#dbeafe", "#1e40af"),
    "neutral": ("#f3f4f6", "#374151"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_sparkline_svg",
        "description": (
            "Generate a standalone accessible inline SVG sparkline (line, area, or bar) "
            "with zero external CDNs and optional min/max endpoint markers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {
                    "type": "array",
                    "description": "Numeric time-series values.",
                    "items": {"type": "number"},
                },
                "width": {"type": "integer", "description": "SVG width in px (default 120)."},
                "height": {"type": "integer", "description": "SVG height in px (default 28)."},
                "variant": {
                    "type": "string",
                    "enum": ["line", "area", "bar"],
                    "description": "Sparkline geometry type (default line).",
                },
                "label": {"type": "string", "description": "Accessible aria-label prefix."},
                "stroke_color": {"type": "string", "description": "Optional explicit stroke hex color."},
            },
            "required": ["values"],
        },
    },
    {
        "name": "compute_series_stats",
        "description": (
            "Compute start, latest, min, max, mean, delta, percentage change, and trend "
            "direction for multiple metric rows."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "description": "List of row objects with label and numeric values.",
                    "items": {"type": "object"},
                },
            },
            "required": ["rows"],
        },
    },
    {
        "name": "evaluate_status_badge",
        "description": (
            "Evaluate ordered conditional rules (gte, lte, gt, lt, eq) against a numeric "
            "metric value to emit a semantic status badge."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "description": "Metric value to classify."},
                "rules": {
                    "type": "array",
                    "description": "Ordered list of rule objects {op, threshold, label, tone}.",
                    "items": {"type": "object"},
                },
                "default_label": {"type": "string", "description": "Fallback badge label."},
                "default_tone": {"type": "string", "description": "Fallback badge tone."},
            },
            "required": ["value", "rules"],
        },
    },
    {
        "name": "render_spark_table_html",
        "description": (
            "Compile multi-row metric series into a complete zero-CDN accessible HTML5 "
            "table with inline SVG sparklines, delta indicators, and conditional badges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Table caption title."},
                "rows": {
                    "type": "array",
                    "description": "Metric rows with label, values, optional unit, category, and badge_rules.",
                    "items": {"type": "object"},
                },
                "variant": {
                    "type": "string",
                    "enum": ["line", "area", "bar"],
                    "description": "Default sparkline style (default area).",
                },
                "theme": {
                    "type": "string",
                    "enum": ["light", "dark"],
                    "description": "Table theme preset (default light).",
                },
                "include_document": {
                    "type": "boolean",
                    "description": "Wrap output in a full standalone HTML document when true.",
                },
            },
            "required": ["rows"],
        },
    },
]


def _validate_values(values: list[Any]) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list of numbers.")
    cleaned: list[float] = []
    for idx, val in enumerate(values):
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ValueError(f"values[{idx}] must be numeric.")
        cleaned.append(float(val))
    return cleaned


def _series_metrics(nums: list[float]) -> dict[str, Any]:
    start = nums[0]
    latest = nums[-1]
    min_v = min(nums)
    max_v = max(nums)
    mean_v = sum(nums) / len(nums)
    delta = latest - start
    pct = ((delta / abs(start)) * 100.0) if start != 0 else (0.0 if delta == 0 else None)
    if delta > 0:
        direction = "up"
    elif delta < 0:
        direction = "down"
    else:
        direction = "flat"
    return {
        "count": len(nums),
        "start": round(start, 2),
        "latest": round(latest, 2),
        "min": round(min_v, 2),
        "max": round(max_v, 2),
        "mean": round(mean_v, 2),
        "delta": round(delta, 2),
        "pct_change": round(pct, 2) if pct is not None else None,
        "direction": direction,
    }


def _default_stroke(direction: str) -> str:
    if direction == "up":
        return "#16a34a"
    if direction == "down":
        return "#dc2626"
    return "#2563eb"


def render_sparkline_svg(
    values: list[float],
    width: int = 120,
    height: int = 28,
    variant: str = "line",
    label: str = "Trend",
    stroke_color: str | None = None,
) -> dict[str, Any]:
    """Render a standalone zero-CDN inline SVG sparkline."""
    nums = _validate_values(values)
    if variant not in VALID_VARIANTS:
        raise ValueError(f"variant must be one of {sorted(VALID_VARIANTS)}.")
    w = max(40, int(width))
    h = max(16, int(height))
    pad = 3.0
    stats = _series_metrics(nums)
    color = stroke_color or _default_stroke(stats["direction"])
    lo = stats["min"]
    hi = stats["max"]
    span = (hi - lo) if hi != lo else 1.0
    usable_w = w - 2.0 * pad
    usable_h = h - 2.0 * pad
    aria = (
        f"{label}: start {stats['start']}, latest {stats['latest']}, "
        f"min {stats['min']}, max {stats['max']}, trend {stats['direction']}"
    )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{html.escape(aria)}">',
    ]
    if variant == "bar":
        slot = usable_w / len(nums)
        bar_w = max(1.5, slot * 0.72)
        for idx, val in enumerate(nums):
            norm = (val - lo) / span if hi != lo else 0.5
            bh = max(2.0, norm * usable_h)
            x = pad + idx * slot + (slot - bar_w) * 0.5
            y = h - pad - bh
            opacity = "1" if idx == len(nums) - 1 else "0.65"
            parts.append(
                f'<rect x="{round(x, 1)}" y="{round(y, 1)}" '
                f'width="{round(bar_w, 1)}" height="{round(bh, 1)}" '
                f'rx="1" fill="{html.escape(color)}" fill-opacity="{opacity}" />'
            )
    else:
        coords: list[tuple[float, float]] = []
        step = usable_w / (len(nums) - 1) if len(nums) > 1 else 0.0
        for idx, val in enumerate(nums):
            x = pad + idx * step if len(nums) > 1 else w * 0.5
            norm = (val - lo) / span if hi != lo else 0.5
            y = h - pad - norm * usable_h
            coords.append((round(x, 1), round(y, 1)))
        pts = " ".join(f"{x},{y}" for x, y in coords)
        if variant == "area" and len(coords) > 1:
            base_y = round(h - pad, 1)
            area_pts = f"{coords[0][0]},{base_y} {pts} {coords[-1][0]},{base_y}"
            parts.append(
                f'<polygon points="{area_pts}" fill="{html.escape(color)}" fill-opacity="0.16" />'
            )
        if len(coords) > 1:
            parts.append(
                f'<polyline points="{pts}" fill="none" stroke="{html.escape(color)}" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />'
            )
        last_x, last_y = coords[-1]
        parts.append(
            f'<circle cx="{last_x}" cy="{last_y}" r="2.4" fill="{html.escape(color)}" />'
        )
    parts.append("</svg>")
    return {
        "plugin_id": PLUGIN_ID,
        "svg": "".join(parts),
        "variant": variant,
        "stats": stats,
    }


def compute_series_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute descriptive and delta stats across multiple rows."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list.")
    results: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{idx}] must be an object.")
        label = str(row.get("label") or f"Metric {idx + 1}")
        nums = _validate_values(row.get("values", []))
        stats = _series_metrics(nums)
        results.append({"label": label, "unit": str(row.get("unit") or ""), **stats})
    return {
        "plugin_id": PLUGIN_ID,
        "row_count": len(results),
        "rows": results,
    }


def evaluate_status_badge(
    value: float,
    rules: list[dict[str, Any]],
    default_label: str = "Normal",
    default_tone: str = "neutral",
) -> dict[str, Any]:
    """Evaluate ordered conditional threshold rules for a status badge."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("value must be numeric.")
    if not isinstance(rules, list):
        raise ValueError("rules must be a list.")
    num = float(value)
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        op = str(rule.get("op") or "").strip().lower()
        thresh = float(rule.get("threshold", 0))
        matched = (
            (op == "gte" and num >= thresh)
            or (op == "lte" and num <= thresh)
            or (op == "gt" and num > thresh)
            or (op == "lt" and num < thresh)
            or (op == "eq" and num == thresh)
        )
        if matched:
            tone = str(rule.get("tone") or "info").lower()
            if tone not in TONE_STYLES:
                tone = "info"
            bg, fg = TONE_STYLES[tone]
            return {
                "plugin_id": PLUGIN_ID,
                "label": str(rule.get("label") or default_label),
                "tone": tone,
                "bg_color": bg,
                "text_color": fg,
                "matched_op": op,
                "threshold": thresh,
            }
    tone = default_tone if default_tone in TONE_STYLES else "neutral"
    bg, fg = TONE_STYLES[tone]
    return {
        "plugin_id": PLUGIN_ID,
        "label": default_label,
        "tone": tone,
        "bg_color": bg,
        "text_color": fg,
        "matched_op": None,
        "threshold": None,
    }


def _format_val(val: float, unit: str) -> str:
    txt = f"{val:g}"
    return f"{txt}{unit}" if unit else txt


def render_spark_table_html(
    rows: list[dict[str, Any]],
    title: str = "Metric Trends",
    variant: str = "area",
    theme: str = "light",
    include_document: bool = False,
) -> dict[str, Any]:
    """Compile metric rows into an accessible zero-CDN HTML table with inline SVGs."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list.")
    if variant not in VALID_VARIANTS:
        raise ValueError(f"variant must be one of {sorted(VALID_VARIANTS)}.")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")

    is_dark = theme == "dark"
    bg = "#0f172a" if is_dark else "#ffffff"
    fg = "#f8fafc" if is_dark else "#0f172a"
    muted = "#94a3b8" if is_dark else "#475569"
    border = "#334155" if is_dark else "#e2e8f0"
    head_bg = "#1e293b" if is_dark else "#f8fafc"

    style = (
        f".spark-wrap{{overflow-x:auto;background:{bg};color:{fg};padding:12px;"
        f"border:1px solid {border};border-radius:10px;font-family:system-ui,sans-serif;}}"
        f".spark-tbl{{width:100%;border-collapse:collapse;font-size:13px;}}"
        f".spark-tbl caption{{text-align:left;font-weight:700;font-size:15px;padding-bottom:8px;}}"
        f".spark-tbl th,.spark-tbl td{{padding:8px 10px;border-bottom:1px solid {border};text-align:left;vertical-align:middle;}}"
        f".spark-tbl thead th{{background:{head_bg};color:{muted};font-weight:600;font-size:12px;}}"
        f".spark-num{{text-align:right;font-variant-numeric:tabular-nums;}}"
        f".spark-badge{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;}}"
    )

    body_rows: list[str] = []
    badge_counts: dict[str, int] = {}
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{idx}] must be an object.")
        label = str(row.get("label") or f"Metric {idx + 1}")
        unit = str(row.get("unit") or "")
        row_variant = str(row.get("variant") or variant)
        nums = _validate_values(row.get("values", []))
        spark = render_sparkline_svg(nums, variant=row_variant, label=label)
        st = spark["stats"]
        delta_sign = "+" if st["delta"] > 0 else ""
        pct_txt = f" ({delta_sign}{st['pct_change']}%)" if st["pct_change"] is not None else ""
        delta_txt = f"{delta_sign}{_format_val(st['delta'], unit)}{pct_txt}"
        delta_color = _default_stroke(st["direction"])
        rules = row.get("badge_rules")
        if isinstance(rules, list) and rules:
            badge = evaluate_status_badge(st["latest"], rules)
        elif row.get("status"):
            tone = str(row.get("tone") or "info").lower()
            tbg, tfg = TONE_STYLES.get(tone, TONE_STYLES["info"])
            badge = {"label": str(row["status"]), "tone": tone, "bg_color": tbg, "text_color": tfg}
        else:
            auto_tone = "ok" if st["direction"] == "up" else ("danger" if st["direction"] == "down" else "neutral")
            tbg, tfg = TONE_STYLES[auto_tone]
            auto_lbl = "Rising" if auto_tone == "ok" else ("Falling" if auto_tone == "danger" else "Flat")
            badge = {"label": auto_lbl, "tone": auto_tone, "bg_color": tbg, "text_color": tfg}
        badge_counts[badge["tone"]] = badge_counts.get(badge["tone"], 0) + 1
        body_rows.append(
            "<tr>"
            f'<th scope="row">{html.escape(label)}</th>'
            f'<td class="spark-num">{html.escape(_format_val(st["latest"], unit))}</td>'
            f'<td class="spark-num" style="color:{delta_color};">{html.escape(delta_txt)}</td>'
            f'<td class="spark-num">{html.escape(_format_val(st["min"], unit))} / {html.escape(_format_val(st["max"], unit))}</td>'
            f'<td>{spark["svg"]}</td>'
            f'<td><span class="spark-badge" style="background:{badge["bg_color"]};color:{badge["text_color"]};">'
            f'{html.escape(badge["label"])}</span></td>'
            "</tr>"
        )

    table_html = (
        f'<style>{style}</style>'
        f'<div class="spark-wrap" role="region" aria-label="{html.escape(title)}" tabindex="0">'
        f'<table class="spark-tbl"><caption>{html.escape(title)}</caption>'
        '<thead><tr>'
        '<th scope="col">Metric</th>'
        '<th scope="col" class="spark-num">Latest</th>'
        '<th scope="col" class="spark-num">Delta</th>'
        '<th scope="col" class="spark-num">Min / Max</th>'
        '<th scope="col">Trend</th>'
        '<th scope="col">Status</th>'
        '</tr></thead><tbody>'
        + "".join(body_rows)
        + '</tbody></table></div>'
    )
    if include_document:
        table_html = (
            "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title></head>"
            f"<body style=\"margin:16px;background:{bg};\">{table_html}</body></html>"
        )
    return {
        "plugin_id": PLUGIN_ID,
        "row_count": len(rows),
        "theme": theme,
        "badge_counts": badge_counts,
        "html": table_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "render_sparkline_svg":
        return render_sparkline_svg(
            values=args.get("values", []),
            width=int(args.get("width", 120)),
            height=int(args.get("height", 28)),
            variant=str(args.get("variant", "line")),
            label=str(args.get("label", "Trend")),
            stroke_color=args.get("stroke_color"),
        )
    if name == "compute_series_stats":
        return compute_series_stats(rows=args.get("rows", []))
    if name == "evaluate_status_badge":
        return evaluate_status_badge(
            value=args.get("value", 0),
            rules=args.get("rules", []),
            default_label=str(args.get("default_label", "Normal")),
            default_tone=str(args.get("default_tone", "neutral")),
        )
    if name == "render_spark_table_html":
        return render_spark_table_html(
            rows=args.get("rows", []),
            title=str(args.get("title", "Metric Trends")),
            variant=str(args.get("variant", "area")),
            theme=str(args.get("theme", "light")),
            include_document=bool(args.get("include_document", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Data Table with Inline SVG Sparklines CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
