"""Marketplace discovery-funnel, shelf-lift, and featured-rotation simulator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-usage-sim"

_PLACEMENT_MULTIPLIERS = {
    "search_tail": 0.65,
    "search_top": 1.0,
    "category_shelf": 1.45,
    "featured_grid": 2.1,
    "hero_banner": 3.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_discovery_funnel",
        "description": "Simulate impression -> click -> install -> D1/D7/D30 retention counts and drop-offs.",
        "inputSchema": {
            "type": "object",
            "required": ["impressions"],
            "properties": {
                "impressions": {"type": "integer"},
                "ctr_pct": {"type": "number"},
                "install_pct": {"type": "number"},
                "d1_pct": {"type": "number"},
                "d7_pct": {"type": "number"},
                "d30_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "compare_shelf_placement",
        "description": "Compare baseline vs target shelf placement lift in clicks, installs, and D30 users.",
        "inputSchema": {
            "type": "object",
            "required": ["impressions", "baseline_slot", "target_slot"],
            "properties": {
                "impressions": {"type": "integer"},
                "baseline_slot": {"type": "string"},
                "target_slot": {"type": "string"},
                "base_ctr_pct": {"type": "number"},
                "install_pct": {"type": "number"},
                "d30_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "plan_featured_rotation",
        "description": "Schedule rotating featured slots across candidate plugins balancing lift and fairness.",
        "inputSchema": {
            "type": "object",
            "required": ["candidates", "weeks", "slots_per_week"],
            "properties": {
                "candidates": {"type": "array"},
                "weeks": {"type": "integer"},
                "slots_per_week": {"type": "integer"},
                "max_appearances_per_plugin": {"type": "integer"},
                "slot_impressions": {"type": "integer"},
            },
        },
    },
    {
        "name": "model_retention_cohort",
        "description": "Project multi-month active installed base from recurring installs and decay retention.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_new_installs", "months"],
            "properties": {
                "monthly_new_installs": {"type": "number"},
                "months": {"type": "integer"},
                "monthly_retention_rate": {"type": "number"},
                "growth_rate_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "render_usage_sim_report",
        "description": "Render a Markdown discovery-funnel and placement-lift report.",
        "inputSchema": {
            "type": "object",
            "required": ["impressions"],
            "properties": {
                "impressions": {"type": "integer"},
                "ctr_pct": {"type": "number"},
                "install_pct": {"type": "number"},
                "d30_pct": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _pct(val: Any, name: str) -> float:
    x = float(val)
    if not (0.0 <= x <= 100.0):
        raise ValueError(f"{name} must be in [0, 100].")
    return x


def _run_funnel(
    impressions: int,
    ctr_pct: float,
    install_pct: float,
    d1_pct: float,
    d7_pct: float,
    d30_pct: float,
) -> dict[str, Any]:
    if impressions < 0:
        raise ValueError("impressions must be >= 0.")
    clicks = int(round(impressions * (ctr_pct / 100.0)))
    installs = int(round(clicks * (install_pct / 100.0)))
    d1 = int(round(installs * (d1_pct / 100.0)))
    d7 = int(round(installs * (d7_pct / 100.0)))
    d30 = int(round(installs * (d30_pct / 100.0)))
    overall_cvr = (100.0 * d30 / impressions) if impressions > 0 else 0.0
    install_rate_from_imp = (100.0 * installs / impressions) if impressions > 0 else 0.0

    stage_rates = {
        "click_from_impression": ctr_pct,
        "install_from_click": install_pct,
        "d30_from_install": d30_pct,
    }
    bottleneck = min(stage_rates.items(), key=lambda kv: kv[1])[0]
    return {
        "stages": {
            "impressions": impressions,
            "clicks": clicks,
            "installs": installs,
            "d1_retained": d1,
            "d7_retained": d7,
            "d30_retained": d30,
        },
        "rates_pct": {
            "ctr_pct": round(ctr_pct, 2),
            "install_pct": round(install_pct, 2),
            "d1_pct": round(d1_pct, 2),
            "d7_pct": round(d7_pct, 2),
            "d30_pct": round(d30_pct, 2),
            "install_from_impression_pct": round(install_rate_from_imp, 3),
            "d30_from_impression_pct": round(overall_cvr, 4),
        },
        "biggest_bottleneck": bottleneck,
    }


def _tool_simulate_discovery_funnel(args: dict[str, Any]) -> dict[str, Any]:
    return _run_funnel(
        int(args.get("impressions", 0)),
        _pct(args.get("ctr_pct", 5.0), "ctr_pct"),
        _pct(args.get("install_pct", 25.0), "install_pct"),
        _pct(args.get("d1_pct", 68.0), "d1_pct"),
        _pct(args.get("d7_pct", 45.0), "d7_pct"),
        _pct(args.get("d30_pct", 30.0), "d30_pct"),
    )


def _tool_compare_shelf_placement(args: dict[str, Any]) -> dict[str, Any]:
    impressions = int(args.get("impressions", 0))
    base_slot = str(args.get("baseline_slot") or "search_top").strip().lower()
    target_slot = str(args.get("target_slot") or "featured_grid").strip().lower()
    if base_slot not in _PLACEMENT_MULTIPLIERS or target_slot not in _PLACEMENT_MULTIPLIERS:
        raise ValueError(f"Unknown slot; valid slots: {sorted(_PLACEMENT_MULTIPLIERS)}")
    base_ctr = _pct(args.get("base_ctr_pct", 4.5), "base_ctr_pct")
    install_pct = _pct(args.get("install_pct", 24.0), "install_pct")
    d30_pct = _pct(args.get("d30_pct", 30.0), "d30_pct")

    b_mult = _PLACEMENT_MULTIPLIERS[base_slot]
    t_mult = _PLACEMENT_MULTIPLIERS[target_slot]
    base_res = _run_funnel(impressions, min(100.0, base_ctr * b_mult), install_pct, 68.0, 45.0, d30_pct)
    target_res = _run_funnel(impressions, min(100.0, base_ctr * t_mult), install_pct, 68.0, 45.0, d30_pct)

    delta_installs = target_res["stages"]["installs"] - base_res["stages"]["installs"]
    delta_d30 = target_res["stages"]["d30_retained"] - base_res["stages"]["d30_retained"]
    lift_pct = (100.0 * delta_installs / base_res["stages"]["installs"]) if base_res["stages"]["installs"] > 0 else 0.0
    return {
        "baseline_slot": base_slot,
        "target_slot": target_slot,
        "baseline": base_res["stages"],
        "target": target_res["stages"],
        "incremental_installs": delta_installs,
        "incremental_d30_users": delta_d30,
        "install_lift_pct": round(lift_pct, 2),
    }


def _tool_plan_featured_rotation(args: dict[str, Any]) -> dict[str, Any]:
    candidates = args.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("'candidates' must be a non-empty list.")
    weeks = max(1, int(args.get("weeks", 4)))
    slots_per_week = max(1, int(args.get("slots_per_week", 2)))
    max_app = max(1, int(args.get("max_appearances_per_plugin", 2)))
    slot_imp = max(100, int(args.get("slot_impressions", 10000)))

    scored: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        if not isinstance(cand, dict):
            raise ValueError(f"Candidate #{idx} must be an object.")
        pid = str(cand.get("slug") or cand.get("id") or f"plugin-{idx + 1}").strip()
        ctr = _pct(cand.get("ctr_pct", 5.0), f"{pid}.ctr_pct")
        inst = _pct(cand.get("install_pct", 24.0), f"{pid}.install_pct")
        d30 = _pct(cand.get("d30_pct", 30.0), f"{pid}.d30_pct")
        expected = _run_funnel(slot_imp, ctr, inst, 68.0, 45.0, d30)["stages"]["d30_retained"]
        scored.append({"slug": pid, "expected_d30": expected, "appearances": 0})

    schedule: list[dict[str, Any]] = []
    total_d30 = 0
    for week in range(1, weeks + 1):
        eligible = [c for c in scored if c["appearances"] < max_app]
        eligible.sort(key=lambda c: (c["appearances"], -c["expected_d30"], c["slug"]))
        picked = eligible[:slots_per_week]
        for item in picked:
            item["appearances"] += 1
            total_d30 += item["expected_d30"]
        schedule.append({"week": week, "featured": [p["slug"] for p in picked]})

    return {
        "schedule": schedule,
        "summary": {
            "weeks": weeks,
            "slots_filled": sum(len(w["featured"]) for w in schedule),
            "unique_plugins_featured": sum(1 for c in scored if c["appearances"] > 0),
            "projected_d30_users": total_d30,
        },
    }


def _tool_model_retention_cohort(args: dict[str, Any]) -> dict[str, Any]:
    monthly_new = float(args.get("monthly_new_installs", 0.0))
    months = max(1, int(args.get("months", 6)))
    ret_rate = float(args.get("monthly_retention_rate", 0.72))
    if monthly_new < 0 or not (0.0 <= ret_rate <= 1.0):
        raise ValueError("monthly_new_installs must be >= 0 and monthly_retention_rate in [0, 1].")
    growth = float(args.get("growth_rate_pct", 0.0)) / 100.0

    active = 0.0
    timeline: list[dict[str, Any]] = []
    for m in range(1, months + 1):
        new_m = monthly_new * ((1.0 + growth) ** (m - 1))
        active = active * ret_rate + new_m
        timeline.append({"month": m, "new_installs": round(new_m, 1), "active_base": round(active, 1)})
    return {
        "timeline": timeline,
        "ending_active_base": timeline[-1]["active_base"],
        "steady_state_ratio": round(1.0 / max(1e-6, 1.0 - ret_rate), 2) if ret_rate < 1.0 else None,
    }


def _tool_render_usage_sim_report(args: dict[str, Any]) -> dict[str, Any]:
    funnel = _tool_simulate_discovery_funnel(args)
    title = str(args.get("title") or "Marketplace Discovery Funnel Report").strip()
    st = funnel["stages"]
    lines = [
        f"# {title}",
        "",
        f"- Impressions: **{st['impressions']}** -> Clicks: **{st['clicks']}** -> Installs: **{st['installs']}** -> D30: **{st['d30_retained']}**",
        f"- D30 from impression: `{funnel['rates_pct']['d30_from_impression_pct']}%`",
        f"- Primary bottleneck: **{funnel['biggest_bottleneck']}**",
    ]
    return {"markdown": "\n".join(lines) + "\n", "funnel": funnel}


_DISPATCH = {
    "simulate_discovery_funnel": _tool_simulate_discovery_funnel,
    "compare_shelf_placement": _tool_compare_shelf_placement,
    "plan_featured_rotation": _tool_plan_featured_rotation,
    "model_retention_cohort": _tool_model_retention_cohort,
    "render_usage_sim_report": _tool_render_usage_sim_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="catalog-usage-sim")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
