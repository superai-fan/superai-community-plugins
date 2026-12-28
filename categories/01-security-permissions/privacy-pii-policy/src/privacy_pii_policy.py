"""Pure-stdlib offline GDPR/CCPA data-inventory, retention, and DSR SLA auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-privacy-pii-policy"

_VALID_CLASSIFICATIONS = frozenset({"public", "internal", "personal", "sensitive"})
_VALID_LAWFUL_BASES = frozenset({
    "consent", "contract", "legal_obligation", "vital_interests",
    "public_task", "legitimate_interests",
})
_SENSITIVE_SAFEGUARDS = frozenset({"explicit_consent", "encryption", "pseudonymization", "access_control"})
_APPROVED_TRANSFER_MECHS = frozenset({"adequacy", "scc", "bcr", "explicit_consent"})
_PURPOSE_MAX_DAYS: dict[str, int] = {
    "session": 30,
    "analytics": 395,
    "marketing": 730,
    "support": 730,
    "account": 1095,
    "billing": 2555,
    "legal": 3650,
}
_DSR_SLA_DAYS = {"gdpr": 30, "ccpa": 45, "cpra": 45, "pipl": 15}
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_data_inventory",
        "description": "Audit datasets for classification, lawful basis, safeguards, and minimization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
    {
        "name": "check_retention_schedule",
        "description": "Validate dataset retention windows against purpose ceilings and auto-purge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
    {
        "name": "evaluate_dsr_sla",
        "description": "Evaluate DSR access/deletion tickets against GDPR/CCPA/PIPL SLA deadlines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "check_cross_border_transfers",
        "description": "Audit cross-border data transfers for SCC/adequacy/BCR safeguards and TIA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transfers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transfers"],
        },
    },
    {
        "name": "generate_privacy_report",
        "description": "Run combined privacy audit and emit a Markdown compliance summary report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "org_name": {"type": "string"},
                "datasets": {"type": "array", "items": {"type": "object"}},
                "transfers": {"type": "array", "items": {"type": "object"}},
                "dsr_requests": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
]


def _score(findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    penalty = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or penalty >= 45 else ("warn" if findings else "pass")
    return {
        "compliance_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def audit_data_inventory(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit dataset inventory entries for GDPR/CCPA privacy compliance."""
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("datasets must be a non-empty list")
    findings: list[dict[str, str]] = []
    class_counts: dict[str, int] = {}

    for idx, ds in enumerate(datasets):
        if not isinstance(ds, dict):
            continue
        name = str(ds.get("name", f"dataset-{idx + 1}"))
        cls = str(ds.get("classification", "")).strip().lower()
        purpose = str(ds.get("purpose", "")).strip().lower()
        basis = str(ds.get("lawful_basis", "")).strip().lower()
        encrypted = ds.get("encrypted")
        safeguards = {str(s).strip().lower() for s in (ds.get("safeguards") or [])}

        if cls not in _VALID_CLASSIFICATIONS:
            findings.append({"rule_id": "PRIV-UNKNOWN-CLASS", "severity": "medium", "target": name, "message": f"Dataset '{name}' lacks a valid classification."})
            cls = "personal"
        class_counts[cls] = class_counts.get(cls, 0) + 1

        if cls in ("personal", "sensitive"):
            if not purpose:
                findings.append({"rule_id": "PRIV-MISSING-PURPOSE", "severity": "high", "target": name, "message": f"Dataset '{name}' omits processing purpose."})
            if basis not in _VALID_LAWFUL_BASES:
                findings.append({"rule_id": "PRIV-MISSING-BASIS", "severity": "critical", "target": name, "message": f"Dataset '{name}' lacks a valid GDPR lawful_basis."})
            if encrypted is False or encrypted is None:
                findings.append({"rule_id": "PRIV-UNENCRYPTED-PII", "severity": "high", "target": name, "message": f"Dataset '{name}' storing {cls} data does not confirm encryption at rest."})
            if ds.get("shared_third_party") is True and not ds.get("dpa_signed"):
                findings.append({"rule_id": "PRIV-MISSING-DPA", "severity": "high", "target": name, "message": f"Third-party shared dataset '{name}' is missing a signed DPA."})

        if cls == "sensitive":
            if "explicit_consent" not in safeguards and basis != "legal_obligation":
                findings.append({"rule_id": "PRIV-SPECIAL-CAT-BASIS", "severity": "critical", "target": name, "message": f"Sensitive dataset '{name}' lacks explicit_consent safeguard or legal_obligation basis."})
            if not (safeguards & (_SENSITIVE_SAFEGUARDS - {"explicit_consent"})):
                findings.append({"rule_id": "PRIV-SENSITIVE-SAFEGUARDS", "severity": "high", "target": name, "message": f"Sensitive dataset '{name}' lacks technical safeguards (encryption/pseudonymization/access_control)."})

    ret = check_retention_schedule(datasets)
    findings.extend(ret["findings"])
    result = _score(findings)
    result["dataset_count"] = len(datasets)
    result["classification_counts"] = class_counts
    return result


