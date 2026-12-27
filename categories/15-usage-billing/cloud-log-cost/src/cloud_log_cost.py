"""Observability Log & Metric Ingestion Calc (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-log-cost"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _require_pct(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num > 100.0:
        raise ValueError(f"{field} must be between 0 and 100")
    return num


def estimate_observability_bill(
    daily_log_gb: float,
    hot_retention_days: int = 30,
    cold_retention_days: int = 0,
    custom_metric_series: int = 0,
    daily_trace_gb: float = 0.0,
    trace_sample_rate_pct: float = 100.0,
    log_ingest_per_gb_usd: float = 0.50,
    hot_storage_per_gb_month_usd: float = 0.10,
    cold_storage_per_gb_month_usd: float = 0.02,
    metric_cost_per_1k_series_usd: float = 5.0,
    trace_ingest_per_gb_usd: float = 0.60,
    compression_ratio: float = 4.0,
) -> dict[str, Any]:
    """Compute monthly and annual observability bill breakdown."""
    log_gb = _require_non_negative(daily_log_gb, "daily_log_gb")
    hot_days = _require_non_negative_int(hot_retention_days, "hot_retention_days")
    cold_days = _require_non_negative_int(cold_retention_days, "cold_retention_days")
    series = _require_non_negative_int(custom_metric_series, "custom_metric_series")
    trace_gb = _require_non_negative(daily_trace_gb, "daily_trace_gb")
    sample_frac = _require_pct(trace_sample_rate_pct, "trace_sample_rate_pct") / 100.0
    comp = _require_non_negative(compression_ratio, "compression_ratio")
    if comp < 1.0:
        raise ValueError("compression_ratio must be >= 1.0")

    ingest_rate = _require_non_negative(log_ingest_per_gb_usd, "log_ingest_per_gb_usd")
    hot_rate = _require_non_negative(hot_storage_per_gb_month_usd, "hot_storage_per_gb_month_usd")
    cold_rate = _require_non_negative(cold_storage_per_gb_month_usd, "cold_storage_per_gb_month_usd")
    metric_rate = _require_non_negative(metric_cost_per_1k_series_usd, "metric_cost_per_1k_series_usd")
    trace_rate = _require_non_negative(trace_ingest_per_gb_usd, "trace_ingest_per_gb_usd")

    monthly_log_gb = log_gb * 30.0
    log_ingest_usd = monthly_log_gb * ingest_rate
    # Steady-state compressed storage volume held concurrently
    hot_stored_gb = (log_gb * hot_days) / comp
    cold_stored_gb = (log_gb * cold_days) / comp
    hot_storage_usd = hot_stored_gb * hot_rate
    cold_storage_usd = cold_stored_gb * cold_rate
    metrics_usd = (series / 1000.0) * metric_rate
    sampled_trace_gb_m = trace_gb * 30.0 * sample_frac
    traces_usd = sampled_trace_gb_m * trace_rate

    total_m = log_ingest_usd + hot_storage_usd + cold_storage_usd + metrics_usd + traces_usd
    return {
        "plugin_id": PLUGIN_ID,
        "volumes": {
            "monthly_log_ingest_gb": round(monthly_log_gb, 2),
            "hot_stored_compressed_gb": round(hot_stored_gb, 2),
            "cold_stored_compressed_gb": round(cold_stored_gb, 2),
            "custom_metric_series": series,
            "monthly_sampled_trace_gb": round(sampled_trace_gb_m, 2),
        },
        "breakdown_monthly_usd": {
            "log_ingestion_usd": round(log_ingest_usd, 2),
            "hot_storage_usd": round(hot_storage_usd, 2),
            "cold_storage_usd": round(cold_storage_usd, 2),
            "metrics_usd": round(metrics_usd, 2),
            "traces_usd": round(traces_usd, 2),
        },
        "total_monthly_usd": round(total_m, 2),
        "total_annual_usd": round(total_m * 12.0, 2),
    }


def simulate_log_drop_rules(
    streams: list[dict[str, Any]],
    hot_retention_days: int = 30,
    log_ingest_per_gb_usd: float = 0.50,
    hot_storage_per_gb_month_usd: float = 0.10,
    compression_ratio: float = 4.0,
) -> dict[str, Any]:
    """Simulate dropping or sampling noisy log streams to quantify savings."""
    if not isinstance(streams, list) or not streams:
        raise ValueError("streams must be a non-empty list")
    hot_days = _require_non_negative_int(hot_retention_days, "hot_retention_days")
    base_gb_day = 0.0
    kept_gb_day = 0.0
    rows: list[dict[str, Any]] = []
    for idx, entry in enumerate(streams):
        if not isinstance(entry, dict):
            raise ValueError(f"streams[{idx}] must be an object")
        name = str(entry.get("stream", f"stream-{idx}")).strip() or f"stream-{idx}"
        gb = _require_non_negative(entry.get("daily_gb", 0.0), f"streams[{idx}].daily_gb")
        drop_pct = _require_pct(entry.get("drop_pct", 0.0), f"streams[{idx}].drop_pct")
        kept = gb * (1.0 - drop_pct / 100.0)
        base_gb_day += gb
        kept_gb_day += kept
        rows.append(
            {
                "stream": name,
                "daily_gb_before": round(gb, 2),
                "drop_pct": drop_pct,
                "daily_gb_after": round(kept, 2),
                "dropped_daily_gb": round(gb - kept, 2),
            }
        )

    base_bill = estimate_observability_bill(
        daily_log_gb=base_gb_day,
        hot_retention_days=hot_days,
        log_ingest_per_gb_usd=log_ingest_per_gb_usd,
        hot_storage_per_gb_month_usd=hot_storage_per_gb_month_usd,
        compression_ratio=compression_ratio,
    )["total_monthly_usd"]
    kept_bill = estimate_observability_bill(
        daily_log_gb=kept_gb_day,
        hot_retention_days=hot_days,
        log_ingest_per_gb_usd=log_ingest_per_gb_usd,
        hot_storage_per_gb_month_usd=hot_storage_per_gb_month_usd,
        compression_ratio=compression_ratio,
    )["total_monthly_usd"]
    savings = base_bill - kept_bill
    return {
        "plugin_id": PLUGIN_ID,
        "daily_gb_before": round(base_gb_day, 2),
        "daily_gb_after": round(kept_gb_day, 2),
        "baseline_monthly_usd": base_bill,
        "optimized_monthly_usd": kept_bill,
        "monthly_savings_usd": round(savings, 2),
        "annual_savings_usd": round(savings * 12.0, 2),
        "savings_pct": round((savings / base_bill) * 100.0, 2) if base_bill > 0.0 else 0.0,
        "streams": rows,
    }


def analyze_metric_cardinality(
    metrics: list[dict[str, Any]],
    metric_cost_per_1k_series_usd: float = 5.0,
    high_cardinality_threshold: int = 5000,
) -> dict[str, Any]:
    """Identify high-cardinality metric series and potential savings from label pruning."""
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("metrics must be a non-empty list")
    rate = _require_non_negative(metric_cost_per_1k_series_usd, "metric_cost_per_1k_series_usd")
    thresh = _require_non_negative_int(high_cardinality_threshold, "high_cardinality_threshold")

    rows: list[dict[str, Any]] = []
    tot_series = 0
    tot_cost = 0.0
    flagged = 0
    for idx, entry in enumerate(metrics):
        if not isinstance(entry, dict):
            raise ValueError(f"metrics[{idx}] must be an object")
        name = str(entry.get("metric_name", "")).strip()
        if not name:
            raise ValueError(f"metrics[{idx}].metric_name is required")
        series = _require_non_negative_int(entry.get("active_series", 0), f"metrics[{idx}].active_series")
        labels = entry.get("label_cardinalities", {})
        top_label = None
        top_card = 0
        if isinstance(labels, dict) and labels:
            top_label, top_card = max(
                ((str(k), int(v)) for k, v in labels.items()), key=lambda kv: kv[1]
            )
        cost = (series / 1000.0) * rate
        is_high = series >= thresh
        if is_high:
            flagged += 1
        est_sav = cost * (1.0 - 1.0 / max(1, top_card)) if (is_high and top_card > 1) else 0.0
        tot_series += series
        tot_cost += cost
        rows.append(
            {
                "metric_name": name,
                "active_series": series,
                "monthly_cost_usd": round(cost, 2),
                "high_cardinality": is_high,
                "top_cardinality_label": top_label,
                "top_label_values": top_card,
                "potential_monthly_savings_usd": round(est_sav, 2),
            }
        )
    rows.sort(key=lambda r: (-r["active_series"], r["metric_name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "metric_count": len(rows),
        "high_cardinality_count": flagged,
        "total_series": tot_series,
        "total_monthly_cost_usd": round(tot_cost, 2),
        "metrics": rows,
    }


def compare_retention_tiers(
    daily_log_gb: float,
    total_retention_days: int = 90,
    hot_day_options: list[int] | None = None,
    log_ingest_per_gb_usd: float = 0.50,
    hot_storage_per_gb_month_usd: float = 0.10,
    cold_storage_per_gb_month_usd: float = 0.02,
    compression_ratio: float = 4.0,
) -> dict[str, Any]:
    """Compare monthly storage bills shifting older logs from hot to cold archival."""
    total_days = _require_non_negative_int(total_retention_days, "total_retention_days")
    if hot_day_options is None:
        options = [7, 14, 30, 90]
    else:
        if not isinstance(options := hot_day_options, list) or not options:
            raise ValueError("hot_day_options must be a non-empty list")
        options = [_require_non_negative_int(d, "hot_day_options[]") for d in options]

    rows: list[dict[str, Any]] = []
    for hot in sorted(set(options)):
        eff_hot = min(hot, total_days)
        cold = max(0, total_days - eff_hot)
        bill = estimate_observability_bill(
            daily_log_gb=daily_log_gb,
            hot_retention_days=eff_hot,
            cold_retention_days=cold,
            log_ingest_per_gb_usd=log_ingest_per_gb_usd,
            hot_storage_per_gb_month_usd=hot_storage_per_gb_month_usd,
            cold_storage_per_gb_month_usd=cold_storage_per_gb_month_usd,
            compression_ratio=compression_ratio,
        )
        rows.append(
            {
                "hot_days": eff_hot,
                "cold_days": cold,
                "storage_monthly_usd": round(
                    bill["breakdown_monthly_usd"]["hot_storage_usd"]
                    + bill["breakdown_monthly_usd"]["cold_storage_usd"],
                    2,
                ),
                "total_monthly_usd": bill["total_monthly_usd"],
            }
        )
    best = min(rows, key=lambda r: r["total_monthly_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "total_retention_days": total_days,
        "lowest_cost_tier": best,
        "tiers": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_observability_bill",
        "description": "Estimate monthly and annual spend for logs, storage, metrics, and traces.",
        "inputSchema": {
            "type": "object",
            "required": ["daily_log_gb"],
            "properties": {
                "daily_log_gb": {"type": "number", "minimum": 0},
                "hot_retention_days": {"type": "integer", "default": 30},
                "cold_retention_days": {"type": "integer", "default": 0},
                "custom_metric_series": {"type": "integer", "default": 0},
                "daily_trace_gb": {"type": "number", "default": 0.0},
                "trace_sample_rate_pct": {"type": "number", "default": 100.0},
            },
        },
    },
    {
        "name": "simulate_log_drop_rules",
        "description": "Simulate dropping or sampling noisy log streams to quantify cost savings.",
        "inputSchema": {
            "type": "object",
            "required": ["streams"],
            "properties": {
                "streams": {"type": "array", "minItems": 1},
                "hot_retention_days": {"type": "integer", "default": 30},
            },
        },
    },
    {
        "name": "analyze_metric_cardinality",
        "description": "Flag high-cardinality custom metrics and estimate label-pruning savings.",
        "inputSchema": {
            "type": "object",
            "required": ["metrics"],
            "properties": {
                "metrics": {"type": "array", "minItems": 1},
                "metric_cost_per_1k_series_usd": {"type": "number", "default": 5.0},
                "high_cardinality_threshold": {"type": "integer", "default": 5000},
            },
        },
    },
    {
        "name": "compare_retention_tiers",
        "description": "Compare hot vs cold archival retention splits for log storage cost.",
        "inputSchema": {
            "type": "object",
            "required": ["daily_log_gb"],
            "properties": {
                "daily_log_gb": {"type": "number", "minimum": 0},
                "total_retention_days": {"type": "integer", "default": 90},
                "hot_day_options": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the observability cost calculator."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "estimate_observability_bill":
        return estimate_observability_bill(**args)
    if name == "simulate_log_drop_rules":
        return simulate_log_drop_rules(**args)
    if name == "analyze_metric_cardinality":
        return analyze_metric_cardinality(**args)
    if name == "compare_retention_tiers":
        return compare_retention_tiers(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Observability Log & Metric Ingestion Calc")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
