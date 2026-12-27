"""CSV/JSON Dataset to Executive Markdown Report (数据表转高管摘要报表编译器).

Pure Python 3.12 standard-library plugin providing:
- CSV and JSON dataset profiling with percentiles (p50/p90/p95) and std dev
- IQR-based anomaly/outlier detection per numeric column
- Top-N and Bottom-N ranking with share-of-total computation
- Bilingual executive Markdown and zero-CDN HTML report rendering
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-csv-to-md-report"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_dataset",
        "description": "Compute summary stats, percentiles, missing counts, and IQR anomalies for CSV/JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV string or JSON array/string of objects."},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "rank_top_n",
        "description": "Rank top-N and bottom-N records by a numeric metric column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV string or JSON array/string of objects."},
                "metric_column": {"type": "string"},
                "label_column": {"type": "string", "default": ""},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
                "top_n": {"type": "integer", "default": 5},
            },
            "required": ["data", "metric_column"],
        },
    },
    {
        "name": "render_executive_markdown",
        "description": "Render a bilingual executive summary report as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV string or JSON array/string of objects."},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
                "title": {"type": "string", "default": "Executive Summary Report"},
                "metric_column": {"type": "string", "default": ""},
                "label_column": {"type": "string", "default": ""},
                "top_n": {"type": "integer", "default": 5},
            },
            "required": ["data"],
        },
    },
    {
        "name": "render_executive_html",
        "description": "Render a zero-CDN self-contained HTML executive summary report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV string or JSON array/string of objects."},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
                "title": {"type": "string", "default": "Executive Summary Report"},
                "metric_column": {"type": "string", "default": ""},
                "label_column": {"type": "string", "default": ""},
                "top_n": {"type": "integer", "default": 5},
            },
            "required": ["data"],
        },
    },
]


def _load_records(data: Any, source_format: str) -> tuple[list[str], list[dict[str, Any]]]:
    fmt = source_format.lower().strip()
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(str(data).strip()))
        headers = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader if any(str(v or "").strip() for v in r.values())]
        if not headers or not rows:
            raise ValueError("CSV input must include headers and at least one row")
        return headers, rows
    if fmt == "json":
        parsed = json.loads(data) if isinstance(data, str) else data
        if not isinstance(parsed, list) or not parsed or not isinstance(parsed[0], dict):
            raise ValueError("JSON input must be a non-empty list of objects")
        headers = []
        for obj in parsed:
            for k in obj.keys():
                ks = str(k)
                if ks not in headers:
                    headers.append(ks)
        return headers, [{str(k): v for k, v in obj.items()} for obj in parsed]
    raise ValueError(f"Unsupported source_format: {source_format}")


def _to_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().replace(",", "")
    if not s:
        return None
    if s.endswith("%"):
        s = s[:-1].strip()
    try:
        return float(s)
    except ValueError:
        return None


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    low = int(math.floor(pos))
    high = min(len(sorted_vals) - 1, low + 1)
    frac = pos - low
    return sorted_vals[low] * (1.0 - frac) + sorted_vals[high] * frac


def _fmt(v: float) -> str:
    if abs(v - round(v)) < 1e-6:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}"


def profile_dataset(data: Any, source_format: str = "csv") -> dict[str, Any]:
    """Compute column statistics, percentiles, missing rates, and IQR outliers."""
    headers, rows = _load_records(data, source_format)
    n_rows = len(rows)
    columns: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    for col in headers:
        raw_vals = [r.get(col) for r in rows]
        non_empty = [v for v in raw_vals if v is not None and str(v).strip() != ""]
        missing = n_rows - len(non_empty)
        unique_cnt = len({str(v).strip() for v in non_empty})
        nums = [n for v in non_empty if (n := _to_float(v)) is not None]

        is_numeric = bool(non_empty) and len(nums) == len(non_empty)
        col_info: dict[str, Any] = {
            "name": col,
            "type": "numeric" if is_numeric else "categorical",
            "missing_count": missing,
            "missing_pct": round(missing / n_rows * 100.0, 2),
            "unique_count": unique_cnt,
        }
        if is_numeric:
            s_nums = sorted(nums)
            mean = sum(s_nums) / len(s_nums)
            var = sum((x - mean) ** 2 for x in s_nums) / len(s_nums)
            std = math.sqrt(var)
            q1 = _percentile(s_nums, 25)
            med = _percentile(s_nums, 50)
            q3 = _percentile(s_nums, 75)
            p90 = _percentile(s_nums, 90)
            p95 = _percentile(s_nums, 95)
            iqr = q3 - q1
            low_fence = q1 - 1.5 * iqr
            high_fence = q3 + 1.5 * iqr

            col_info.update(
                {
                    "sum": round(sum(s_nums), 4),
                    "min": round(s_nums[0], 4),
                    "max": round(s_nums[-1], 4),
                    "mean": round(mean, 4),
                    "median": round(med, 4),
                    "p90": round(p90, 4),
                    "p95": round(p95, 4),
                    "std_dev": round(std, 4),
                }
            )
            if iqr > 0:
                for idx, r in enumerate(rows, start=1):
                    val = _to_float(r.get(col))
                    if val is not None and (val < low_fence or val > high_fence):
                        anomalies.append(
                            {
                                "row": idx,
                                "column": col,
                                "value": round(val, 4),
                                "direction": "high" if val > high_fence else "low",
                                "fence": round(high_fence if val > high_fence else low_fence, 4),
                            }
                        )
        columns.append(col_info)

    return {
        "row_count": n_rows,
        "column_count": len(headers),
        "numeric_columns": [c["name"] for c in columns if c["type"] == "numeric"],
        "categorical_columns": [c["name"] for c in columns if c["type"] == "categorical"],
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
        "columns": columns,
    }


def rank_top_n(
    data: Any,
    metric_column: str,
    label_column: str = "",
    source_format: str = "csv",
    top_n: int = 5,
) -> dict[str, Any]:
    """Rank top-N and bottom-N rows by a numeric metric with share-of-total %."""
    if top_n <= 0:
        raise ValueError("top_n must be positive")
    headers, rows = _load_records(data, source_format)
    if metric_column not in headers:
        raise ValueError(f"Metric column '{metric_column}' not found")
    lbl_col = label_column if (label_column and label_column in headers) else (
        next((h for h in headers if h != metric_column), metric_column)
    )

    scored: list[tuple[str, float]] = []
    for idx, r in enumerate(rows, start=1):
        val = _to_float(r.get(metric_column))
        if val is None:
            continue
        lbl = str(r.get(lbl_col) or f"Row {idx}").strip()
        scored.append((lbl, val))

    total = sum(v for _, v in scored)
    desc = sorted(scored, key=lambda x: x[1], reverse=True)
    asc = sorted(scored, key=lambda x: x[1])

    def _pack(items: list[tuple[str, float]]) -> list[dict[str, Any]]:
        out = []
        for rank_idx, (lbl, val) in enumerate(items[:top_n], start=1):
            share = round((val / total) * 100.0, 2) if total > 0 else 0.0
            out.append({"rank": rank_idx, "label": lbl, "value": round(val, 4), "share_pct": share})
        return out

    return {
        "metric_column": metric_column,
        "label_column": lbl_col,
        "total": round(total, 4),
        "top": _pack(desc),
        "bottom": _pack(asc),
    }


def render_executive_markdown(
    data: Any,
    source_format: str = "csv",
    title: str = "Executive Summary Report",
    metric_column: str = "",
    label_column: str = "",
    top_n: int = 5,
) -> dict[str, Any]:
    """Render a polished bilingual executive summary report as Markdown."""
    prof = profile_dataset(data, source_format=source_format)
    chosen_metric = metric_column or (prof["numeric_columns"][0] if prof["numeric_columns"] else "")
    ranking = rank_top_n(data, chosen_metric, label_column=label_column, source_format=source_format, top_n=top_n) if chosen_metric else None

    lines = [
        f"# {title}",
        "",
        f"- **Rows / 行数:** `{prof['row_count']:,}` | **Columns / 字段数:** `{prof['column_count']}`",
        f"- **Numeric Metrics / 数值指标:** {len(prof['numeric_columns'])} | **IQR Anomalies / 异常值:** `{prof['anomaly_count']}`",
        "",
    ]

    num_cols = [c for c in prof["columns"] if c["type"] == "numeric"]
    if num_cols:
        lines.extend([
            "## Summary Statistics / 指标统计摘要",
            "",
            "| Column | Sum | Mean | Median | P90 | Min | Max | Std Dev |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for c in num_cols:
            lines.append(
                f"| `{c['name']}` | {_fmt(c['sum'])} | {_fmt(c['mean'])} | {_fmt(c['median'])} | "
                f"{_fmt(c['p90'])} | {_fmt(c['min'])} | {_fmt(c['max'])} | {_fmt(c['std_dev'])} |"
            )
        lines.append("")

    if ranking:
        lines.extend([
            f"## Top {len(ranking['top'])} by `{ranking['metric_column']}` / 排名",
            "",
            "| Rank | Label | Value | Share |",
            "| ---: | --- | ---: | ---: |",
        ])
        for item in ranking["top"]:
            lines.append(f"| {item['rank']} | {item['label'].replace('|', '/')} | {_fmt(item['value'])} | {item['share_pct']:.1f}% |")
        lines.append("")

    if prof["anomalies"]:
        lines.extend(["## Anomaly Alerts / 异常值提醒", ""])
        for a in prof["anomalies"][:10]:
            lines.append(f"- Row `{a['row']}` · `{a['column']}` = **{_fmt(a['value'])}** ({a['direction']} outlier, fence {_fmt(a['fence'])})")

    return {
        "row_count": prof["row_count"],
        "anomaly_count": prof["anomaly_count"],
        "markdown": "\n".join(lines).strip(),
    }


def render_executive_html(
    data: Any,
    source_format: str = "csv",
    title: str = "Executive Summary Report",
    metric_column: str = "",
    label_column: str = "",
    top_n: int = 5,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML executive summary report."""
    prof = profile_dataset(data, source_format=source_format)
    chosen_metric = metric_column or (prof["numeric_columns"][0] if prof["numeric_columns"] else "")
    ranking = rank_top_n(data, chosen_metric, label_column=label_column, source_format=source_format, top_n=top_n) if chosen_metric else None
    safe_title = html.escape(title)

    stat_rows = "".join(
        "<tr>"
        f"<td><code>{html.escape(c['name'])}</code></td>"
        f"<td class=\"num\">{_fmt(c['sum'])}</td><td class=\"num\">{_fmt(c['mean'])}</td>"
        f"<td class=\"num\">{_fmt(c['median'])}</td><td class=\"num\">{_fmt(c['p90'])}</td>"
        f"<td class=\"num\">{_fmt(c['min'])}</td><td class=\"num\">{_fmt(c['max'])}</td>"
        "</tr>"
        for c in prof["columns"]
        if c["type"] == "numeric"
    )
    rank_html = ""
    if ranking and ranking["top"]:
        max_val = max((it["value"] for it in ranking["top"]), default=1.0) or 1.0
        bars = "".join(
            f'<div class="bar-row"><div class="bar-lbl">{html.escape(it["label"])}</div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{max(2.0, (it["value"] / max_val) * 100.0):.1f}%"></div></div>'
            f'<div class="bar-val">{_fmt(it["value"])} ({it["share_pct"]:.1f}%)</div></div>'
            for it in ranking["top"]
        )
        rank_html = f'<section><h2>Top {len(ranking["top"])} · {html.escape(ranking["metric_column"])}</h2>{bars}</section>'

    anomaly_html = ""
    if prof["anomalies"]:
        items_li = "".join(
            f"<li>Row {a['row']} &middot; <code>{html.escape(a['column'])}</code> = <strong>{_fmt(a['value'])}</strong> ({a['direction']})</li>"
            for a in prof["anomalies"][:10]
        )
        anomaly_html = f'<section class="anoms"><h2>IQR Anomalies / 异常提醒</h2><ul>{items_li}</ul></section>'

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 960px; margin: 0 auto; }
    h1 { margin: 0 0 16px 0; color: #0f172a; font-size: 1.6rem; }
    h2 { margin: 22px 0 10px 0; font-size: 1.15rem; color: #163a5f; }
    .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 16px; }
    .kpi .v { font-size: 1.45rem; font-weight: 700; color: #163a5f; }
    .kpi .l { font-size: 0.78rem; color: #64748b; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.9rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; }
    th { background: #163a5f; color: #ffffff; }
    .bar-row { display: grid; grid-template-columns: 160px 1fr 130px; gap: 10px; align-items: center; margin: 8px 0; font-size: 0.88rem; }
    .bar-track { background: #e2e8f0; border-radius: 4px; height: 14px; overflow: hidden; }
    .bar-fill { background: #2563eb; height: 100%; border-radius: 4px; }
    .bar-val { text-align: right; color: #334155; font-variant-numeric: tabular-nums; }
    .anoms { background: #fff7ed; border: 1px solid #fdba74; border-radius: 8px; padding: 12px 18px; margin-top: 20px; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        '<div class="kpis">'
        f'<div class="kpi"><div class="v">{prof["row_count"]:,}</div><div class="l">Rows / 行数</div></div>'
        f'<div class="kpi"><div class="v">{prof["column_count"]}</div><div class="l">Columns / 字段</div></div>'
        f'<div class="kpi"><div class="v">{len(prof["numeric_columns"])}</div><div class="l">Metrics / 指标</div></div>'
        f'<div class="kpi"><div class="v">{prof["anomaly_count"]}</div><div class="l">Anomalies / 异常</div></div>'
        "</div>"
        f'<section><h2>Summary Statistics / 指标统计</h2><table><thead><tr><th>Column</th><th class="num">Sum</th><th class="num">Mean</th><th class="num">Median</th><th class="num">P90</th><th class="num">Min</th><th class="num">Max</th></tr></thead><tbody>{stat_rows}</tbody></table></section>'
        f"{rank_html}{anomaly_html}</div></body></html>"
    )
    return {"row_count": prof["row_count"], "anomaly_count": prof["anomaly_count"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "profile_dataset":
        return profile_dataset(data=args.get("data", ""), source_format=args.get("source_format", "csv"))
    if name == "rank_top_n":
        return rank_top_n(
            data=args.get("data", ""),
            metric_column=args.get("metric_column", ""),
            label_column=args.get("label_column", ""),
            source_format=args.get("source_format", "csv"),
            top_n=int(args.get("top_n", 5)),
        )
    if name == "render_executive_markdown":
        return render_executive_markdown(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Executive Summary Report"),
            metric_column=args.get("metric_column", ""),
            label_column=args.get("label_column", ""),
            top_n=int(args.get("top_n", 5)),
        )
    if name == "render_executive_html":
        return render_executive_html(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Executive Summary Report"),
            metric_column=args.get("metric_column", ""),
            label_column=args.get("label_column", ""),
            top_n=int(args.get("top_n", 5)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="CSV/JSON Dataset to Executive Markdown Report CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
