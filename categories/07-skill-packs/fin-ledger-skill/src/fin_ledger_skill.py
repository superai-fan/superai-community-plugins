"""Offline double-entry financial ledger and reconciliation review toolkit."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import Any

PLUGIN_ID = "superai-fin-ledger-skill"

_ROUND_MODES = {"ROUND_HALF_EVEN": ROUND_HALF_EVEN, "ROUND_HALF_UP": ROUND_HALF_UP}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_trial_balance",
        "description": "Verify signed integer postings balance to zero per journal and per currency.",
        "input_schema": {
            "type": "object",
            "properties": {
                "postings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["postings"],
        },
    },
    {
        "name": "audit_holds_and_captures",
        "description": "Audit pending holds for over-captures, expiries, and release hygiene.",
        "input_schema": {
            "type": "object",
            "properties": {
                "holds": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["holds"],
        },
    },
    {
        "name": "audit_rounding_policy",
        "description": "Allocate total_minor by weights using Decimal rounding and verify dust balance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "total_minor": {"type": "integer"},
                "weights": {"type": "array", "items": {"type": "number"}},
                "mode": {"type": "string"},
                "remainder_account": {"type": "string"},
            },
            "required": ["total_minor", "weights"],
        },
    },
    {
        "name": "verify_audit_chain",
        "description": "Verify SHA-256 hash-chain integrity over immutable ledger events.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_fin_ledger_review",
        "description": "Render a Markdown financial ledger & reconciliation review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ledger_name": {"type": "string"},
                "postings": {"type": "array", "items": {"type": "object"}},
                "holds": {"type": "array", "items": {"type": "object"}},
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["ledger_name"],
        },
    },
]


def _verify_trial_balance(args: dict[str, Any]) -> dict[str, Any]:
    postings = args.get("postings")
    if not isinstance(postings, list) or not postings:
        raise ValueError("postings must be a non-empty list")

    by_journal_ccy: dict[tuple[str, str], int] = defaultdict(int)
    by_ccy: dict[str, int] = defaultdict(int)
    by_acct: dict[str, int] = defaultdict(int)
    blockers: list[str] = []

    for idx, p in enumerate(postings):
        if not isinstance(p, dict):
            raise ValueError("each posting must be an object")
        jid = str(p.get("journal_id", "")).strip()
        ccy = str(p.get("currency", "USD")).strip().upper()
        acct = str(p.get("account", "")).strip()
        amt = p.get("amount_minor")
        if not jid or not acct:
            blockers.append(f"Posting #{idx} missing journal_id or account.")
            continue
        if isinstance(amt, bool) or not isinstance(amt, int) or amt == 0:
            blockers.append(f"Posting #{idx} ({jid}) amount_minor must be a non-zero int (got {amt!r}).")
            continue
        by_journal_ccy[(jid, ccy)] += amt
        by_ccy[ccy] += amt
        by_acct[f"{ccy}:{acct}"] += amt

    unbalanced_journals = [
        {"journal_id": j, "currency": c, "net_minor": val}
        for (j, c), val in sorted(by_journal_ccy.items())
        if val != 0
    ]
    if unbalanced_journals:
        blockers.append(f"Found {len(unbalanced_journals)} unbalanced journal/currency group(s).")

    unbalanced_ccy = {c: v for c, v in sorted(by_ccy.items()) if v != 0}
    status = "BLOCKED" if blockers else "READY"
    return {
        "status": status,
        "posting_count": len(postings),
        "journal_groups": len(by_journal_ccy),
        "unbalanced_journals": unbalanced_journals,
        "currency_net_totals": dict(sorted(by_ccy.items())),
        "account_balances": dict(sorted(by_acct.items())),
        "all_currencies_zero": len(unbalanced_ccy) == 0,
        "blockers": blockers,
    }


def _audit_holds_and_captures(args: dict[str, Any]) -> dict[str, Any]:
    holds = args.get("holds")
    if not isinstance(holds, list) or not holds:
        raise ValueError("holds must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    pending_total = 0

    for h in holds:
        if not isinstance(h, dict) or not h.get("hold_id"):
            raise ValueError("each hold requires a hold_id")
        hid = str(h["hold_id"]).strip()
        auth_amt = int(h.get("authorized_minor", 0))
        cap_amt = int(h.get("captured_minor", 0))
        rel_amt = int(h.get("released_minor", 0))
        expired = bool(h.get("expired", False))
        has_ttl = bool(h.get("has_expiry_ttl", True))

        if auth_amt <= 0 or cap_amt < 0 or rel_amt < 0:
            blockers.append(f"Hold '{hid}' has invalid negative/zero amounts.")
            continue
        if cap_amt + rel_amt > auth_amt:
            blockers.append(f"Hold '{hid}' over-allocated: captured({cap_amt}) + released({rel_amt}) > authorized({auth_amt}).")
        remaining = max(0, auth_amt - cap_amt - rel_amt)
        if expired and remaining > 0:
            warnings.append(f"Hold '{hid}' is expired with {remaining} minor units still unreleased.")
        if not has_ttl:
            warnings.append(f"Hold '{hid}' lacks an automatic expiry TTL.")
        pending_total += remaining

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_holds": len(holds),
        "remaining_held_minor": pending_total,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_rounding_policy(args: dict[str, Any]) -> dict[str, Any]:
    total = args.get("total_minor")
    weights = args.get("weights")
    mode_name = str(args.get("mode", "ROUND_HALF_EVEN")).strip().upper()
    rem_acct = str(args.get("remainder_account", "suspense:rounding")).strip()
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        raise ValueError("total_minor must be a positive integer")
    if not isinstance(weights, list) or not weights:
        raise ValueError("weights must be a non-empty list")
    if mode_name not in _ROUND_MODES:
        raise ValueError(f"mode must be one of {sorted(_ROUND_MODES)}")
    w_dec = [Decimal(str(w)) for w in weights]
    if any(w <= 0 for w in w_dec):
        raise ValueError("all weights must be positive")

    w_sum = sum(w_dec)
    t_dec = Decimal(total)
    rm = _ROUND_MODES[mode_name]
    allocs = [int((t_dec * w / w_sum).quantize(Decimal("1"), rounding=rm)) for w in w_dec]
    residual = total - sum(allocs)
    return {
        "mode": mode_name,
        "total_minor": total,
        "allocations_minor": allocs,
        "sum_allocations_minor": sum(allocs),
        "residual_minor": residual,
        "remainder_account": rem_acct if residual != 0 else None,
        "balanced_with_residual": sum(allocs) + residual == total,
    }


def compute_event_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 chain hash for a ledger event payload."""
    canonical = json.dumps({"prev_hash": prev_hash, "payload": payload}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _verify_audit_chain(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")

    broken: list[str] = []
    expected_prev = "0" * 64
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError("each event must be an object")
        prev_h = str(ev.get("prev_hash", ""))
        cur_h = str(ev.get("hash", ""))
        payload = ev.get("payload", {})
        if prev_h != expected_prev:
            broken.append(f"Event #{idx} prev_hash mismatch.")
        calc = compute_event_hash(prev_h, payload if isinstance(payload, dict) else {})
        if cur_h != calc:
            broken.append(f"Event #{idx} digest mismatch (tampered payload or hash).")
        expected_prev = cur_h

    return {
        "status": "BLOCKED" if broken else "READY",
        "events_checked": len(events),
        "chain_valid": len(broken) == 0,
        "head_hash": expected_prev,
        "errors": broken,
    }


def _render_fin_ledger_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("ledger_name", "")).strip()
    if not name:
        raise ValueError("ledger_name is required")

    sections: list[str] = [f"# Financial Ledger & Reconciliation Review: {name}", ""]
    statuses: list[str] = []

    if args.get("postings"):
        r = _verify_trial_balance({"postings": args["postings"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Sum-Zero Trial Balance", f"- Status: **{r['status']}** (`{r['journal_groups']}` journals, zero=`{r['all_currencies_zero']}`)", ""])
    if args.get("holds"):
        r = _audit_holds_and_captures({"holds": args["holds"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Holds & Captures", f"- Status: **{r['status']}** (remaining held `{r['remaining_held_minor']}`)", ""])
    if args.get("events"):
        r = _verify_audit_chain({"events": args["events"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Audit Hash Chain", f"- Status: **{r['status']}** (`{r['events_checked']}` events, valid=`{r['chain_valid']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "ledger_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "verify_trial_balance": _verify_trial_balance,
    "audit_holds_and_captures": _audit_holds_and_captures,
    "audit_rounding_policy": _audit_rounding_policy,
    "verify_audit_chain": _verify_audit_chain,
    "render_fin_ledger_review": _render_fin_ledger_review,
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
    parser = argparse.ArgumentParser(prog="fin-ledger-skill")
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