def check_retention_schedule(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate retention windows and purge automation for datasets."""
    if not isinstance(datasets, list):
        raise ValueError("datasets must be a list")
    findings: list[dict[str, str]] = []
    for idx, ds in enumerate(datasets):
        if not isinstance(ds, dict):
            continue
        name = str(ds.get("name", f"dataset-{idx + 1}"))
        cls = str(ds.get("classification", "personal")).strip().lower()
        if cls not in ("personal", "sensitive"):
            continue
        purpose = str(ds.get("purpose", "")).strip().lower()
        days = ds.get("retention_days")
        auto_purge = bool(ds.get("auto_purge", False))

        if days is None or (isinstance(days, int) and days <= 0):
            findings.append({"rule_id": "RET-INDEFINITE", "severity": "critical", "target": name, "message": f"Dataset '{name}' has indefinite or missing retention_days."})
            continue
        ceiling = _PURPOSE_MAX_DAYS.get(purpose, 1095)
        if int(days) > ceiling:
            findings.append({"rule_id": "RET-EXCESSIVE", "severity": "high", "target": name, "message": f"Dataset '{name}' retains data {days}d (> {ceiling}d ceiling for purpose '{purpose or 'default'}')."})
        if not auto_purge:
            findings.append({"rule_id": "RET-NO-AUTO-PURGE", "severity": "medium", "target": name, "message": f"Dataset '{name}' lacks automated purge enforcement."})

    res = _score(findings)
    res["checked"] = len(datasets)
    return res


def check_cross_border_transfers(transfers: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit cross-border data transfers for approved legal mechanisms and TIAs."""
    if not isinstance(transfers, list):
        raise ValueError("transfers must be a list")
    findings: list[dict[str, str]] = []
    for idx, tr in enumerate(transfers):
        if not isinstance(tr, dict):
            continue
        tid = str(tr.get("id", tr.get("dataset", f"transfer-{idx + 1}")))
        src = str(tr.get("from_region", "")).strip().upper()
        dst = str(tr.get("to_region", "")).strip().upper()
        mech = str(tr.get("mechanism", "")).strip().lower()
        tia_done = bool(tr.get("tia_completed", False))
        encrypted = bool(tr.get("encrypted_in_transit", False))

        if src and dst and src != dst:
            if mech not in _APPROVED_TRANSFER_MECHS:
                findings.append({"rule_id": "XFER-NO-MECHANISM", "severity": "critical", "target": tid, "message": f"Cross-border transfer '{tid}' ({src}->{dst}) lacks valid mechanism (adequacy/scc/bcr)."})
            elif mech == "scc" and not tia_done:
                findings.append({"rule_id": "XFER-MISSING-TIA", "severity": "high", "target": tid, "message": f"SCC transfer '{tid}' is missing a Transfer Impact Assessment (TIA)."})
            if not encrypted:
                findings.append({"rule_id": "XFER-UNENCRYPTED", "severity": "high", "target": tid, "message": f"Cross-border transfer '{tid}' lacks confirmed encryption in transit."})

    res = _score(findings)
    res["checked"] = len(transfers)
    return res


def evaluate_dsr_sla(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate Data Subject Request (DSR) completion and overdue SLA compliance."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty list")
    breaches: list[dict[str, Any]] = []
    at_risk: list[dict[str, Any]] = []
    on_time = 0

    for idx, req in enumerate(requests):
        if not isinstance(req, dict):
            continue
        rid = str(req.get("id", f"DSR-{idx + 1}"))
        fw = str(req.get("framework", "gdpr")).strip().lower()
        sla_days = _DSR_SLA_DAYS.get(fw, 30)
        elapsed = int(req.get("days_elapsed", 0))
        status = str(req.get("status", "open")).strip().lower()

        if elapsed > sla_days:
            breaches.append({"id": rid, "framework": fw, "days_elapsed": elapsed, "sla_days": sla_days, "status": status, "overdue_by": elapsed - sla_days})
        elif status != "completed" and elapsed >= sla_days - 5:
            at_risk.append({"id": rid, "framework": fw, "days_elapsed": elapsed, "sla_days": sla_days, "days_left": sla_days - elapsed})
        else:
            on_time += 1

    total = len(requests)
    compliance_rate = round(on_time / total, 4) if total else 1.0
    verdict = "fail" if breaches else ("warn" if at_risk else "pass")
    return {
        "total_requests": total,
        "on_time_count": on_time,
        "at_risk_count": len(at_risk),
        "breach_count": len(breaches),
        "compliance_rate": compliance_rate,
        "verdict": verdict,
        "breaches": breaches,
        "at_risk": at_risk,
    }


def generate_privacy_report(
    datasets: list[dict[str, Any]],
    transfers: list[dict[str, Any]] | None = None,
    dsr_requests: list[dict[str, Any]] | None = None,
    org_name: str = "Workspace",
) -> dict[str, Any]:
    """Generate a combined privacy audit report in JSON and Markdown."""
    inv = audit_data_inventory(datasets)
    xfer = check_cross_border_transfers(transfers or [])
    dsr = evaluate_dsr_sla(dsr_requests) if dsr_requests else None

    all_findings = list(inv["findings"]) + list(xfer["findings"])
    overall = _score(all_findings)
    if dsr and dsr["verdict"] == "fail":
        overall["verdict"] = "block"

    lines = [
        f"# Privacy & PII Audit Report: {org_name}",
        "",
        f"- Overall Compliance Score: {overall['compliance_score']}/100 ({overall['verdict'].upper()})",
        f"- Datasets Audited: {inv['dataset_count']}",
        f"- Cross-Border Transfers Audited: {xfer['checked']}",
        f"- Total Findings: {overall['findings_count']}",
        "",
        "## Findings",
        "",
        "| Rule | Severity | Target | Detail |",
        "| --- | --- | --- | --- |",
    ]
    for f in all_findings:
        lines.append(f"| {f['rule_id']} | {f['severity']} | {f['target']} | {f['message']} |")
    if dsr:
        lines.extend([
            "",
            "## DSR SLA Summary",
            "",
            f"- Total: {dsr['total_requests']} | On-time: {dsr['on_time_count']} | At-risk: {dsr['at_risk_count']} | Breaches: {dsr['breach_count']}",
        ])

    return {
        "org_name": org_name,
        "overall": overall,
        "inventory": inv,
        "transfers": xfer,
        "dsr_sla": dsr,
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_data_inventory":
            result = audit_data_inventory(args["datasets"])
        elif tool_name == "check_retention_schedule":
            result = check_retention_schedule(args["datasets"])
        elif tool_name == "evaluate_dsr_sla":
            result = evaluate_dsr_sla(args["requests"])
        elif tool_name == "check_cross_border_transfers":
            result = check_cross_border_transfers(args["transfers"])
        elif tool_name == "generate_privacy_report":
            result = generate_privacy_report(
                args["datasets"],
                transfers=args.get("transfers"),
                dsr_requests=args.get("dsr_requests"),
                org_name=str(args.get("org_name", "Workspace")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Privacy & PII retention auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
