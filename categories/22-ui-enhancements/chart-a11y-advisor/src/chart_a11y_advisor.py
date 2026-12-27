"""Pure-stdlib accessible data visualization auditor, alt-text generator, contrast checker, and fallback table builder."""

from __future__ import annotations

import argparse
import html
import json
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-chart-a11y-advisor"

# Colorblind-safe high-contrast palette (Okabe-Ito inspired)
_SAFE_LIGHT_BG_PALETTE = ["#005a9c", "#b45309", "#0f766e", "#9d174d", "#4338ca", "#334155"]
_SAFE_DARK_BG_PALETTE = ["#60a5fa", "#fbbf24", "#2dd4bf", "#f472b6", "#a78bfa", "#e2e8f0"]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_chart_a11y",
        "description": "Audit a chart specification for WCAG issues such as color-only encoding, contrast, and dense labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chart_type": {"type": "string", "default": "line"},
                "title": {"type": "string", "default": ""},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "background": {"type": "string", "default": "#ffffff"},
                "width_px": {"type": "integer", "default": 640},
                "has_legend": {"type": "boolean", "default": True},
                "has_data_table": {"type": "boolean", "default": False},
                "has_alt_text": {"type": "boolean", "default": False},
                "has_direct_labels": {"type": "boolean", "default": False},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "generate_chart_alt_text",
        "description": "Generate concise and extended bilingual EN/ZH screen-reader alt-text for a chart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chart_type": {"type": "string", "default": "line"},
                "title": {"type": "string", "default": "Chart"},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "unit": {"type": "string", "default": ""},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "build_fallback_table_html",
        "description": "Build a self-contained zero-CDN WCAG-accessible HTML5 fallback data table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Chart Data"},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "unit": {"type": "string", "default": ""},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "check_palette_contrast",
        "description": "Check WCAG 2.1 contrast ratios of chart series hex colors against a background.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}},
                "background": {"type": "string", "default": "#ffffff"},
                "min_ratio": {"type": "number", "default": 3.0},
            },
            "required": ["colors"],
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(ch * 2 for ch in cleaned)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid hex color: '{color}'")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _linear_channel(byte_val: int) -> float:
    s = byte_val / 255.0
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def _relative_luminance(color: str) -> float:
    r, g, b = _parse_hex(color)
    return 0.2126 * _linear_channel(r) + 0.7152 * _linear_channel(g) + 0.0722 * _linear_channel(b)


def _contrast_ratio(color_a: str, color_b: str) -> float:
    la = _relative_luminance(color_a)
    lb = _relative_luminance(color_b)
    lighter = max(la, lb)
    darker = min(la, lb)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def check_palette_contrast(
    colors: list[str],
    background: str = "#ffffff",
    min_ratio: float = 3.0,
) -> dict[str, Any]:
    """Evaluate WCAG 2.1 contrast of series colors against a background."""
    if not isinstance(colors, list) or not colors:
        raise ValueError("colors must be a non-empty list")
    bg_lum = _relative_luminance(background)
    fallbacks = _SAFE_LIGHT_BG_PALETTE if bg_lum >= 0.5 else _SAFE_DARK_BG_PALETTE
    items: list[dict[str, Any]] = []
    failing_count = 0

    for idx, col in enumerate(colors):
        ratio = _contrast_ratio(col, background)
        passes = ratio >= min_ratio
        if not passes:
            failing_count += 1
        items.append(
            {
                "color": col,
                "contrast_ratio": ratio,
                "passes_non_text_ui": ratio >= 3.0,
                "passes_aa_text": ratio >= 4.5,
                "passes_target": passes,
                "suggested_replacement": None if passes else fallbacks[idx % len(fallbacks)],
            }
        )

    return {
        "background": background,
        "min_ratio": min_ratio,
        "all_pass": failing_count == 0,
        "failing_count": failing_count,
        "results": items,
    }


def _describe_trend(values: list[float]) -> tuple[str, str]:
    if len(values) < 2:
        return "steady", "平稳"
    first = values[0]
    last = values[-1]
    spread = max(values) - min(values)
    if spread == 0:
        return "flat", "持平"
    delta = last - first
    if delta > spread * 0.25:
        return "upward", "上升"
    if delta < -spread * 0.25:
        return "downward", "下降"
    return "fluctuating", "波动"


