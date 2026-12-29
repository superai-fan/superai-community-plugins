"""Dashboard Information-Density & Clutter QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-density-audit"

WIDGET_AREA_DEFAULTS = {
    "kpi": 0.06,
    "chart": 0.22,
    "table": 0.30,
    "list": 0.14,
    "filter": 0.05,
    "banner": 0.08,
    "card": 0.10,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_screen_density",
        "description": (
            "Evaluate dashboard screen widget specs for KPI count, chart series overload, "
            "competing primary CTAs, wide tables, and estimated whitespace ratio."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "screen_name": {"type": "string", "description": "Name of the screen/view."},
                "widgets": {
                    "type": "array",
                    "description": "List of widget specification objects.",
                    "items": {"type": "object"},
                },
                "primary_ctas": {"type": "integer", "description": "Count of primary CTA buttons."},
                "whitespace_ratio": {
                    "type": "number",
                    "description": "Optional measured whitespace ratio (0..1).",
                },
            },
            "required": ["widgets"],
        },
    },
    {
        "name": "compare_density_variants",
        "description": (
            "Compare multiple dashboard layout variants (e.g. baseline vs redesigned) "
            "and rank them by density score and clutter reduction."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "variants": {
                    "type": "array",
                    "description": "List of variant objects with name, widgets, and optional primary_ctas.",
                    "items": {"type": "object"},
                },
            },
            "required": ["variants"],
        },
    },
    {
        "name": "suggest_progressive_disclosure",
        "description": (
            "Assign dashboard widgets to above_fold, tab_or_section, or drawer_or_modal "
            "tiers to reduce cognitive load while keeping critical KPIs visible."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "widgets": {"type": "array", "description": "Widget specs.", "items": {"type": "object"}},
                "max_above_fold": {"type": "integer", "description": "Max widgets above the fold (default 6)."},
            },
            "required": ["widgets"],
        },
    },
    {
        "name": "render_density_gauge_svg",
        "description": (
            "Render a self-contained zero-CDN inline SVG gauge visualizing a screen's "
            "density score across balanced, busy, and overloaded bands."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "screen_name": {"type": "string", "description": "Screen title."},
                "widgets": {"type": "array", "description": "Widget specs.", "items": {"type": "object"}},
                "primary_ctas": {"type": "integer", "description": "Primary CTA count."},
                "whitespace_ratio": {"type": "number", "description": "Optional whitespace ratio (0..1)."},
            },
            "required": ["widgets"],
        },
    },
]


def _estimate_whitespace(widgets: list[dict[str, Any]], explicit: float | None) -> float:
    if explicit is not None:
        return round(max(0.0, min(1.0, float(explicit))), 3)
    occupied = 0.0
    for w in widgets:
        wtype = str(w.get("type") or "card").strip().lower()
        area = float(w.get("area_share", WIDGET_AREA_DEFAULTS.get(wtype, 0.10)))
        occupied += area
    # Account for container overlap/scroll folding via smooth compression
    effective = occupied / (1.0 + 0.35 * max(0.0, occupied - 0.6))
    return round(max(0.05, min(0.95, 1.0 - effective)), 3)


def audit_screen_density(
    widgets: list[dict[str, Any]],
    screen_name: str = "Dashboard",
    primary_ctas: int = 1,
    whitespace_ratio: float | None = None,
) -> dict[str, Any]:
    """Audit a dashboard widget specification for visual density and clutter."""
    if not isinstance(widgets, list):
        raise ValueError("widgets must be a list.")

    kpi_count = 0
    chart_count = 0
    total_series = 0
    table_count = 0
    max_table_cols = 0
    filter_count = 0
    banner_count = 0
    issues: list[dict[str, Any]] = []

    for idx, w in enumerate(widgets):
        if not isinstance(w, dict):
            raise ValueError(f"widgets[{idx}] must be an object.")
        wtype = str(w.get("type") or "card").strip().lower()
        label = str(w.get("label") or f"widget-{idx + 1}")
        if wtype == "kpi":
            kpi_count += 1
        elif wtype == "chart":
            chart_count += 1
            series = int(w.get("series", 1) or 1)
            total_series += series
            if series > 5:
                issues.append({
                    "rule": "chart-too-many-series", "severity": "warning", "widget": label,
                    "message": f"Chart '{label}' overlays {series} series (>5 reduces legibility).",
                    "fix": "Group tail series into 'Other' or move comparisons into small multiples.",
                })
        elif wtype == "table":
            table_count += 1
            cols = int(w.get("columns", 4) or 4)
            max_table_cols = max(max_table_cols, cols)
            if cols > 8:
                issues.append({
                    "rule": "table-too-many-columns", "severity": "warning", "widget": label,
                    "message": f"Table '{label}' displays {cols} columns (>8 increases horizontal scanning load).",
                    "fix": "Keep 5–7 core columns visible and move secondary fields into a detail drawer.",
                })
        elif wtype == "filter":
            filter_count += int(w.get("controls", 1) or 1)
        elif wtype == "banner":
            banner_count += 1

    if kpi_count > 6:
        issues.append({
            "rule": "too-many-kpis", "severity": "error" if kpi_count > 10 else "warning", "widget": screen_name,
            "message": f"Screen shows {kpi_count} KPI cards (recommended <= 6 for top-row scan).",
            "fix": "Promote 4–6 primary KPIs and nest secondary metrics inside detail tabs.",
        })
    if chart_count > 4:
        issues.append({
            "rule": "too-many-charts", "severity": "warning", "widget": screen_name,
            "message": f"Screen displays {chart_count} simultaneous charts (>4 creates visual fatigue).",
            "fix": "Split charts by analytical topic into tabs or scrollable sections.",
        })
    if primary_ctas > 2:
        issues.append({
            "rule": "competing-primary-ctas", "severity": "error", "widget": screen_name,
            "message": f"Screen has {primary_ctas} competing primary CTA buttons.",
            "fix": "Keep 1 primary CTA per viewport and demote others to secondary/ghost style.",
        })
    elif primary_ctas == 2:
        issues.append({
            "rule": "dual-primary-ctas", "severity": "warning", "widget": screen_name,
            "message": "Screen has 2 primary CTAs; verify hierarchy is unmistakable.",
            "fix": "Consider making one action secondary to sharpen user focus.",
        })
    if filter_count > 5:
        issues.append({
            "rule": "filter-bar-overload", "severity": "warning", "widget": screen_name,
            "message": f"Filter bar exposes {filter_count} simultaneous controls (>5).",
            "fix": "Surface 3 core filters and tuck the rest inside an 'Advanced filters' popover.",
        })
    if banner_count > 1:
        issues.append({
            "rule": "banner-stacking", "severity": "warning", "widget": screen_name,
            "message": f"Found {banner_count} stacked notice banners pushing core content below the fold.",
            "fix": "Consolidate banners into a single priority notice or notification tray.",
        })

    ws_ratio = _estimate_whitespace(widgets, whitespace_ratio)
    if ws_ratio < 0.20:
        issues.append({
            "rule": "low-whitespace-ratio", "severity": "error", "widget": screen_name,
            "message": f"Estimated whitespace ratio ({round(ws_ratio * 100, 1)}%) is below 20%.",
            "fix": "Increase grid gutters/padding or defer low-priority widgets behind tabs.",
        })
    elif ws_ratio < 0.28:
        issues.append({
            "rule": "tight-whitespace-ratio", "severity": "warning", "widget": screen_name,
            "message": f"Estimated whitespace ratio ({round(ws_ratio * 100, 1)}%) is tight (<28%).",
            "fix": "Trim redundant borders and add breathing room around high-density modules.",
        })

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    density_score = round(
        min(100.0, kpi_count * 5.0 + chart_count * 10.0 + total_series * 2.5 + table_count * 12.0 + max(0, primary_ctas - 1) * 8.0 + (1.0 - ws_ratio) * 30.0),
        1,
    )
    band = "balanced" if density_score <= 50 else ("busy" if density_score <= 75 else "overloaded")
    return {
        "plugin_id": PLUGIN_ID,
        "screen_name": screen_name,
        "metrics": {
            "widget_count": len(widgets),
            "kpi_count": kpi_count,
            "chart_count": chart_count,
            "total_series": total_series,
            "table_count": table_count,
            "max_table_cols": max_table_cols,
            "filter_controls": filter_count,
            "primary_ctas": primary_ctas,
            "whitespace_ratio": ws_ratio,
            "density_score": density_score,
            "band": band,
        },
        "summary": {
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0 and band != "overloaded",
        },
        "issues": issues,
    }


def compare_density_variants(variants: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare multiple dashboard layout drafts by density score."""
    if not isinstance(variants, list) or len(variants) < 2:
        raise ValueError("variants must be a list of at least 2 layouts.")
    results: list[dict[str, Any]] = []
    for idx, var in enumerate(variants):
        if not isinstance(var, dict):
            raise ValueError(f"variants[{idx}] must be an object.")
        name = str(var.get("name") or f"variant-{idx + 1}")
        audit = audit_screen_density(
            widgets=var.get("widgets", []),
            screen_name=name,
            primary_ctas=int(var.get("primary_ctas", 1)),
            whitespace_ratio=var.get("whitespace_ratio"),
        )
        results.append({
            "name": name,
            "density_score": audit["metrics"]["density_score"],
            "band": audit["metrics"]["band"],
            "whitespace_ratio": audit["metrics"]["whitespace_ratio"],
            "errors": audit["summary"]["errors"],
            "warnings": audit["summary"]["warnings"],
        })
    ranked = sorted(results, key=lambda r: (r["errors"], r["density_score"]))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended": ranked[0]["name"],
        "score_spread": round(ranked[-1]["density_score"] - ranked[0]["density_score"], 1),
        "ranked": ranked,
    }


