"""Department AI Chargeback & Showback Engine (superai-org-chargeback-rpt).

Pure Python 3.12 stdlib MCP plugin computing penny-exact department AI
chargeback/showback statements with shared-overhead splits, budget variance
flags, and Markdown/CSV exports.
"""

from __future__ import annotations

import argparse
import csv
import decimal
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-org-chargeback-rpt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_chargeback_statement",
        "description": (
            "Compute department chargeback statements combining direct spend and "
            "shared overhead allocated via proportional, headcount, or even rules."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "default": "2026-12"},
                "department_spend": {"type": "object"},
                "shared_overhead_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "split_rule": {
                    "type": "string",
                    "enum": ["proportional", "headcount", "even"],
                    "default": "proportional",
                },
                "headcounts": {"type": "object"},
                "budgets": {"type": "object"},
                "currency": {"type": "string", "default": "USD"},
            },
            "required": ["department_spend"],
        },
    },
    {
        "name": "evaluate_budget_variances",
        "description": (
            "Compare department chargeback totals against monthly budgets and "
            "classify healthy, watch, and over_budget statuses."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "actuals": {"type": "object"},
                "budgets": {"type": "object"},
                "watch_utilization_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 85.0},
            },
            "required": ["actuals", "budgets"],
        },
    },
    {
        "name": "render_markdown_ledger",
        "description": (
            "Render a department chargeback statement as a formatted Markdown "
            "executive ledger table."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "statement": {"type": "object"},
                "title": {"type": "string", "default": "AI Department Chargeback Statement"},
            },
            "required": ["statement"],
        },
    },
    {
        "name": "export_csv_ledger",
        "description": (
            "Export a department chargeback statement as RFC 4180 CSV text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "statement": {"type": "object"},
            },
            "required": ["statement"],
        },
    },
]


def _dec(val: Any, name: str) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal.") from exc
    if not out.is_finite() or out < 0:
        raise ValueError(f"Field '{name}' must be finite and >= 0.")
    return out


def _cents(val: decimal.Decimal) -> decimal.Decimal:
    return val.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP)


def compute_chargeback_statement(
    department_spend: dict[str, float],
    shared_overhead_usd: float = 0.0,
    split_rule: str = "proportional",
    headcounts: dict[str, float] | None = None,
    budgets: dict[str, float] | None = None,
    period: str = "2026-12",
    currency: str = "USD",
) -> dict[str, Any]:
    """Build a penny-exact department chargeback statement."""
    if not isinstance(department_spend, dict) or not department_spend:
        raise ValueError("'department_spend' must be a non-empty object.")
    if split_rule not in {"proportional", "headcount", "even"}:
        raise ValueError(f"Unsupported split_rule: {split_rule!r}.")

    depts = sorted(str(k) for k in department_spend.keys())
    direct_map = {d: _cents(_dec(department_spend[d], f"department_spend.{d}")) for d in depts}
    direct_total = sum(direct_map.values(), decimal.Decimal("0.00"))
    shared = _cents(_dec(shared_overhead_usd, "shared_overhead_usd"))

    if split_rule == "headcount":
        if not headcounts:
            raise ValueError("'headcounts' is required when split_rule='headcount'.")
        weights = {d: _dec(headcounts.get(d, 0), f"headcounts.{d}") for d in depts}
    elif split_rule == "even":
        weights = {d: decimal.Decimal("1") for d in depts}
    else:
        if direct_total > 0:
            weights = dict(direct_map)
        else:
            weights = {d: decimal.Decimal("1") for d in depts}

    weight_sum = sum(weights.values(), decimal.Decimal("0"))
    if weight_sum <= 0:
        raise ValueError("Allocation weights must sum to > 0.")

    running = decimal.Decimal("0.00")
    shared_alloc: dict[str, decimal.Decimal] = {}
    for idx, dept in enumerate(depts):
        if idx == len(depts) - 1:
            alloc = shared - running
        else:
            alloc = _cents(shared * (weights[dept] / weight_sum))
            running += alloc
        shared_alloc[dept] = alloc

    grand_total = direct_total + shared
    lines: list[dict[str, Any]] = []
    budget_map = budgets or {}
    over_budget_count = 0

    for dept in depts:
        d_amt = direct_map[dept]
        s_amt = shared_alloc[dept]
        t_amt = d_amt + s_amt
        share_pct = float((t_amt / grand_total * decimal.Decimal("100"))) if grand_total > 0 else 0.0
        entry: dict[str, Any] = {
            "department": dept,
            "direct_usd": float(d_amt),
            "shared_overhead_usd": float(s_amt),
            "total_usd": float(t_amt),
            "share_pct": round(share_pct, 2),
        }
        if dept in budget_map:
            bud = _cents(_dec(budget_map[dept], f"budgets.{dept}"))
            variance = t_amt - bud
            util_pct = float((t_amt / bud * decimal.Decimal("100"))) if bud > 0 else (999.0 if t_amt > 0 else 0.0)
            status = "over_budget" if variance > 0 else ("watch" if util_pct >= 85.0 else "healthy")
            if status == "over_budget":
                over_budget_count += 1
            entry["budget_usd"] = float(bud)
            entry["variance_usd"] = float(variance)
            entry["utilization_pct"] = round(util_pct, 2)
            entry["status"] = status
        lines.append(entry)

    return {
        "plugin_id": PLUGIN_ID,
        "period": str(period),
        "currency": str(currency).upper().strip(),
        "split_rule": split_rule,
        "department_count": len(depts),
        "direct_total_usd": float(direct_total),
        "shared_overhead_usd": float(shared),
        "grand_total_usd": float(grand_total),
        "over_budget_departments": over_budget_count,
        "lines": lines,
    }


