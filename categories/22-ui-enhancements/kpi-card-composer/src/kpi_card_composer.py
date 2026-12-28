"""Pure-stdlib executive KPI metric card, SVG sparkline, and zero-CDN dashboard composer."""

from __future__ import annotations

import argparse
import html
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-kpi-card-composer"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "page_bg": "#f1f5f9",
        "card_bg": "#ffffff",
        "border": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#475569",
        "track": "#e2e8f0",
        "good_fg": "#065f46",
        "good_bg": "#d1fae5",
        "bad_fg": "#7f1d1d",
        "bad_bg": "#fee2e2",
        "flat_fg": "#334155",
        "flat_bg": "#e2e8f0",
        "accent": "#2563eb",
    },
    "dark": {
        "page_bg": "#020617",
        "card_bg": "#0f172a",
        "border": "#334155",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "track": "#1e293b",
        "good_fg": "#a7f3d0",
        "good_bg": "#064e3b",
        "bad_fg": "#fecaca",
        "bad_bg": "#7f1d1d",
        "flat_fg": "#cbd5e1",
        "flat_bg": "#334155",
        "accent": "#60a5fa",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_kpi_stats",
        "description": "Compute KPI delta, percentage change, target attainment, and trend statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "value": {"type": "number"},
                "previous": {"type": "number"},
                "target": {"type": "number"},
                "polarity": {"type": "string", "enum": ["higher_is_better", "lower_is_better"], "default": "higher_is_better"},
                "history": {"type": "array", "items": {"type": "number"}, "default": []},
            },
            "required": ["label", "value"],
        },
    },
    {
        "name": "build_sparkline_svg",
        "description": "Render an accessible standalone inline SVG sparkline (line, area, or bar).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "style": {"type": "string", "enum": ["line", "area", "bar"], "default": "line"},
                "color": {"type": "string", "default": "#2563eb"},
                "width": {"type": "integer", "default": 160},
                "height": {"type": "integer", "default": 44},
                "label": {"type": "string", "default": "Trend sparkline"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "render_kpi_card",
        "description": "Render an accessible zero-CDN KPI card with sparkline, delta badge, and progress bar.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "value": {"type": "number"},
                "previous": {"type": "number"},
                "target": {"type": "number"},
                "prefix": {"type": "string", "default": ""},
                "unit": {"type": "string", "default": ""},
                "polarity": {"type": "string", "enum": ["higher_is_better", "lower_is_better"], "default": "higher_is_better"},
                "history": {"type": "array", "items": {"type": "number"}, "default": []},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["label", "value"],
        },
    },
    {
        "name": "render_kpi_dashboard",
        "description": "Compose multiple KPI cards into a self-contained zero-CDN HTML5 dashboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "KPI Dashboard"},
                "cards": {"type": "array", "items": {"type": "object"}},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["cards"],
        },
    },
]