def generate_chart_alt_text(
    labels: list[str],
    series: list[dict[str, Any]],
    chart_type: str = "line",
    title: str = "Chart",
    unit: str = "",
) -> dict[str, Any]:
    """Generate concise and extended bilingual EN/ZH screen-reader alt-text."""
    if not isinstance(labels, list) or not isinstance(series, list) or not series:
        raise ValueError("labels must be a list and series must be a non-empty list")

    suffix = f" {unit}" if unit else ""
    series_summaries_en: list[str] = []
    series_summaries_zh: list[str] = []
    stats_list: list[dict[str, Any]] = []

    for s in series:
        name = str(s.get("name", "Series"))
        raw_vals = s.get("values", [])
        nums = [float(v) for v in raw_vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if not nums:
            continue
        vmin = min(nums)
        vmax = max(nums)
        avg = round(statistics.mean(nums), 2)
        max_idx = next((i for i, v in enumerate(raw_vals) if v == vmax), 0)
        min_idx = next((i for i, v in enumerate(raw_vals) if v == vmin), 0)
        peak_lbl = str(labels[max_idx]) if max_idx < len(labels) else f"#{max_idx + 1}"
        trough_lbl = str(labels[min_idx]) if min_idx < len(labels) else f"#{min_idx + 1}"
        trend_en, trend_zh = _describe_trend(nums)

        stats_list.append(
            {
                "name": name,
                "min": vmin,
                "max": vmax,
                "mean": avg,
                "peak_label": peak_lbl,
                "trough_label": trough_lbl,
                "trend": trend_en,
            }
        )
        series_summaries_en.append(
            f"{name} shows a {trend_en} trend ranging from {vmin:g}{suffix} ({trough_lbl}) "
            f"to {vmax:g}{suffix} ({peak_lbl}), averaging {avg:g}{suffix}"
        )
        series_summaries_zh.append(
            f"{name}呈{trend_zh}趋势，最低 {vmin:g}{suffix}（{trough_lbl}），"
            f"最高 {vmax:g}{suffix}（{peak_lbl}），均值 {avg:g}{suffix}"
        )

    span_en = f"across {labels[0]} to {labels[-1]}" if len(labels) >= 2 else f"across {len(labels)} category"
    span_zh = f"覆盖 {labels[0]} 至 {labels[-1]}" if len(labels) >= 2 else f"共 {len(labels)} 个类别"
    short_en = f"{chart_type.title()} chart titled '{title}' showing {len(series)} series {span_en}."
    long_en = short_en + " " + "; ".join(series_summaries_en) + "."
    short_zh = f"标题为「{title}」的 {chart_type} 图表，包含 {len(series)} 组数据，{span_zh}。"
    long_zh = short_zh + "；".join(series_summaries_zh) + "。"

    return {
        "title": title,
        "chart_type": chart_type,
        "series_stats": stats_list,
        "alt_text_en": {"short": short_en, "long": long_en},
        "alt_text_zh": {"short": short_zh, "long": long_zh},
    }


def audit_chart_a11y(
    labels: list[str],
    series: list[dict[str, Any]],
    chart_type: str = "line",
    title: str = "",
    background: str = "#ffffff",
    width_px: int = 640,
    has_legend: bool = True,
    has_data_table: bool = False,
    has_alt_text: bool = False,
    has_direct_labels: bool = False,
) -> dict[str, Any]:
    """Audit chart specifications for WCAG accessibility issues."""
    if not isinstance(labels, list) or not isinstance(series, list) or not series:
        raise ValueError("labels must be a list and series must be a non-empty list")

    findings: list[dict[str, str]] = []
    score = 100

    if not title.strip():
        score -= 10
        findings.append(
            {
                "severity": "warning",
                "rule": "missing-title",
                "message_en": "Add a descriptive chart title explaining what metric and period are shown.",
                "message_zh": "请提供清晰的图表标题以说明指标含义与时间范围。",
            }
        )
    if not has_alt_text:
        score -= 15
        findings.append(
            {
                "severity": "error",
                "rule": "missing-alt-text",
                "message_en": "Provide screen-reader alt text or an aria-label summarizing key trends.",
                "message_zh": "请为图表提供读屏替代文本或 aria-label 以总结关键趋势。",
            }
        )
    if not has_data_table:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "missing-fallback-table",
                "message_en": "Offer an accessible HTML <table> fallback for keyboard and screen-reader users.",
                "message_zh": "建议提供语义化 HTML <table> 数据回退表以照顾键盘与读屏用户。",
            }
        )

    if len(series) >= 2:
        signatures = set()
        for s in series:
            sig = (str(s.get("marker", "none")), str(s.get("dash", "solid")), str(s.get("pattern", "none")))
            signatures.add(sig)
        if len(signatures) == 1 and not has_direct_labels:
            score -= 20
            findings.append(
                {
                    "severity": "error",
                    "rule": "color-only-encoding",
                    "message_en": "Multiple series differ only by color; add distinct markers, dashes, patterns, or direct labels.",
                    "message_zh": "多组数据仅靠颜色区分，违反 WCAG 1.4.1，请增加点标记、虚线样式、填充纹理或直接标签。",
                }
            )
        if not has_legend and not has_direct_labels:
            score -= 10
            findings.append(
                {
                    "severity": "warning",
                    "rule": "missing-legend",
                    "message_en": "Provide a legend or direct series labels.",
                    "message_zh": "请提供图例或直接数据系列标签。",
                }
            )

    colors = [str(s["color"]) for s in series if isinstance(s, dict) and s.get("color")]
    if colors:
        contrast = check_palette_contrast(colors, background=background, min_ratio=3.0)
        if not contrast["all_pass"]:
            score -= 15
            findings.append(
                {
                    "severity": "warning",
                    "rule": "low-series-contrast",
                    "message_en": f"{contrast['failing_count']} series color(s) fall below 3:1 contrast against {background}.",
                    "message_zh": f"有 {contrast['failing_count']} 组系列配色相对背景 {background} 的对比度低于 3:1。",
                }
            )

    if labels and chart_type.lower() in {"bar", "line", "area", "column"}:
        px_per_label = width_px / max(1, len(labels))
        if px_per_label < 42:
            score -= 10
            findings.append(
                {
                    "severity": "warning",
                    "rule": "dense-axis-labels",
                    "message_en": f"Axis labels average only {round(px_per_label, 1)}px each; thin or rotate ticks.",
                    "message_zh": f"坐标轴标签平均间距仅 {round(px_per_label, 1)}px，建议抽稀刻度或分组展示。",
                }
            )

    if chart_type.lower() in {"pie", "donut"} and len(labels) > 6:
        score -= 10
        findings.append(
            {
                "severity": "warning",
                "rule": "too-many-pie-slices",
                "message_en": f"Pie/donut chart has {len(labels)} slices (>6); group tail items or use a horizontal bar chart.",
                "message_zh": f"饼图/环图包含 {len(labels)} 个扇区（超过 6 个），建议合并长尾项或改用条形图。",
            }
        )

    score = max(0, score)
    return {
        "score": score,
        "compliant": score >= 80 and not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def build_fallback_table_html(
    labels: list[str],
    series: list[dict[str, Any]],
    title: str = "Chart Data",
    unit: str = "",
) -> dict[str, Any]:
    """Render a self-contained zero-CDN WCAG-accessible HTML5 fallback table."""
    if not isinstance(labels, list) or not isinstance(series, list) or not series:
        raise ValueError("labels must be a list and series must be a non-empty list")

    safe_title = html.escape(title)
    unit_note = f" ({html.escape(unit)})" if unit else ""
    header_cells = ['<th scope="col">Category</th>'] + [
        f'<th scope="col" class="num">{html.escape(str(s.get("name", "Series")))}{unit_note}</th>'
        for s in series
    ]

    body_rows: list[str] = []
    for idx, label in enumerate(labels):
        row_cells = [f'<th scope="row">{html.escape(str(label))}</th>']
        for s in series:
            vals = s.get("values", [])
            val = vals[idx] if idx < len(vals) else ""
            row_cells.append(f'<td class="num">{html.escape(str(val))}</td>')
        body_rows.append(f"<tr>{''.join(row_cells)}</tr>")

    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;padding:24px;margin:0;background:#f8fafc;color:#0f172a}"
        "table{width:100%;max-width:760px;border-collapse:collapse;background:#fff;border:1px solid #cbd5e1}"
        "caption{text-align:left;font-weight:700;padding:10px 12px}"
        "th,td{padding:8px 12px;border-bottom:1px solid #e2e8f0;text-align:left}"
        "thead th{background:#f1f5f9}.num{text-align:right;font-variant-numeric:tabular-nums}"
        "</style></head><body>"
        f"<table><caption>{safe_title}</caption>"
        f"<thead><tr>{''.join(header_cells)}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table></body></html>"
    )
    return {
        "title": title,
        "row_count": len(labels),
        "series_count": len(series),
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-chart-a11y-advisor."""
    args = arguments or {}
    if name == "audit_chart_a11y":
        if "labels" not in args or "series" not in args:
            raise ValueError("Missing required arguments: labels, series")
        return audit_chart_a11y(
            args["labels"],
            args["series"],
            chart_type=str(args.get("chart_type", "line")),
            title=str(args.get("title", "")),
            background=str(args.get("background", "#ffffff")),
            width_px=int(args.get("width_px", 640)),
            has_legend=bool(args.get("has_legend", True)),
            has_data_table=bool(args.get("has_data_table", False)),
            has_alt_text=bool(args.get("has_alt_text", False)),
            has_direct_labels=bool(args.get("has_direct_labels", False)),
        )
    if name == "generate_chart_alt_text":
        if "labels" not in args or "series" not in args:
            raise ValueError("Missing required arguments: labels, series")
        return generate_chart_alt_text(
            args["labels"],
            args["series"],
            chart_type=str(args.get("chart_type", "line")),
            title=str(args.get("title", "Chart")),
            unit=str(args.get("unit", "")),
        )
    if name == "build_fallback_table_html":
        if "labels" not in args or "series" not in args:
            raise ValueError("Missing required arguments: labels, series")
        return build_fallback_table_html(
            args["labels"],
            args["series"],
            title=str(args.get("title", "Chart Data")),
            unit=str(args.get("unit", "")),
        )
    if name == "check_palette_contrast":
        if "colors" not in args:
            raise ValueError("Missing required argument: colors")
        return check_palette_contrast(
            args["colors"],
            background=str(args.get("background", "#ffffff")),
            min_ratio=float(args.get("min_ratio", 3.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible Data Visualization Advisor")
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
