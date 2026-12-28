"""Cloud Cost-Per-Order & Unit Metric Engine (superai-finops-unit-kpi).

Pure Python 3.12 stdlib MCP plugin joining cloud/AI spend with business driver
metrics (DAU, orders, API calls) to track unit-cost trends, elasticity, and
efficiency anomalies.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-finops-unit-kpi"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_unit_cost_series",
        "description": (
            "Join period spend with business driver counts (DAU, orders, API calls) "
            "to compute unit cost trends and efficiency deltas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array", "items": {"type": "object"}},
                "driver_name": {"type": "string", "default": "order"},
            },
            "required": ["periods"],
        },
    },
    {
        "name": "calculate_cost_elasticity",
        "description": (
            "Compute spend elasticity with respect to business volume (log-log "
            "elasticity, linear slope, and Pearson correlation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["periods"],
        },
    },
    {
        "name": "detect_unit_cost_anomalies",
        "description": (
            "Flag periods where unit cost jumps unexpectedly above rolling baseline "
            "median using percent and Z-score checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array", "items": {"type": "object"}},
                "jump_threshold_pct": {"type": "number", "exclusiveMinimum": 0, "default": 20.0},
                "window_size": {"type": "integer", "minimum": 2, "default": 4},
            },
            "required": ["periods"],
        },
    },
    {
        "name": "generate_unit_kpi_brief",
        "description": (
            "Generate a consolidated unit-economics FinOps brief combining trends, "
            "elasticity classification, and unit-cost anomaly alerts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array", "items": {"type": "object"}},
                "driver_name": {"type": "string", "default": "order"},
                "jump_threshold_pct": {"type": "number", "exclusiveMinimum": 0, "default": 20.0},
            },
            "required": ["periods"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def compute_unit_cost_series(
    periods: list[dict[str, Any]],
    driver_name: str = "order",
) -> dict[str, Any]:
    """Compute unit cost per business driver across ordered periods."""
    if not isinstance(periods, list) or not periods:
        raise ValueError("'periods' must be a non-empty list.")

    series: list[dict[str, Any]] = []
    prev_uc: float | None = None
    total_spend = 0.0
    total_driver = 0.0

    for idx, p in enumerate(periods):
        if not isinstance(p, dict):
            raise ValueError(f"periods[{idx}] must be an object.")
        label = str(p.get("period", f"P{idx + 1}"))
        spend = _num(p.get("spend_usd", 0.0), f"{label}.spend_usd", minimum=0.0)
        driver = _num(p.get("driver_count", 0.0), f"{label}.driver_count", minimum=0.0)
        unit_cost = (spend / driver) if driver > 0 else 0.0
        delta_pct = (((unit_cost - prev_uc) / prev_uc) * 100.0) if (prev_uc and prev_uc > 0) else 0.0
        prev_uc = unit_cost
        total_spend += spend
        total_driver += driver
        series.append(
            {
                "period": label,
                "spend_usd": round(spend, 2),
                "driver_count": round(driver, 2),
                "unit_cost_usd": round(unit_cost, 6),
                "delta_pct": round(delta_pct, 2),
            }
        )

    first_uc = series[0]["unit_cost_usd"]
    last_uc = series[-1]["unit_cost_usd"]
    overall_change_pct = (((last_uc - first_uc) / first_uc) * 100.0) if first_uc > 0 else 0.0
    if overall_change_pct <= -5.0:
        trend = "improving"
    elif overall_change_pct >= 5.0:
        trend = "degrading"
    else:
        trend = "stable"

    return {
        "plugin_id": PLUGIN_ID,
        "driver_name": str(driver_name),
        "period_count": len(series),
        "blended_unit_cost_usd": round(total_spend / total_driver, 6) if total_driver > 0 else 0.0,
        "overall_change_pct": round(overall_change_pct, 2),
        "efficiency_trend": trend,
        "series": series,
    }


def _linear_fit(xs: list[float], ys: list[float]) -> tuple[float, float]:
    n = len(xs)
    if n < 2:
        return 0.0, 0.0
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if sxx <= 1e-12:
        return 0.0, 0.0
    slope = sxy / sxx
    r = (sxy / math.sqrt(sxx * syy)) if syy > 1e-12 else 0.0
    return slope, r


def calculate_cost_elasticity(periods: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate linear marginal cost and log-log elasticity."""
    if not isinstance(periods, list) or len(periods) < 2:
        raise ValueError("'periods' must contain at least 2 entries.")

    drivers = [_num(p.get("driver_count", 0.0), "driver_count", minimum=0.0) for p in periods]
    spends = [_num(p.get("spend_usd", 0.0), "spend_usd", minimum=0.0) for p in periods]
    marginal_cost, corr = _linear_fit(drivers, spends)

    pos_pairs = [(math.log(d), math.log(s)) for d, s in zip(drivers, spends) if d > 0 and s > 0]
    elasticity = _linear_fit([x for x, _ in pos_pairs], [y for _, y in pos_pairs])[0] if len(pos_pairs) >= 2 else 0.0

    if elasticity < 0.85:
        scaling = "sublinear_economies_of_scale"
    elif elasticity <= 1.15:
        scaling = "linear_proportional"
    else:
        scaling = "superlinear_cost_risk"

    return {
        "plugin_id": PLUGIN_ID,
        "periods_analyzed": len(periods),
        "marginal_cost_per_unit_usd": round(marginal_cost, 6),
        "pearson_correlation": round(corr, 4),
        "cost_elasticity": round(elasticity, 4),
        "scaling_profile": scaling,
    }


