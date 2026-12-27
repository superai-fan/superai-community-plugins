"""Light/Dark Data-Viz Theme & Axis Style Lab.

Clean-room pure Python 3.12 stdlib generator for cohesive light and dark chart
themes covering axes, gridlines, tooltips, categorical/sequential/diverging
ramps, WCAG contrast auditing, CSS token export, and SVG previews.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-chart-theme-forge"

CHART_STYLES: dict[str, dict[str, Any]] = {
    "executive": {
        "label": "Executive / 商务报表",
        "categorical_light": ["#1d4ed8", "#047857", "#b45309", "#7e22ce", "#be123c", "#0e7490"],
        "categorical_dark": ["#60a5fa", "#34d399", "#fbbf24", "#c084fc", "#fb7185", "#22d3ee"],
        "sequential_light": ["#dbeafe", "#93c5fd", "#60a5fa", "#2563eb", "#1e3a8a"],
        "sequential_dark": ["#172554", "#1d4ed8", "#3b82f6", "#60a5fa", "#bfdbfe"],
        "diverging": ["#b91c1c", "#f87171", "#94a3b8", "#38bdf8", "#0369a1"],
    },
    "oceanic": {
        "label": "Oceanic / 海洋遥测",
        "categorical_light": ["#0369a1", "#0f766e", "#4338ca", "#0e7490", "#6d28d9", "#475569"],
        "categorical_dark": ["#38bdf8", "#2dd4bf", "#818cf8", "#22d3ee", "#a78bfa", "#cbd5e1"],
        "sequential_light": ["#e0f2fe", "#7dd3fc", "#0ea5e9", "#0369a1", "#0c4a6e"],
        "sequential_dark": ["#082f49", "#0369a1", "#0ea5e9", "#7dd3fc", "#e0f2fe"],
        "diverging": ["#c2410c", "#fb923c", "#cbd5e1", "#2dd4bf", "#0f766e"],
    },
    "editorial": {
        "label": "Editorial / 杂志研究",
        "categorical_light": ["#1e3a8a", "#9a3412", "#166534", "#86198f", "#854d0e", "#334155"],
        "categorical_dark": ["#93c5fd", "#fdba74", "#86efac", "#f0abfc", "#fde047", "#cbd5e1"],
        "sequential_light": ["#fef3c7", "#fcd34d", "#f59e0b", "#b45309", "#78350f"],
        "sequential_dark": ["#451a03", "#b45309", "#f59e0b", "#fcd34d", "#fef3c7"],
        "diverging": ["#9f1239", "#fb7185", "#94a3b8", "#60a5fa", "#1e40af"],
    },
    "high_contrast": {
        "label": "High Contrast / 无障碍高对比",
        "categorical_light": ["#005a8d", "#007254", "#9a5b00", "#7c2d6e", "#a61c00", "#111827"],
        "categorical_dark": ["#56b4e9", "#00d29a", "#f0b429", "#e599c5", "#ff7a59", "#f8fafc"],
        "sequential_light": ["#f1f5f9", "#94a3b8", "#475569", "#1e293b", "#020617"],
        "sequential_dark": ["#1e293b", "#475569", "#94a3b8", "#cbd5e1", "#f8fafc"],
        "diverging": ["#cc3311", "#ee8866", "#94a3b8", "#44bb99", "#0072b2"],
    },
}

SURFACE_TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "background": "#ffffff",
        "axis_line": "#64748b",
        "axis_label": "#334155",
        "grid_line": "#e2e8f0",
        "legend_text": "#0f172a",
        "tooltip_bg": "#0f172a",
        "tooltip_text": "#f8fafc",
        "tooltip_border": "#334155",
    },
    "dark": {
        "background": "#0f172a",
        "axis_line": "#94a3b8",
        "axis_label": "#cbd5e1",
        "grid_line": "#1e293b",
        "legend_text": "#f1f5f9",
        "tooltip_bg": "#f8fafc",
        "tooltip_text": "#0f172a",
        "tooltip_border": "#cbd5e1",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_chart_theme",
        "description": "Generate a cohesive light or dark chart theme config with axes, grid, tooltip, ramps, and WCAG audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(CHART_STYLES.keys())},
                "mode": {"type": "string", "enum": ["light", "dark"]},
            },
        },
    },
    {
        "name": "audit_chart_theme",
        "description": "Verify WCAG 2.1 contrast for axis labels, legend text, tooltip text, and categorical series against canvas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "theme": {"type": "object", "description": "Chart theme dict emitted by generate_chart_theme."},
            },
            "required": ["theme"],
        },
    },
    {
        "name": "export_chart_theme_css",
        "description": "Export paired light (:root) and dark ([data-theme='dark']) CSS custom properties for charts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(CHART_STYLES.keys())},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'chart')."},
            },
        },
    },
    {
        "name": "render_sample_chart_svg",
        "description": "Render a standalone zero-CDN SVG bar chart previewing a chart style and mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(CHART_STYLES.keys())},
                "mode": {"type": "string", "enum": ["light", "dark"]},
                "values": {"type": "array", "items": {"type": "number"}},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _luminance(color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def audit_chart_theme(theme: dict[str, Any]) -> dict[str, Any]:
    """Audit WCAG contrast of text, tooltip, and categorical series in a chart theme."""
    if not isinstance(theme, dict) or "surface" not in theme:
        raise ValueError("theme must be a dict containing a 'surface' section.")
    surf = theme["surface"]
    bg = surf["background"]
    checks: list[dict[str, Any]] = []
    failures: list[str] = []

    text_targets = [
        ("axis_label", surf["axis_label"], bg, 4.5),
        ("legend_text", surf["legend_text"], bg, 4.5),
        ("tooltip_text", surf["tooltip_text"], surf["tooltip_bg"], 4.5),
        ("axis_line", surf["axis_line"], bg, 3.0),
    ]
    for name, fg, ref_bg, threshold in text_targets:
        ratio = _contrast(fg, ref_bg)
        ok = ratio >= threshold
        if not ok:
            failures.append(name)
        checks.append({"element": name, "ratio": round(ratio, 3), "threshold": threshold, "passes": ok})

    for idx, color in enumerate(theme.get("categorical", [])):
        ratio = _contrast(color, bg)
        ok = ratio >= 3.0
        if not ok:
            failures.append(f"series_{idx}")
        checks.append({"element": f"series_{idx}", "color": color, "ratio": round(ratio, 3), "threshold": 3.0, "passes": ok})

    return {
        "passes_all": len(failures) == 0,
        "failure_count": len(failures),
        "failures": failures,
        "grid_subtle_ratio": round(_contrast(surf["grid_line"], bg), 3),
        "checks": checks,
    }


def generate_chart_theme(style: str = "executive", mode: str = "light") -> dict[str, Any]:
    """Generate a cohesive light or dark chart theme config with audit telemetry."""
    s_key = style.strip().lower()
    m_key = mode.strip().lower()
    if s_key not in CHART_STYLES:
        raise ValueError(f"Unknown style: {style!r}. Choose from {list(CHART_STYLES)}.")
    if m_key not in ("light", "dark"):
        raise ValueError("mode must be 'light' or 'dark'.")
    preset = CHART_STYLES[s_key]
    theme = {
        "style": s_key,
        "label": preset["label"],
        "mode": m_key,
        "surface": dict(SURFACE_TOKENS[m_key]),
        "categorical": list(preset[f"categorical_{m_key}"]),
        "sequential": list(preset[f"sequential_{m_key}"]),
        "diverging": list(preset["diverging"]),
        "typography": {
            "font_family": '"Inter", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif',
            "axis_font_px": 11,
            "legend_font_px": 12,
            "title_font_px": 15,
        },
        "geometry": {
            "bar_radius_px": 4,
            "line_width_px": 2.2,
            "grid_dash": "3 3",
        },
    }
    theme["audit"] = audit_chart_theme(theme)
    return theme


def export_chart_theme_css(style: str = "executive", prefix: str = "chart") -> dict[str, Any]:
    """Export paired light and dark CSS custom properties for a chart style."""
    light = generate_chart_theme(style=style, mode="light")
    dark = generate_chart_theme(style=style, mode="dark")
    clean_prefix = prefix.strip().strip("-") or "chart"

    def _emit_vars(cfg: dict[str, Any]) -> list[str]:
        rows: list[str] = []
        for k, v in cfg["surface"].items():
            rows.append(f"  --{clean_prefix}-{k.replace('_', '-')}: {v};")
        for idx, hx in enumerate(cfg["categorical"], start=1):
            rows.append(f"  --{clean_prefix}-series-{idx}: {hx};")
        return rows

    lines = [":root {"] + _emit_vars(light) + ["}", "", '[data-theme="dark"] {'] + _emit_vars(dark) + ["}"]
    return {
        "style": style,
        "light_passes": light["audit"]["passes_all"],
        "dark_passes": dark["audit"]["passes_all"],
        "css": "\n".join(lines),
    }


def render_sample_chart_svg(
    style: str = "executive",
    mode: str = "light",
    values: list[float] | None = None,
    title: str = "Quarterly Metrics",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG bar chart preview."""
    theme = generate_chart_theme(style=style, mode=mode)
    data = values if values else [42.0, 68.0, 54.0, 86.0, 72.0, 94.0]
    if not data or any(v < 0 for v in data):
        raise ValueError("values must be non-empty non-negative numbers.")
    surf = theme["surface"]
    series = theme["categorical"]
    width, height = 520, 260
    pad_l, pad_r, pad_t, pad_b = 48, 20, 44, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_val = max(data) or 1.0

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{surf["background"]}"/>',
        f'<text x="{pad_l}" y="26" fill="{surf["legend_text"]}" font-size="14" font-weight="600" font-family="system-ui, sans-serif">{title}</text>',
    ]
    for step in range(5):
        y = pad_t + plot_h * (step / 4.0)
        label_val = round(max_val * (1.0 - step / 4.0))
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="{surf["grid_line"]}" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" fill="{surf["axis_label"]}" font-size="10" font-family="system-ui, sans-serif">{label_val}</text>')

    bar_slot = plot_w / len(data)
    bar_w = bar_slot * 0.62
    for idx, val in enumerate(data):
        bh = (val / max_val) * plot_h
        bx = pad_l + idx * bar_slot + (bar_slot - bar_w) * 0.5
        by = pad_t + plot_h - bh
        color = series[idx % len(series)]
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{color}"/>')
        parts.append(f'<text x="{bx + bar_w * 0.5:.1f}" y="{height - 14}" text-anchor="middle" fill="{surf["axis_label"]}" font-size="10" font-family="system-ui, sans-serif">S{idx + 1}</text>')

    parts.append(f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" stroke="{surf["axis_line"]}"/>')
    parts.append("</svg>")
    return {
        "style": theme["style"],
        "mode": theme["mode"],
        "passes_wcag": theme["audit"]["passes_all"],
        "svg": "".join(parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_chart_theme":
            data = generate_chart_theme(
                style=args.get("style", "executive"),
                mode=args.get("mode", "light"),
            )
        elif name == "audit_chart_theme":
            data = audit_chart_theme(theme=args["theme"])
        elif name == "export_chart_theme_css":
            data = export_chart_theme_css(
                style=args.get("style", "executive"),
                prefix=args.get("prefix", "chart"),
            )
        elif name == "render_sample_chart_svg":
            data = render_sample_chart_svg(
                style=args.get("style", "executive"),
                mode=args.get("mode", "light"),
                values=args.get("values"),
                title=args.get("title", "Quarterly Metrics"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Light/Dark Data-Viz Theme & Axis Style Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
