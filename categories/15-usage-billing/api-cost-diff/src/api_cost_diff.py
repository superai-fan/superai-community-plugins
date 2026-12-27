"""Model Price-Sheet Change & Impact Differ (superai-api-cost-diff).

Pure Python 3.12 stdlib MCP plugin diffing old vs new LLM pricing sheets
against historical token mixes, ranking top cost movers, finding cheaper
model alternatives, and computing migration break-even targets.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-api-cost-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_price_sheets",
        "description": (
            "Diff old and new LLM pricing sheets (input/output/cache per 1M tokens) "
            "and classify additions, removals, increases, and reductions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_sheet": {"type": "object"},
                "new_sheet": {"type": "object"},
            },
            "required": ["old_sheet", "new_sheet"],
        },
    },
    {
        "name": "project_bill_impact",
        "description": (
            "Project monthly and annual bill impact of a price-sheet change on "
            "historical model usage records and rank top movers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_sheet": {"type": "object"},
                "new_sheet": {"type": "object"},
                "usage_records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["old_sheet", "new_sheet", "usage_records"],
        },
    },
    {
        "name": "find_migration_candidates",
        "description": (
            "Identify lower-cost alternative models in a pricing catalog for each "
            "historical usage mix."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "price_sheet": {"type": "object"},
                "usage_records": {"type": "array", "items": {"type": "object"}},
                "min_savings_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 10.0},
            },
            "required": ["price_sheet", "usage_records"],
        },
    },
    {
        "name": "compute_migration_breakeven",
        "description": (
            "Calculate minimum traffic migration share and payback months required "
            "to recover a one-time migration cost."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_monthly_spend_usd": {"type": "number", "exclusiveMinimum": 0},
                "savings_pct_on_migrated": {"type": "number", "exclusiveMinimum": 0, "maximum": 99},
                "one_time_migration_cost_usd": {"type": "number", "minimum": 0},
                "target_payback_months": {"type": "number", "exclusiveMinimum": 0, "default": 3.0},
            },
            "required": ["current_monthly_spend_usd", "savings_pct_on_migrated", "one_time_migration_cost_usd"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _usage_cost(price: dict[str, Any], in_tok: float, out_tok: float, cached_tok: float) -> float:
    in_r = _num(price.get("input_per_1m", 0.0), "input_per_1m", minimum=0.0)
    out_r = _num(price.get("output_per_1m", 0.0), "output_per_1m", minimum=0.0)
    cache_r = _num(price.get("cache_read_per_1m", in_r * 0.5), "cache_read_per_1m", minimum=0.0)
    billable_in = max(0.0, in_tok - cached_tok)
    return (billable_in / 1_000_000.0) * in_r + (cached_tok / 1_000_000.0) * cache_r + (out_tok / 1_000_000.0) * out_r


def diff_price_sheets(old_sheet: dict[str, Any], new_sheet: dict[str, Any]) -> dict[str, Any]:
    """Compare old and new pricing sheets model by model."""
    if not isinstance(old_sheet, dict) or not isinstance(new_sheet, dict):
        raise ValueError("'old_sheet' and 'new_sheet' must be JSON objects.")

    all_models = sorted(set(old_sheet.keys()) | set(new_sheet.keys()))
    changes: list[dict[str, Any]] = []
    counts = {"added": 0, "removed": 0, "increased": 0, "decreased": 0, "unchanged": 0}

    for model in all_models:
        if model not in old_sheet:
            counts["added"] += 1
            changes.append({"model": model, "status": "added", "new_rates": new_sheet[model]})
            continue
        if model not in new_sheet:
            counts["removed"] += 1
            changes.append({"model": model, "status": "removed", "old_rates": old_sheet[model]})
            continue

        o = old_sheet[model]
        n = new_sheet[model]
        o_in = _num(o.get("input_per_1m", 0.0), f"{model}.old.input_per_1m", minimum=0.0)
        n_in = _num(n.get("input_per_1m", 0.0), f"{model}.new.input_per_1m", minimum=0.0)
        o_out = _num(o.get("output_per_1m", 0.0), f"{model}.old.output_per_1m", minimum=0.0)
        n_out = _num(n.get("output_per_1m", 0.0), f"{model}.new.output_per_1m", minimum=0.0)

        in_pct = ((n_in - o_in) / o_in * 100.0) if o_in > 0 else (100.0 if n_in > 0 else 0.0)
        out_pct = ((n_out - o_out) / o_out * 100.0) if o_out > 0 else (100.0 if n_out > 0 else 0.0)

        if abs(n_in - o_in) <= 1e-9 and abs(n_out - o_out) <= 1e-9:
            status = "unchanged"
        elif (n_in + n_out) > (o_in + o_out):
            status = "increased"
        else:
            status = "decreased"
        counts[status] += 1
        changes.append(
            {
                "model": model,
                "status": status,
                "old_input_per_1m": o_in,
                "new_input_per_1m": n_in,
                "input_change_pct": round(in_pct, 2),
                "old_output_per_1m": o_out,
                "new_output_per_1m": n_out,
                "output_change_pct": round(out_pct, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "models_compared": len(all_models),
        "status_counts": counts,
        "changes": changes,
    }


def project_bill_impact(
    old_sheet: dict[str, Any],
    new_sheet: dict[str, Any],
    usage_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Replay historical usage mix under old and new price sheets."""
    if not isinstance(usage_records, list) or not usage_records:
        raise ValueError("'usage_records' must be a non-empty list.")

    old_total = 0.0
    new_total = 0.0
    movers: list[dict[str, Any]] = []
    missing_in_new: list[str] = []

    for idx, rec in enumerate(usage_records):
        if not isinstance(rec, dict) or "model" not in rec:
            raise ValueError(f"usage_records[{idx}] must include 'model'.")
        model = str(rec["model"])
        in_tok = _num(rec.get("input_tokens", 0.0), f"usage[{idx}].input_tokens", minimum=0.0)
        out_tok = _num(rec.get("output_tokens", 0.0), f"usage[{idx}].output_tokens", minimum=0.0)
        cached_tok = _num(rec.get("cached_tokens", 0.0), f"usage[{idx}].cached_tokens", minimum=0.0)

        if model not in old_sheet:
            raise ValueError(f"Model {model!r} missing from old_sheet.")
        old_cost = _usage_cost(old_sheet[model], in_tok, out_tok, cached_tok)
        old_total += old_cost

        if model not in new_sheet:
            missing_in_new.append(model)
            continue
        new_cost = _usage_cost(new_sheet[model], in_tok, out_tok, cached_tok)
        new_total += new_cost
        delta = new_cost - old_cost
        pct = (delta / old_cost * 100.0) if old_cost > 0 else 0.0
        movers.append(
            {
                "model": model,
                "old_monthly_usd": round(old_cost, 4),
                "new_monthly_usd": round(new_cost, 4),
                "delta_usd": round(delta, 4),
                "delta_pct": round(pct, 2),
            }
        )

    movers.sort(key=lambda item: abs(item["delta_usd"]), reverse=True)
    net_delta = new_total - old_total
    net_pct = (net_delta / old_total * 100.0) if old_total > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "old_monthly_total_usd": round(old_total, 2),
        "new_monthly_total_usd": round(new_total, 2),
        "monthly_delta_usd": round(net_delta, 2),
        "annual_delta_usd": round(net_delta * 12.0, 2),
        "net_change_pct": round(net_pct, 2),
        "missing_in_new_sheet": sorted(set(missing_in_new)),
        "movers": movers,
    }


