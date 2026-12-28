"""Pure-stdlib Decimal-exact on-call stipend and escalation compensation calculator."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

PLUGIN_ID = "superai-oncall-cost-calc"

DEFAULT_POLICY: dict[str, Any] = {
    "currency": "USD",
    "standby_hourly_rate": 10.0,
    "overtime_hourly_rate": 60.0,
    "per_page_bonus": 15.0,
    "weekday_multiplier": 1.0,
    "weekend_multiplier": 1.5,
    "holiday_multiplier": 2.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_oncall_stipend",
        "description": "Calculate weekday/weekend/holiday stipends, page bonuses, and overtime pay per responder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "check_budget_variance",
        "description": "Compare projected on-call compensation against a budget ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "budget_cap": {"type": "number"},
                "policy": {"type": "object"},
            },
            "required": ["shifts", "budget_cap"],
        },
    },
    {
        "name": "compute_equity_summary",
        "description": "Compute Gini coefficient, payout shares, and min/max/mean compensation equity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "compare_compensation_policies",
        "description": "Compare total compensation spend across named stipend policy scenarios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "policies": {"type": "object"},
            },
            "required": ["shifts", "policies"],
        },
    },
    {
        "name": "render_payroll_markdown",
        "description": "Render a clean Markdown on-call compensation summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "budget_cap": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["shifts"],
        },
    },
]


def _dec(val: Any) -> Decimal:
    return Decimal(str(val))


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_POLICY)
    if policy is not None:
        if not isinstance(policy, dict):
            raise ValueError("policy must be an object")
        merged.update(policy)
    for k in ("standby_hourly_rate", "overtime_hourly_rate", "per_page_bonus", "weekday_multiplier", "weekend_multiplier", "holiday_multiplier"):
        if _dec(merged[k]) < 0:
            raise ValueError(f"Policy field '{k}' cannot be negative")
    return merged


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total == 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((i + 1) * v for i, v in enumerate(ordered))
    return round(max(0.0, (2.0 * weighted) / (n * total) - (n + 1.0) / n), 4)


def calculate_oncall_stipend(shifts: list[dict[str, Any]], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Calculate exact Decimal-rounded compensation across all shifts and responders."""
    if not isinstance(shifts, list):
        raise ValueError("shifts must be a list of shift objects")
    pol = _merge_policy(policy)
    standby_rate = _dec(pol["standby_hourly_rate"])
    ot_rate = _dec(pol["overtime_hourly_rate"])
    page_bonus = _dec(pol["per_page_bonus"])
    mult_map = {
        "weekday": _dec(pol["weekday_multiplier"]),
        "weekend": _dec(pol["weekend_multiplier"]),
        "holiday": _dec(pol["holiday_multiplier"]),
    }

    by_person: dict[str, dict[str, Any]] = {}
    grand_standby = Decimal("0")
    grand_overtime = Decimal("0")
    grand_pages = Decimal("0")

    for idx, sh in enumerate(shifts):
        if not isinstance(sh, dict):
            raise ValueError(f"Shift at index {idx} must be an object")
        who = str(sh.get("responder", "")).strip()
        if not who:
            raise ValueError(f"Shift at index {idx} requires non-empty 'responder'")
        hours = _dec(sh.get("hours", 0))
        paged_hours = _dec(sh.get("paged_hours", 0))
        pages = int(sh.get("pages", 0))
        if hours < 0 or paged_hours < 0 or pages < 0:
            raise ValueError(f"Shift hours/pages cannot be negative at index {idx}")
        day_type = str(sh.get("day_type", "weekday")).strip().lower()
        if day_type not in mult_map:
            raise ValueError(f"Invalid day_type '{day_type}'; expected weekday, weekend, or holiday")

        mult = mult_map[day_type]
        s_pay = _money(hours * standby_rate * mult)
        o_pay = _money(paged_hours * ot_rate * mult)
        p_pay = _money(_dec(pages) * page_bonus)

        entry = by_person.setdefault(who, {
            "shifts": 0,
            "standby_hours": Decimal("0"),
            "paged_hours": Decimal("0"),
            "pages": 0,
            "standby_pay": Decimal("0"),
            "overtime_pay": Decimal("0"),
            "page_bonus_pay": Decimal("0"),
        })
        entry["shifts"] += 1
        entry["standby_hours"] += hours
        entry["paged_hours"] += paged_hours
        entry["pages"] += pages
        entry["standby_pay"] += s_pay
        entry["overtime_pay"] += o_pay
        entry["page_bonus_pay"] += p_pay

        grand_standby += s_pay
        grand_overtime += o_pay
        grand_pages += p_pay

    payouts: dict[str, dict[str, Any]] = {}
    for who in sorted(by_person):
        e = by_person[who]
        tot = _money(e["standby_pay"] + e["overtime_pay"] + e["page_bonus_pay"])
        payouts[who] = {
            "shifts": e["shifts"],
            "standby_hours": float(e["standby_hours"]),
            "paged_hours": float(e["paged_hours"]),
            "pages": e["pages"],
            "standby_pay": float(_money(e["standby_pay"])),
            "overtime_pay": float(_money(e["overtime_pay"])),
            "page_bonus_pay": float(_money(e["page_bonus_pay"])),
            "total_pay": float(tot),
        }

    total_cost = _money(grand_standby + grand_overtime + grand_pages)
    return {
        "currency": str(pol["currency"]),
        "shift_count": len(shifts),
        "responder_count": len(payouts),
        "total_standby_pay": float(_money(grand_standby)),
        "total_overtime_pay": float(_money(grand_overtime)),
        "total_page_bonus_pay": float(_money(grand_pages)),
        "total_cost": float(total_cost),
        "payouts": payouts,
    }


