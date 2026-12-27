"""AI FinOps Spend Anomaly Detector (superai-finops-anomaly-eye).

Pure Python 3.12 stdlib MCP plugin providing rolling Z-score, MAD, and IQR
spend anomaly detection, retry-loop and model tier-drift diagnostics, and
month-end burn-rate forecasting.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-finops-anomaly-eye"

DEFAULT_TIER_COSTS_PER_1K: dict[str, float] = {
    "mini": 0.0005,
    "small": 0.001,
    "standard": 0.005,
    "pro": 0.015,
    "frontier": 0.045,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_spend_anomalies",
        "description": (
            "Detect AI spend spikes or drops across ordered usage records using "
            "rolling Z-score, MAD, IQR, or ensemble consensus."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {
                    "type": "array",
                    "description": "Ordered spend records with timestamp and cost_usd.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "timestamp": {"type": "string"},
                            "cost_usd": {"type": "number"},
                            "model": {"type": "string"},
                            "service": {"type": "string"},
                        },
                        "required": ["timestamp", "cost_usd"],
                    },
                },
                "method": {
                    "type": "string",
                    "enum": ["zscore", "mad", "iqr", "ensemble"],
                    "default": "ensemble",
                },
                "window_size": {"type": "integer", "minimum": 3, "default": 7},
                "z_threshold": {"type": "number", "exclusiveMinimum": 0, "default": 3.0},
                "mad_threshold": {"type": "number", "exclusiveMinimum": 0, "default": 3.5},
                "iqr_multiplier": {"type": "number", "exclusiveMinimum": 0, "default": 1.5},
                "min_delta_usd": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["records"],
        },
    },
    {
        "name": "diagnose_cost_drivers",
        "description": (
            "Diagnose retry-loop storms, token inflation, cache-hit degradation, "
            "and model tier drift comparing a baseline window to a target window."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_records": {"type": "array", "items": {"type": "object"}},
                "target_records": {"type": "array", "items": {"type": "object"}},
                "tier_weights": {
                    "type": "object",
                    "description": "Optional mapping of tier/model names to cost weights per 1k tokens.",
                },
                "retry_rate_threshold": {"type": "number", "minimum": 0, "default": 0.08},
                "tier_drift_threshold": {"type": "number", "minimum": 0, "default": 0.15},
            },
            "required": ["baseline_records", "target_records"],
        },
    },
    {
        "name": "forecast_month_end_burn",
        "description": (
            "Forecast month-end spend using linear run-rate, EWMA trend, and "
            "weekday weighting against an optional monthly budget."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "daily_spend": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "date": {"type": "string"},
                            "cost_usd": {"type": "number"},
                        },
                        "required": ["date", "cost_usd"],
                    },
                },
                "monthly_budget_usd": {"type": "number", "minimum": 0},
                "ewma_alpha": {"type": "number", "exclusiveMinimum": 0, "maximum": 1, "default": 0.35},
                "days_in_month": {"type": "integer", "minimum": 28, "maximum": 31},
            },
            "required": ["daily_spend"],
        },
    },
    {
        "name": "generate_finops_report",
        "description": (
            "Generate a consolidated FinOps health report combining anomaly "
            "detection, driver diagnostics, and month-end burn forecast."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "monthly_budget_usd": {"type": "number", "minimum": 0},
                "method": {
                    "type": "string",
                    "enum": ["zscore", "mad", "iqr", "ensemble"],
                    "default": "ensemble",
                },
                "window_size": {"type": "integer", "minimum": 3, "default": 7},
                "baseline_split_ratio": {"type": "number", "exclusiveMinimum": 0.1, "maximum": 0.9, "default": 0.6},
            },
            "required": ["records"],
        },
    },
]


def _percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        raise ValueError("Cannot compute percentile of an empty sequence.")
    if q <= 0.0:
        return sorted_values[0]
    if q >= 1.0:
        return sorted_values[-1]
    pos = (len(sorted_values) - 1) * q
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return sorted_values[low]
    weight = pos - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def _to_float(value: Any, field_name: str, minimum: float | None = None) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{field_name}' must be a number.") from exc
    if math.isnan(result) or math.isinf(result):
        raise ValueError(f"Field '{field_name}' must be finite.")
    if minimum is not None and result < minimum:
        raise ValueError(f"Field '{field_name}' must be >= {minimum}.")
    return result


def _parse_date(value: str) -> dt.date:
    text = str(value).strip()
    if len(text) >= 10:
        text = text[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date string: {value!r}") from exc


def _classify_severity(score: float, threshold: float, delta_usd: float) -> str:
    ratio = score / threshold if threshold > 0 else score
    if ratio >= 2.0 or delta_usd >= 500.0:
        return "critical"
    if ratio >= 1.4 or delta_usd >= 100.0:
        return "high"
    if ratio >= 1.0:
        return "medium"
    return "low"


def _rolling_stats(window: list[float]) -> dict[str, float]:
    sorted_vals = sorted(window)
    mean_val = statistics.fmean(window)
    std_val = statistics.pstdev(window) if len(window) > 1 else 0.0
    median_val = statistics.median(sorted_vals)
    abs_devs = sorted(abs(v - median_val) for v in sorted_vals)
    mad_val = statistics.median(abs_devs)
    q1 = _percentile(sorted_vals, 0.25)
    q3 = _percentile(sorted_vals, 0.75)
    iqr_val = q3 - q1
    return {
        "mean": mean_val,
        "std": std_val,
        "median": median_val,
        "mad": mad_val,
        "q1": q1,
        "q3": q3,
        "iqr": iqr_val,
    }


def _evaluate_point(
    value: float,
    stats: dict[str, float],
    method: str,
    z_threshold: float,
    mad_threshold: float,
    iqr_multiplier: float,
) -> dict[str, Any]:
    std_val = stats["std"]
    mad_val = stats["mad"]
    iqr_val = stats["iqr"]

    if std_val > 1e-12:
        z_score = (value - stats["mean"]) / std_val
    else:
        z_score = 0.0 if abs(value - stats["mean"]) <= 1e-12 else math.copysign(10.0, value - stats["mean"])

    if mad_val > 1e-12:
        mod_z = 0.6745 * (value - stats["median"]) / mad_val
    else:
        mod_z = 0.0 if abs(value - stats["median"]) <= 1e-12 else math.copysign(10.0, value - stats["median"])

    lower_fence = stats["q1"] - iqr_multiplier * iqr_val
    upper_fence = stats["q3"] + iqr_multiplier * iqr_val
    if iqr_val > 1e-12:
        if value > upper_fence:
            iqr_score = (value - stats["q3"]) / iqr_val
        elif value < lower_fence:
            iqr_score = (value - stats["q1"]) / iqr_val
        else:
            iqr_score = 0.0
    else:
        iqr_score = 0.0 if abs(value - stats["median"]) <= 1e-12 else math.copysign(5.0, value - stats["median"])

    votes: list[str] = []
    if abs(z_score) >= z_threshold:
        votes.append("zscore")
    if abs(mod_z) >= mad_threshold:
        votes.append("mad")
    if value > upper_fence or value < lower_fence:
        votes.append("iqr")

    if method == "zscore":
        flagged = "zscore" in votes
        primary_score = abs(z_score)
        primary_threshold = z_threshold
    elif method == "mad":
        flagged = "mad" in votes
        primary_score = abs(mod_z)
        primary_threshold = mad_threshold
    elif method == "iqr":
        flagged = "iqr" in votes
        primary_score = abs(iqr_score)
        primary_threshold = iqr_multiplier
    else:
        flagged = len(votes) >= 2
        primary_score = max(
            abs(z_score) / z_threshold if z_threshold > 0 else 0.0,
            abs(mod_z) / mad_threshold if mad_threshold > 0 else 0.0,
            abs(iqr_score) / iqr_multiplier if iqr_multiplier > 0 else 0.0,
        )
        primary_threshold = 1.0

    return {
        "flagged": flagged,
        "votes": votes,
        "z_score": round(z_score, 4),
        "modified_z_score": round(mod_z, 4),
        "iqr_score": round(iqr_score, 4),
        "upper_fence": round(upper_fence, 4),
        "lower_fence": round(lower_fence, 4),
        "primary_score": primary_score,
        "primary_threshold": primary_threshold,
    }


def detect_spend_anomalies(
    records: list[dict[str, Any]],
    method: str = "ensemble",
    window_size: int = 7,
    z_threshold: float = 3.0,
    mad_threshold: float = 3.5,
    iqr_multiplier: float = 1.5,
    min_delta_usd: float = 0.0,
) -> dict[str, Any]:
    """Detect spend spikes or drops across ordered usage records."""
    if not isinstance(records, list) or not records:
        raise ValueError("'records' must be a non-empty list.")
    if method not in {"zscore", "mad", "iqr", "ensemble"}:
        raise ValueError(f"Unsupported detection method: {method!r}.")
    if window_size < 3:
        raise ValueError("'window_size' must be >= 3.")
    if z_threshold <= 0 or mad_threshold <= 0 or iqr_multiplier <= 0:
        raise ValueError("Detection thresholds must be positive.")

    normalized: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict) or "timestamp" not in rec or "cost_usd" not in rec:
            raise ValueError(f"Record at index {idx} must include 'timestamp' and 'cost_usd'.")
        cost = _to_float(rec["cost_usd"], f"records[{idx}].cost_usd", minimum=0.0)
        normalized.append(
            {
                "index": idx,
                "timestamp": str(rec["timestamp"]),
                "cost_usd": cost,
                "model": str(rec.get("model", "unknown")),
                "service": str(rec.get("service", "default")),
            }
        )

    costs = [item["cost_usd"] for item in normalized]
    anomalies: list[dict[str, Any]] = []
    warmup = min(window_size, max(3, len(costs) - 1)) if len(costs) >= 4 else len(costs)

    for idx in range(warmup, len(normalized)):
        start = max(0, idx - window_size)
        window = costs[start:idx]
        stats = _rolling_stats(window)
        current = normalized[idx]
        eval_res = _evaluate_point(
            current["cost_usd"],
            stats,
            method,
            z_threshold,
            mad_threshold,
            iqr_multiplier,
        )
        baseline = stats["median"] if method in {"mad", "iqr", "ensemble"} else stats["mean"]
        delta_usd = current["cost_usd"] - baseline
        if eval_res["flagged"] and abs(delta_usd) >= min_delta_usd:
            direction = "spike" if delta_usd > 0 else "drop"
            pct_change = (delta_usd / baseline * 100.0) if baseline > 1e-12 else 0.0
            severity = _classify_severity(
                eval_res["primary_score"],
                eval_res["primary_threshold"],
                abs(delta_usd),
            )
            anomalies.append(
                {
                    "index": idx,
                    "timestamp": current["timestamp"],
                    "model": current["model"],
                    "service": current["service"],
                    "cost_usd": round(current["cost_usd"], 4),
                    "baseline_usd": round(baseline, 4),
                    "delta_usd": round(delta_usd, 4),
                    "pct_change": round(pct_change, 2),
                    "direction": direction,
                    "severity": severity,
                    "votes": eval_res["votes"],
                    "z_score": eval_res["z_score"],
                    "modified_z_score": eval_res["modified_z_score"],
                    "iqr_score": eval_res["iqr_score"],
                }
            )

    total_spend = sum(costs)
    spike_excess = sum(a["delta_usd"] for a in anomalies if a["direction"] == "spike")
    return {
        "plugin_id": PLUGIN_ID,
        "method": method,
        "window_size": window_size,
        "records_analyzed": len(normalized),
        "points_evaluated": max(0, len(normalized) - warmup),
        "total_spend_usd": round(total_spend, 4),
        "anomaly_count": len(anomalies),
        "spike_excess_usd": round(spike_excess, 4),
        "anomalies": anomalies,
    }


def _infer_tier_weight(model_name: str, tier_weights: dict[str, float]) -> float:
    lower = model_name.lower()
    if lower in tier_weights:
        return tier_weights[lower]
    for key, weight in sorted(tier_weights.items(), key=lambda kv: len(kv[0]), reverse=True):
        if key in lower:
            return weight
    if any(tag in lower for tag in ("opus", "ultra", "frontier", "o1", "max")):
        return tier_weights.get("frontier", DEFAULT_TIER_COSTS_PER_1K["frontier"])
    if any(tag in lower for tag in ("pro", "sonnet", "large")):
        return tier_weights.get("pro", DEFAULT_TIER_COSTS_PER_1K["pro"])
    if any(tag in lower for tag in ("mini", "flash", "nano", "haiku", "lite")):
        return tier_weights.get("mini", DEFAULT_TIER_COSTS_PER_1K["mini"])
    return tier_weights.get("standard", DEFAULT_TIER_COSTS_PER_1K["standard"])


def _summarize_window(records: list[dict[str, Any]], tier_weights: dict[str, float]) -> dict[str, Any]:
    total_cost = 0.0
    total_requests = 0.0
    total_retries = 0.0
    total_input_tokens = 0.0
    total_output_tokens = 0.0
    total_cached_tokens = 0.0
    weighted_token_sum = 0.0
    model_cost: dict[str, float] = {}
    model_tokens: dict[str, float] = {}

    for idx, rec in enumerate(records):
        cost = _to_float(rec.get("cost_usd", 0.0), f"record[{idx}].cost_usd", minimum=0.0)
        requests = _to_float(rec.get("requests", 1.0), f"record[{idx}].requests", minimum=0.0)
        retries = _to_float(rec.get("retries", 0.0), f"record[{idx}].retries", minimum=0.0)
        in_tok = _to_float(rec.get("input_tokens", 0.0), f"record[{idx}].input_tokens", minimum=0.0)
        out_tok = _to_float(rec.get("output_tokens", 0.0), f"record[{idx}].output_tokens", minimum=0.0)
        cached_tok = _to_float(rec.get("cached_tokens", 0.0), f"record[{idx}].cached_tokens", minimum=0.0)
        model = str(rec.get("tier") or rec.get("model") or "standard")
        tokens = in_tok + out_tok
        weight = _infer_tier_weight(model, tier_weights)

        total_cost += cost
        total_requests += requests
        total_retries += retries
        total_input_tokens += in_tok
        total_output_tokens += out_tok
        total_cached_tokens += min(cached_tok, in_tok) if in_tok > 0 else cached_tok
        weighted_token_sum += (tokens if tokens > 0 else max(requests, 1.0)) * weight
        model_cost[model] = model_cost.get(model, 0.0) + cost
        model_tokens[model] = model_tokens.get(model, 0.0) + tokens

    total_tokens = total_input_tokens + total_output_tokens
    retry_rate = total_retries / total_requests if total_requests > 0 else 0.0
    avg_tokens_per_req = total_tokens / total_requests if total_requests > 0 else 0.0
    cache_hit_rate = total_cached_tokens / total_input_tokens if total_input_tokens > 0 else 0.0
    effective_weight = (
        weighted_token_sum / total_tokens
        if total_tokens > 0
        else (weighted_token_sum / total_requests if total_requests > 0 else 0.0)
    )
    cost_per_1k = (total_cost / total_tokens * 1000.0) if total_tokens > 0 else 0.0
    model_share = {
        k: round(v / total_cost, 4) if total_cost > 0 else 0.0
        for k, v in sorted(model_cost.items(), key=lambda kv: kv[1], reverse=True)
    }

    return {
        "total_cost_usd": round(total_cost, 4),
        "total_requests": round(total_requests, 2),
        "total_retries": round(total_retries, 2),
        "retry_rate": round(retry_rate, 4),
        "total_tokens": round(total_tokens, 2),
        "avg_tokens_per_request": round(avg_tokens_per_req, 2),
        "cache_hit_rate": round(cache_hit_rate, 4),
        "effective_tier_weight": round(effective_weight, 6),
        "cost_per_1k_tokens": round(cost_per_1k, 6),
        "model_cost_share": model_share,
    }


def diagnose_cost_drivers(
    baseline_records: list[dict[str, Any]],
    target_records: list[dict[str, Any]],
    tier_weights: dict[str, float] | None = None,
    retry_rate_threshold: float = 0.08,
    tier_drift_threshold: float = 0.15,
) -> dict[str, Any]:
    """Diagnose retry loops, token inflation, cache drop, and model tier drift."""
    if not baseline_records or not target_records:
        raise ValueError("Both 'baseline_records' and 'target_records' must be non-empty lists.")

    weights = {k.lower(): float(v) for k, v in DEFAULT_TIER_COSTS_PER_1K.items()}
    if tier_weights:
        for k, v in tier_weights.items():
            weights[str(k).lower()] = _to_float(v, f"tier_weights.{k}", minimum=0.0)

    base = _summarize_window(baseline_records, weights)
    target = _summarize_window(target_records, weights)

    findings: list[dict[str, Any]] = []
    retry_delta = target["retry_rate"] - base["retry_rate"]
    if target["retry_rate"] >= retry_rate_threshold and retry_delta >= 0.02:
        severity = "high" if target["retry_rate"] >= retry_rate_threshold * 2 else "medium"
        findings.append(
            {
                "driver": "retry_loop",
                "severity": severity,
                "baseline_value": base["retry_rate"],
                "target_value": target["retry_rate"],
                "delta": round(retry_delta, 4),
                "recommendation": "Apply exponential backoff with jitter, cap max retries, and fail fast on 4xx errors.",
            }
        )

    base_weight = base["effective_tier_weight"]
    tier_drift_ratio = ((target["effective_tier_weight"] - base_weight) / base_weight) if base_weight > 1e-12 else 0.0
    if tier_drift_ratio >= tier_drift_threshold:
        severity = "high" if tier_drift_ratio >= tier_drift_threshold * 2 else "medium"
        findings.append(
            {
                "driver": "tier_drift",
                "severity": severity,
                "baseline_value": base["effective_tier_weight"],
                "target_value": target["effective_tier_weight"],
                "delta_ratio": round(tier_drift_ratio, 4),
                "recommendation": "Route routine classification and extraction back to mini/standard tiers and audit fallback rules.",
            }
        )

    base_avg_tok = base["avg_tokens_per_request"]
    token_inflation = (
        (target["avg_tokens_per_request"] - base_avg_tok) / base_avg_tok if base_avg_tok > 1e-12 else 0.0
    )
    if token_inflation >= 0.25:
        findings.append(
            {
                "driver": "token_inflation",
                "severity": "high" if token_inflation >= 0.6 else "medium",
                "baseline_value": base["avg_tokens_per_request"],
                "target_value": target["avg_tokens_per_request"],
                "delta_ratio": round(token_inflation, 4),
                "recommendation": "Trim bloated system prompts, cap max_tokens, and compact conversation history.",
            }
        )

    cache_drop = base["cache_hit_rate"] - target["cache_hit_rate"]
    if base["cache_hit_rate"] >= 0.1 and cache_drop >= 0.15:
        findings.append(
            {
                "driver": "cache_degradation",
                "severity": "medium",
                "baseline_value": base["cache_hit_rate"],
                "target_value": target["cache_hit_rate"],
                "delta": round(-cache_drop, 4),
                "recommendation": "Stabilize static prompt prefixes and avoid volatile timestamps at the start of prompts.",
            }
        )

    cost_delta = target["total_cost_usd"] - base["total_cost_usd"]
    cost_delta_pct = (
        cost_delta / base["total_cost_usd"] * 100.0 if base["total_cost_usd"] > 1e-12 else 0.0
    )
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_summary": base,
        "target_summary": target,
        "cost_delta_usd": round(cost_delta, 4),
        "cost_delta_pct": round(cost_delta_pct, 2),
        "findings_count": len(findings),
        "findings": findings,
    }


def forecast_month_end_burn(
    daily_spend: list[dict[str, Any]],
    monthly_budget_usd: float | None = None,
    ewma_alpha: float = 0.35,
    days_in_month: int | None = None,
) -> dict[str, Any]:
    """Forecast month-end burn rate using linear, EWMA, and weekday-weighted models."""
    if not isinstance(daily_spend, list) or not daily_spend:
        raise ValueError("'daily_spend' must be a non-empty list.")
    if not (0.0 < ewma_alpha <= 1.0):
        raise ValueError("'ewma_alpha' must be in (0, 1].")

    parsed: list[tuple[dt.date, float]] = []
    for idx, entry in enumerate(daily_spend):
        if not isinstance(entry, dict) or "date" not in entry or "cost_usd" not in entry:
            raise ValueError(f"daily_spend[{idx}] must include 'date' and 'cost_usd'.")
        day = _parse_date(str(entry["date"]))
        cost = _to_float(entry["cost_usd"], f"daily_spend[{idx}].cost_usd", minimum=0.0)
        parsed.append((day, cost))

    parsed.sort(key=lambda pair: pair[0])
    last_date = parsed[-1][0]
    month_days = days_in_month if days_in_month is not None else calendar.monthrange(last_date.year, last_date.month)[1]
    if month_days < 28 or month_days > 31:
        raise ValueError("'days_in_month' must be between 28 and 31.")

    spend_so_far = sum(cost for _, cost in parsed)
    observed_days = len(parsed)
    elapsed_day = max(last_date.day, observed_days)
    elapsed_day = min(elapsed_day, month_days)
    remaining_days = max(0, month_days - elapsed_day)

    avg_daily = spend_so_far / observed_days
    linear_forecast = spend_so_far + avg_daily * remaining_days

    ewma_daily = parsed[0][1]
    for _, cost in parsed[1:]:
        ewma_daily = ewma_alpha * cost + (1.0 - ewma_alpha) * ewma_daily
    ewma_forecast = spend_so_far + ewma_daily * remaining_days

    weekday_costs = [cost for day, cost in parsed if day.weekday() < 5]
    weekend_costs = [cost for day, cost in parsed if day.weekday() >= 5]
    weekday_avg = statistics.fmean(weekday_costs) if weekday_costs else avg_daily
    weekend_avg = statistics.fmean(weekend_costs) if weekend_costs else avg_daily

    projected_remaining_seasonal = 0.0
    for offset in range(1, remaining_days + 1):
        future_date = last_date + dt.timedelta(days=offset)
        projected_remaining_seasonal += weekday_avg if future_date.weekday() < 5 else weekend_avg
    seasonal_forecast = spend_so_far + projected_remaining_seasonal

    blended_forecast = 0.25 * linear_forecast + 0.45 * ewma_forecast + 0.30 * seasonal_forecast

    budget_result: dict[str, Any] | None = None
    if monthly_budget_usd is not None:
        budget = _to_float(monthly_budget_usd, "monthly_budget_usd", minimum=0.0)
        projected_variance = blended_forecast - budget
        utilization_pct = (blended_forecast / budget * 100.0) if budget > 0 else (999.0 if blended_forecast > 0 else 0.0)
        recommended_daily_cap = max(0.0, (budget - spend_so_far) / remaining_days) if remaining_days > 0 else 0.0
        if projected_variance > 0 and utilization_pct >= 115.0:
            risk = "critical"
        elif projected_variance > 0:
            risk = "high"
        elif utilization_pct >= 90.0:
            risk = "watch"
        else:
            risk = "healthy"
        budget_result = {
            "monthly_budget_usd": round(budget, 4),
            "projected_variance_usd": round(projected_variance, 4),
            "projected_utilization_pct": round(utilization_pct, 2),
            "recommended_daily_cap_usd": round(recommended_daily_cap, 4),
            "risk_level": risk,
        }

    return {
        "plugin_id": PLUGIN_ID,
        "observed_days": observed_days,
        "days_in_month": month_days,
        "remaining_days": remaining_days,
        "spend_so_far_usd": round(spend_so_far, 4),
        "avg_daily_burn_usd": round(avg_daily, 4),
        "ewma_daily_burn_usd": round(ewma_daily, 4),
        "linear_forecast_usd": round(linear_forecast, 4),
        "ewma_forecast_usd": round(ewma_forecast, 4),
        "seasonal_forecast_usd": round(seasonal_forecast, 4),
        "blended_forecast_usd": round(blended_forecast, 4),
        "budget_assessment": budget_result,
    }


def generate_finops_report(
    records: list[dict[str, Any]],
    monthly_budget_usd: float | None = None,
    method: str = "ensemble",
    window_size: int = 7,
    baseline_split_ratio: float = 0.6,
) -> dict[str, Any]:
    """Produce a consolidated FinOps anomaly, driver, and forecast report."""
    if not isinstance(records, list) or len(records) < 4:
        raise ValueError("'records' must contain at least 4 entries for a consolidated report.")
    if not (0.1 < baseline_split_ratio < 0.9):
        raise ValueError("'baseline_split_ratio' must be between 0.1 and 0.9.")

    anomaly_report = detect_spend_anomalies(records, method=method, window_size=window_size)
    split_idx = max(1, min(len(records) - 1, int(len(records) * baseline_split_ratio)))
    diagnostics = diagnose_cost_drivers(records[:split_idx], records[split_idx:])

    daily_map: dict[str, float] = {}
    for rec in records:
        ts = str(rec["timestamp"])
        day_key = ts[:10]
        _parse_date(day_key)
        daily_map[day_key] = daily_map.get(day_key, 0.0) + _to_float(rec["cost_usd"], "cost_usd", minimum=0.0)
    daily_spend = [{"date": day, "cost_usd": cost} for day, cost in sorted(daily_map.items())]
    forecast = forecast_month_end_burn(daily_spend, monthly_budget_usd=monthly_budget_usd)

    priorities: list[str] = []
    if anomaly_report["anomaly_count"] > 0:
        priorities.append(
            f"Investigate {anomaly_report['anomaly_count']} detected spend anomaly point(s) totaling ${anomaly_report['spike_excess_usd']:.2f} spike excess."
        )
    for finding in diagnostics["findings"]:
        priorities.append(f"[{finding['severity'].upper()}] {finding['driver']}: {finding['recommendation']}")
    budget = forecast["budget_assessment"]
    if budget and budget["risk_level"] in {"high", "critical"}:
        priorities.append(
            f"Projected spend exceeds budget by ${budget['projected_variance_usd']:.2f}; cap daily spend near ${budget['recommended_daily_cap_usd']:.2f}."
        )
    if not priorities:
        priorities.append("Spend trajectory is stable and within configured thresholds.")

    return {
        "plugin_id": PLUGIN_ID,
        "anomalies": anomaly_report,
        "cost_drivers": diagnostics,
        "forecast": forecast,
        "priority_actions": priorities,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "detect_spend_anomalies":
        return detect_spend_anomalies(
            records=args.get("records", []),
            method=args.get("method", "ensemble"),
            window_size=int(args.get("window_size", 7)),
            z_threshold=float(args.get("z_threshold", 3.0)),
            mad_threshold=float(args.get("mad_threshold", 3.5)),
            iqr_multiplier=float(args.get("iqr_multiplier", 1.5)),
            min_delta_usd=float(args.get("min_delta_usd", 0.0)),
        )
    if name == "diagnose_cost_drivers":
        return diagnose_cost_drivers(
            baseline_records=args.get("baseline_records", []),
            target_records=args.get("target_records", []),
            tier_weights=args.get("tier_weights"),
            retry_rate_threshold=float(args.get("retry_rate_threshold", 0.08)),
            tier_drift_threshold=float(args.get("tier_drift_threshold", 0.15)),
        )
    if name == "forecast_month_end_burn":
        return forecast_month_end_burn(
            daily_spend=args.get("daily_spend", []),
            monthly_budget_usd=args.get("monthly_budget_usd"),
            ewma_alpha=float(args.get("ewma_alpha", 0.35)),
            days_in_month=args.get("days_in_month"),
        )
    if name == "generate_finops_report":
        return generate_finops_report(
            records=args.get("records", []),
            monthly_budget_usd=args.get("monthly_budget_usd"),
            method=args.get("method", "ensemble"),
            window_size=int(args.get("window_size", 7)),
            baseline_split_ratio=float(args.get("baseline_split_ratio", 0.6)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="AI FinOps Spend Anomaly Detector CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