def evaluate_budget_variances(
    actuals: dict[str, float],
    budgets: dict[str, float],
    watch_utilization_pct: float = 85.0,
) -> dict[str, Any]:
    """Compare department actuals against budgets."""
    if not isinstance(actuals, dict) or not isinstance(budgets, dict):
        raise ValueError("'actuals' and 'budgets' must be objects.")
    watch_pct = float(_dec(watch_utilization_pct, "watch_utilization_pct"))
    if watch_pct > 100.0:
        raise ValueError("'watch_utilization_pct' must be <= 100.")

    all_depts = sorted(set(actuals.keys()) | set(budgets.keys()))
    rows: list[dict[str, Any]] = []
    counts = {"healthy": 0, "watch": 0, "over_budget": 0, "unbudgeted": 0}
    total_actual = decimal.Decimal("0.00")
    total_budget = decimal.Decimal("0.00")

    for dept in all_depts:
        act = _cents(_dec(actuals.get(dept, 0), f"actuals.{dept}"))
        total_actual += act
        if dept not in budgets:
            counts["unbudgeted"] += 1
            rows.append({"department": dept, "actual_usd": float(act), "budget_usd": None, "variance_usd": None, "status": "unbudgeted"})
            continue
        bud = _cents(_dec(budgets[dept], f"budgets.{dept}"))
        total_budget += bud
        var = act - bud
        util = float((act / bud * decimal.Decimal("100"))) if bud > 0 else (999.0 if act > 0 else 0.0)
        if var > 0:
            status = "over_budget"
        elif util >= watch_pct:
            status = "watch"
        else:
            status = "healthy"
        counts[status] += 1
        rows.append(
            {
                "department": dept,
                "actual_usd": float(act),
                "budget_usd": float(bud),
                "variance_usd": float(var),
                "utilization_pct": round(util, 2),
                "status": status,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "total_actual_usd": float(total_actual),
        "total_budget_usd": float(total_budget),
        "net_variance_usd": float(total_actual - total_budget),
        "status_counts": counts,
        "departments": rows,
    }


def render_markdown_ledger(
    statement: dict[str, Any],
    title: str = "AI Department Chargeback Statement",
) -> dict[str, Any]:
    """Render a chargeback statement as a Markdown table."""
    if not isinstance(statement, dict) or "lines" not in statement:
        raise ValueError("'statement' must include 'lines'.")
    lines = statement["lines"]
    has_budget = any("budget_usd" in row for row in lines)
    currency = statement.get("currency", "USD")
    period = statement.get("period", "N/A")

    out = [
        f"# {title}",
        "",
        f"- **Period**: `{period}`",
        f"- **Split Rule**: `{statement.get('split_rule', 'proportional')}`",
        f"- **Grand Total ({currency})**: `{statement.get('grand_total_usd', 0.0):.2f}`",
        "",
    ]
    if has_budget:
        out.append("| Department | Direct | Shared | Total | Share | Budget | Variance | Status |")
        out.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |")
        for r in lines:
            out.append(
                f"| {r['department']} | {r['direct_usd']:.2f} | {r['shared_overhead_usd']:.2f} | "
                f"{r['total_usd']:.2f} | {r['share_pct']:.2f}% | "
                f"{r.get('budget_usd', 0.0):.2f} | {r.get('variance_usd', 0.0):+.2f} | {r.get('status', '-')} |"
            )
    else:
        out.append("| Department | Direct | Shared | Total | Share |")
        out.append("| :--- | ---: | ---: | ---: | ---: |")
        for r in lines:
            out.append(
                f"| {r['department']} | {r['direct_usd']:.2f} | {r['shared_overhead_usd']:.2f} | "
                f"{r['total_usd']:.2f} | {r['share_pct']:.2f}% |"
            )

    markdown = "\n".join(out)
    return {"plugin_id": PLUGIN_ID, "row_count": len(lines), "markdown": markdown}


def export_csv_ledger(statement: dict[str, Any]) -> dict[str, Any]:
    """Export a chargeback statement to RFC 4180 CSV text."""
    if not isinstance(statement, dict) or "lines" not in statement:
        raise ValueError("'statement' must include 'lines'.")
    buf = io.StringIO()
    fieldnames = [
        "period",
        "department",
        "direct_usd",
        "shared_overhead_usd",
        "total_usd",
        "share_pct",
        "budget_usd",
        "variance_usd",
        "status",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    period = statement.get("period", "")
    for row in statement["lines"]:
        writer.writerow(
            {
                "period": period,
                "department": row.get("department", ""),
                "direct_usd": f"{float(row.get('direct_usd', 0.0)):.2f}",
                "shared_overhead_usd": f"{float(row.get('shared_overhead_usd', 0.0)):.2f}",
                "total_usd": f"{float(row.get('total_usd', 0.0)):.2f}",
                "share_pct": f"{float(row.get('share_pct', 0.0)):.2f}",
                "budget_usd": f"{float(row['budget_usd']):.2f}" if "budget_usd" in row else "",
                "variance_usd": f"{float(row['variance_usd']):.2f}" if "variance_usd" in row else "",
                "status": row.get("status", ""),
            }
        )
    return {"plugin_id": PLUGIN_ID, "row_count": len(statement["lines"]), "csv": buf.getvalue()}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_chargeback_statement":
        return compute_chargeback_statement(
            department_spend=args.get("department_spend", {}),
            shared_overhead_usd=float(args.get("shared_overhead_usd", 0.0)),
            split_rule=str(args.get("split_rule", "proportional")),
            headcounts=args.get("headcounts"),
            budgets=args.get("budgets"),
            period=str(args.get("period", "2026-12")),
            currency=str(args.get("currency", "USD")),
        )
    if name == "evaluate_budget_variances":
        return evaluate_budget_variances(
            actuals=args.get("actuals", {}),
            budgets=args.get("budgets", {}),
            watch_utilization_pct=float(args.get("watch_utilization_pct", 85.0)),
        )
    if name == "render_markdown_ledger":
        return render_markdown_ledger(
            statement=args.get("statement", {}),
            title=str(args.get("title", "AI Department Chargeback Statement")),
        )
    if name == "export_csv_ledger":
        return export_csv_ledger(statement=args.get("statement", {}))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Department AI Chargeback & Showback Engine CLI")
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
