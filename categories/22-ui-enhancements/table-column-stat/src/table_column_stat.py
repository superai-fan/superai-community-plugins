"""Tabular Column Summary & Mini-Bar HTML (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-table-column-stat"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_table_columns",
        "description": (
            "Compute per-column type, null percentage, distinct count, and numeric "
            "min/median/max/mean statistics across tabular row objects."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "description": "List of row dictionaries.",
                    "items": {"type": "object"},
                },
                "columns": {
                    "type": "array",
                    "description": "Optional ordered list of column names.",
                    "items": {"type": "string"},
                },
            },
            "required": ["rows"],
        },
    },
    {
        "name": "render_databar_svg",
        "description": (
            "Render a compact zero-CDN inline proportional SVG data bar for a numeric "
            "value inside a min..max column range."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "description": "Cell numeric value."},
                "min_val": {"type": "number", "description": "Column minimum value."},
                "max_val": {"type": "number", "description": "Column maximum value."},
                "width": {"type": "integer", "description": "SVG width in px (default 84)."},
                "height": {"type": "integer", "description": "SVG height in px (default 10)."},
                "color": {"type": "string", "description": "Bar fill hex color."},
            },
            "required": ["value", "min_val", "max_val"],
        },
    },
    {
        "name": "render_profiled_table_html",
        "description": (
            "Render an accessible zero-CDN HTML5 data table with inline proportional SVG "
            "data bars for numeric columns and a summary footer row."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "description": "List of row dicts.", "items": {"type": "object"}},
                "title": {"type": "string", "description": "Table caption title."},
                "columns": {"type": "array", "description": "Optional column order.", "items": {"type": "string"}},
                "theme": {"type": "string", "enum": ["light", "dark"], "description": "Color theme."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "render_column_summary_html",
        "description": (
            "Render a zero-CDN HTML column-health summary table showing type, null %, "
            "distinct count, and min/median/max distributions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "description": "List of row dicts.", "items": {"type": "object"}},
                "title": {"type": "string", "description": "Summary caption title."},
                "theme": {"type": "string", "enum": ["light", "dark"], "description": "Color theme."},
            },
            "required": ["rows"],
        },
    },
]


def _is_null(val: Any) -> bool:
    return val is None or (isinstance(val, str) and val.strip() == "")


def _is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _discover_columns(rows: list[dict[str, Any]], explicit: list[str] | None) -> list[str]:
    if explicit:
        return [str(c) for c in explicit]
    cols: list[str] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        for k in row.keys():
            ks = str(k)
            if ks not in seen:
                seen.add(ks)
                cols.append(ks)
    return cols


def profile_table_columns(
    rows: list[dict[str, Any]],
    columns: list[str] | None = None,
) -> dict[str, Any]:
    """Compute column statistics across tabular records."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list.")
    if not rows:
        return {"plugin_id": PLUGIN_ID, "row_count": 0, "column_count": 0, "columns": []}

    col_names = _discover_columns(rows, columns)
    profiles: list[dict[str, Any]] = []
    total_rows = len(rows)

    for col in col_names:
        values = [r.get(col) if isinstance(r, dict) else None for r in rows]
        null_count = sum(1 for v in values if _is_null(v))
        non_null = [v for v in values if not _is_null(v)]
        null_pct = round((null_count / total_rows) * 100.0, 2)
        distinct = len({json.dumps(v, sort_keys=True, default=str) for v in non_null})

        numeric_vals = [float(v) for v in non_null if _is_num(v)]
        is_numeric = bool(non_null) and len(numeric_vals) == len(non_null)

        entry: dict[str, Any] = {
            "name": col,
            "type": "numeric" if is_numeric else ("empty" if not non_null else "categorical"),
            "non_null_count": len(non_null),
            "null_count": null_count,
            "null_pct": null_pct,
            "distinct_count": distinct,
        }
        if is_numeric:
            entry["min"] = round(min(numeric_vals), 2)
            entry["median"] = round(float(statistics.median(numeric_vals)), 2)
            entry["max"] = round(max(numeric_vals), 2)
            entry["mean"] = round(float(statistics.fmean(numeric_vals)), 2)
            entry["sum"] = round(sum(numeric_vals), 2)
        profiles.append(entry)

    return {
        "plugin_id": PLUGIN_ID,
        "row_count": total_rows,
        "column_count": len(profiles),
        "columns": profiles,
    }


