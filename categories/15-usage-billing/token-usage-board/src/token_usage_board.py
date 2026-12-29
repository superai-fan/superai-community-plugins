"""Token Usage Board — pure-Python 3.12 stdlib token ledger & dashboard engine."""

from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-token-usage-board"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rollup_usage",
        "description": "Aggregate token ledger records into totals, daily/weekly/model/project rollups, and trend statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {
                    "type": "array",
                    "description": "List of usage records with date/timestamp, model, project, and token counts.",
                    "items": {"type": "object"},
                },
                "moving_avg_window": {"type": "integer", "minimum": 1, "default": 3},
            },
            "required": ["records"],
        },
    },
    {
        "name": "render_dashboard",
        "description": "Generate Markdown summary tables and a self-contained inline SVG bar chart from usage records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "group_by": {
                    "type": "string",
                    "enum": ["daily", "weekly", "model", "project"],
                    "default": "daily",
                },
                "title": {"type": "string", "default": "Token Usage Dashboard"},
                "metric": {
                    "type": "string",
                    "enum": ["total_tokens", "cost_usd", "input_tokens", "output_tokens"],
                    "default": "total_tokens",
                },
                "width": {"type": "integer", "minimum": 320, "maximum": 1400, "default": 680},
                "height": {"type": "integer", "minimum": 180, "maximum": 800, "default": 280},
            },
            "required": ["records"],
        },
    },
    {
        "name": "detect_usage_anomalies",
        "description": "Detect daily token or cost spikes using median-ratio and z-score rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "metric": {
                    "type": "string",
                    "enum": ["total_tokens", "cost_usd"],
                    "default": "total_tokens",
                },
                "z_threshold": {"type": "number", "minimum": 0.5, "default": 1.8},
                "median_ratio_threshold": {"type": "number", "minimum": 1.1, "default": 2.0},
            },
            "required": ["records"],
        },
    },
]

_TOKEN_FIELDS = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens")


def _new_bucket() -> dict[str, Any]:
    return {
        "records": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cached_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
    }


def _parse_date(rec: dict[str, Any]) -> dt.date:
    raw = rec.get("date") or rec.get("timestamp")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Each record must include a non-empty 'date' or 'timestamp' string")
    text = raw.strip()
    if len(text) >= 10:
        try:
            return dt.date.fromisoformat(text[:10])
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date/timestamp: {raw!r}") from exc
    raise ValueError(f"Invalid ISO date/timestamp: {raw!r}")


def _to_nonneg_int(value: Any, name: str) -> int:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a non-negative number")
    if value < 0:
        raise ValueError(f"{name} cannot be negative")
    return int(round(value))


def _to_nonneg_float(value: Any, name: str) -> float:
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a non-negative number")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return float(value)


def _normalize_records(records: Any) -> list[dict[str, Any]]:
    if not isinstance(records, list):
        raise ValueError("'records' must be a list of objects")
    normalized: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"Record at index {idx} must be an object")
        day = _parse_date(rec)
        iso_year, iso_week, _ = day.isocalendar()
        model = str(rec.get("model") or "unknown").strip() or "unknown"
        project = str(rec.get("project") or "default").strip() or "default"
        inp = _to_nonneg_int(rec.get("input_tokens"), "input_tokens")
        out = _to_nonneg_int(rec.get("output_tokens"), "output_tokens")
        cached = _to_nonneg_int(rec.get("cached_tokens"), "cached_tokens")
        reasoning = _to_nonneg_int(rec.get("reasoning_tokens"), "reasoning_tokens")
        cost = _to_nonneg_float(rec.get("cost_usd"), "cost_usd")
        total = inp + out + reasoning
        normalized.append(
            {
                "date": day.isoformat(),
                "week": f"{iso_year}-W{iso_week:02d}",
                "model": model,
                "project": project,
                "input_tokens": inp,
                "output_tokens": out,
                "cached_tokens": cached,
                "reasoning_tokens": reasoning,
                "total_tokens": total,
                "cost_usd": cost,
            }
        )
    return normalized


def _add_to_bucket(bucket: dict[str, Any], rec: dict[str, Any]) -> None:
    bucket["records"] += 1
    for key in _TOKEN_FIELDS:
        bucket[key] += rec[key]
    bucket["total_tokens"] += rec["total_tokens"]
    bucket["cost_usd"] += rec["cost_usd"]


def _finalize_bucket(bucket: dict[str, Any]) -> dict[str, Any]:
    denom_in = max(1, bucket["input_tokens"])
    denom_out = max(1, bucket["output_tokens"] + bucket["reasoning_tokens"])
    return {
        **bucket,
        "cost_usd": round(bucket["cost_usd"], 6),
        "cache_hit_ratio": round(min(1.0, bucket["cached_tokens"] / denom_in), 4) if bucket["input_tokens"] > 0 else 0.0,
        "reasoning_ratio": round(bucket["reasoning_tokens"] / denom_out, 4) if (bucket["output_tokens"] + bucket["reasoning_tokens"]) > 0 else 0.0,
    }