def _fmt_value(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return f"{int(round(val)):,}"
    return f"{val:,.2f}".rstrip("0").rstrip(".")


def compute_kpi_stats(
    label: str,
    value: float,
    previous: float | None = None,
    target: float | None = None,
    polarity: str = "higher_is_better",
    history: list[float] | None = None,
) -> dict[str, Any]:
    """Compute KPI delta, polarity tone, target attainment, and history summary."""
    if polarity not in {"higher_is_better", "lower_is_better"}:
        raise ValueError("polarity must be 'higher_is_better' or 'lower_is_better'")
    delta: float | None = None
    delta_pct: float | None = None
    direction = "flat"
    tone = "flat"

    if previous is not None:
        delta = round(float(value) - float(previous), 4)
        if previous != 0:
            delta_pct = round((delta / abs(float(previous))) * 100.0, 1)
        if delta > 0:
            direction = "up"
            tone = "good" if polarity == "higher_is_better" else "bad"
        elif delta < 0:
            direction = "down"
            tone = "bad" if polarity == "higher_is_better" else "good"

    attainment_pct: float | None = None
    if target is not None and target > 0:
        if polarity == "higher_is_better":
            attainment_pct = round((float(value) / float(target)) * 100.0, 1)
        else:
            attainment_pct = round((float(target) / max(float(value), 1e-6)) * 100.0, 1)

    hist = [float(v) for v in (history or [])]
    hist_stats: dict[str, float] | None = None
    if hist:
        hist_stats = {
            "min": round(min(hist), 2),
            "max": round(max(hist), 2),
            "mean": round(statistics.mean(hist), 2),
        }

    return {
        "label": label,
        "value": value,
        "previous": previous,
        "target": target,
        "polarity": polarity,
        "delta": delta,
        "delta_pct": delta_pct,
        "direction": direction,
        "tone": tone,
        "attainment_pct": attainment_pct,
        "history_stats": hist_stats,
    }


def build_sparkline_svg(
    values: list[float],
    style: str = "line",
    color: str = "#2563eb",
    width: int = 160,
    height: int = 44,
    label: str = "Trend sparkline",
) -> dict[str, Any]:
    """Generate an accessible standalone inline SVG sparkline."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list")
    if style not in {"line", "area", "bar"}:
        raise ValueError("style must be 'line', 'area', or 'bar'")
    nums = [float(v) for v in values]
    vmin = min(nums)
    vmax = max(nums)
    span = (vmax - vmin) or 1.0
    pad = 4.0
    inner_w = max(10.0, width - pad * 2)
    inner_h = max(10.0, height - pad * 2)
    safe_label = html.escape(label)
    safe_color = html.escape(color)

    if style == "bar":
        gap = 2.0
        bw = max(2.0, (inner_w - gap * (len(nums) - 1)) / len(nums))
        rects = []
        for idx, v in enumerate(nums):
            bh = max(2.0, ((v - vmin) / span) * inner_h) if vmax != vmin else inner_h * 0.5
            x = pad + idx * (bw + gap)
            y = height - pad - bh
            rects.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="1.5" fill="{safe_color}"/>')
        body = "".join(rects)
    else:
        pts: list[tuple[float, float]] = []
        step = inner_w / max(1, len(nums) - 1) if len(nums) > 1 else 0.0
        for idx, v in enumerate(nums):
            x = pad + idx * step if len(nums) > 1 else width / 2.0
            y = pad + inner_h - (((v - vmin) / span) * inner_h if vmax != vmin else inner_h * 0.5)
            pts.append((x, y))
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        last_x, last_y = pts[-1]
        area = ""
        if style == "area" and len(pts) >= 2:
            area_pts = f"{pts[0][0]:.1f},{height - pad:.1f} {poly} {last_x:.1f},{height - pad:.1f}"
            area = f'<polygon points="{area_pts}" fill="{safe_color}" fill-opacity="0.16"/>'
        body = (
            f"{area}"
            f'<polyline fill="none" stroke="{safe_color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="{poly}"/>'
            f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3" fill="{safe_color}"/>'
        )

    svg = (
        f'<svg role="img" aria-label="{safe_label}: min {vmin:g}, max {vmax:g}, latest {nums[-1]:g}" '
        f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="display:block">'
        f"<title>{safe_label}</title>{body}</svg>"
    )
    return {
        "style": style,
        "point_count": len(nums),
        "min": vmin,
        "max": vmax,
        "latest": nums[-1],
        "svg": svg,
    }


def render_kpi_card(
    label: str,
    value: float,
    previous: float | None = None,
    target: float | None = None,
    prefix: str = "",
    unit: str = "",
    polarity: str = "higher_is_better",
    history: list[float] | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible zero-CDN KPI card with sparkline and progress bar."""
    if theme not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    pal = _THEMES[theme]
    stats = compute_kpi_stats(label, value, previous=previous, target=target, polarity=polarity, history=history)
    formatted_val = f"{html.escape(prefix)}{_fmt_value(float(value))}{html.escape(unit)}"

    badge_html = ""
    if stats["delta_pct"] is not None:
        arrow = "↑" if stats["direction"] == "up" else ("↓" if stats["direction"] == "down" else "→")
        fg_key = f"{stats['tone']}_fg"
        bg_key = f"{stats['tone']}_bg"
        sign = "+" if stats["delta_pct"] > 0 else ""
        badge_html = (
            f'<span style="font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;'
            f'color:{pal[fg_key]};background:{pal[bg_key]}">{arrow} {sign}{stats["delta_pct"]}%</span>'
        )

    spark_html = ""
    if history:
        line_color = pal["good_fg"] if stats["tone"] == "good" else (pal["bad_fg"] if stats["tone"] == "bad" else pal["accent"])
        spark_html = build_sparkline_svg(history, style="area", color=line_color, label=f"{label} trend")["svg"]

    progress_html = ""
    if stats["attainment_pct"] is not None:
        pct_clamped = max(0.0, min(100.0, stats["attainment_pct"]))
        progress_html = (
            f'<div style="margin-top:10px">'
            f'<div style="display:flex;justify-content:space-between;font-size:11px;color:{pal["muted"]};margin-bottom:4px">'
            f'<span>Target attainment</span><span>{stats["attainment_pct"]}%</span></div>'
            f'<div role="progressbar" aria-valuenow="{pct_clamped:.0f}" aria-valuemin="0" aria-valuemax="100" '
            f'style="height:6px;border-radius:999px;background:{pal["track"]};overflow:hidden">'
            f'<div style="height:100%;width:{pct_clamped:.1f}%;background:{pal["accent"]}"></div></div></div>'
        )

    card_html = (
        f'<article aria-label="{html.escape(label, quote=True)}: {formatted_val}" '
        f'style="background:{pal["card_bg"]};color:{pal["text"]};border:1px solid {pal["border"]};'
        f'border-radius:12px;padding:18px;font-family:system-ui,-apple-system,sans-serif">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px">'
        f'<h3 style="margin:0;font-size:13px;font-weight:600;color:{pal["muted"]}">{html.escape(label)}</h3>'
        f"{badge_html}</div>"
        f'<div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;margin-top:10px">'
        f'<div style="font-size:28px;font-weight:700;font-variant-numeric:tabular-nums">{formatted_val}</div>'
        f"{spark_html}</div>"
        f"{progress_html}</article>"
    )
    return {
        "stats": stats,
        "theme": theme,
        "html": card_html,
    }


def render_kpi_dashboard(
    cards: list[dict[str, Any]],
    title: str = "KPI Dashboard",
    theme: str = "light",
) -> dict[str, Any]:
    """Compose multiple KPI cards into a self-contained zero-CDN HTML5 dashboard."""
    if not isinstance(cards, list) or not cards:
        raise ValueError("cards must be a non-empty list")
    if theme not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    pal = _THEMES[theme]
    rendered_cards: list[str] = []
    for c in cards:
        res = render_kpi_card(
            label=str(c["label"]),
            value=float(c["value"]),
            previous=float(c["previous"]) if c.get("previous") is not None else None,
            target=float(c["target"]) if c.get("target") is not None else None,
            prefix=str(c.get("prefix", "")),
            unit=str(c.get("unit", "")),
            polarity=str(c.get("polarity", "higher_is_better")),
            history=c.get("history"),
            theme=theme,
        )
        rendered_cards.append(res["html"])

    safe_title = html.escape(title)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        f"body{{margin:0;padding:24px;background:{pal['page_bg']};color:{pal['text']};font-family:system-ui,-apple-system,sans-serif}}"
        "main{max-width:1100px;margin:0 auto}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1>"
        f'<div class="grid">{"".join(rendered_cards)}</div>'
        "</main></body></html>"
    )
    return {
        "title": title,
        "theme": theme,
        "card_count": len(rendered_cards),
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-kpi-card-composer."""
    args = arguments or {}
    if name == "compute_kpi_stats":
        if "label" not in args or "value" not in args:
            raise ValueError("Missing required arguments: label, value")
        return compute_kpi_stats(
            str(args["label"]),
            float(args["value"]),
            previous=float(args["previous"]) if args.get("previous") is not None else None,
            target=float(args["target"]) if args.get("target") is not None else None,
            polarity=str(args.get("polarity", "higher_is_better")),
            history=args.get("history"),
        )
    if name == "build_sparkline_svg":
        if "values" not in args:
            raise ValueError("Missing required argument: values")
        return build_sparkline_svg(
            args["values"],
            style=str(args.get("style", "line")),
            color=str(args.get("color", "#2563eb")),
            width=int(args.get("width", 160)),
            height=int(args.get("height", 44)),
            label=str(args.get("label", "Trend sparkline")),
        )
    if name == "render_kpi_card":
        if "label" not in args or "value" not in args:
            raise ValueError("Missing required arguments: label, value")
        return render_kpi_card(
            str(args["label"]),
            float(args["value"]),
            previous=float(args["previous"]) if args.get("previous") is not None else None,
            target=float(args["target"]) if args.get("target") is not None else None,
            prefix=str(args.get("prefix", "")),
            unit=str(args.get("unit", "")),
            polarity=str(args.get("polarity", "higher_is_better")),
            history=args.get("history"),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_kpi_dashboard":
        if "cards" not in args:
            raise ValueError("Missing required argument: cards")
        return render_kpi_dashboard(
            args["cards"],
            title=str(args.get("title", "KPI Dashboard")),
            theme=str(args.get("theme", "light")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Executive KPI Metric Card SVG/HTML Studio")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
