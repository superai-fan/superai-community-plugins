"""Offline build-vs-buy and SaaS vendor evaluation toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-vendor-eval-skill"

_DEFAULT_REQUIRED_GATES = (
    "soc2_or_iso27001",
    "sso_saml_oidc",
    "encryption_at_rest",
    "encryption_in_transit",
    "dpa_signed",
    "data_export_supported",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_rfp_matrix",
        "description": "Compute normalized weighted RFP scores, rankings, and weak spots per vendor.",
        "input_schema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": {"type": "object"}},
                "vendors": {"type": "array", "items": {"type": "object"}},
                "max_score": {"type": "number"},
            },
            "required": ["criteria", "vendors"],
        },
    },
    {
        "name": "check_compliance_gates",
        "description": "Evaluate mandatory and conditional security/compliance gates per vendor.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vendors": {"type": "array", "items": {"type": "object"}},
                "required_controls": {"type": "array", "items": {"type": "string"}},
                "preferred_controls": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["vendors"],
        },
    },
    {
        "name": "calculate_3yr_tco",
        "description": "Calculate Year 1-3 and cumulative 3-year TCO with optional discount rate.",
        "input_schema": {
            "type": "object",
            "properties": {
                "option_name": {"type": "string"},
                "annual_license": {"type": "number"},
                "annual_uplift_pct": {"type": "number"},
                "implementation_cost": {"type": "number"},
                "migration_cost": {"type": "number"},
                "training_cost": {"type": "number"},
                "annual_ops_cost": {"type": "number"},
                "annual_support_addon": {"type": "number"},
                "discount_rate_pct": {"type": "number"},
                "currency": {"type": "string"},
            },
            "required": ["option_name", "annual_license"],
        },
    },
    {
        "name": "compare_build_vs_buy",
        "description": "Compare 3-year build vs buy economics, break-even year, and strategic fit.",
        "input_schema": {
            "type": "object",
            "properties": {
                "build": {"type": "object"},
                "buy": {"type": "object"},
                "strategic_differentiator": {"type": "boolean"},
                "core_competency_fit": {"type": "boolean"},
                "currency": {"type": "string"},
            },
            "required": ["build", "buy"],
        },
    },
    {
        "name": "render_decision_memo",
        "description": "Render an executive Markdown decision memo from RFP, compliance, and TCO data.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "sponsor": {"type": "string"},
                "criteria": {"type": "array", "items": {"type": "object"}},
                "vendors": {"type": "array", "items": {"type": "object"}},
                "compliance_vendors": {"type": "array", "items": {"type": "object"}},
                "required_controls": {"type": "array", "items": {"type": "string"}},
                "tco_options": {"type": "array", "items": {"type": "object"}},
                "risks": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
]


def _score_rfp_matrix(args: dict[str, Any]) -> dict[str, Any]:
    criteria = args.get("criteria")
    vendors = args.get("vendors")
    max_score = float(args.get("max_score", 5.0))
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("criteria must be a non-empty list")
    if not isinstance(vendors, list) or not vendors:
        raise ValueError("vendors must be a non-empty list")
    if max_score <= 0:
        raise ValueError("max_score must be positive")

    raw_weights: dict[str, float] = {}
    for crit in criteria:
        if not isinstance(crit, dict) or not crit.get("name"):
            raise ValueError("each criterion requires a non-empty name")
        cname = str(crit["name"]).strip()
        weight = float(crit.get("weight", 0.0))
        if weight <= 0:
            raise ValueError(f"weight for criterion '{cname}' must be positive")
        raw_weights[cname] = weight

    total_w = sum(raw_weights.values())
    norm_weights = {k: v / total_w for k, v in raw_weights.items()}

    rankings: list[dict[str, Any]] = []
    for vendor in vendors:
        if not isinstance(vendor, dict) or not vendor.get("name"):
            raise ValueError("each vendor requires a non-empty name")
        vname = str(vendor["name"]).strip()
        scores = vendor.get("scores", {})
        if not isinstance(scores, dict):
            raise ValueError(f"scores for vendor '{vname}' must be an object")

        weighted_sum = 0.0
        breakdown: dict[str, float] = {}
        missing_criteria: list[str] = []
        weak_criteria: list[str] = []
        strong_criteria: list[str] = []

        for cname, w in norm_weights.items():
            if cname not in scores:
                missing_criteria.append(cname)
                val = 0.0
            else:
                val = float(scores[cname])
                if not (0.0 <= val <= max_score):
                    raise ValueError(f"score '{vname}.{cname}'={val} outside [0, {max_score}]")
            contrib = (val / max_score) * 100.0 * w
            breakdown[cname] = round(contrib, 2)
            weighted_sum += contrib
            if val <= max_score * 0.4:
                weak_criteria.append(cname)
            elif val >= max_score * 0.85:
                strong_criteria.append(cname)

        rankings.append({
            "vendor": vname,
            "weighted_score_100": round(weighted_sum, 2),
            "weighted_score_raw": round((weighted_sum / 100.0) * max_score, 3),
            "breakdown": breakdown,
            "strong_criteria": strong_criteria,
            "weak_criteria": weak_criteria,
            "missing_criteria": missing_criteria,
        })

    rankings.sort(key=lambda r: r["weighted_score_100"], reverse=True)
    for idx, row in enumerate(rankings, start=1):
        row["rank"] = idx

    margin = 0.0
    if len(rankings) >= 2:
        margin = round(rankings[0]["weighted_score_100"] - rankings[1]["weighted_score_100"], 2)

    return {
        "normalized_weights": {k: round(v, 4) for k, v in norm_weights.items()},
        "max_score": max_score,
        "leader": rankings[0]["vendor"],
        "lead_margin": margin,
        "tie_risk": len(rankings) >= 2 and margin < 3.0,
        "rankings": rankings,
    }


def _check_compliance_gates(args: dict[str, Any]) -> dict[str, Any]:
    vendors = args.get("vendors")
    if not isinstance(vendors, list) or not vendors:
        raise ValueError("vendors must be a non-empty list")
    req_raw = args.get("required_controls", list(_DEFAULT_REQUIRED_GATES))
    pref_raw = args.get("preferred_controls", [])
    if not isinstance(req_raw, list) or not isinstance(pref_raw, list):
        raise ValueError("required_controls and preferred_controls must be lists")

    required = [str(c).strip().lower() for c in req_raw if str(c).strip()]
    preferred = [str(c).strip().lower() for c in pref_raw if str(c).strip()]

    results: list[dict[str, Any]] = []
    passing_vendors: list[str] = []
    for item in vendors:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("each vendor requires a name")
        vname = str(item["name"]).strip()
        controls = item.get("controls", {})
        if not isinstance(controls, dict):
            raise ValueError(f"controls for '{vname}' must be an object")
        norm_ctrl = {str(k).strip().lower(): bool(v) for k, v in controls.items()}

        failed_required = [c for c in required if not norm_ctrl.get(c, False)]
        met_preferred = [c for c in preferred if norm_ctrl.get(c, False)]
        missing_preferred = [c for c in preferred if not norm_ctrl.get(c, False)]
        gate_passed = len(failed_required) == 0
        if gate_passed:
            passing_vendors.append(vname)

        results.append({
            "vendor": vname,
            "gate_status": "PASS" if gate_passed else "FAIL",
            "required_met": len(required) - len(failed_required),
            "required_total": len(required),
            "failed_required": failed_required,
            "preferred_met": met_preferred,
            "missing_preferred": missing_preferred,
            "pref_coverage_pct": round((len(met_preferred) / len(preferred)) * 100.0, 1) if preferred else 100.0,
        })

    return {
        "required_controls": required,
        "preferred_controls": preferred,
        "passing_vendors": passing_vendors,
        "blocked_count": len(results) - len(passing_vendors),
        "vendors": results,
    }


def _calculate_3yr_tco(args: dict[str, Any]) -> dict[str, Any]:
    option_name = str(args.get("option_name", "")).strip()
    if not option_name:
        raise ValueError("option_name is required")
    annual_license = float(args.get("annual_license", -1))
    if annual_license < 0:
        raise ValueError("annual_license must be non-negative")
    uplift_pct = float(args.get("annual_uplift_pct", 5.0))
    impl_cost = float(args.get("implementation_cost", 0.0))
    mig_cost = float(args.get("migration_cost", 0.0))
    train_cost = float(args.get("training_cost", 0.0))
    annual_ops = float(args.get("annual_ops_cost", 0.0))
    annual_support = float(args.get("annual_support_addon", 0.0))
    discount_pct = float(args.get("discount_rate_pct", 0.0))
    currency = str(args.get("currency", "USD")).strip().upper() or "USD"

    if uplift_pct < -50 or uplift_pct > 100:
        raise ValueError("annual_uplift_pct out of valid range [-50, 100]")
    if any(v < 0 for v in (impl_cost, mig_cost, train_cost, annual_ops, annual_support)):
        raise ValueError("cost components must be non-negative")
    if discount_pct < 0 or discount_pct > 50:
        raise ValueError("discount_rate_pct must be in [0, 50]")

    growth = 1.0 + (uplift_pct / 100.0)
    disc = 1.0 + (discount_pct / 100.0)
    yearly: list[dict[str, Any]] = []
    total_nominal = 0.0
    total_npv = 0.0

    for year in (1, 2, 3):
        lic = annual_license * (growth ** (year - 1))
        one_time = (impl_cost + mig_cost + train_cost) if year == 1 else 0.0
        recurring = lic + annual_ops + annual_support
        yr_total = one_time + recurring
        yr_npv = yr_total / (disc ** (year - 1))
        total_nominal += yr_total
        total_npv += yr_npv
        yearly.append({
            "year": year,
            "license": round(lic, 2),
            "one_time": round(one_time, 2),
            "ops_and_support": round(annual_ops + annual_support, 2),
            "total": round(yr_total, 2),
            "discounted_total": round(yr_npv, 2),
        })

    return {
        "option_name": option_name,
        "currency": currency,
        "total_3yr_nominal": round(total_nominal, 2),
        "total_3yr_npv": round(total_npv, 2),
        "annualized_avg": round(total_nominal / 3.0, 2),
        "year1_cash_outflow": yearly[0]["total"],
        "yearly_breakdown": yearly,
    }


def _compare_build_vs_buy(args: dict[str, Any]) -> dict[str, Any]:
    build = args.get("build")
    buy = args.get("buy")
    if not isinstance(build, dict) or not isinstance(buy, dict):
        raise ValueError("build and buy must be objects")
    strategic = bool(args.get("strategic_differentiator", False))
    core_fit = bool(args.get("core_competency_fit", False))
    currency = str(args.get("currency", "USD")).strip().upper() or "USD"

    eng_months = float(build.get("eng_months", 0.0))
    cost_per_month = float(build.get("cost_per_eng_month", 15000.0))
    build_maint = float(build.get("annual_maintenance_cost", 0.0))
    build_ttv = float(build.get("time_to_value_months", 9.0))
    build_infra = float(build.get("annual_infra_cost", 0.0))
    if eng_months <= 0 or cost_per_month <= 0 or build_maint < 0 or build_infra < 0:
        raise ValueError("invalid build cost parameters")

    build_upfront = eng_months * cost_per_month
    build_annual_run = build_maint + build_infra
    build_cum = [
        round(build_upfront + build_annual_run * yr, 2)
        for yr in (1, 2, 3)
    ]

    buy_res = _calculate_3yr_tco({
        "option_name": str(buy.get("option_name", "SaaS Buy")),
        "annual_license": buy.get("annual_license", 0.0),
        "annual_uplift_pct": buy.get("annual_uplift_pct", 5.0),
        "implementation_cost": buy.get("implementation_cost", 0.0),
        "migration_cost": buy.get("migration_cost", 0.0),
        "training_cost": buy.get("training_cost", 0.0),
        "annual_ops_cost": buy.get("annual_ops_cost", 0.0),
        "annual_support_addon": buy.get("annual_support_addon", 0.0),
        "currency": currency,
    })
    buy_ttv = float(buy.get("time_to_value_months", 2.0))
    buy_cum: list[float] = []
    running = 0.0
    for row in buy_res["yearly_breakdown"]:
        running += row["total"]
        buy_cum.append(round(running, 2))

    break_even_year: int | None = None
    for idx in range(3):
        if build_cum[idx] <= buy_cum[idx]:
            break_even_year = idx + 1
            break

    delta_3yr = round(build_cum[2] - buy_cum[2], 2)
    reasons: list[str] = []
    if strategic or core_fit:
        reasons.append("Capability is marked strategic/core differentiator, favoring ownership control.")
    if build_ttv - buy_ttv >= 4:
        reasons.append(f"Build lags Buy time-to-value by {round(build_ttv - buy_ttv, 1)} months.")
    if delta_3yr > 0:
        reasons.append(f"Buy saves {currency} {delta_3yr} over 3 years.")
    elif delta_3yr < 0:
        reasons.append(f"Build saves {currency} {abs(delta_3yr)} over 3 years.")

    if (strategic or core_fit) and delta_3yr <= buy_cum[2] * 0.15:
        rec = "BUILD"
    elif delta_3yr >= 0:
        rec = "BUY"
    elif build_ttv - buy_ttv >= 6 and abs(delta_3yr) < buy_cum[2] * 0.2:
        rec = "BUY"
    else:
        rec = "BUILD"

    return {
        "recommendation": rec,
        "currency": currency,
        "build_3yr_total": build_cum[2],
        "buy_3yr_total": buy_cum[2],
        "delta_build_minus_buy": delta_3yr,
        "break_even_year": break_even_year,
        "build_cumulative_by_year": build_cum,
        "buy_cumulative_by_year": buy_cum,
        "time_to_value_gap_months": round(build_ttv - buy_ttv, 1),
        "rationale": reasons,
    }


def _render_decision_memo(args: dict[str, Any]) -> dict[str, Any]:
    title = str(args.get("title", "")).strip()
    if not title:
        raise ValueError("title is required")
    sponsor = str(args.get("sponsor", "TBD")).strip()
    lines = [f"# Executive Decision Memo: {title}", f"- Sponsor: {sponsor}", ""]

    leader: str | None = None
    passing: set[str] | None = None
    if args.get("criteria") and args.get("vendors"):
        rfp = _score_rfp_matrix({"criteria": args["criteria"], "vendors": args["vendors"]})
        leader = rfp["leader"]
        lines.append("## 1. Weighted RFP Rankings")
        lines.append("| Rank | Vendor | Score (/100) | Strong | Weak |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in rfp["rankings"]:
            s_txt = ", ".join(row["strong_criteria"]) or "-"
            w_txt = ", ".join(row["weak_criteria"]) or "-"
            lines.append(f"| {row['rank']} | {row['vendor']} | {row['weighted_score_100']} | {s_txt} | {w_txt} |")
        if rfp["tie_risk"]:
            lines.append(f"\n> Tie risk detected: top margin is only {rfp['lead_margin']} points.")
        lines.append("")

    if args.get("compliance_vendors"):
        comp = _check_compliance_gates({
            "vendors": args["compliance_vendors"],
            "required_controls": args.get("required_controls", list(_DEFAULT_REQUIRED_GATES)),
        })
        passing = set(comp["passing_vendors"])
        lines.append("## 2. Security & Compliance Gates")
        for v in comp["vendors"]:
            fails = f" (missing: {', '.join(v['failed_required'])})" if v["failed_required"] else ""
            lines.append(f"- **{v['vendor']}**: `{v['gate_status']}` ({v['required_met']}/{v['required_total']}){fails}")
        lines.append("")

    if args.get("tco_options"):
        lines.append("## 3. 3-Year TCO Summary")
        lines.append("| Option | Year 1 Outflow | 3-Year Nominal | 3-Year NPV |")
        lines.append("| --- | --- | --- | --- |")
        for opt in args["tco_options"]:
            tco = _calculate_3yr_tco(opt)
            lines.append(
                f"| {tco['option_name']} | {tco['currency']} {tco['year1_cash_outflow']} "
                f"| {tco['currency']} {tco['total_3yr_nominal']} | {tco['currency']} {tco['total_3yr_npv']} |"
            )
        lines.append("")

    risks = args.get("risks", [])
    if isinstance(risks, list) and risks:
        lines.append("## 4. Key Risks & Mitigations")
        for rk in risks:
            lines.append(f"- {rk}")
        lines.append("")

    recommended = leader
    if leader and passing is not None and leader not in passing:
        recommended = next(iter(sorted(passing)), "NONE (all blocked by compliance)")
        lines.append(f"**Decision Note**: Top-scored vendor `{leader}` failed compliance gates; advancing `{recommended}`.")
    elif recommended:
        lines.append(f"**Recommended Selection**: `{recommended}`")

    return {
        "title": title,
        "recommended": recommended,
        "markdown": "\n".join(lines).strip() + "\n",
    }


_HANDLERS = {
    "score_rfp_matrix": _score_rfp_matrix,
    "check_compliance_gates": _check_compliance_gates,
    "calculate_3yr_tco": _calculate_3yr_tco,
    "compare_build_vs_buy": _compare_build_vs_buy,
    "render_decision_memo": _render_decision_memo,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="vendor-eval-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
