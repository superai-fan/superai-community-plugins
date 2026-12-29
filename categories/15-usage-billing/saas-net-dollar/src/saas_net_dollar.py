"""NRR, GRR & Cohort Expansion/Contraction Lab (pure Python 3.12 stdlib, Decimal-exact)."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

PLUGIN_ID = "superai-saas-net-dollar"

CENT = Decimal("0.01")


def _to_decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a valid decimal value")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a valid decimal value") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{field} must be a finite non-negative decimal")
    return dec


def _q2(val: Decimal) -> Decimal:
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_accounts(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("accounts must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"accounts[{idx}] must be an object")
        aid = str(entry.get("account_id", "")).strip()
        if not aid:
            raise ValueError(f"accounts[{idx}].account_id is required")
        if aid in seen:
            raise ValueError(f"Duplicate account_id: {aid}")
        seen.add(aid)
        start_mrr = _to_decimal(entry.get("start_mrr", "0.00"), f"accounts[{idx}].start_mrr")
        end_mrr = _to_decimal(entry.get("end_mrr", "0.00"), f"accounts[{idx}].end_mrr")
        seg = str(entry.get("segment", "default")).strip() or "default"
        parsed.append({"account_id": aid, "segment": seg, "start_mrr": start_mrr, "end_mrr": end_mrr})
    return parsed


def compute_retention_bridge(accounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Decimal-exact GRR, NRR, logo retention, MRR bridge, and Quick Ratio."""
    records = _parse_accounts(accounts)
    start_total = Decimal("0.00")
    existing_end_total = Decimal("0.00")
    expansion = Decimal("0.00")
    contraction = Decimal("0.00")
    churn = Decimal("0.00")
    new_mrr = Decimal("0.00")
    start_logos = 0
    retained_logos = 0

    for rec in records:
        s = rec["start_mrr"]
        e = rec["end_mrr"]
        if s == Decimal("0"):
            if e > Decimal("0"):
                new_mrr += e
            continue
        start_logos += 1
        start_total += s
        existing_end_total += e
        if e == Decimal("0"):
            churn += s
        else:
            retained_logos += 1
            if e > s:
                expansion += e - s
            elif e < s:
                contraction += s - e

    if start_total > Decimal("0"):
        grr_num = start_total - contraction - churn
        grr_pct = _q2((grr_num / start_total) * Decimal("100"))
        nrr_pct = _q2((existing_end_total / start_total) * Decimal("100"))
    else:
        grr_pct = Decimal("0.00")
        nrr_pct = Decimal("0.00")

    logo_ret_pct = _q2((Decimal(retained_logos) / Decimal(start_logos)) * Decimal("100")) if start_logos > 0 else Decimal("0.00")
    gross_loss = churn + contraction
    gross_gain = new_mrr + expansion
    quick_ratio = f"{_q2(gross_gain / gross_loss):.2f}" if gross_loss > Decimal("0") else None

    if nrr_pct >= Decimal("120"):
        grade = "elite"
    elif nrr_pct >= Decimal("105"):
        grade = "strong"
    elif nrr_pct >= Decimal("95"):
        grade = "stable"
    else:
        grade = "at_risk"

    return {
        "plugin_id": PLUGIN_ID,
        "retention_grade": grade,
        "starting_logos": start_logos,
        "retained_logos": retained_logos,
        "logo_retention_pct": f"{logo_ret_pct:.2f}",
        "starting_mrr": f"{_q2(start_total):.2f}",
        "existing_ending_mrr": f"{_q2(existing_end_total):.2f}",
        "expansion_mrr": f"{_q2(expansion):.2f}",
        "contraction_mrr": f"{_q2(contraction):.2f}",
        "churn_mrr": f"{_q2(churn):.2f}",
        "new_mrr": f"{_q2(new_mrr):.2f}",
        "total_ending_mrr": f"{_q2(existing_end_total + new_mrr):.2f}",
        "grr_pct": f"{grr_pct:.2f}",
        "nrr_pct": f"{nrr_pct:.2f}",
        "quick_ratio": quick_ratio,
    }