def suggest_progressive_disclosure(
    widgets: list[dict[str, Any]],
    max_above_fold: int = 6,
) -> dict[str, Any]:
    """Partition widgets into above_fold, tab_or_section, and drawer_or_modal."""
    if not isinstance(widgets, list):
        raise ValueError("widgets must be a list.")
    prio_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    sorted_w = sorted(
        enumerate(widgets),
        key=lambda item: (prio_rank.get(str(item[1].get("priority") or "medium").lower(), 2), item[0]),
    )
    tiers: dict[str, list[str]] = {"above_fold": [], "tab_or_section": [], "drawer_or_modal": []}
    for pos, (orig_idx, w) in enumerate(sorted_w):
        lbl = str(w.get("label") or f"widget-{orig_idx + 1}")
        prio = str(w.get("priority") or "medium").lower()
        if prio in {"critical", "high"} and len(tiers["above_fold"]) < max_above_fold:
            tiers["above_fold"].append(lbl)
        elif prio == "low":
            tiers["drawer_or_modal"].append(lbl)
        else:
            tiers["tab_or_section"].append(lbl)
    return {
        "plugin_id": PLUGIN_ID,
        "max_above_fold": max_above_fold,
        "tiers": tiers,
    }


def render_density_gauge_svg(
    widgets: list[dict[str, Any]],
    screen_name: str = "Dashboard",
    primary_ctas: int = 1,
    whitespace_ratio: float | None = None,
) -> dict[str, Any]:
    """Render a zero-CDN inline SVG density gauge bar."""
    audit = audit_screen_density(widgets, screen_name=screen_name, primary_ctas=primary_ctas, whitespace_ratio=whitespace_ratio)
    score = audit["metrics"]["density_score"]
    band = audit["metrics"]["band"]
    marker_x = round(24 + (score / 100.0) * 352, 1)
    title_txt = html.escape(f"{screen_name} Density Score: {score} ({band})")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 96" width="400" height="96" role="img" aria-label="{title_txt}">'
        '<rect x="0" y="0" width="400" height="96" rx="10" fill="#ffffff" />'
        f'<text x="24" y="28" font-family="system-ui,sans-serif" font-size="14" font-weight="700" fill="#0f172a">{title_txt}</text>'
        '<rect x="24" y="42" width="176" height="18" rx="4" fill="#16a34a" />'
        '<rect x="200" y="42" width="88" height="18" fill="#d97706" />'
        '<rect x="288" y="42" width="88" height="18" rx="4" fill="#dc2626" />'
        f'<polygon points="{marker_x},38 {marker_x - 6},30 {marker_x + 6},30" fill="#0f172a" />'
        f'<line x1="{marker_x}" y1="38" x2="{marker_x}" y2="64" stroke="#0f172a" stroke-width="2" />'
        '<text x="24" y="78" font-family="system-ui,sans-serif" font-size="10" fill="#475569">0 Balanced</text>'
        '<text x="200" y="78" text-anchor="middle" font-family="system-ui,sans-serif" font-size="10" fill="#475569">50 Busy</text>'
        '<text x="376" y="78" text-anchor="end" font-family="system-ui,sans-serif" font-size="10" fill="#475569">100 Overloaded</text>'
        '</svg>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "density_score": score,
        "band": band,
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_screen_density":
        return audit_screen_density(
            widgets=args.get("widgets", []),
            screen_name=str(args.get("screen_name", "Dashboard")),
            primary_ctas=int(args.get("primary_ctas", 1)),
            whitespace_ratio=args.get("whitespace_ratio"),
        )
    if name == "compare_density_variants":
        return compare_density_variants(variants=args.get("variants", []))
    if name == "suggest_progressive_disclosure":
        return suggest_progressive_disclosure(
            widgets=args.get("widgets", []),
            max_above_fold=int(args.get("max_above_fold", 6)),
        )
    if name == "render_density_gauge_svg":
        return render_density_gauge_svg(
            widgets=args.get("widgets", []),
            screen_name=str(args.get("screen_name", "Dashboard")),
            primary_ctas=int(args.get("primary_ctas", 1)),
            whitespace_ratio=args.get("whitespace_ratio"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Dashboard Information-Density & Clutter QA CLI")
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