def find_migration_candidates(
    price_sheet: dict[str, Any],
    usage_records: list[dict[str, Any]],
    min_savings_pct: float = 10.0,
) -> dict[str, Any]:
    """Find cheaper model alternatives for each usage record's token mix."""
    if not isinstance(price_sheet, dict) or not price_sheet:
        raise ValueError("'price_sheet' must be a non-empty object.")
    if not isinstance(usage_records, list) or not usage_records:
        raise ValueError("'usage_records' must be a non-empty list.")
    min_pct = _num(min_savings_pct, "min_savings_pct", minimum=0.0, maximum=100.0)

    recommendations: list[dict[str, Any]] = []
    total_potential_savings = 0.0

    for idx, rec in enumerate(usage_records):
        model = str(rec["model"])
        if model not in price_sheet:
            raise ValueError(f"Model {model!r} not found in price_sheet.")
        in_tok = _num(rec.get("input_tokens", 0.0), "input_tokens", minimum=0.0)
        out_tok = _num(rec.get("output_tokens", 0.0), "output_tokens", minimum=0.0)
        cached_tok = _num(rec.get("cached_tokens", 0.0), "cached_tokens", minimum=0.0)

        current_cost = _usage_cost(price_sheet[model], in_tok, out_tok, cached_tok)
        options: list[dict[str, Any]] = []
        for alt_name, alt_rates in price_sheet.items():
            if alt_name == model:
                continue
            alt_cost = _usage_cost(alt_rates, in_tok, out_tok, cached_tok)
            if current_cost > 0:
                savings = current_cost - alt_cost
                pct = (savings / current_cost) * 100.0
                if pct >= min_pct:
                    options.append(
                        {
                            "target_model": alt_name,
                            "projected_cost_usd": round(alt_cost, 4),
                            "savings_usd": round(savings, 4),
                            "savings_pct": round(pct, 2),
                        }
                    )
        options.sort(key=lambda o: o["projected_cost_usd"])
        if options:
            total_potential_savings += options[0]["savings_usd"]
            recommendations.append(
                {
                    "current_model": model,
                    "current_cost_usd": round(current_cost, 4),
                    "best_alternative": options[0],
                    "all_alternatives": options,
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "candidates_found": len(recommendations),
        "total_monthly_savings_potential_usd": round(total_potential_savings, 2),
        "recommendations": recommendations,
    }


def compute_migration_breakeven(
    current_monthly_spend_usd: float,
    savings_pct_on_migrated: float,
    one_time_migration_cost_usd: float,
    target_payback_months: float = 3.0,
) -> dict[str, Any]:
    """Compute minimum migration share to recover one-time migration cost."""
    spend = _num(current_monthly_spend_usd, "current_monthly_spend_usd", strict_pos=True)
    save_pct = _num(savings_pct_on_migrated, "savings_pct_on_migrated", strict_pos=True, maximum=99.0) / 100.0
    mig_cost = _num(one_time_migration_cost_usd, "one_time_migration_cost_usd", minimum=0.0)
    payback = _num(target_payback_months, "target_payback_months", strict_pos=True)

    full_monthly_savings = spend * save_pct
    full_payback_months = (mig_cost / full_monthly_savings) if full_monthly_savings > 0 else float("inf")
    required_share = (mig_cost / (full_monthly_savings * payback)) if full_monthly_savings > 0 else 1.0
    feasible = required_share <= 1.0

    return {
        "plugin_id": PLUGIN_ID,
        "full_migration_monthly_savings_usd": round(full_monthly_savings, 2),
        "full_migration_payback_months": round(full_payback_months, 2),
        "target_payback_months": payback,
        "required_migration_share_pct": round(min(100.0, required_share * 100.0), 2),
        "feasible_within_target": feasible,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "diff_price_sheets":
        return diff_price_sheets(old_sheet=args.get("old_sheet", {}), new_sheet=args.get("new_sheet", {}))
    if name == "project_bill_impact":
        return project_bill_impact(
            old_sheet=args.get("old_sheet", {}),
            new_sheet=args.get("new_sheet", {}),
            usage_records=args.get("usage_records", []),
        )
    if name == "find_migration_candidates":
        return find_migration_candidates(
            price_sheet=args.get("price_sheet", {}),
            usage_records=args.get("usage_records", []),
            min_savings_pct=float(args.get("min_savings_pct", 10.0)),
        )
    if name == "compute_migration_breakeven":
        return compute_migration_breakeven(
            current_monthly_spend_usd=args.get("current_monthly_spend_usd", 0),
            savings_pct_on_migrated=args.get("savings_pct_on_migrated", 0),
            one_time_migration_cost_usd=args.get("one_time_migration_cost_usd", 0),
            target_payback_months=float(args.get("target_payback_months", 3.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Model Price-Sheet Change & Impact Differ CLI")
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