def analyze_segment_retention(accounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute GRR and NRR independently per segment to expose cohort dispersion."""
    records = _parse_accounts(accounts)
    by_seg: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        by_seg.setdefault(rec["segment"], []).append(
            {
                "account_id": rec["account_id"],
                "segment": rec["segment"],
                "start_mrr": str(rec["start_mrr"]),
                "end_mrr": str(rec["end_mrr"]),
            }
        )
    rows: list[dict[str, Any]] = []
    for seg in sorted(by_seg):
        res = compute_retention_bridge(by_seg[seg])
        rows.append(
            {
                "segment": seg,
                "starting_logos": res["starting_logos"],
                "starting_mrr": res["starting_mrr"],
                "existing_ending_mrr": res["existing_ending_mrr"],
                "grr_pct": res["grr_pct"],
                "nrr_pct": res["nrr_pct"],
                "retention_grade": res["retention_grade"],
            }
        )
    rows.sort(key=lambda r: (-Decimal(r["nrr_pct"]), r["segment"]))
    return {
        "plugin_id": PLUGIN_ID,
        "segment_count": len(rows),
        "segments": rows,
    }


def project_nrr_compounding(
    starting_arr: str | float | int,
    annual_nrr_pct: str | float | int,
    years: int = 5,
) -> dict[str, Any]:
    """Project cohort ARR compounding over multiple years at constant NRR."""
    if isinstance(years, bool) or not isinstance(years, int) or years <= 0:
        raise ValueError("years must be a positive integer")
    arr = _to_decimal(starting_arr, "starting_arr")
    nrr = _to_decimal(annual_nrr_pct, "annual_nrr_pct")
    mult = nrr / Decimal("100")

    points: list[dict[str, Any]] = []
    cur = arr
    for yr in range(1, years + 1):
        cur = cur * mult
        points.append(
            {
                "year": yr,
                "projected_arr": f"{_q2(cur):.2f}",
                "multiple_of_start": f"{_q2(cur / arr):.2f}" if arr > Decimal("0") else "0.00",
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "starting_arr": f"{_q2(arr):.2f}",
        "annual_nrr_pct": f"{_q2(nrr):.2f}",
        "ending_arr": points[-1]["projected_arr"],
        "projections": points,
    }


def flag_contraction_accounts(accounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank churned and downgraded accounts by MRR lost."""
    records = _parse_accounts(accounts)
    flagged: list[dict[str, Any]] = []
    total_lost = Decimal("0.00")
    for rec in records:
        s = rec["start_mrr"]
        e = rec["end_mrr"]
        if s > Decimal("0") and e < s:
            lost = s - e
            total_lost += lost
            drop_pct = _q2((lost / s) * Decimal("100"))
            kind = "churn" if e == Decimal("0") else "contraction"
            flagged.append(
                {
                    "account_id": rec["account_id"],
                    "segment": rec["segment"],
                    "kind": kind,
                    "start_mrr": f"{_q2(s):.2f}",
                    "end_mrr": f"{_q2(e):.2f}",
                    "lost_mrr": f"{_q2(lost):.2f}",
                    "drop_pct": f"{drop_pct:.2f}",
                }
            )
    flagged.sort(key=lambda r: (-Decimal(r["lost_mrr"]), r["account_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "flagged_count": len(flagged),
        "total_lost_mrr": f"{_q2(total_lost):.2f}",
        "accounts": flagged,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_retention_bridge",
        "description": "Compute Decimal-exact GRR, NRR, logo retention, MRR bridge, and Quick Ratio.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {"accounts": {"type": "array", "minItems": 1}},
        },
    },
    {
        "name": "analyze_segment_retention",
        "description": "Break down GRR and NRR by customer segment.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {"accounts": {"type": "array", "minItems": 1}},
        },
    },
    {
        "name": "project_nrr_compounding",
        "description": "Project cohort ARR compounding over N years at constant annual NRR.",
        "inputSchema": {
            "type": "object",
            "required": ["starting_arr", "annual_nrr_pct"],
            "properties": {
                "starting_arr": {"type": ["string", "number"]},
                "annual_nrr_pct": {"type": ["string", "number"]},
                "years": {"type": "integer", "default": 5},
            },
        },
    },
    {
        "name": "flag_contraction_accounts",
        "description": "Rank churned and downgraded accounts by MRR lost.",
        "inputSchema": {
            "type": "object",
            "required": ["accounts"],
            "properties": {"accounts": {"type": "array", "minItems": 1}},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the NRR/GRR retention lab."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_retention_bridge":
        return compute_retention_bridge(**args)
    if name == "analyze_segment_retention":
        return analyze_segment_retention(**args)
    if name == "project_nrr_compounding":
        return project_nrr_compounding(**args)
    if name == "flag_contraction_accounts":
        return flag_contraction_accounts(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="NRR, GRR & Cohort Expansion/Contraction Lab")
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
