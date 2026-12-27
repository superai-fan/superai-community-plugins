"""Offline SaaS metering and idempotent double-entry ledger billing review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-billing-arch-skill"

_VALID_AGGREGATIONS = {"sum", "max", "unique_count", "last_during_period"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_double_entry_ledger",
        "description": "Verify journal entries use integer minor units, unique keys, and balanced debits/credits.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "audit_usage_metering",
        "description": "Audit usage metering for idempotency keys, UTC periods, and late-event windows.",
        "input_schema": {
            "type": "object",
            "properties": {
                "meters": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["meters"],
        },
    },
    {
        "name": "compute_proration_check",
        "description": "Compute exact integer minor-unit proration credit, charge, and net amount.",
        "input_schema": {
            "type": "object",
            "properties": {
                "old_plan_cents": {"type": "integer"},
                "new_plan_cents": {"type": "integer"},
                "days_remaining": {"type": "integer"},
                "days_in_cycle": {"type": "integer"},
                "currency": {"type": "string"},
            },
            "required": ["old_plan_cents", "new_plan_cents", "days_remaining", "days_in_cycle"],
        },
    },
    {
        "name": "audit_tax_and_reconciliation",
        "description": "Audit tax hooks, immutable invoice snapshots, reversals, and daily reconciliation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tax_hook_configured": {"type": "boolean"},
                "immutable_invoice_snapshots": {"type": "boolean"},
                "append_only_reversals": {"type": "boolean"},
                "automated_daily_reconciliation": {"type": "boolean"},
                "discrepancy_sla_hours": {"type": "number"},
                "stores_minor_units_int": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_billing_review",
        "description": "Render a Markdown SaaS billing & ledger architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}},
                "meters": {"type": "array", "items": {"type": "object"}},
                "controls": {"type": "object"},
            },
            "required": ["system_name"],
        },
    },
]


def _verify_double_entry_ledger(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")

    blockers: list[str] = []
    seen_keys: set[str] = set()
    balanced_count = 0
    total_debits = 0
    total_credits = 0

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("each entry must be an object")
        key = str(entry.get("idempotency_key", "")).strip()
        if not key:
            blockers.append(f"Entry #{idx} is missing an idempotency_key.")
        elif key in seen_keys:
            blockers.append(f"Duplicate idempotency_key '{key}' detected.")
        seen_keys.add(key)

        lines = entry.get("lines", [])
        if not isinstance(lines, list) or len(lines) < 2:
            blockers.append(f"Entry '{key or idx}' must have at least 2 posting lines.")
            continue

        e_debit = 0
        e_credit = 0
        entry_bad = False
        for line in lines:
            side = str(line.get("side", "")).strip().lower()
            raw_amt = line.get("amount_minor")
            if isinstance(raw_amt, bool) or not isinstance(raw_amt, int) or raw_amt <= 0:
                blockers.append(f"Entry '{key or idx}' line amount_minor must be a positive integer (got {raw_amt!r}).")
                entry_bad = True
                continue
            if side == "debit":
                e_debit += raw_amt
            elif side == "credit":
                e_credit += raw_amt
            else:
                blockers.append(f"Entry '{key or idx}' has invalid side '{side}'.")
                entry_bad = True

        total_debits += e_debit
        total_credits += e_credit
        if e_debit != e_credit:
            blockers.append(f"Entry '{key or idx}' is unbalanced: debit={e_debit}, credit={e_credit}.")
            entry_bad = True
        if not entry_bad:
            balanced_count += 1

    status = "BLOCKED" if blockers else "READY"
    return {
        "status": status,
        "total_entries": len(entries),
        "balanced_entries": balanced_count,
        "total_debits": total_debits,
        "total_credits": total_credits,
        "net_imbalance": total_debits - total_credits,
        "blockers": blockers,
    }


def _audit_usage_metering(args: dict[str, Any]) -> dict[str, Any]:
    meters = args.get("meters")
    if not isinstance(meters, list) or not meters:
        raise ValueError("meters must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for m in meters:
        if not isinstance(m, dict) or not m.get("name"):
            raise ValueError("each meter requires a name")
        name = str(m["name"]).strip()
        agg = str(m.get("aggregation", "")).strip().lower()
        idemp = bool(m.get("idempotency_key_enforced", False))
        utc = bool(m.get("utc_period_boundaries", False))
        grace_hrs = float(m.get("late_event_grace_hours", 0.0))
        int_units = bool(m.get("integer_minor_units", True))

        issues: list[str] = []
        if agg not in _VALID_AGGREGATIONS:
            issues.append("invalid_aggregation")
            blockers.append(f"Meter '{name}' must use aggregation in {sorted(_VALID_AGGREGATIONS)}.")
        if not idemp:
            issues.append("missing_idempotency")
            blockers.append(f"Meter '{name}' does not enforce idempotency_key deduplication.")
        if not int_units:
            issues.append("floating_point_pricing")
            blockers.append(f"Meter '{name}' uses non-integer pricing units.")
        if not utc:
            issues.append("non_utc_boundaries")
            warnings.append(f"Meter '{name}' should align billing windows to UTC boundaries.")
        if grace_hrs <= 0:
            issues.append("no_late_event_window")
            warnings.append(f"Meter '{name}' defines no late_event_grace_hours before invoice close.")

        details.append({"name": name, "aggregation": agg or "unset", "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_meters": len(meters),
        "blockers": blockers,
        "warnings": warnings,
        "meters": details,
    }


def _compute_proration_check(args: dict[str, Any]) -> dict[str, Any]:
    old_c = args.get("old_plan_cents")
    new_c = args.get("new_plan_cents")
    rem = args.get("days_remaining")
    cycle = args.get("days_in_cycle")
    currency = str(args.get("currency", "USD")).strip().upper() or "USD"

    if any(isinstance(v, bool) or not isinstance(v, int) for v in (old_c, new_c, rem, cycle)):
        raise ValueError("plan amounts and day counts must be integers")
    if old_c < 0 or new_c < 0 or cycle <= 0 or rem < 0 or rem > cycle:
        raise ValueError("invalid proration amounts or day range")

    unused_credit = (old_c * rem + cycle // 2) // cycle
    new_charge = (new_c * rem + cycle // 2) // cycle
    net_due = new_charge - unused_credit
    return {
        "currency": currency,
        "old_plan_cents": old_c,
        "new_plan_cents": new_c,
        "days_remaining": rem,
        "days_in_cycle": cycle,
        "unused_credit_cents": unused_credit,
        "new_charge_cents": new_charge,
        "net_amount_due_cents": net_due,
        "direction": "upgrade" if net_due > 0 else ("downgrade_credit" if net_due < 0 else "even"),
    }


def _audit_tax_and_reconciliation(args: dict[str, Any]) -> dict[str, Any]:
    tax_hook = bool(args.get("tax_hook_configured", False))
    immutable = bool(args.get("immutable_invoice_snapshots", False))
    append_only = bool(args.get("append_only_reversals", False))
    daily_recon = bool(args.get("automated_daily_reconciliation", False))
    sla_hrs = float(args.get("discrepancy_sla_hours", 0.0))
    int_minor = bool(args.get("stores_minor_units_int", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not int_minor:
        blockers.append("Monetary balances must be stored as integer minor units (never floats).")
    if not immutable:
        blockers.append("Finalized invoices must persist immutable line-item & tax snapshots.")
    if not append_only:
        blockers.append("Corrections must use append-only credit notes/reversals (no destructive edits).")
    if not tax_hook:
        warnings.append("Configure jurisdiction tax calculation hook before commercial billing.")
    if not daily_recon:
        warnings.append("Enable automated daily ledger-vs-PSP reconciliation job.")
    if sla_hrs <= 0 or sla_hrs > 48:
        warnings.append(f"Set discrepancy_sla_hours <= 48h (found {sla_hrs}h).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "blockers": blockers,
        "warnings": warnings,
    }


def _render_billing_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("system_name", "")).strip()
    if not name:
        raise ValueError("system_name is required")

    sections: list[str] = [f"# SaaS Billing & Ledger Review: {name}", ""]
    statuses: list[str] = []

    if args.get("entries"):
        r = _verify_double_entry_ledger({"entries": args["entries"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Double-Entry Ledger", f"- Status: **{r['status']}** (`{r['balanced_entries']}/{r['total_entries']}` balanced, imbalance `{r['net_imbalance']}`)", ""])
    if args.get("meters"):
        r = _audit_usage_metering({"meters": args["meters"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Usage Metering", f"- Status: **{r['status']}** (`{r['total_meters']}` meters)", ""])
    if isinstance(args.get("controls"), dict):
        r = _audit_tax_and_reconciliation(args["controls"])
        statuses.append(r["status"])
        sections.extend(["## 3. Tax & Reconciliation", f"- Status: **{r['status']}**", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "system_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "verify_double_entry_ledger": _verify_double_entry_ledger,
    "audit_usage_metering": _audit_usage_metering,
    "compute_proration_check": _compute_proration_check,
    "audit_tax_and_reconciliation": _audit_tax_and_reconciliation,
    "render_billing_review": _render_billing_review,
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
    parser = argparse.ArgumentParser(prog="billing-arch-skill")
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