def render_databar_svg(
    value: float,
    min_val: float,
    max_val: float,
    width: int = 84,
    height: int = 10,
    color: str = "#2563eb",
) -> dict[str, Any]:
    """Render an inline proportional SVG data bar."""
    if not _is_num(value) or not _is_num(min_val) or not _is_num(max_val):
        raise ValueError("value, min_val, and max_val must be numeric.")
    w = max(24, int(width))
    h = max(6, int(height))
    lo = min(0.0, float(min_val))
    hi = float(max_val)
    span = (hi - lo) if hi > lo else 1.0
    ratio = max(0.0, min(1.0, (float(value) - lo) / span))
    fill_w = round(ratio * w, 1)
    aria = f"Value {value:g} ({round(ratio * 100, 1)}% of {lo:g} to {hi:g})"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{html.escape(aria)}">'
        f'<rect x="0" y="0" width="{w}" height="{h}" rx="3" fill="#e2e8f0" />'
        f'<rect x="0" y="0" width="{fill_w}" height="{h}" rx="3" fill="{html.escape(color)}" />'
        f'</svg>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "ratio": round(ratio, 4),
        "svg": svg,
    }


def _theme_tokens(theme: str) -> dict[str, str]:
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    if theme == "dark":
        return {
            "bg": "#0f172a", "fg": "#f8fafc", "muted": "#94a3b8",
            "border": "#334155", "head": "#1e293b", "bar": "#60a5fa",
        }
    return {
        "bg": "#ffffff", "fg": "#0f172a", "muted": "#475569",
        "border": "#e2e8f0", "head": "#f8fafc", "bar": "#2563eb",
    }


def render_profiled_table_html(
    rows: list[dict[str, Any]],
    title: str = "Data Table",
    columns: list[str] | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible zero-CDN HTML table with inline numeric SVG bars."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list.")
    pal = _theme_tokens(theme)
    prof = profile_table_columns(rows, columns=columns)
    col_defs = prof["columns"]

    style = (
        f".tstat-wrap{{overflow-x:auto;background:{pal['bg']};color:{pal['fg']};padding:12px;"
        f"border:1px solid {pal['border']};border-radius:10px;font-family:system-ui,sans-serif;}}"
        f".tstat-tbl{{width:100%;border-collapse:collapse;font-size:13px;}}"
        f".tstat-tbl caption{{text-align:left;font-weight:700;font-size:15px;padding-bottom:8px;}}"
        f".tstat-tbl th,.tstat-tbl td{{padding:7px 10px;border-bottom:1px solid {pal['border']};text-align:left;vertical-align:middle;}}"
        f".tstat-tbl thead th{{background:{pal['head']};color:{pal['muted']};font-size:12px;}}"
        f".tstat-tbl tfoot td{{background:{pal['head']};color:{pal['muted']};font-size:11px;font-variant-numeric:tabular-nums;}}"
        f".tstat-num{{display:inline-flex;align-items:center;gap:8px;font-variant-numeric:tabular-nums;}}"
    )

    head_cells = "".join(f'<th scope="col">{html.escape(c["name"])}</th>' for c in col_defs)
    body_rows: list[str] = []
    for row in rows:
        cells: list[str] = []
        for c in col_defs:
            val = row.get(c["name"]) if isinstance(row, dict) else None
            if _is_null(val):
                cells.append(f'<td style="color:{pal["muted"]};">&mdash;</td>')
            elif c["type"] == "numeric" and _is_num(val):
                bar = render_databar_svg(float(val), c["min"], c["max"], color=pal["bar"])["svg"]
                cells.append(f'<td><span class="tstat-num"><span>{val:g}</span>{bar}</span></td>')
            else:
                cells.append(f'<td>{html.escape(str(val))}</td>')
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    foot_cells: list[str] = []
    for c in col_defs:
        if c["type"] == "numeric":
            foot_cells.append(
                f'<td>min {c["min"]:g} | med {c["median"]:g} | max {c["max"]:g} | null {c["null_pct"]:g}%</td>'
            )
        else:
            foot_cells.append(f'<td>{c["distinct_count"]} uniq | null {c["null_pct"]:g}%</td>')

    out_html = (
        f'<style>{style}</style>'
        f'<div class="tstat-wrap" role="region" aria-label="{html.escape(title)}" tabindex="0">'
        f'<table class="tstat-tbl"><caption>{html.escape(title)}</caption>'
        f'<thead><tr>{head_cells}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'<tfoot><tr>{"".join(foot_cells)}</tr></tfoot>'
        f'</table></div>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "row_count": len(rows),
        "column_count": len(col_defs),
        "html": out_html,
    }


