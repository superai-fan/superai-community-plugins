"""SaaS MRR, NRR & Cohort Retention Modeler (superai-sub-churn-cohort).

Pure Python 3.12 stdlib MCP plugin building monthly cohort retention matrices,
MRR waterfalls, NRR/GRR retention metrics, and LTV/CAC payback tables.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-sub-churn-cohort"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_mrr_waterfall",
        "description": (
            "Compute MRR movement waterfalls (new, expansion, contraction, churn), "
            "SaaS Quick Ratio, GRR, and NRR across monthly periods."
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
        "name": "build_cohort_retention",
        "description": (
            "Build monthly logo and revenue retention cohort matrices from account "
            "activity snapshots."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "calculate_ltv_cac_table",
        "description": (
            "Calculate gross-margin-adjusted LTV, LTV:CAC ratio, and CAC payback "
            "months across customer segments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["segments"],
        },
    },
    {
        "name": "forecast_mrr_runrate",
        "description": (
            "Project future MRR and ARR trajectories given starting MRR, monthly "
            "new MRR, expansion rate, and churn rate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "starting_mrr_usd": {"type": "number", "minimum": 0},
                "monthly_new_mrr_usd": {"type": "number", "minimum": 0},
                "new_mrr_growth_pct": {"type": "number", "minimum": -50, "maximum": 100, "default": 0.0},
                "monthly_expansion_pct": {"type": "number", "minimum": 0, "maximum": 50, "default": 2.0},
                "monthly_churn_pct": {"type": "number", "minimum": 0, "maximum": 50, "default": 3.0},
                "months": {"type": "integer", "minimum": 1, "maximum": 36, "default": 12},
            },
            "required": ["starting_mrr_usd", "monthly_new_mrr_usd"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def compute_mrr_waterfall(periods: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute monthly MRR waterfall, Quick Ratio, GRR, and NRR."""
    if not isinstance(periods, list) or not periods:
        raise ValueError("'periods' must be a non-empty list.")

    rows: list[dict[str, Any]] = []
    running_mrr = 0.0
    for idx, p in enumerate(periods):
        if not isinstance(p, dict):
            raise ValueError(f"periods[{idx}] must be an object.")
        label = str(p.get("month", f"M{idx + 1}"))
        start_mrr = _num(p["starting_mrr"], f"{label}.starting_mrr", minimum=0.0) if "starting_mrr" in p else running_mrr
        new_mrr = _num(p.get("new_mrr", 0.0), f"{label}.new_mrr", minimum=0.0)
        exp_mrr = _num(p.get("expansion_mrr", 0.0), f"{label}.expansion_mrr", minimum=0.0)
        con_mrr = _num(p.get("contraction_mrr", 0.0), f"{label}.contraction_mrr", minimum=0.0)
        churn_mrr = _num(p.get("churn_mrr", 0.0), f"{label}.churn_mrr", minimum=0.0)

        net_new = new_mrr + exp_mrr - con_mrr - churn_mrr
        ending_mrr = max(0.0, start_mrr + net_new)
        losses = con_mrr + churn_mrr
        gains = new_mrr + exp_mrr
        quick_ratio = (gains / losses) if losses > 0 else (None if gains == 0 else 999.0)
        grr_pct = ((start_mrr - losses) / start_mrr * 100.0) if start_mrr > 0 else 100.0
        nrr_pct = ((start_mrr + exp_mrr - losses) / start_mrr * 100.0) if start_mrr > 0 else 100.0
        running_mrr = ending_mrr

        rows.append(
            {
                "month": label,
                "starting_mrr_usd": round(start_mrr, 2),
                "new_mrr_usd": round(new_mrr, 2),
                "expansion_mrr_usd": round(exp_mrr, 2),
                "contraction_mrr_usd": round(con_mrr, 2),
                "churn_mrr_usd": round(churn_mrr, 2),
                "net_new_mrr_usd": round(net_new, 2),
                "ending_mrr_usd": round(ending_mrr, 2),
                "quick_ratio": round(quick_ratio, 2) if quick_ratio is not None else None,
                "grr_pct": round(max(0.0, grr_pct), 2),
                "nrr_pct": round(max(0.0, nrr_pct), 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "period_count": len(rows),
        "ending_mrr_usd": rows[-1]["ending_mrr_usd"],
        "ending_arr_usd": round(rows[-1]["ending_mrr_usd"] * 12.0, 2),
        "latest_nrr_pct": rows[-1]["nrr_pct"],
        "latest_grr_pct": rows[-1]["grr_pct"],
        "waterfall": rows,
    }


def _month_index(ym: str) -> int:
    parts = ym.strip().split("-")
    if len(parts) != 2:
        raise ValueError(f"Expected YYYY-MM month format, got {ym!r}.")
    year, month = int(parts[0]), int(parts[1])
    if month < 1 or month > 12:
        raise ValueError(f"Month out of range in {ym!r}.")
    return year * 12 + (month - 1)


def build_cohort_retention(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    """Construct logo and revenue retention cohort matrices."""
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("'snapshots' must be a non-empty list.")

    cohort_data: dict[str, dict[int, dict[str, Any]]] = {}
    for idx, snap in enumerate(snapshots):
        if not isinstance(snap, dict):
            raise ValueError(f"snapshots[{idx}] must be an object.")
        c_month = str(snap["cohort_month"]).strip()
        a_month = str(snap["active_month"]).strip()
        acct = str(snap["account_id"]).strip()
        mrr = _num(snap.get("mrr", 0.0), f"snapshots[{idx}].mrr", minimum=0.0)
        offset = _month_index(a_month) - _month_index(c_month)
        if offset < 0:
            continue
        bucket = cohort_data.setdefault(c_month, {}).setdefault(offset, {"accounts": set(), "mrr": 0.0})
        if mrr > 0:
            bucket["accounts"].add(acct)
        bucket["mrr"] += mrr

    cohorts: list[dict[str, Any]] = []
    for c_month in sorted(cohort_data.keys()):
        offsets = cohort_data[c_month]
        base = offsets.get(0)
        base_logos = len(base["accounts"]) if base else 0
        base_mrr = base["mrr"] if base else 0.0
        logo_retention: dict[str, float] = {}
        rev_retention: dict[str, float] = {}
        for off in sorted(offsets.keys()):
            logo_pct = (len(offsets[off]["accounts"]) / base_logos * 100.0) if base_logos > 0 else 0.0
            rev_pct = (offsets[off]["mrr"] / base_mrr * 100.0) if base_mrr > 0 else 0.0
            logo_retention[f"M+{off}"] = round(logo_pct, 2)
            rev_retention[f"M+{off}"] = round(rev_pct, 2)
        cohorts.append(
            {
                "cohort_month": c_month,
                "initial_logos": base_logos,
                "initial_mrr_usd": round(base_mrr, 2),
                "logo_retention_pct": logo_retention,
                "revenue_retention_pct": rev_retention,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "cohort_count": len(cohorts),
        "cohorts": cohorts,
    }


def calculate_ltv_cac_table(segments: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute LTV, LTV:CAC, and payback months per customer segment."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("'segments' must be a non-empty list.")

    rows: list[dict[str, Any]] = []
    for idx, seg in enumerate(segments):
        if not isinstance(seg, dict) or "name" not in seg:
            raise ValueError(f"segments[{idx}] must include 'name'.")
        name = str(seg["name"])
        arpu = _num(seg.get("arpu_usd", 0.0), f"{name}.arpu_usd", minimum=0.0)
        gm = _num(seg.get("gross_margin_pct", 75.0), f"{name}.gross_margin_pct", minimum=0.0, maximum=100.0) / 100.0
        churn = _num(seg.get("monthly_churn_pct", 5.0), f"{name}.monthly_churn_pct", minimum=0.01, maximum=100.0) / 100.0
        cac = _num(seg.get("cac_usd", 0.0), f"{name}.cac_usd", minimum=0.0)

        monthly_gp = arpu * gm
        ltv = monthly_gp / churn
        payback = (cac / monthly_gp) if (cac > 0 and monthly_gp > 0) else 0.0
        ltv_cac = (ltv / cac) if cac > 0 else None

        if ltv_cac is not None and ltv_cac >= 3.0 and payback <= 12.0:
            health = "strong"
        elif ltv_cac is not None and ltv_cac >= 2.0:
            health = "acceptable"
        else:
            health = "needs_attention"

        rows.append(
            {
                "segment": name,
                "arpu_usd": round(arpu, 2),
                "monthly_gross_profit_usd": round(monthly_gp, 2),
                "ltv_usd": round(ltv, 2),
                "cac_usd": round(cac, 2),
                "ltv_to_cac": round(ltv_cac, 2) if ltv_cac is not None else None,
                "cac_payback_months": round(payback, 2),
                "health": health,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "segment_count": len(rows),
        "segments": rows,
    }


def forecast_mrr_runrate(
    starting_mrr_usd: float,
    monthly_new_mrr_usd: float,
    new_mrr_growth_pct: float = 0.0,
    monthly_expansion_pct: float = 2.0,
    monthly_churn_pct: float = 3.0,
    months: int = 12,
) -> dict[str, Any]:
    """Forecast monthly MRR and ARR trajectories."""
    mrr = _num(starting_mrr_usd, "starting_mrr_usd", minimum=0.0)
    new_mrr = _num(monthly_new_mrr_usd, "monthly_new_mrr_usd", minimum=0.0)
    new_g = _num(new_mrr_growth_pct, "new_mrr_growth_pct", minimum=-50.0, maximum=100.0) / 100.0
    exp_r = _num(monthly_expansion_pct, "monthly_expansion_pct", minimum=0.0, maximum=50.0) / 100.0
    churn_r = _num(monthly_churn_pct, "monthly_churn_pct", minimum=0.0, maximum=50.0) / 100.0
    n_months = int(_num(months, "months", minimum=1, maximum=36))

    timeline: list[dict[str, Any]] = []
    for m in range(1, n_months + 1):
        expansion = mrr * exp_r
        churn = mrr * churn_r
        mrr = max(0.0, mrr + new_mrr + expansion - churn)
        timeline.append(
            {
                "month": m,
                "new_mrr_usd": round(new_mrr, 2),
                "expansion_usd": round(expansion, 2),
                "churn_usd": round(churn, 2),
                "ending_mrr_usd": round(mrr, 2),
                "ending_arr_usd": round(mrr * 12.0, 2),
            }
        )
        new_mrr = max(0.0, new_mrr * (1.0 + new_g))

    return {
        "plugin_id": PLUGIN_ID,
        "months": n_months,
        "ending_mrr_usd": timeline[-1]["ending_mrr_usd"],
        "ending_arr_usd": timeline[-1]["ending_arr_usd"],
        "implied_nrr_monthly_pct": round((1.0 + exp_r - churn_r) * 100.0, 2),
        "timeline": timeline,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_mrr_waterfall":
        return compute_mrr_waterfall(periods=args.get("periods", []))
    if name == "build_cohort_retention":
        return build_cohort_retention(snapshots=args.get("snapshots", []))
    if name == "calculate_ltv_cac_table":
        return calculate_ltv_cac_table(segments=args.get("segments", []))
    if name == "forecast_mrr_runrate":
        return forecast_mrr_runrate(
            starting_mrr_usd=args.get("starting_mrr_usd", 0),
            monthly_new_mrr_usd=args.get("monthly_new_mrr_usd", 0),
            new_mrr_growth_pct=float(args.get("new_mrr_growth_pct", 0.0)),
            monthly_expansion_pct=float(args.get("monthly_expansion_pct", 2.0)),
            monthly_churn_pct=float(args.get("monthly_churn_pct", 3.0)),
            months=int(args.get("months", 12)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="SaaS MRR, NRR & Cohort Retention Modeler CLI")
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
