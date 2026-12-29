"""Stephen-Few bullet chart KPI scorer, comparator, and zero-CDN SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-bar-spark-cmp"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "bands": ["#cbd5e1", "#e2e8f0", "#f1f5f9"],
        "bar": "#1e3a8a",
        "target": "#dc2626",
        "grid": "#cbd5e1",
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "bands": ["#334155", "#475569", "#64748b"],
        "bar": "#60a5fa",
        "target": "#f87171",
        "grid": "#475569",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_bullet_metrics",
        "description": "Score KPI bullet metrics for target attainment %, gap, and qualitative band.",
        "inputSchema": {
            "type": "object",
            "properties": {"metrics": {"type": "array", "items": {"type": "object"}}},
            "required": ["metrics"],
        },
    },
    {
        "name": "render_bullet_svg",
        "description": "Render Stephen-Few bullet charts as a zero-CDN standalone SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "render_bullet_markdown",
        "description": "Render a Markdown table summarizing KPI actuals, targets, bands, and gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "compare_bullet_periods",
        "description": "Compare previous vs current KPI bullet metrics reporting delta and status change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous": {"type": "array", "items": {"type": "object"}},
                "current": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["previous", "current"],
        },
    },
]


def _normalize_metrics(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("metrics must be a non-empty list")
    norm: list[dict[str, Any]] = []
    for idx, m in enumerate(metrics):
        if not isinstance(m, dict):
            raise ValueError(f"metric at index {idx} must be a dict")
        label = str(m.get("label") or f"Metric {idx + 1}").strip()
        unit = str(m.get("unit") or "").strip()
        actual = float(m.get("actual", 0))
        target = float(m.get("target", 0))
        raw_ranges = m.get("ranges")
        if isinstance(raw_ranges, list) and len(raw_ranges) == 3:
            ranges = sorted(float(x) for x in raw_ranges)
        else:
            mx = max(actual, target, 1.0) * 1.2
            ranges = [round(mx * 0.5, 2), round(mx * 0.8, 2), round(mx, 2)]
        norm.append(
            {
                "label": label,
                "unit": unit,
                "actual": actual,
                "target": target,
                "ranges": ranges,
            }
        )
    return norm


def _classify_band(actual: float, ranges: list[float]) -> str:
    if actual < ranges[0]:
        return "poor"
    if actual < ranges[1]:
        return "satisfactory"
    return "good"


def score_bullet_metrics(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute target attainment, gap, and qualitative band per metric."""
    norm = _normalize_metrics(metrics)
    scored: list[dict[str, Any]] = []
    on_target = 0
    for m in norm:
        att = round((m["actual"] / m["target"]) * 100.0, 2) if m["target"] > 0 else 100.0
        gap = round(m["actual"] - m["target"], 2)
        met = m["actual"] >= m["target"]
        if met:
            on_target += 1
        scored.append(
            {
                **m,
                "attainment_pct": att,
                "gap": gap,
                "on_target": met,
                "band": _classify_band(m["actual"], m["ranges"]),
            }
        )
    return {
        "metric_count": len(scored),
        "on_target_count": on_target,
        "below_target_count": len(scored) - on_target,
        "metrics": scored,
    }


