"""Prepaid Credit & Quota Ledger Auditor (superai-credit-ledger-audit).

Pure Python 3.12 stdlib MCP plugin verifying double-entry prepaid credit
ledgers, grant/burn/expiry/refund invariants, negative-balance leaks,
duplicate transactions, and snapshot reconciliation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-credit-ledger-audit"

_VALID_EVENT_TYPES = {"grant", "burn", "expire", "refund", "adjust"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_double_entry_ledger",
        "description": (
            "Verify that double-entry journal postings balance (debits == credits), "
            "have valid amounts, and contain no duplicate tx_id or idempotency keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "journal_entries": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number", "minimum": 0, "default": 0.0001},
            },
            "required": ["journal_entries"],
        },
    },
    {
        "name": "audit_credit_lifecycle",
        "description": (
            "Replay prepaid credit grant, burn, expire, refund, and adjust events "
            "to catch negative balances, over-refunds, burn-after-expiry, and dupes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "allow_overdraft": {"type": "boolean", "default": False},
                "overdraft_limit": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "reconcile_account_snapshots",
        "description": (
            "Reconcile expected balances computed from credit events against "
            "reported account balance snapshots."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "snapshots": {"type": "object"},
                "tolerance": {"type": "number", "minimum": 0, "default": 0.0001},
            },
            "required": ["events", "snapshots"],
        },
    },
    {
        "name": "generate_audit_summary",
        "description": (
            "Run lifecycle checks, optional double-entry verification, and snapshot "
            "reconciliation into a consolidated ledger integrity report."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "snapshots": {"type": "object"},
                "journal_entries": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number", "minimum": 0, "default": 0.0001},
            },
            "required": ["events"],
        },
    },
]


def _dec(val: Any, name: str) -> decimal.Decimal:
    try:
        d = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal number.") from exc
    if not d.is_finite():
        raise ValueError(f"Field '{name}' must be finite.")
    return d


def _parse_ts(raw: Any) -> dt.datetime | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: {raw!r}") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return parsed


def _fmt(val: decimal.Decimal) -> float:
    return float(val.quantize(decimal.Decimal("0.0001"), rounding=decimal.ROUND_HALF_UP))


def verify_double_entry_ledger(
    journal_entries: list[dict[str, Any]],
    tolerance: float = 0.0001,
) -> dict[str, Any]:
    """Validate double-entry debit/credit balance and uniqueness invariants."""
    if not isinstance(journal_entries, list) or not journal_entries:
        raise ValueError("'journal_entries' must be a non-empty list.")
    tol = _dec(tolerance, "tolerance")
    if tol < 0:
        raise ValueError("'tolerance' must be >= 0.")

    seen_tx_ids: set[str] = set()
    seen_idem: set[str] = set()
    findings: list[dict[str, Any]] = []
    total_debits = decimal.Decimal("0")
    total_credits = decimal.Decimal("0")
    account_net: dict[str, decimal.Decimal] = {}

    for idx, entry in enumerate(journal_entries):
        if not isinstance(entry, dict):
            raise ValueError(f"journal_entries[{idx}] must be an object.")
        tx_id = str(entry.get("tx_id", "")).strip()
        if not tx_id:
            findings.append({"code": "missing_tx_id", "severity": "high", "index": idx})
        elif tx_id in seen_tx_ids:
            findings.append({"code": "duplicate_tx_id", "severity": "high", "tx_id": tx_id, "index": idx})
        else:
            seen_tx_ids.add(tx_id)

        idem = entry.get("idempotency_key")
        if idem is not None and str(idem).strip():
            idem_str = str(idem).strip()
            if idem_str in seen_idem:
                findings.append({"code": "duplicate_idempotency_key", "severity": "high", "tx_id": tx_id, "key": idem_str})
            else:
                seen_idem.add(idem_str)

        postings = entry.get("postings", [])
        if not isinstance(postings, list) or len(postings) < 2:
            findings.append({"code": "incomplete_postings", "severity": "high", "tx_id": tx_id, "index": idx})
            continue

        entry_debit = decimal.Decimal("0")
        entry_credit = decimal.Decimal("0")
        for p_idx, post in enumerate(postings):
            account = str(post.get("account", "")).strip()
            if not account:
                findings.append({"code": "missing_account", "severity": "medium", "tx_id": tx_id, "posting_index": p_idx})
            debit = _dec(post.get("debit", 0), f"entry[{idx}].post[{p_idx}].debit")
            credit = _dec(post.get("credit", 0), f"entry[{idx}].post[{p_idx}].credit")
            if debit < 0 or credit < 0:
                findings.append({"code": "negative_posting_amount", "severity": "high", "tx_id": tx_id, "account": account})
            if debit > 0 and credit > 0:
                findings.append({"code": "both_debit_and_credit", "severity": "medium", "tx_id": tx_id, "account": account})
            entry_debit += debit
            entry_credit += credit
            account_net[account] = account_net.get(account, decimal.Decimal("0")) + debit - credit

        total_debits += entry_debit
        total_credits += entry_credit
        diff = abs(entry_debit - entry_credit)
        if diff > tol:
            findings.append(
                {
                    "code": "unbalanced_entry",
                    "severity": "critical",
                    "tx_id": tx_id,
                    "debits": _fmt(entry_debit),
                    "credits": _fmt(entry_credit),
                    "diff": _fmt(diff),
                }
            )

    net_diff = total_debits - total_credits
    return {
        "plugin_id": PLUGIN_ID,
        "entries_checked": len(journal_entries),
        "balanced": abs(net_diff) <= tol and not any(f["code"] == "unbalanced_entry" for f in findings),
        "total_debits": _fmt(total_debits),
        "total_credits": _fmt(total_credits),
        "net_difference": _fmt(net_diff),
        "findings_count": len(findings),
        "findings": findings,
        "account_net_balances": {k: _fmt(v) for k, v in sorted(account_net.items()) if k},
    }


def _replay_credit_events(
    events: list[dict[str, Any]],
    allow_overdraft: bool,
    overdraft_limit: decimal.Decimal,
) -> tuple[dict[str, decimal.Decimal], dict[str, dict[str, float]], list[dict[str, Any]]]:
    seen_tx: set[str] = set()
    seen_idem: set[str] = set()
    ordered: list[tuple[dt.datetime, int, dict[str, Any]]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object.")
        ts = _parse_ts(ev.get("timestamp")) or dt.datetime.min
        ordered.append((ts, idx, ev))
    ordered.sort(key=lambda item: (item[0], item[1]))

    balances: dict[str, decimal.Decimal] = {}
    totals: dict[str, dict[str, decimal.Decimal]] = {}
    # FIFO grant lots per account: [{"remaining": Decimal, "expires_at": datetime|None}]
    lots: dict[str, list[dict[str, Any]]] = {}
    anomalies: list[dict[str, Any]] = []

    for ts, idx, ev in ordered:
        tx_id = str(ev.get("tx_id", f"idx_{idx}")).strip()
        acct = str(ev.get("account_id", "")).strip()
        ev_type = str(ev.get("event_type", "")).lower().strip()
        if not acct:
            anomalies.append({"code": "missing_account_id", "severity": "high", "tx_id": tx_id})
            continue
        if ev_type not in _VALID_EVENT_TYPES:
            anomalies.append({"code": "invalid_event_type", "severity": "high", "tx_id": tx_id, "event_type": ev_type})
            continue

        if tx_id in seen_tx:
            anomalies.append({"code": "duplicate_tx_id", "severity": "high", "tx_id": tx_id, "account_id": acct})
            continue
        seen_tx.add(tx_id)

        idem = ev.get("idempotency_key")
        if idem is not None and str(idem).strip():
            idem_str = str(idem).strip()
            if idem_str in seen_idem:
                anomalies.append({"code": "duplicate_idempotency_key", "severity": "high", "tx_id": tx_id, "account_id": acct, "key": idem_str})
                continue
            seen_idem.add(idem_str)

        amt = _dec(ev.get("amount", 0), f"events[{idx}].amount")
        if ev_type != "adjust" and amt <= 0:
            anomalies.append({"code": "non_positive_amount", "severity": "high", "tx_id": tx_id, "account_id": acct, "amount": _fmt(amt)})
            continue

        bal = balances.get(acct, decimal.Decimal("0"))
        acct_tot = totals.setdefault(
            acct,
            {
                "granted": decimal.Decimal("0"),
                "burned": decimal.Decimal("0"),
                "expired": decimal.Decimal("0"),
                "refunded": decimal.Decimal("0"),
                "adjusted": decimal.Decimal("0"),
            },
        )
        acct_lots = lots.setdefault(acct, [])

        if ev_type == "grant":
            expires_at = _parse_ts(ev.get("expires_at"))
            bal += amt
            acct_tot["granted"] += amt
            acct_lots.append({"remaining": amt, "expires_at": expires_at})
        elif ev_type == "burn":
            # Detect attempts to consume credits whose grant lots have already expired.
            expired_unprocessed = decimal.Decimal("0")
            if ts != dt.datetime.min:
                for lot in acct_lots:
                    if lot["remaining"] > 0 and lot["expires_at"] is not None and lot["expires_at"] < ts:
                        expired_unprocessed += lot["remaining"]
            if expired_unprocessed > 0 and (bal - expired_unprocessed) < amt:
                anomalies.append(
                    {
                        "code": "burn_using_expired_credits",
                        "severity": "high",
                        "tx_id": tx_id,
                        "account_id": acct,
                        "amount": _fmt(amt),
                        "expired_unprocessed": _fmt(expired_unprocessed),
                    }
                )
            left_to_consume = amt
            for lot in acct_lots:
                if left_to_consume <= 0:
                    break
                if lot["remaining"] > 0 and (lot["expires_at"] is None or ts == dt.datetime.min or lot["expires_at"] >= ts):
                    take = min(lot["remaining"], left_to_consume)
                    lot["remaining"] -= take
                    left_to_consume -= take
            bal -= amt
            acct_tot["burned"] += amt
            floor = -overdraft_limit if allow_overdraft else decimal.Decimal("0")
            if bal < floor:
                anomalies.append(
                    {
                        "code": "negative_balance_leak",
                        "severity": "critical",
                        "tx_id": tx_id,
                        "account_id": acct,
                        "resulting_balance": _fmt(bal),
                    }
                )
        elif ev_type == "expire":
            if amt > bal:
                anomalies.append(
                    {
                        "code": "over_expiry",
                        "severity": "medium",
                        "tx_id": tx_id,
                        "account_id": acct,
                        "amount": _fmt(amt),
                        "balance_before": _fmt(bal),
                    }
                )
            bal -= amt
            acct_tot["expired"] += amt
        elif ev_type == "refund":
            if amt + acct_tot["refunded"] > acct_tot["burned"]:
                anomalies.append(
                    {
                        "code": "over_refund",
                        "severity": "high",
                        "tx_id": tx_id,
                        "account_id": acct,
                        "refund_amount": _fmt(amt),
                        "total_burned": _fmt(acct_tot["burned"]),
                    }
                )
            bal += amt
            acct_tot["refunded"] += amt
        else:
            bal += amt
            acct_tot["adjusted"] += amt

        balances[acct] = bal

    serialized_totals = {
        acct: {k: _fmt(v) for k, v in data.items()}
        for acct, data in sorted(totals.items())
    }
    return balances, serialized_totals, anomalies


def audit_credit_lifecycle(
    events: list[dict[str, Any]],
    allow_overdraft: bool = False,
    overdraft_limit: float = 0.0,
) -> dict[str, Any]:
    """Replay prepaid credit events and flag invariant violations."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    limit = _dec(overdraft_limit, "overdraft_limit")
    if limit < 0:
        raise ValueError("'overdraft_limit' must be >= 0.")

    balances, totals, anomalies = _replay_credit_events(events, allow_overdraft, limit)
    return {
        "plugin_id": PLUGIN_ID,
        "events_processed": len(events),
        "accounts_audited": len(balances),
        "anomaly_count": len(anomalies),
        "passed": len(anomalies) == 0,
        "anomalies": anomalies,
        "ending_balances": {k: _fmt(v) for k, v in sorted(balances.items())},
        "account_totals": totals,
    }


