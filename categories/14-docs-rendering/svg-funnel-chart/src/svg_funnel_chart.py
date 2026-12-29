"""Pure-SVG conversion funnel calculator, cohort comparator, and chart renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-funnel-chart"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "track": "#e2e8f0",
        "drop": "#b91c1c",
        "bars": ["#2563eb", "#3b82f6", "#0ea5e9", "#14b8a6", "#10b981", "#22c55e"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "track": "#1e293b",
        "drop": "#fca5a5",
        "bars": ["#60a5fa", "#38bdf8", "#2dd4bf", "#34d399", "#4ade80", "#86efac"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_funnel_metrics",
        "description": "Compute step-to-step conversion, drop-off, overall conversion, and biggest leak stage.",
        "inputSchema": {
            "type": "object",
            "properties": {"stages": {"type": "array", "items": {"type": "object"}}},
            "required": ["stages"],
        },
    },
    {
        "name": "render_funnel_svg",
        "description": "Render a zero-CDN SVG conversion funnel (stepped or horizontal) with light/dark theme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "layout": {"type": "string", "enum": ["stepped", "horizontal"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["stages"],
        },
    },
    {
        "name": "compare_funnel_cohorts",
        "description": "Compare baseline vs variant funnel stages computing conversion lift in percentage points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "variant": {"type": "array", "items": {"type": "object"}},
                "baseline_name": {"type": "string"},
                "variant_name": {"type": "string"},
            },
            "required": ["baseline", "variant"],
        },
    },
    {
        "name": "render_funnel_markdown",
        "description": "Render a compact Markdown conversion funnel and drop-off summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["stages"],
        },
    },
]


def _normalize_stages(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(stages, list) or not stages:
        raise ValueError("stages must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(stages):
        if not isinstance(raw, dict):
            raise ValueError(f"stage at index {idx} must be a dict")
        label = str(raw.get("label") or f"Stage {idx + 1}").strip()
        val = float(raw.get("value", 0))
        if val < 0:
            raise ValueError(f"stage '{label}' value must be >= 0")
        out.append({"label": label, "value": val})
    return out


def compute_funnel_metrics(stages: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate conversion rates, drop-offs, and identify biggest leak."""
    norm = _normalize_stages(stages)
    top_val = norm[0]["value"]
    enriched: list[dict[str, Any]] = []
    biggest_drop_stage: str | None = None
    biggest_drop_pct = -1.0

    for idx, st in enumerate(norm):
        val = st["value"]
        overall_pct = round((val / top_val) * 100.0, 2) if top_val > 0 else 0.0
        if idx == 0:
            step_pct = 100.0 if val > 0 else 0.0
            drop_cnt = 0.0
            drop_pct = 0.0
        else:
            prev_val = norm[idx - 1]["value"]
            step_pct = round((val / prev_val) * 100.0, 2) if prev_val > 0 else 0.0
            drop_cnt = round(prev_val - val, 2)
            drop_pct = round((drop_cnt / prev_val) * 100.0, 2) if prev_val > 0 else 0.0
            if drop_pct > biggest_drop_pct:
                biggest_drop_pct = drop_pct
                biggest_drop_stage = st["label"]
        enriched.append(
            {
                "index": idx + 1,
                "label": st["label"],
                "value": val,
                "overall_pct": overall_pct,
                "step_conversion_pct": step_pct,
                "drop_off_count": drop_cnt,
                "drop_off_pct": drop_pct,
            }
        )

    final_val = norm[-1]["value"]
    return {
        "stage_count": len(enriched),
        "top_value": top_val,
        "final_value": final_val,
        "overall_conversion_pct": round((final_val / top_val) * 100.0, 2) if top_val > 0 else 0.0,
        "biggest_drop_stage": biggest_drop_stage,
        "biggest_drop_pct": round(biggest_drop_pct, 2) if biggest_drop_stage else 0.0,
        "stages": enriched,
    }