def render_bullet_svg(
    metrics: list[dict[str, Any]],
    title: str = "KPI Target Bullet Charts",
    theme: str = "light",
) -> dict[str, Any]:
    """Render Stephen-Few horizontal bullet charts as pure zero-CDN SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    scored = score_bullet_metrics(metrics)
    pal = _THEMES[theme]
    esc = html.escape

    width = 680
    label_w = 156
    bar_x = 180
    bar_w = 370
    row_h = 56
    top_y = 66
    legend_h = 30
    height = top_y + len(scored["metrics"]) * row_h + legend_h + 18

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="24" y="34" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
        f'<text x="24" y="52" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">'
        f'{scored["on_target_count"]}/{scored["metric_count"]} on target</text>',
    ]

    for idx, m in enumerate(scored["metrics"]):
        y = top_y + idx * row_h
        max_r = max(m["ranges"][2], m["actual"], m["target"], 1.0)
        parts.append(
            f'<text x="24" y="{y + 20}" font-family="system-ui, sans-serif" font-size="12" font-weight="700" fill="{pal["text"]}">{esc(m["label"][:18])}</text>'
        )
        parts.append(
            f'<text x="24" y="{y + 35}" font-family="system-ui, sans-serif" font-size="10" fill="{pal["muted"]}">{esc(m["band"].upper())} · {m["attainment_pct"]:.1f}%</text>'
        )

        # Draw qualitative background bands widest -> narrowest.
        for b_idx in (2, 1, 0):
            bw = max(0.0, (m["ranges"][b_idx] / max_r) * bar_w)
            parts.append(
                f'<rect x="{bar_x}" y="{y + 6}" width="{bw:.1f}" height="28" rx="2" fill="{pal["bands"][b_idx]}"/>'
            )

        # Actual value bar.
        aw = max(0.0, min(bar_w, (m["actual"] / max_r) * bar_w))
        parts.append(
            f'<rect x="{bar_x}" y="{y + 13}" width="{aw:.1f}" height="14" rx="2" fill="{pal["bar"]}"/>'
        )

        # Target marker line.
        tx = bar_x + max(0.0, min(bar_w, (m["target"] / max_r) * bar_w))
        parts.append(
            f'<line x1="{tx:.1f}" y1="{y + 4}" x2="{tx:.1f}" y2="{y + 36}" stroke="{pal["target"]}" stroke-width="3"/>'
        )

        val_txt = f"{m['actual']:g}{m['unit']} / {m['target']:g}{m['unit']}"
        parts.append(
            f'<text x="{bar_x + bar_w + 12}" y="{y + 24}" font-family="monospace" font-size="11" fill="{pal["text"]}">{esc(val_txt)}</text>'
        )

    ly = top_y + len(scored["metrics"]) * row_h + 18
    parts.extend(
        [
            f'<rect x="{bar_x}" y="{ly - 9}" width="14" height="10" fill="{pal["bar"]}"/>',
            f'<text x="{bar_x + 20}" y="{ly}" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">Actual</text>',
            f'<line x1="{bar_x + 80}" y1="{ly - 11}" x2="{bar_x + 80}" y2="{ly + 2}" stroke="{pal["target"]}" stroke-width="3"/>',
            f'<text x="{bar_x + 90}" y="{ly}" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">Target</text>',
            f'<rect x="{bar_x + 150}" y="{ly - 9}" width="12" height="10" fill="{pal["bands"][0]}"/>',
            f'<rect x="{bar_x + 162}" y="{ly - 9}" width="12" height="10" fill="{pal["bands"][1]}"/>',
            f'<rect x="{bar_x + 174}" y="{ly - 9}" width="12" height="10" fill="{pal["bands"][2]}"/>',
            f'<text x="{bar_x + 194}" y="{ly}" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">Poor / Satisfactory / Good</text>',
            "</svg>",
        ]
    )
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "on_target_count": scored["on_target_count"],
        "svg": "\n".join(parts),
    }


def render_bullet_markdown(metrics: list[dict[str, Any]], title: str = "KPI Target Summary") -> dict[str, Any]:
    """Emit a Markdown KPI benchmark summary table."""
    scored = score_bullet_metrics(metrics)
    lines = [
        f"# {title}",
        "",
        f"- **On Target:** {scored['on_target_count']} / {scored['metric_count']}",
        "",
        "| Metric | Actual | Target | Attainment | Gap | Band |",
        "| --- | ---: | ---: | ---: | ---: | :---: |",
    ]
    for m in scored["metrics"]:
        sign = "+" if m["gap"] > 0 else ""
        lines.append(
            f"| {m['label']} | {m['actual']:g}{m['unit']} | {m['target']:g}{m['unit']} | "
            f"{m['attainment_pct']:.1f}% | {sign}{m['gap']:g}{m['unit']} | `{m['band']}` |"
        )
    return {"on_target_count": scored["on_target_count"], "markdown": "\n".join(lines) + "\n"}


def compare_bullet_periods(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare previous vs current KPI bullet sets by label."""
    prev_map = {m["label"]: m for m in score_bullet_metrics(previous)["metrics"]}
    curr_list = score_bullet_metrics(current)["metrics"]
    deltas: list[dict[str, Any]] = []
    for cur in curr_list:
        prev = prev_map.get(cur["label"])
        if not prev:
            deltas.append({"label": cur["label"], "delta": None, "status": "new", "current_band": cur["band"]})
            continue
        delta = round(cur["actual"] - prev["actual"], 2)
        direction = "improved" if delta > 0 else ("regressed" if delta < 0 else "flat")
        deltas.append(
            {
                "label": cur["label"],
                "previous_actual": prev["actual"],
                "current_actual": cur["actual"],
                "delta": delta,
                "status": direction,
                "band_change": f"{prev['band']} -> {cur['band']}",
            }
        )
    return {"compared_count": len(deltas), "deltas": deltas}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "score_bullet_metrics":
        return score_bullet_metrics(args.get("metrics", []))
    if name == "render_bullet_svg":
        return render_bullet_svg(
            args.get("metrics", []),
            title=str(args.get("title", "KPI Target Bullet Charts")),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_bullet_markdown":
        return render_bullet_markdown(args.get("metrics", []), title=str(args.get("title", "KPI Target Summary")))
    if name == "compare_bullet_periods":
        return compare_bullet_periods(args.get("previous", []), args.get("current", []))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bullet chart SVG generator CLI")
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