def _rollup_usage(args: dict[str, Any]) -> dict[str, Any]:
    records = _normalize_records(args.get("records"))
    window = _to_nonneg_int(args.get("moving_avg_window", 3), "moving_avg_window")
    window = max(1, window)

    totals = _new_bucket()
    by_day: dict[str, dict[str, Any]] = defaultdict(_new_bucket)
    by_week: dict[str, dict[str, Any]] = defaultdict(_new_bucket)
    by_model: dict[str, dict[str, Any]] = defaultdict(_new_bucket)
    by_project: dict[str, dict[str, Any]] = defaultdict(_new_bucket)

    for rec in records:
        _add_to_bucket(totals, rec)
        _add_to_bucket(by_day[rec["date"]], rec)
        _add_to_bucket(by_week[rec["week"]], rec)
        _add_to_bucket(by_model[rec["model"]], rec)
        _add_to_bucket(by_project[rec["project"]], rec)

    daily_keys = sorted(by_day.keys())
    daily_series = []
    running_vals: list[int] = []
    for key in daily_keys:
        entry = _finalize_bucket(by_day[key])
        running_vals.append(entry["total_tokens"])
        slice_vals = running_vals[-window:]
        entry["moving_avg_tokens"] = round(sum(slice_vals) / len(slice_vals), 2)
        daily_series.append({"key": key, **entry})

    delta_pct = 0.0
    if len(daily_series) >= 2 and daily_series[-2]["total_tokens"] > 0:
        prev = daily_series[-2]["total_tokens"]
        curr = daily_series[-1]["total_tokens"]
        delta_pct = round(((curr - prev) / prev) * 100.0, 2)

    peak_day = max(daily_series, key=lambda x: x["total_tokens"]) if daily_series else None
    avg_daily = round(totals["total_tokens"] / len(daily_series), 2) if daily_series else 0.0

    return {
        "totals": _finalize_bucket(totals),
        "daily": daily_series,
        "weekly": [{"key": k, **_finalize_bucket(by_week[k])} for k in sorted(by_week)],
        "by_model": [
            {"key": k, **_finalize_bucket(v)}
            for k, v in sorted(by_model.items(), key=lambda kv: (-kv[1]["total_tokens"], kv[0]))
        ],
        "by_project": [
            {"key": k, **_finalize_bucket(v)}
            for k, v in sorted(by_project.items(), key=lambda kv: (-kv[1]["total_tokens"], kv[0]))
        ],
        "trends": {
            "active_days": len(daily_series),
            "avg_daily_tokens": avg_daily,
            "last_day_delta_pct": delta_pct,
            "peak_day": peak_day["key"] if peak_day else None,
            "peak_day_tokens": peak_day["total_tokens"] if peak_day else 0,
            "moving_avg_window": window,
        },
    }