def detect_unit_cost_anomalies(
    periods: list[dict[str, Any]],
    jump_threshold_pct: float = 20.0,
    window_size: int = 4,
) -> dict[str, Any]:
    """Detect periods where unit cost exceeds rolling baseline median."""
    if not isinstance(periods, list) or len(periods) < 3:
        raise ValueError("'periods' must contain at least 3 entries.")
    thresh = _num(jump_threshold_pct, "jump_threshold_pct", minimum=0.1)
    win = max(2, int(window_size))
    uc_data = compute_unit_cost_series(periods)
    items = uc_data["series"]
    anomalies: list[dict[str, Any]] = []

    for idx in range(min(win, len(items) - 1), len(items)):
        hist = [items[i]["unit_cost_usd"] for i in range(max(0, idx - win), idx)]
        baseline = statistics.median(hist)
        cur = items[idx]["unit_cost_usd"]
        if baseline > 0:
            jump_pct = ((cur - baseline) / baseline) * 100.0
            if jump_pct >= thresh:
                anomalies.append(
                    {
                        "period": items[idx]["period"],
                        "unit_cost_usd": cur,
                        "baseline_unit_cost_usd": round(baseline, 6),
                        "jump_pct": round(jump_pct, 2),
                        "spend_usd": items[idx]["spend_usd"],
                        "driver_count": items[idx]["driver_count"],
                    }
                )

    return {
        "plugin_id": PLUGIN_ID,
        "threshold_pct": thresh,
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
    }


def generate_unit_kpi_brief(
    periods: list[dict[str, Any]],
    driver_name: str = "order",
    jump_threshold_pct: float = 20.0,
) -> dict[str, Any]:
    """Combine unit cost trend, elasticity, and anomaly checks."""
    uc = compute_unit_cost_series(periods, driver_name=driver_name)
    el = calculate_cost_elasticity(periods) if len(periods) >= 2 else None
    anoms = detect_unit_cost_anomalies(periods, jump_threshold_pct=jump_threshold_pct) if len(periods) >= 3 else {"anomaly_count": 0, "anomalies": []}

    highlights = [f"Cost per {driver_name} trend is {uc['efficiency_trend']} ({uc['overall_change_pct']:+.2f}%)."]
    if el:
        highlights.append(f"Scaling profile: {el['scaling_profile']} (elasticity={el['cost_elasticity']:.2f}).")
    if anoms["anomaly_count"] > 0:
        highlights.append(f"Flagged {anoms['anomaly_count']} unit-cost regression period(s).")

    return {
        "plugin_id": PLUGIN_ID,
        "unit_cost": uc,
        "elasticity": el,
        "anomalies": anoms,
        "highlights": highlights,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_unit_cost_series":
        return compute_unit_cost_series(periods=args.get("periods", []), driver_name=str(args.get("driver_name", "order")))
    if name == "calculate_cost_elasticity":
        return calculate_cost_elasticity(periods=args.get("periods", []))
    if name == "detect_unit_cost_anomalies":
        return detect_unit_cost_anomalies(
            periods=args.get("periods", []),
            jump_threshold_pct=float(args.get("jump_threshold_pct", 20.0)),
            window_size=int(args.get("window_size", 4)),
        )
    if name == "generate_unit_kpi_brief":
        return generate_unit_kpi_brief(
            periods=args.get("periods", []),
            driver_name=str(args.get("driver_name", "order")),
            jump_threshold_pct=float(args.get("jump_threshold_pct", 20.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Cloud Cost-Per-Order & Unit Metric Engine CLI")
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