def render_funnel_svg(
    stages: list[dict[str, Any]],
    title: str = "Conversion Funnel",
    layout: str = "stepped",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a self-contained zero-CDN SVG conversion funnel."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    if layout not in ("stepped", "horizontal"):
        raise ValueError(f"Unsupported layout: {layout}")
    metrics = compute_funnel_metrics(stages)
    pal = _THEMES[theme]
    esc = html.escape
    items = metrics["stages"]
    max_val = max((s["value"] for s in items), default=1.0) or 1.0

    width = 680
    row_h = 52
    top_y = 66
    height = top_y + len(items) * row_h + 36
    bars = pal["bars"]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="24" y="34" font-family="system-ui, sans-serif" font-size="18" '
        f'font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
        f'<text x="24" y="53" font-family="system-ui, sans-serif" font-size="12" fill="{pal["muted"]}">'
        f'Overall conversion: {metrics["overall_conversion_pct"]:.1f}% · '
        f'Biggest drop: {esc(metrics["biggest_drop_stage"] or "-")} ({metrics["biggest_drop_pct"]:.1f}%)</text>',
    ]

    if layout == "stepped":
        cx = 280.0
        max_w = 340.0
        min_w = 36.0
        for idx, st in enumerate(items):
            y = top_y + idx * row_h
            w_top = max(min_w, (st["value"] / max_val) * max_w)
            nxt_val = items[idx + 1]["value"] if idx + 1 < len(items) else st["value"]
            w_bot = max(min_w, (nxt_val / max_val) * max_w) if idx + 1 < len(items) else w_top
            x1_l, x1_r = cx - w_top / 2, cx + w_top / 2
            x2_l, x2_r = cx - w_bot / 2, cx + w_bot / 2
            color = bars[idx % len(bars)]
            poly = f"{x1_l:.1f},{y} {x1_r:.1f},{y} {x2_r:.1f},{y + row_h - 6} {x2_l:.1f},{y + row_h - 6}"
            parts.append(f'<polygon points="{poly}" fill="{color}" fill-opacity="0.9"/>')
            parts.append(
                f'<text x="{cx:.1f}" y="{y + 21}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="12" font-weight="700" fill="#ffffff">{st["value"]:g}</text>'
            )
            parts.append(
                f'<text x="{cx:.1f}" y="{y + 36}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="10" fill="#f8fafc">{st["overall_pct"]:.1f}%</text>'
            )
            parts.append(
                f'<text x="24" y="{y + 26}" font-family="system-ui, sans-serif" font-size="12" '
                f'font-weight="600" fill="{pal["text"]}">{esc(st["label"][:18])}</text>'
            )
            if idx > 0:
                parts.append(
                    f'<text x="480" y="{y + 26}" font-family="system-ui, sans-serif" font-size="11" '
                    f'fill="{pal["drop"]}">step {st["step_conversion_pct"]:.1f}% · -{st["drop_off_pct"]:.1f}%</text>'
                )
    else:
        bar_x = 170.0
        max_w = 340.0
        for idx, st in enumerate(items):
            y = top_y + idx * row_h + 6
            bw = max(6.0, (st["value"] / max_val) * max_w)
            color = bars[idx % len(bars)]
            parts.append(
                f'<text x="24" y="{y + 20}" font-family="system-ui, sans-serif" font-size="12" '
                f'font-weight="600" fill="{pal["text"]}">{esc(st["label"][:20])}</text>'
            )
            parts.append(
                f'<rect x="{bar_x}" y="{y}" width="{max_w}" height="28" rx="6" fill="{pal["track"]}"/>'
            )
            parts.append(
                f'<rect x="{bar_x}" y="{y}" width="{bw:.1f}" height="28" rx="6" fill="{color}"/>'
            )
            parts.append(
                f'<text x="{bar_x + max_w + 12}" y="{y + 18}" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["text"]}">{st["value"]:g} ({st["overall_pct"]:.1f}%)</text>'
            )

    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "layout": layout,
        "theme": theme,
        "overall_conversion_pct": metrics["overall_conversion_pct"],
        "svg": "\n".join(parts),
    }


def compare_funnel_cohorts(
    baseline: list[dict[str, Any]],
    variant: list[dict[str, Any]],
    baseline_name: str = "Baseline",
    variant_name: str = "Variant",
) -> dict[str, Any]:
    """Compare two cohorts stage by stage and report percentage-point lifts."""
    bm = compute_funnel_metrics(baseline)
    vm = compute_funnel_metrics(variant)
    count = min(len(bm["stages"]), len(vm["stages"]))
    comparison: list[dict[str, Any]] = []
    for idx in range(count):
        bs = bm["stages"][idx]
        vs = vm["stages"][idx]
        lift = round(vs["overall_pct"] - bm["stages"][idx]["overall_pct"], 2)
        step_lift = round(vs["step_conversion_pct"] - bs["step_conversion_pct"], 2)
        comparison.append(
            {
                "stage": vs["label"],
                "baseline_pct": bs["overall_pct"],
                "variant_pct": vs["overall_pct"],
                "overall_lift_pp": lift,
                "step_lift_pp": step_lift,
            }
        )
    net_lift = round(vm["overall_conversion_pct"] - bm["overall_conversion_pct"], 2)
    return {
        "baseline_name": baseline_name,
        "variant_name": variant_name,
        "baseline_overall_pct": bm["overall_conversion_pct"],
        "variant_overall_pct": vm["overall_conversion_pct"],
        "overall_lift_pp": net_lift,
        "winner": variant_name if net_lift > 0 else (baseline_name if net_lift < 0 else "tie"),
        "stages": comparison,
    }


def render_funnel_markdown(stages: list[dict[str, Any]], title: str = "Conversion Funnel") -> dict[str, Any]:
    """Emit a Markdown summary table of funnel conversion and drop-offs."""
    m = compute_funnel_metrics(stages)
    lines = [
        f"# {title}",
        "",
        f"- **Overall Conversion:** {m['overall_conversion_pct']:.2f}% | **Biggest Drop:** {m['biggest_drop_stage'] or '-'} ({m['biggest_drop_pct']:.2f}%)",
        "",
        "| Stage | Count | Overall % | Step Conv % | Drop-Off | Drop % |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for st in m["stages"]:
        lines.append(
            f"| {st['label']} | {st['value']:g} | {st['overall_pct']:.1f}% | "
            f"{st['step_conversion_pct']:.1f}% | {st['drop_off_count']:g} | {st['drop_off_pct']:.1f}% |"
        )
    return {"markdown": "\n".join(lines), "overall_conversion_pct": m["overall_conversion_pct"]}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "compute_funnel_metrics":
        return compute_funnel_metrics(args.get("stages", []))
    if name == "render_funnel_svg":
        return render_funnel_svg(
            args.get("stages", []),
            title=str(args.get("title", "Conversion Funnel")),
            layout=str(args.get("layout", "stepped")),
            theme=str(args.get("theme", "light")),
        )
    if name == "compare_funnel_cohorts":
        return compare_funnel_cohorts(
            args.get("baseline", []),
            args.get("variant", []),
            baseline_name=str(args.get("baseline_name", "Baseline")),
            variant_name=str(args.get("variant_name", "Variant")),
        )
    if name == "render_funnel_markdown":
        return render_funnel_markdown(args.get("stages", []), title=str(args.get("title", "Conversion Funnel")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SVG conversion funnel engine CLI")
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
