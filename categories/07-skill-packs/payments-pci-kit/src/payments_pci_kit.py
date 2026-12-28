"""Offline payments checkout and PCI-DSS review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-payments-pci-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pci_tokenization",
        "description": "Audit PCI scope minimization, hosted tokenization, TLS floor, and log redaction.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stores_raw_pan": {"type": "boolean"},
                "stores_cvv": {"type": "boolean"},
                "uses_hosted_tokenization": {"type": "boolean"},
                "tls_min_1_2": {"type": "boolean"},
                "logs_redact_card_fields": {"type": "boolean"},
                "quarterly_asv_scan": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_charge_and_sca",
        "description": "Audit idempotency keys, server-side pricing, 3DS2/SCA, and fraud controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "idempotency_key_required": {"type": "boolean"},
                "server_computes_amount": {"type": "boolean"},
                "supports_3ds2_sca": {"type": "boolean"},
                "velocity_fraud_checks": {"type": "boolean"},
                "currency_whitelist_enforced": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_webhook_reconciliation",
        "description": "Audit webhook signature verification, dedup, replay window, and PSP tie-out.",
        "input_schema": {
            "type": "object",
            "properties": {
                "hmac_signature_verified": {"type": "boolean"},
                "event_id_deduplicated": {"type": "boolean"},
                "timestamp_tolerance_sec": {"type": "integer"},
                "daily_psp_reconciliation": {"type": "boolean"},
                "async_queue_ack_fast": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_refunds_chargebacks",
        "description": "Audit over-refund prevention, dual approvals, evidence templates, and dispute ratios.",
        "input_schema": {
            "type": "object",
            "properties": {
                "prevents_over_refund": {"type": "boolean"},
                "dual_approval_high_value": {"type": "boolean"},
                "dispute_evidence_template": {"type": "boolean"},
                "chargeback_ratio_pct": {"type": "number"},
                "max_chargeback_ratio_pct": {"type": "number"},
                "idempotent_refunds": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_payments_review",
        "description": "Render a Markdown payments checkout & PCI-DSS review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "pci": {"type": "object"},
                "charge": {"type": "object"},
                "webhook": {"type": "object"},
                "disputes": {"type": "object"},
            },
            "required": ["system_name"],
        },
    },
]


def _audit_pci_tokenization(args: dict[str, Any]) -> dict[str, Any]:
    raw_pan = bool(args.get("stores_raw_pan", False))
    cvv = bool(args.get("stores_cvv", False))
    hosted = bool(args.get("uses_hosted_tokenization", False))
    tls_ok = bool(args.get("tls_min_1_2", False))
    redacted = bool(args.get("logs_redact_card_fields", False))
    asv = bool(args.get("quarterly_asv_scan", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if cvv:
        blockers.append("Never store CVV/CVC security codes after authorization (strict PCI-DSS violation).")
    if raw_pan:
        blockers.append("Eliminate raw PAN storage; replace with PSP tokens to minimize PCI scope.")
    if not hosted:
        warnings.append("Use hosted fields/checkout elements to target SAQ-A/A-EP scope.")
    if not tls_ok:
        blockers.append("Enforce TLS 1.2+ on all payment API and checkout endpoints.")
    if not redacted:
        blockers.append("Redact card/token fields from structured logs, traces, and error payloads.")
    if not asv:
        warnings.append("Schedule quarterly ASV external vulnerability scans when applicable.")

    scope_hint = "SAQ-D (high)" if raw_pan else ("SAQ-A" if hosted else "SAQ-A-EP")
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "estimated_saq_scope": scope_hint, "blockers": blockers, "warnings": warnings}


def _audit_charge_and_sca(args: dict[str, Any]) -> dict[str, Any]:
    idemp = bool(args.get("idempotency_key_required", False))
    srv_amt = bool(args.get("server_computes_amount", False))
    sca = bool(args.get("supports_3ds2_sca", False))
    fraud = bool(args.get("velocity_fraud_checks", False))
    ccy_wl = bool(args.get("currency_whitelist_enforced", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not idemp:
        blockers.append("Require idempotency_key on every charge/capture mutation to prevent double charges.")
    if not srv_amt:
        blockers.append("Compute authoritative order totals server-side (never trust client-supplied amounts).")
    if not sca:
        warnings.append("Enable 3DS2 / SCA challenge flows for EEA/UK and high-risk transactions.")
    if not fraud:
        warnings.append("Enable velocity/card-testing fraud checks before hitting PSP authorize endpoints.")
    if not ccy_wl:
        warnings.append("Restrict accepted currencies via an explicit allowlist matching settlement accounts.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_webhook_reconciliation(args: dict[str, Any]) -> dict[str, Any]:
    hmac_ok = bool(args.get("hmac_signature_verified", False))
    dedup = bool(args.get("event_id_deduplicated", False))
    tol = int(args.get("timestamp_tolerance_sec", 300))
    daily_recon = bool(args.get("daily_psp_reconciliation", False))
    ack_fast = bool(args.get("async_queue_ack_fast", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not hmac_ok:
        blockers.append("Verify PSP webhook HMAC signatures over raw request bytes before parsing.")
    if not dedup:
        blockers.append("Deduplicate webhook deliveries by provider event_id for idempotent state transitions.")
    if tol <= 0 or tol > 600:
        warnings.append(f"Webhook replay tolerance ({tol}s) should stay within 60-300s.")
    if not daily_recon:
        warnings.append("Run automated daily PSP settlement vs internal order/ledger reconciliation.")
    if not ack_fast:
        warnings.append("Enqueue verified webhooks for async processing and return HTTP 2xx quickly.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "timestamp_tolerance_sec": tol, "blockers": blockers, "warnings": warnings}


def _audit_refunds_chargebacks(args: dict[str, Any]) -> dict[str, Any]:
    no_over = bool(args.get("prevents_over_refund", False))
    dual = bool(args.get("dual_approval_high_value", False))
    evidence = bool(args.get("dispute_evidence_template", False))
    cb_ratio = float(args.get("chargeback_ratio_pct", 0.0))
    max_cb = float(args.get("max_chargeback_ratio_pct", 0.75))
    idemp_ref = bool(args.get("idempotent_refunds", True))

    if cb_ratio < 0 or max_cb <= 0:
        raise ValueError("chargeback ratios must be non-negative and max positive")

    blockers: list[str] = []
    warnings: list[str] = []

    if not no_over:
        blockers.append("Enforce cumulative refund <= captured amount atomically.")
    if not idemp_ref:
        blockers.append("Require idempotency keys on refund API calls.")
    if cb_ratio >= max_cb:
        blockers.append(f"Chargeback ratio ({cb_ratio}%) breaches monitoring threshold ({max_cb}%).")
    elif cb_ratio >= max_cb * 0.7:
        warnings.append(f"Chargeback ratio ({cb_ratio}%) approaching threshold ({max_cb}%).")
    if not dual:
        warnings.append("Require dual approval for high-value manual refunds.")
    if not evidence:
        warnings.append("Prepare automated dispute-evidence assembly templates for card-network SLAs.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "chargeback_ratio_pct": cb_ratio, "blockers": blockers, "warnings": warnings}


def _render_payments_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("system_name", "")).strip()
    if not name:
        raise ValueError("system_name is required")

    sections: list[str] = [f"# Payments & PCI-DSS Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("pci"), dict):
        r = _audit_pci_tokenization(args["pci"])
        statuses.append(r["status"])
        sections.extend(["## 1. PCI Scope & Tokenization", f"- Status: **{r['status']}** (scope `{r['estimated_saq_scope']}`)", ""])
    if isinstance(args.get("charge"), dict):
        r = _audit_charge_and_sca(args["charge"])
        statuses.append(r["status"])
        sections.extend(["## 2. Charge Idempotency & 3DS/SCA", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("webhook"), dict):
        r = _audit_webhook_reconciliation(args["webhook"])
        statuses.append(r["status"])
        sections.extend(["## 3. Webhook Reconciliation", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("disputes"), dict):
        r = _audit_refunds_chargebacks(args["disputes"])
        statuses.append(r["status"])
        sections.extend(["## 4. Refunds & Chargebacks", f"- Status: **{r['status']}** (dispute ratio `{r['chargeback_ratio_pct']}%`)", ""])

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
    "audit_pci_tokenization": _audit_pci_tokenization,
    "audit_charge_and_sca": _audit_charge_and_sca,
    "audit_webhook_reconciliation": _audit_webhook_reconciliation,
    "audit_refunds_chargebacks": _audit_refunds_chargebacks,
    "render_payments_review": _render_payments_review,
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
    parser = argparse.ArgumentParser(prog="payments-pci-kit")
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
