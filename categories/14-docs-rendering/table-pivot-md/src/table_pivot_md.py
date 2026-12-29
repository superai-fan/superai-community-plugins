"""Multi-dimension pivot aggregation and CJK-aligned Markdown/HTML table compiler."""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-table-pivot-md"

_AGGS = ("sum", "avg", "count", "min", "max")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pivot_matrix",
        "description": "Compute a row-by-column pivot table with subtotals and grand total.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "row_field": {"type": "string"},
                "col_field": {"type": "string"},
                "value_field": {"type": "string"},
                "agg": {"type": "string", "enum": list(_AGGS)},
                "include_totals": {"type": "boolean"},
            },
            "required": ["rows", "row_field", "col_field"],
        },
    },
    {
        "name": "render_pivot_markdown",
        "description": "Render a CJK-width-aligned Markdown pivot table with optional percent-of-total share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "row_field": {"type": "string"},
                "col_field": {"type": "string"},
                "value_field": {"type": "string"},
                "agg": {"type": "string", "enum": list(_AGGS)},
                "decimals": {"type": "integer"},
                "show_percent": {"type": "boolean"},
                "include_totals": {"type": "boolean"},
            },
            "required": ["rows", "row_field", "col_field"],
        },
    },
    {
        "name": "render_pivot_html",
        "description": "Render a zero-CDN self-contained HTML pivot table with inline styling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "row_field": {"type": "string"},
                "col_field": {"type": "string"},
                "value_field": {"type": "string"},
                "agg": {"type": "string", "enum": list(_AGGS)},
                "title": {"type": "string"},
                "decimals": {"type": "integer"},
                "show_percent": {"type": "boolean"},
            },
            "required": ["rows", "row_field", "col_field"],
        },
    },
    {
        "name": "compute_group_rollup",
        "description": "Compute multi-key rollup aggregations sorted by metric value descending.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "group_fields": {"type": "array", "items": {"type": "string"}},
                "value_field": {"type": "string"},
                "agg": {"type": "string", "enum": list(_AGGS)},
            },
            "required": ["rows", "group_fields"],
        },
    },
]


def _display_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad_cell(text: str, target_width: int, align: str = "left") -> str:
    pad = max(0, target_width - _display_width(text))
    if align == "right":
        return (" " * pad) + text
    if align == "center":
        left = pad // 2
        return (" " * left) + text + (" " * (pad - left))
    return text + (" " * pad)


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    raw = str(val).strip().replace(",", "")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _aggregate(values: list[float], agg: str, count_all: int) -> float | int | None:
    if agg == "count":
        return count_all
    if not values:
        return None
    if agg == "sum":
        return sum(values)
    if agg == "avg":
        return sum(values) / len(values)
    if agg == "min":
        return min(values)
    if agg == "max":
        return max(values)
    raise ValueError(f"Unsupported agg: {agg}")


def _fmt_value(val: float | int | None, agg: str, decimals: int, grand_total: float | int | None, show_percent: bool) -> str:
    if val is None:
        return "-"
    if agg == "count":
        base = f"{int(val)}"
    else:
        base = f"{float(val):,.{decimals}f}"
    if show_percent and grand_total and float(grand_total) != 0.0 and agg in ("sum", "count"):
        pct = (float(val) / float(grand_total)) * 100.0
        return f"{base} ({pct:.1f}%)"
    return base