def render_column_summary_html(
    rows: list[dict[str, Any]],
    title: str = "Column Distribution Summary",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN HTML table summarizing column health and distributions."""
    prof = profile_table_columns(rows)
    pal = _theme_tokens(theme)
    body_rows: list[str] = []
    for c in prof["columns"]:
        null_bar = render_databar_svg(
            c["null_pct"], 0, 100, width=60, height=8,
            color="#dc2626" if c["null_pct"] >= 20 else pal["bar"],
        )["svg"]
        dist = (
            f'{c["min"]:g} / {c["median"]:g} / {c["max"]:g}'
            if c["type"] == "numeric"
            else "—"
        )
        body_rows.append(
            "<tr>"
            f'<th scope="row">{html.escape(c["name"])}</th>'
            f'<td>{c["type"]}</td>'
            f'<td>{c["distinct_count"]}</td>'
            f'<td><span style="display:inline-flex;align-items:center;gap:6px;">{c["null_pct"]:g}%{null_bar}</span></td>'
            f'<td>{dist}</td>'
            "</tr>"
        )
    out_html = (
        f'<div role="region" aria-label="{html.escape(title)}" style="overflow-x:auto;background:{pal["bg"]};color:{pal["fg"]};padding:12px;border:1px solid {pal["border"]};border-radius:10px;font-family:system-ui,sans-serif;">'
        f'<table style="width:100%;border-collapse:collapse;font-size:13px;">'
        f'<caption style="text-align:left;font-weight:700;padding-bottom:8px;">{html.escape(title)}</caption>'
        '<thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col">Distinct</th><th scope="col">Null %</th><th scope="col">Min / Median / Max</th></tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "column_count": prof["column_count"],
        "html": out_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "profile_table_columns":
        return profile_table_columns(rows=args.get("rows", []), columns=args.get("columns"))
    if name == "render_databar_svg":
        return render_databar_svg(
            value=args.get("value", 0),
            min_val=args.get("min_val", 0),
            max_val=args.get("max_val", 100),
            width=int(args.get("width", 84)),
            height=int(args.get("height", 10)),
            color=str(args.get("color", "#2563eb")),
        )
    if name == "render_profiled_table_html":
        return render_profiled_table_html(
            rows=args.get("rows", []),
            title=str(args.get("title", "Data Table")),
            columns=args.get("columns"),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_column_summary_html":
        return render_column_summary_html(
            rows=args.get("rows", []),
            title=str(args.get("title", "Column Distribution Summary")),
            theme=str(args.get("theme", "light")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Tabular Column Summary & Mini-Bar HTML CLI")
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