def check_budget_variance(
    shifts: list[dict[str, Any]],
    budget_cap: float,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare total projected compensation against a budget ceiling."""
    cap = _dec(budget_cap)
    if cap <= 0:
        raise ValueError("budget_cap must be positive")
    calc = calculate_oncall_stipend(shifts, policy=policy)
    cost = _dec(calc["total_cost"])
    variance = _money(cost - cap)
    util_pct = round(float((cost / cap) * Decimal("100")), 2)
    var_pct = round(float((variance / cap) * Decimal("100")), 2)
    return {
        "currency": calc["currency"],
        "budget_cap": float(_money(cap)),
        "projected_cost": calc["total_cost"],
        "variance": float(variance),
        "variance_pct": var_pct,
        "utilization_pct": util_pct,
        "over_budget": cost > cap,
    }


def compute_equity_summary(shifts: list[dict[str, Any]], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute payout Gini coefficient and per-responder share percentages."""
    calc = calculate_oncall_stipend(shifts, policy=policy)
    payouts = calc["payouts"]
    vals = [v["total_pay"] for v in payouts.values()]
    total = sum(vals)
    shares = {k: round((v["total_pay"] / total) * 100.0, 2) if total > 0 else 0.0 for k, v in payouts.items()}
    return {
        "currency": calc["currency"],
        "responder_count": len(vals),
        "gini": _gini(vals),
        "min_pay": round(min(vals), 2) if vals else 0.0,
        "max_pay": round(max(vals), 2) if vals else 0.0,
        "mean_pay": round(total / len(vals), 2) if vals else 0.0,
        "payout_shares_pct": shares,
        "equitable": _gini(vals) <= 0.20,
    }


def compare_compensation_policies(shifts: list[dict[str, Any]], policies: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compare total compensation across multiple named stipend policies."""
    if not isinstance(policies, dict) or not policies:
        raise ValueError("policies must be a non-empty object mapping name -> policy")
    results: list[dict[str, Any]] = []
    for name, pol in policies.items():
        calc = calculate_oncall_stipend(shifts, policy=pol)
        results.append({
            "policy_name": str(name),
            "total_cost": calc["total_cost"],
            "standby_pay": calc["total_standby_pay"],
            "overtime_pay": calc["total_overtime_pay"],
            "page_bonus_pay": calc["total_page_bonus_pay"],
        })
    results.sort(key=lambda r: r["total_cost"])
    low = results[0]["total_cost"]
    for row in results:
        row["delta_from_lowest"] = float(_money(_dec(row["total_cost"]) - _dec(low)))
    return {"shift_count": len(shifts), "comparison": results}


def render_payroll_markdown(
    shifts: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    budget_cap: float | None = None,
    title: str = "On-Call Compensation Summary",
) -> dict[str, Any]:
    """Render a clean Markdown compensation summary table."""
    calc = calculate_oncall_stipend(shifts, policy=policy)
    eq = compute_equity_summary(shifts, policy=policy)
    lines = [
        f"# {title}",
        "",
        f"- Total Cost: **{calc['currency']} {calc['total_cost']:.2f}** | Responders: `{calc['responder_count']}` | Gini: `{eq['gini']}`",
    ]
    if budget_cap is not None:
        bv = check_budget_variance(shifts, budget_cap, policy=policy)
        lines.append(f"- Budget Cap: `{bv['budget_cap']:.2f}` | Utilization: `{bv['utilization_pct']}%` | Over Budget: `{bv['over_budget']}`")
    lines.extend([
        "",
        "| Responder | Shifts | Standby | Overtime | Page Bonus | Total | Share % |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for who, p in calc["payouts"].items():
        lines.append(
            f"| {who} | {p['shifts']} | {p['standby_pay']:.2f} | {p['overtime_pay']:.2f} | "
            f"{p['page_bonus_pay']:.2f} | {p['total_pay']:.2f} | {eq['payout_shares_pct'][who]}% |"
        )
    return {"format": "markdown", "total_cost": calc["total_cost"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "calculate_oncall_stipend":
            res = calculate_oncall_stipend(args["shifts"], args.get("policy"))
        elif tool_name == "check_budget_variance":
            res = check_budget_variance(args["shifts"], float(args["budget_cap"]), args.get("policy"))
        elif tool_name == "compute_equity_summary":
            res = compute_equity_summary(args["shifts"], args.get("policy"))
        elif tool_name == "compare_compensation_policies":
            res = compare_compensation_policies(args["shifts"], args["policies"])
        elif tool_name == "render_payroll_markdown":
            res = render_payroll_markdown(
                args["shifts"],
                args.get("policy"),
                args.get("budget_cap"),
                str(args.get("title", "On-Call Compensation Summary")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="On-call stipend calculator")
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