def _render_svg_bars(rows: list[dict[str, Any]], metric: str, title: str, width: int, height: int) -> str:
    pad_l, pad_r, pad_t, pad_b = 58, 24, 42, 54
    chart_w = max(100, width - pad_l - pad_r)
    chart_h = max(80, height - pad_t - pad_b)
    values = [float(r[metric]) for r in rows] if rows else [0.0]
    max_val = max(values) if max(values) > 0 else 1.0
    esc_title = html.escape(title, quote=True)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc_title}">',
        '<rect width="100%" height="100%" fill="#0f172a" rx="8"/>',
        f'<text x="{pad_l}" y="26" fill="#e2e8f0" font-family="sans-serif" font-size="14" font-weight="600">{esc_title}</text>',
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + chart_h}" stroke="#475569" stroke-width="1"/>',
        f'<line x1="{pad_l}" y1="{pad_t + chart_h}" x2="{pad_l + chart_w}" y2="{pad_t + chart_h}" stroke="#475569" stroke-width="1"/>',
    ]

    if not rows:
        parts.append(
            f'<text x="{width // 2}" y="{height // 2}" fill="#94a3b8" text-anchor="middle" font-family="sans-serif" font-size="13">No usage records</text>'
        )
    else:
        slot = chart_w / len(rows)
        bar_w = max(8.0, min(48.0, slot * 0.68))
        for idx, row in enumerate(rows):
            val = float(row[metric])
            bar_h = (val / max_val) * chart_h
            x = pad_l + idx * slot + (slot - bar_w) / 2.0
            y = pad_t + chart_h - bar_h
            label = html.escape(str(row["key"])[-10:], quote=True)
            val_text = f"{val:.2f}" if metric == "cost_usd" else f"{int(round(val))}"
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="#38bdf8" rx="3">'
                f'<title>{label}: {html.escape(val_text, quote=True)}</title></rect>'
            )
            parts.append(
                f'<text x="{x + bar_w / 2.0:.1f}" y="{max(pad_t + 10, y - 4):.1f}" fill="#cbd5e1" '
                f'text-anchor="middle" font-family="sans-serif" font-size="10">{html.escape(val_text, quote=True)}</text>'
            )
            parts.append(
                f'<text x="{x + bar_w / 2.0:.1f}" y="{pad_t + chart_h + 18}" fill="#94a3b8" '
                f'text-anchor="middle" font-family="sans-serif" font-size="10">{label}</text>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def _render_dashboard(args: dict[str, Any]) -> dict[str, Any]:
    rollup = _rollup_usage(args)
    group_by = str(args.get("group_by") or "daily")
    key_map = {"daily": "daily", "weekly": "weekly", "model": "by_model", "project": "by_project"}
    if group_by not in key_map:
        raise ValueError(f"Unsupported group_by: {group_by!r}")
    metric = str(args.get("metric") or "total_tokens")
    if metric not in {"total_tokens", "cost_usd", "input_tokens", "output_tokens"}:
        raise ValueError(f"Unsupported metric: {metric!r}")
    title = str(args.get("title") or "Token Usage Dashboard")
    width = max(320, min(1400, _to_nonneg_int(args.get("width", 680), "width") or 680))
    height = max(180, min(800, _to_nonneg_int(args.get("height", 280), "height") or 280))

    rows = rollup[key_map[group_by]]
    totals = rollup["totals"]
    trends = rollup["trends"]

    lines = [
        f"# {title}",
        "",
        f"- **Total Tokens**: `{totals['total_tokens']}` (in `{totals['input_tokens']}`, out `{totals['output_tokens']}`, cached `{totals['cached_tokens']}`, reasoning `{totals['reasoning_tokens']}`)",
        f"- **Total Cost (USD)**: `${totals['cost_usd']:.4f}`",
        f"- **Cache Hit Ratio**: `{totals['cache_hit_ratio'] * 100:.1f}%` | **Peak Day**: `{trends['peak_day'] or 'n/a'}` (`{trends['peak_day_tokens']}`)",
        "",
        f"## Breakdown by `{group_by}`",
        "",
        "| Bucket | Input | Output | Cached | Reasoning | Total | Cost (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['key']}` | {row['input_tokens']} | {row['output_tokens']} | {row['cached_tokens']} | "
            f"{row['reasoning_tokens']} | {row['total_tokens']} | {row['cost_usd']:.4f} |"
        )
    if not rows:
        lines.append("| *(empty)* | 0 | 0 | 0 | 0 | 0 | 0.0000 |")

    svg = _render_svg_bars(rows, metric, f"{title} ({group_by} / {metric})", width, height)
    return {
        "group_by": group_by,
        "metric": metric,
        "markdown": "\n".join(lines),
        "svg": svg,
        "summary": {"totals": totals, "trends": trends},
    }


def _detect_anomalies(args: dict[str, Any]) -> dict[str, Any]:
    records = _normalize_records(args.get("records"))
    metric = str(args.get("metric") or "total_tokens")
    if metric not in {"total_tokens", "cost_usd"}:
        raise ValueError(f"Unsupported metric: {metric!r}")
    z_thresh = float(args.get("z_threshold", 1.8))
    ratio_thresh = float(args.get("median_ratio_threshold", 2.0))
    if z_thresh <= 0 or ratio_thresh <= 1.0:
        raise ValueError("z_threshold must be > 0 and median_ratio_threshold must be > 1.0")

    by_day: dict[str, float] = defaultdict(float)
    day_models: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for rec in records:
        val = float(rec[metric])
        by_day[rec["date"]] += val
        day_models[rec["date"]][rec["model"]] += val

    if len(by_day) < 2:
        return {"metric": metric, "anomalies": [], "baseline_median": 0.0, "baseline_mean": 0.0}

    vals = [by_day[d] for d in sorted(by_day)]
    median = statistics.median(vals)
    mean = statistics.mean(vals)
    stdev = statistics.pstdev(vals)

    anomalies: list[dict[str, Any]] = []
    for day in sorted(by_day):
        val = by_day[day]
        z_score = (val - mean) / stdev if stdev > 0 else 0.0
        med_ratio = (val / median) if median > 0 else (val if val > 0 else 0.0)
        if z_score >= z_thresh or (median > 0 and med_ratio >= ratio_thresh):
            top_model = max(day_models[day].items(), key=lambda kv: kv[1])[0]
            anomalies.append(
                {
                    "date": day,
                    "value": round(val, 6),
                    "z_score": round(z_score, 3),
                    "median_ratio": round(med_ratio, 3),
                    "top_model": top_model,
                }
            )

    return {
        "metric": metric,
        "baseline_median": round(median, 6),
        "baseline_mean": round(mean, 6),
        "baseline_stdev": round(stdev, 6),
        "anomalies": anomalies,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool requests with uniform error handling."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "rollup_usage":
            return {"ok": True, "result": _rollup_usage(args)}
        if tool_name == "render_dashboard":
            return {"ok": True, "result": _render_dashboard(args)}
        if tool_name == "detect_usage_anomalies":
            return {"ok": True, "result": _detect_anomalies(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name!r}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Token Usage Board CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