def reconcile_account_snapshots(
    events: list[dict[str, Any]],
    snapshots: dict[str, float],
    tolerance: float = 0.0001,
) -> dict[str, Any]:
    """Compare replayed ledger balances against reported snapshots."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    if not isinstance(snapshots, dict):
        raise ValueError("'snapshots' must be an object mapping account_id to balance.")
    tol = _dec(tolerance, "tolerance")
    if tol < 0:
        raise ValueError("'tolerance' must be >= 0.")

    expected, _, _ = _replay_credit_events(events, allow_overdraft=True, overdraft_limit=decimal.Decimal("999999999"))
    all_accounts = sorted(set(expected.keys()) | set(snapshots.keys()))
    discrepancies: list[dict[str, Any]] = []
    matched = 0

    for acct in all_accounts:
        exp_bal = expected.get(acct, decimal.Decimal("0"))
        if acct not in snapshots:
            discrepancies.append(
                {
                    "account_id": acct,
                    "issue": "missing_in_snapshot",
                    "expected_balance": _fmt(exp_bal),
                    "reported_balance": None,
                    "variance": _fmt(exp_bal),
                }
            )
            continue
        rep_bal = _dec(snapshots[acct], f"snapshots.{acct}")
        variance = rep_bal - exp_bal
        if abs(variance) > tol:
            discrepancies.append(
                {
                    "account_id": acct,
                    "issue": "balance_mismatch" if acct in expected else "missing_in_ledger",
                    "expected_balance": _fmt(exp_bal),
                    "reported_balance": _fmt(rep_bal),
                    "variance": _fmt(variance),
                }
            )
        else:
            matched += 1

    return {
        "plugin_id": PLUGIN_ID,
        "accounts_checked": len(all_accounts),
        "matched_accounts": matched,
        "discrepancy_count": len(discrepancies),
        "reconciled": len(discrepancies) == 0,
        "discrepancies": discrepancies,
    }


def generate_audit_summary(
    events: list[dict[str, Any]],
    snapshots: dict[str, float] | None = None,
    journal_entries: list[dict[str, Any]] | None = None,
    tolerance: float = 0.0001,
) -> dict[str, Any]:
    """Generate a unified ledger integrity report and score."""
    lifecycle = audit_credit_lifecycle(events)
    recon = reconcile_account_snapshots(events, snapshots, tolerance=tolerance) if snapshots is not None else None
    journal = verify_double_entry_ledger(journal_entries, tolerance=tolerance) if journal_entries else None

    penalty = lifecycle["anomaly_count"] * 12
    if recon:
        penalty += recon["discrepancy_count"] * 15
    if journal:
        penalty += journal["findings_count"] * 10
    score = max(0, 100 - penalty)

    return {
        "plugin_id": PLUGIN_ID,
        "integrity_score": score,
        "all_checks_passed": bool(
            lifecycle["passed"]
            and (recon is None or recon["reconciled"])
            and (journal is None or (journal["balanced"] and journal["findings_count"] == 0))
        ),
        "lifecycle_audit": lifecycle,
        "snapshot_reconciliation": recon,
        "double_entry_check": journal,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "verify_double_entry_ledger":
        return verify_double_entry_ledger(
            journal_entries=args.get("journal_entries", []),
            tolerance=float(args.get("tolerance", 0.0001)),
        )
    if name == "audit_credit_lifecycle":
        return audit_credit_lifecycle(
            events=args.get("events", []),
            allow_overdraft=bool(args.get("allow_overdraft", False)),
            overdraft_limit=float(args.get("overdraft_limit", 0.0)),
        )
    if name == "reconcile_account_snapshots":
        return reconcile_account_snapshots(
            events=args.get("events", []),
            snapshots=args.get("snapshots", {}),
            tolerance=float(args.get("tolerance", 0.0001)),
        )
    if name == "generate_audit_summary":
        return generate_audit_summary(
            events=args.get("events", []),
            snapshots=args.get("snapshots"),
            journal_entries=args.get("journal_entries"),
            tolerance=float(args.get("tolerance", 0.0001)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Prepaid Credit & Quota Ledger Auditor CLI")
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