def compute_pivot_matrix(
    rows: list[dict[str, Any]],
    row_field: str,
    col_field: str,
    value_field: str | None = None,
    agg: str = "sum",
    include_totals: bool = True,
) -> dict[str, Any]:
    """Compute a structured row x col pivot matrix with optional rollups."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    if agg not in _AGGS:
        raise ValueError(f"Unsupported agg: {agg}")
    if not row_field or not col_field:
        raise ValueError("row_field and col_field are required")
    if agg != "count" and not value_field:
        raise ValueError("value_field is required for numeric aggregations")

    row_keys: list[str] = []
    col_keys: list[str] = []
    seen_r: set[str] = set()
    seen_c: set[str] = set()
    cell_vals: dict[tuple[str, str], list[float]] = defaultdict(list)
    cell_cnt: dict[tuple[str, str], int] = defaultdict(int)
    row_vals: dict[str, list[float]] = defaultdict(list)
    row_cnt: dict[str, int] = defaultdict(int)
    col_vals: dict[str, list[float]] = defaultdict(list)
    col_cnt: dict[str, int] = defaultdict(int)
    all_vals: list[float] = []
    all_cnt = 0

    for item in rows:
        if not isinstance(item, dict):
            continue
        rk = str(item.get(row_field, "(blank)"))
        ck = str(item.get(col_field, "(blank)"))
        if rk not in seen_r:
            seen_r.add(rk)
            row_keys.append(rk)
        if ck not in seen_c:
            seen_c.add(ck)
            col_keys.append(ck)

        cell_cnt[(rk, ck)] += 1
        row_cnt[rk] += 1
        col_cnt[ck] += 1
        all_cnt += 1

        if value_field is not None:
            num = _to_float(item.get(value_field))
            if num is not None:
                cell_vals[(rk, ck)].append(num)
                row_vals[rk].append(num)
                col_vals[ck].append(num)
                all_vals.append(num)

    matrix: dict[str, dict[str, float | int | None]] = {}
    for rk in row_keys:
        matrix[rk] = {
            ck: _aggregate(cell_vals[(rk, ck)], agg, cell_cnt[(rk, ck)])
            for ck in col_keys
        }

    row_totals = {rk: _aggregate(row_vals[rk], agg, row_cnt[rk]) for rk in row_keys} if include_totals else {}
    col_totals = {ck: _aggregate(col_vals[ck], agg, col_cnt[ck]) for ck in col_keys} if include_totals else {}
    grand_total = _aggregate(all_vals, agg, all_cnt) if include_totals else None

    return {
        "row_field": row_field,
        "col_field": col_field,
        "value_field": value_field,
        "agg": agg,
        "row_keys": row_keys,
        "col_keys": col_keys,
        "matrix": matrix,
        "row_totals": row_totals,
        "col_totals": col_totals,
        "grand_total": grand_total,
        "record_count": all_cnt,
    }


def render_pivot_markdown(
    rows: list[dict[str, Any]],
    row_field: str,
    col_field: str,
    value_field: str | None = None,
    agg: str = "sum",
    decimals: int = 2,
    show_percent: bool = False,
    include_totals: bool = True,
) -> dict[str, Any]:
    """Render a CJK-width-aligned Markdown pivot table."""
    piv = compute_pivot_matrix(
        rows, row_field, col_field, value_field=value_field, agg=agg, include_totals=include_totals
    )
    if not piv["row_keys"]:
        return {"markdown": "_No data_", "row_count": 0, "col_count": 0}

    headers = [row_field] + piv["col_keys"]
    if include_totals:
        headers.append("Total")

    table_rows: list[list[str]] = []
    grand = piv["grand_total"]
    for rk in piv["row_keys"]:
        line = [rk]
        for ck in piv["col_keys"]:
            line.append(_fmt_value(piv["matrix"][rk][ck], agg, decimals, grand, show_percent))
        if include_totals:
            line.append(_fmt_value(piv["row_totals"][rk], agg, decimals, grand, show_percent))
        table_rows.append(line)

    if include_totals:
        tot_line = ["Total"]
        for ck in piv["col_keys"]:
            tot_line.append(_fmt_value(piv["col_totals"][ck], agg, decimals, grand, show_percent))
        tot_line.append(_fmt_value(grand, agg, decimals, grand, False))
        table_rows.append(tot_line)

    widths = [_display_width(h) for h in headers]
    for r in table_rows:
        for idx, cell in enumerate(r):
            widths[idx] = max(widths[idx], _display_width(cell))

    head_md = "| " + " | ".join(_pad_cell(h, widths[i], "left" if i == 0 else "right") for i, h in enumerate(headers)) + " |"
    sep_parts = [":" + "-" * max(2, widths[0] - 1)]
    for w in widths[1:]:
        sep_parts.append("-" * max(2, w - 1) + ":")
    sep_md = "| " + " | ".join(sep_parts) + " |"

    body_md = [
        "| " + " | ".join(_pad_cell(c, widths[i], "left" if i == 0 else "right") for i, c in enumerate(r)) + " |"
        for r in table_rows
    ]
    return {
        "markdown": "\n".join([head_md, sep_md] + body_md),
        "row_count": len(piv["row_keys"]),
        "col_count": len(piv["col_keys"]),
        "grand_total": grand,
    }


def render_pivot_html(
    rows: list[dict[str, Any]],
    row_field: str,
    col_field: str,
    value_field: str | None = None,
    agg: str = "sum",
    title: str = "Pivot Report",
    decimals: int = 2,
    show_percent: bool = False,
) -> dict[str, Any]:
    """Render a self-contained zero-CDN HTML pivot table."""
    piv = compute_pivot_matrix(rows, row_field, col_field, value_field=value_field, agg=agg, include_totals=True)
    esc = html.escape
    grand = piv["grand_total"]
    headers = [row_field] + piv["col_keys"] + ["Total"]

    parts = [
        '<section class="pivot-wrap" style="font-family:system-ui,sans-serif;overflow-x:auto">',
        f'<h2 style="margin:0 0 8px 0;font-size:16px">{esc(title)}</h2>',
        '<table style="border-collapse:collapse;width:100%;font-size:13px">',
        "<thead><tr>",
    ]
    for idx, h in enumerate(headers):
        align = "left" if idx == 0 else "right"
        parts.append(
            f'<th scope="col" style="text-align:{align};padding:6px 10px;'
            f'border-bottom:2px solid #cbd5e1;background:#f8fafc">{esc(h)}</th>'
        )
    parts.append("</tr></thead><tbody>")

    for rk in piv["row_keys"]:
        parts.append(f'<tr><th scope="row" style="text-align:left;padding:6px 10px;border-bottom:1px solid #e2e8f0">{esc(rk)}</th>')
        for ck in piv["col_keys"]:
            val_txt = _fmt_value(piv["matrix"][rk][ck], agg, decimals, grand, show_percent)
            parts.append(f'<td style="text-align:right;padding:6px 10px;border-bottom:1px solid #e2e8f0">{esc(val_txt)}</td>')
        rt_txt = _fmt_value(piv["row_totals"][rk], agg, decimals, grand, show_percent)
        parts.append(f'<td style="text-align:right;font-weight:600;padding:6px 10px;border-bottom:1px solid #e2e8f0">{esc(rt_txt)}</td></tr>')

    parts.append('<tfoot><tr style="background:#f1f5f9;font-weight:700"><th scope="row" style="text-align:left;padding:6px 10px">Total</th>')
    for ck in piv["col_keys"]:
        ct_txt = _fmt_value(piv["col_totals"][ck], agg, decimals, grand, show_percent)
        parts.append(f'<td style="text-align:right;padding:6px 10px">{esc(ct_txt)}</td>')
    gt_txt = _fmt_value(grand, agg, decimals, grand, False)
    parts.append(f'<td style="text-align:right;padding:6px 10px">{esc(gt_txt)}</td></tr></tfoot>')
    parts.append("</tbody></table></section>")

    return {"html": "".join(parts), "row_count": len(piv["row_keys"]), "col_count": len(piv["col_keys"])}


def compute_group_rollup(
    rows: list[dict[str, Any]],
    group_fields: list[str],
    value_field: str | None = None,
    agg: str = "sum",
) -> dict[str, Any]:
    """Aggregate rows by one or more keys and sort descending by metric value."""
    if not isinstance(group_fields, list) or not group_fields:
        raise ValueError("group_fields must be a non-empty list")
    if agg not in _AGGS:
        raise ValueError(f"Unsupported agg: {agg}")
    if agg != "count" and not value_field:
        raise ValueError("value_field is required for numeric aggregations")

    buckets: dict[tuple[str, ...], list[float]] = defaultdict(list)
    counts: dict[tuple[str, ...], int] = defaultdict(int)
    for item in rows:
        if not isinstance(item, dict):
            continue
        key = tuple(str(item.get(f, "(blank)")) for f in group_fields)
        counts[key] += 1
        if value_field is not None:
            num = _to_float(item.get(value_field))
            if num is not None:
                buckets[key].append(num)

    results: list[dict[str, Any]] = []
    for key, cnt in counts.items():
        metric = _aggregate(buckets[key], agg, cnt)
        rec = {f: key[i] for i, f in enumerate(group_fields)}
        rec["value"] = round(metric, 4) if isinstance(metric, float) else metric
        rec["count"] = cnt
        results.append(rec)

    results.sort(key=lambda r: (r["value"] is not None, r["value"] or 0), reverse=True)
    return {"group_count": len(results), "agg": agg, "groups": results}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "compute_pivot_matrix":
        return compute_pivot_matrix(
            args.get("rows", []),
            row_field=str(args.get("row_field", "")),
            col_field=str(args.get("col_field", "")),
            value_field=args.get("value_field"),
            agg=str(args.get("agg", "sum")),
            include_totals=bool(args.get("include_totals", True)),
        )
    if name == "render_pivot_markdown":
        return render_pivot_markdown(
            args.get("rows", []),
            row_field=str(args.get("row_field", "")),
            col_field=str(args.get("col_field", "")),
            value_field=args.get("value_field"),
            agg=str(args.get("agg", "sum")),
            decimals=int(args.get("decimals", 2)),
            show_percent=bool(args.get("show_percent", False)),
            include_totals=bool(args.get("include_totals", True)),
        )
    if name == "render_pivot_html":
        return render_pivot_html(
            args.get("rows", []),
            row_field=str(args.get("row_field", "")),
            col_field=str(args.get("col_field", "")),
            value_field=args.get("value_field"),
            agg=str(args.get("agg", "sum")),
            title=str(args.get("title", "Pivot Report")),
            decimals=int(args.get("decimals", 2)),
            show_percent=bool(args.get("show_percent", False)),
        )
    if name == "compute_group_rollup":
        return compute_group_rollup(
            args.get("rows", []),
            group_fields=args.get("group_fields", []),
            value_field=args.get("value_field"),
            agg=str(args.get("agg", "sum")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pivot table Markdown/HTML compiler CLI")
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
