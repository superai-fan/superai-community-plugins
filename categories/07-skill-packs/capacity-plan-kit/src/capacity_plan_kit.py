"""Pure-stdlib traffic and storage capacity planning toolkit."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-capacity-plan-kit"

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "forecast_growth",
        "description": "Forecast QPS, storage, or bandwidth growth under linear or compound models.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current": {"type": "number"},
                "monthly_growth_pct": {"type": "number"},
                "months": {"type": "integer"},
                "model": {"type": "string", "enum": ["linear", "compound"]},
                "unit": {"type": "string"},
            },
            "required": ["current", "monthly_growth_pct", "months"],
        },
    },
    {
        "name": "compute_redundancy_headroom",
        "description": "Compute N+K redundancy capacity, utilization, and recommended node count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "integer"},
                "capacity_per_node": {"type": "number"},
                "peak_load": {"type": "number"},
                "failover_nodes": {"type": "integer"},
                "target_max_util_pct": {"type": "number"},
            },
            "required": ["nodes", "capacity_per_node", "peak_load"],
        },
    },
    {
        "name": "estimate_exhaustion",
        "description": "Estimate warning (80%) and exhaustion (100%) months and dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current": {"type": "number"},
                "capacity": {"type": "number"},
                "monthly_growth_pct": {"type": "number"},
                "model": {"type": "string", "enum": ["linear", "compound"]},
                "start_date": {"type": "string"},
                "max_months": {"type": "integer"},
            },
            "required": ["current", "capacity", "monthly_growth_pct"],
        },
    },
    {
        "name": "compare_scenarios",
        "description": "Compare baseline, expected, and surge growth scenarios against capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current": {"type": "number"},
                "capacity": {"type": "number"},
                "monthly_growth_pct": {"type": "number"},
                "months": {"type": "integer"},
                "model": {"type": "string", "enum": ["linear", "compound"]},
            },
            "required": ["current", "capacity", "monthly_growth_pct"],
        },
    },
    {
        "name": "render_capacity_memo",
        "description": "Render a clean Markdown capacity planning memo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "unit": {"type": "string"},
                "current": {"type": "number"},
                "capacity": {"type": "number"},
                "monthly_growth_pct": {"type": "number"},
                "months": {"type": "integer"},
                "model": {"type": "string", "enum": ["linear", "compound"]},
                "start_date": {"type": "string"},
                "nodes": {"type": "integer"},
                "capacity_per_node": {"type": "number"},
            },
            "required": ["service", "current", "capacity", "monthly_growth_pct"],
        },
    },
]


def _project_value(current: float, monthly_pct: float, month: int, model: str) -> float:
    rate = monthly_pct / 100.0
    if model == "linear":
        return round(current * (1.0 + rate * month), 2)
    return round(current * ((1.0 + rate) ** month), 2)


def forecast_growth(
    current: float,
    monthly_growth_pct: float,
    months: int,
    model: str = "compound",
    unit: str = "units",
) -> dict[str, Any]:
    """Forecast monthly resource growth under linear or compound models."""
    cur = float(current)
    if cur < 0:
        raise ValueError("current must be >= 0")
    m = int(months)
    if m < 1 or m > 120:
        raise ValueError("months must be between 1 and 120")
    mdl = model.strip().lower()
    if mdl not in ("linear", "compound"):
        raise ValueError("model must be 'linear' or 'compound'")

    series: list[dict[str, Any]] = []
    for idx in range(m + 1):
        val = _project_value(cur, float(monthly_growth_pct), idx, mdl)
        series.append({"month": idx, "value": val})
    final = series[-1]["value"]
    mult = round(final / cur, 2) if cur > 0 else 0.0
    return {
        "model": mdl,
        "unit": unit,
        "current": cur,
        "monthly_growth_pct": float(monthly_growth_pct),
        "months": m,
        "final_value": final,
        "multiplier": mult,
        "series": series,
    }


def compute_redundancy_headroom(
    nodes: int,
    capacity_per_node: float,
    peak_load: float,
    failover_nodes: int = 1,
    target_max_util_pct: float = 75.0,
) -> dict[str, Any]:
    """Compute N+K surviving capacity, headroom, and recommended node count."""
    n = int(nodes)
    k = max(0, int(failover_nodes))
    cap = float(capacity_per_node)
    load = float(peak_load)
    target_u = float(target_max_util_pct)
    if n < 1 or cap <= 0 or load < 0 or not (10 <= target_u <= 100):
        raise ValueError("Invalid capacity or utilization parameters")

    total_cap = round(n * cap, 2)
    surviving_nodes = max(0, n - k)
    effective_cap = round(surviving_nodes * cap, 2)
    util_normal = round((load / total_cap) * 100.0, 2)
    util_failover = round((load / effective_cap) * 100.0, 2) if effective_cap > 0 else 999.0
    headroom_pct = round(max(0.0, 100.0 - util_failover), 2)

    needed_active = math.ceil((load / (target_u / 100.0)) / cap) if load > 0 else 1
    recommended_nodes = needed_active + k
    healthy = util_failover <= target_u and surviving_nodes >= 1
    return {
        "nodes": n,
        "failover_nodes": k,
        "total_capacity": total_cap,
        "effective_n_plus_k_capacity": effective_cap,
        "normal_utilization_pct": util_normal,
        "failover_utilization_pct": util_failover,
        "failover_headroom_pct": headroom_pct,
        "recommended_nodes": recommended_nodes,
        "additional_nodes_needed": max(0, recommended_nodes - n),
        "healthy": healthy,
    }


def estimate_exhaustion(
    current: float,
    capacity: float,
    monthly_growth_pct: float,
    model: str = "compound",
    start_date: str | None = None,
    max_months: int = 36,
) -> dict[str, Any]:
    """Estimate warning (80%) and exhaustion (100%) months and calendar dates."""
    cur = float(current)
    cap = float(capacity)
    if cur < 0 or cap <= 0:
        raise ValueError("current must be >= 0 and capacity must be > 0")
    mdl = model.strip().lower()
    if mdl not in ("linear", "compound"):
        raise ValueError("model must be 'linear' or 'compound'")
    base = date.fromisoformat(start_date) if start_date and _ISO_DATE_RE.match(start_date) else date(2027, 1, 1)

    warn_level = cap * 0.80
    warn_month: int | None = None
    exhaust_month: int | None = None
    for idx in range(0, int(max_months) + 1):
        val = _project_value(cur, float(monthly_growth_pct), idx, mdl)
        if warn_month is None and val >= warn_level:
            warn_month = idx
        if exhaust_month is None and val >= cap:
            exhaust_month = idx
            break

    def _month_date(offset: int | None) -> str | None:
        if offset is None:
            return None
        return (base + timedelta(days=offset * 30)).isoformat()

    return {
        "model": mdl,
        "current": cur,
        "capacity": cap,
        "warning_threshold": round(warn_level, 2),
        "warning_month": warn_month,
        "warning_date": _month_date(warn_month),
        "exhaustion_month": exhaust_month,
        "exhaustion_date": _month_date(exhaust_month),
        "breaches_within_horizon": exhaust_month is not None,
    }


def compare_scenarios(
    current: float,
    capacity: float,
    monthly_growth_pct: float,
    months: int = 12,
    model: str = "compound",
) -> dict[str, Any]:
    """Compare baseline, expected, and surge growth scenarios."""
    factors = {"baseline": 0.6, "expected": 1.0, "surge": 1.8}
    results: list[dict[str, Any]] = []
    for name, mult in factors.items():
        rate = round(float(monthly_growth_pct) * mult, 2)
        fc = forecast_growth(current, rate, months, model=model)
        ex = estimate_exhaustion(current, capacity, rate, model=model, max_months=months)
        results.append({
            "scenario": name,
            "monthly_growth_pct": rate,
            "final_value": fc["final_value"],
            "utilization_pct": round((fc["final_value"] / float(capacity)) * 100.0, 2),
            "exhaustion_month": ex["exhaustion_month"],
            "breaches": ex["breaches_within_horizon"],
        })
    return {"capacity": float(capacity), "months": int(months), "model": model, "scenarios": results}


def render_capacity_memo(
    service: str,
    current: float,
    capacity: float,
    monthly_growth_pct: float,
    months: int = 12,
    model: str = "compound",
    unit: str = "QPS",
    start_date: str | None = None,
    nodes: int = 4,
    capacity_per_node: float | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown capacity planning memo."""
    if not service.strip():
        raise ValueError("service must be non-empty")
    per_node = float(capacity_per_node) if capacity_per_node else round(float(capacity) / max(1, int(nodes)), 2)
    ex = estimate_exhaustion(current, capacity, monthly_growth_pct, model=model, start_date=start_date, max_months=max(12, months))
    sc = compare_scenarios(current, capacity, monthly_growth_pct, months=months, model=model)
    red = compute_redundancy_headroom(nodes=nodes, capacity_per_node=per_node, peak_load=current)

    lines = [
        f"# Capacity Planning Memo: {service.strip()}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Current / Capacity | {current} / {capacity} {unit} |",
        f"| Growth Model | `{model}` ({monthly_growth_pct}% / month) |",
        f"| Warning (80%) | {ex['warning_date'] or 'beyond horizon'} (month {ex['warning_month']}) |",
        f"| Exhaustion (100%) | {ex['exhaustion_date'] or 'beyond horizon'} (month {ex['exhaustion_month']}) |",
        f"| N+1 Failover Util | {red['failover_utilization_pct']}% (recommended nodes: {red['recommended_nodes']}) |",
        "",
        "## Scenario Comparison",
        "| Scenario | Monthly Growth | End Value | End Util % | Breaches? |",
        "| --- | --- | --- | --- | --- |",
    ]
    for s in sc["scenarios"]:
        lines.append(f"| `{s['scenario']}` | {s['monthly_growth_pct']}% | {s['final_value']} {unit} | {s['utilization_pct']}% | {'yes' if s['breaches'] else 'no'} |")

    return {
        "markdown": "\n".join(lines) + "\n",
        "exhaustion": ex,
        "scenarios": sc,
        "redundancy": red,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "forecast_growth":
            result = forecast_growth(
                payload["current"],
                payload["monthly_growth_pct"],
                int(payload["months"]),
                str(payload.get("model", "compound")),
                str(payload.get("unit", "units")),
            )
        elif name == "compute_redundancy_headroom":
            result = compute_redundancy_headroom(
                int(payload["nodes"]),
                payload["capacity_per_node"],
                payload["peak_load"],
                int(payload.get("failover_nodes", 1)),
                float(payload.get("target_max_util_pct", 75.0)),
            )
        elif name == "estimate_exhaustion":
            result = estimate_exhaustion(
                payload["current"],
                payload["capacity"],
                payload["monthly_growth_pct"],
                str(payload.get("model", "compound")),
                payload.get("start_date"),
                int(payload.get("max_months", 36)),
            )
        elif name == "compare_scenarios":
            result = compare_scenarios(
                payload["current"],
                payload["capacity"],
                payload["monthly_growth_pct"],
                int(payload.get("months", 12)),
                str(payload.get("model", "compound")),
            )
        elif name == "render_capacity_memo":
            result = render_capacity_memo(
                service=payload["service"],
                current=payload["current"],
                capacity=payload["capacity"],
                monthly_growth_pct=payload["monthly_growth_pct"],
                months=int(payload.get("months", 12)),
                model=str(payload.get("model", "compound")),
                unit=str(payload.get("unit", "QPS")),
                start_date=payload.get("start_date"),
                nodes=int(payload.get("nodes", 4)),
                capacity_per_node=payload.get("capacity_per_node"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Traffic and storage capacity planning skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
