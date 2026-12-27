"""Offline privacy-by-design engineering review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-data-privacy-kit"

_SENSITIVE_CATEGORIES = {"pii", "sensitive_pii", "financial", "health", "biometric", "credentials", "location"}
_HIGH_SENSITIVITY_HINTS = ("ssn", "passport", "national_id", "gov_id", "biometric", "health", "card_number", "iban", "birth_date")
_VALID_LAWFUL_BASES = {"consent", "contract", "legal_obligation", "legitimate_interest", "vital_interest", "public_task"}
_STRONG_TLS = {"1.2", "1.3", "tls1.2", "tls1.3", "tlsv1.2", "tlsv1.3"}
_REQUIRED_ERASE_STAGES = ("primary_db", "cache", "search_index", "analytics", "backups")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_data_inventory",
        "description": "Audit collected fields for data minimization, purpose limitation, and retention TTL.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "items": {"type": "object"}},
                "max_retention_days": {"type": "integer"},
            },
            "required": ["fields"],
        },
    },
    {
        "name": "audit_consent_records",
        "description": "Audit consent record schemas/samples for versioning, timestamps, and revocation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "active_policy_version": {"type": "string"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "audit_encryption_defaults",
        "description": "Validate at-rest encryption, TLS floor, key rotation, and PII masking in logs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stores": {"type": "array", "items": {"type": "object"}},
                "max_rotation_days": {"type": "integer"},
            },
            "required": ["stores"],
        },
    },
    {
        "name": "verify_deletion_pipeline",
        "description": "Check automated erasure coverage across stores, receipts, and SLA deadlines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array", "items": {"type": "object"}},
                "sla_days": {"type": "integer"},
                "required_stages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["stages"],
        },
    },
    {
        "name": "render_privacy_review",
        "description": "Render a Markdown privacy-by-design engineering review report and gate status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "feature_name": {"type": "string"},
                "fields": {"type": "array", "items": {"type": "object"}},
                "consent_records": {"type": "array", "items": {"type": "object"}},
                "stores": {"type": "array", "items": {"type": "object"}},
                "deletion_stages": {"type": "array", "items": {"type": "object"}},
                "sla_days": {"type": "integer"},
            },
            "required": ["feature_name"],
        },
    },
]


def _audit_data_inventory(args: dict[str, Any]) -> dict[str, Any]:
    fields = args.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be a non-empty list")
    max_retention = int(args.get("max_retention_days", 730))
    if max_retention <= 0:
        raise ValueError("max_retention_days must be positive")

    blockers: list[str] = []
    warnings: list[str] = []
    findings: list[dict[str, Any]] = []
    personal_count = 0

    for item in fields:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("each field must be an object with a non-empty name")
        name = str(item["name"]).strip()
        low_name = name.lower()
        cat = str(item.get("category", "internal")).strip().lower()
        purpose = str(item.get("purpose", "")).strip()
        retention_days = item.get("retention_days")
        required = bool(item.get("required_for_feature", True))
        lawful_basis = str(item.get("lawful_basis", "contract")).strip().lower()

        is_personal = cat in _SENSITIVE_CATEGORIES or any(h in low_name for h in _HIGH_SENSITIVITY_HINTS)
        if is_personal:
            personal_count += 1
        issues: list[str] = []

        if is_personal and not required:
            issues.append("unnecessary_personal_field")
            blockers.append(f"Field '{name}' is personal data but not required for the feature.")
        if is_personal and not purpose:
            issues.append("missing_purpose")
            blockers.append(f"Personal field '{name}' lacks an explicit purpose.")
        if is_personal and lawful_basis not in _VALID_LAWFUL_BASES:
            issues.append("invalid_lawful_basis")
            blockers.append(f"Personal field '{name}' has invalid lawful_basis '{lawful_basis}'.")
        if is_personal:
            if retention_days is None or int(retention_days) <= 0:
                issues.append("missing_retention_ttl")
                blockers.append(f"Personal field '{name}' is missing a bounded retention_days TTL.")
            elif int(retention_days) > max_retention:
                issues.append("retention_exceeds_policy")
                warnings.append(f"Field '{name}' retention ({retention_days}d) exceeds policy ({max_retention}d).")
        if any(h in low_name for h in _HIGH_SENSITIVITY_HINTS) and not bool(item.get("justified_high_sensitivity", False)):
            issues.append("unjustified_high_sensitivity")
            warnings.append(f"High-sensitivity field '{name}' requires documented privacy sign-off.")

        findings.append({
            "name": name,
            "category": cat,
            "is_personal": is_personal,
            "purpose": purpose,
            "retention_days": retention_days,
            "issues": issues,
        })

    minimization_ok = sum(1 for f in findings if "unnecessary_personal_field" not in f["issues"])
    score = round((minimization_ok / len(findings)) * 100.0, 1)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "total_fields": len(fields),
        "personal_fields": personal_count,
        "minimization_score_pct": score,
        "blockers": blockers,
        "warnings": warnings,
        "fields": findings,
    }


def _audit_consent_records(args: dict[str, Any]) -> dict[str, Any]:
    records = args.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")
    active_version = str(args.get("active_policy_version", "")).strip()

    valid_count = 0
    revoked_count = 0
    stale_version_count = 0
    issues: list[dict[str, Any]] = []

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError("each consent record must be an object")
        rec_issues: list[str] = []
        subject = str(rec.get("subject_id", "")).strip()
        purpose = str(rec.get("purpose", "")).strip()
        policy_ver = str(rec.get("policy_version", "")).strip()
        recorded_at = str(rec.get("recorded_at", "")).strip()
        channel = str(rec.get("channel", "")).strip()
        revocable = rec.get("revocable", False)
        status_val = str(rec.get("status", "granted")).strip().lower()

        if not subject:
            rec_issues.append("missing_subject_id")
        if not purpose:
            rec_issues.append("missing_purpose")
        if not policy_ver:
            rec_issues.append("missing_policy_version")
        elif active_version and policy_ver != active_version:
            rec_issues.append("stale_policy_version")
            stale_version_count += 1
        if not recorded_at:
            rec_issues.append("missing_timestamp")
        if not channel:
            rec_issues.append("missing_channel")
        if not bool(revocable):
            rec_issues.append("not_revocable")
        if status_val == "revoked":
            revoked_count += 1
        elif status_val not in {"granted", "withdrawn", "expired"}:
            rec_issues.append("unknown_status")

        fatal = [i for i in rec_issues if i != "stale_policy_version"]
        if not fatal:
            valid_count += 1
        if rec_issues:
            issues.append({"index": idx, "subject_id": subject or "<missing>", "issues": rec_issues})

    compliance_pct = round((valid_count / len(records)) * 100.0, 1)
    if compliance_pct < 100.0:
        status = "BLOCKED"
    elif stale_version_count > 0:
        status = "CONDITIONAL"
    else:
        status = "PASS"

    return {
        "status": status,
        "total_records": len(records),
        "valid_records": valid_count,
        "revoked_records": revoked_count,
        "stale_policy_records": stale_version_count,
        "compliance_pct": compliance_pct,
        "issues": issues,
    }


def _audit_encryption_defaults(args: dict[str, Any]) -> dict[str, Any]:
    stores = args.get("stores")
    if not isinstance(stores, list) or not stores:
        raise ValueError("stores must be a non-empty list")
    max_rotation = int(args.get("max_rotation_days", 365))
    if max_rotation <= 0:
        raise ValueError("max_rotation_days must be positive")

    blockers: list[str] = []
    warnings: list[str] = []
    results: list[dict[str, Any]] = []

    for store in stores:
        if not isinstance(store, dict) or not store.get("name"):
            raise ValueError("each store must have a name")
        name = str(store["name"]).strip()
        at_rest = bool(store.get("at_rest_encrypted", False))
        algo = str(store.get("algorithm", "")).strip().upper()
        tls_ver = str(store.get("tls_version", "")).strip().lower().replace(" ", "")
        rot_days = int(store.get("key_rotation_days", 0))
        masked_logs = bool(store.get("pii_masked_in_logs", False))

        issues: list[str] = []
        if not at_rest:
            issues.append("missing_at_rest_encryption")
            blockers.append(f"Store '{name}' lacks encryption at rest.")
        elif algo and any(weak in algo for weak in ("DES", "RC4", "MD5", "SHA1")):
            issues.append("weak_cipher")
            blockers.append(f"Store '{name}' uses weak algorithm '{algo}'.")
        if tls_ver not in _STRONG_TLS:
            issues.append("weak_or_missing_tls")
            blockers.append(f"Store '{name}' must enforce TLS 1.2+ (found '{tls_ver or 'none'}').")
        if not masked_logs:
            issues.append("unmasked_pii_in_logs")
            blockers.append(f"Store '{name}' does not confirm PII masking in logs.")
        if rot_days <= 0:
            issues.append("missing_key_rotation")
            warnings.append(f"Store '{name}' has no key_rotation_days configured.")
        elif rot_days > max_rotation:
            issues.append("slow_key_rotation")
            warnings.append(f"Store '{name}' key rotation ({rot_days}d) exceeds {max_rotation}d ceiling.")

        results.append({
            "name": name,
            "compliant": len(issues) == 0,
            "at_rest_encrypted": at_rest,
            "tls_version": tls_ver,
            "key_rotation_days": rot_days,
            "pii_masked_in_logs": masked_logs,
            "issues": issues,
        })

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "total_stores": len(stores),
        "compliant_stores": sum(1 for r in results if r["compliant"]),
        "blockers": blockers,
        "warnings": warnings,
        "stores": results,
    }


def _verify_deletion_pipeline(args: dict[str, Any]) -> dict[str, Any]:
    stages = args.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ValueError("stages must be a non-empty list")
    sla_days = int(args.get("sla_days", 30))
    if sla_days <= 0:
        raise ValueError("sla_days must be positive")
    req_raw = args.get("required_stages", list(_REQUIRED_ERASE_STAGES))
    required_stages = [str(s).strip().lower() for s in req_raw if str(s).strip()]

    stage_map: dict[str, dict[str, Any]] = {}
    for item in stages:
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError("each deletion stage must have a name")
        stage_map[str(item["name"]).strip().lower()] = item

    blockers: list[str] = []
    warnings: list[str] = []
    stage_reports: list[dict[str, Any]] = []
    max_completion = 0

    for req_name in required_stages:
        if req_name not in stage_map:
            blockers.append(f"Required deletion stage '{req_name}' is missing from pipeline.")
            stage_reports.append({"stage": req_name, "covered": False, "issues": ["stage_missing"]})
            continue
        info = stage_map[req_name]
        automated = bool(info.get("automated", False))
        days = int(info.get("completion_days", 0))
        receipt = bool(info.get("emits_receipt", False))
        verified = bool(info.get("tested_recently", False))
        max_completion = max(max_completion, days)

        issues: list[str] = []
        if not automated:
            issues.append("manual_erasure")
            warnings.append(f"Stage '{req_name}' relies on manual erasure instead of automation.")
        if days <= 0 or days > sla_days:
            issues.append("exceeds_sla")
            blockers.append(f"Stage '{req_name}' completion_days ({days}d) exceeds SLA ({sla_days}d) or is unset.")
        if not receipt:
            issues.append("missing_audit_receipt")
            warnings.append(f"Stage '{req_name}' does not emit a deletion completion receipt.")
        if not verified:
            issues.append("untested_stage")
            warnings.append(f"Stage '{req_name}' has not been dry-run verified recently.")

        stage_reports.append({
            "stage": req_name,
            "covered": True,
            "automated": automated,
            "completion_days": days,
            "emits_receipt": receipt,
            "tested_recently": verified,
            "issues": issues,
        })

    covered_count = sum(1 for r in stage_reports if r["covered"])
    coverage_pct = round((covered_count / len(required_stages)) * 100.0, 1) if required_stages else 100.0
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "PASS")
    return {
        "status": status,
        "sla_days": sla_days,
        "max_completion_days": max_completion,
        "coverage_pct": coverage_pct,
        "blockers": blockers,
        "warnings": warnings,
        "stages": stage_reports,
    }


def _render_privacy_review(args: dict[str, Any]) -> dict[str, Any]:
    feature_name = str(args.get("feature_name", "")).strip()
    if not feature_name:
        raise ValueError("feature_name is required")

    sections: list[str] = [f"# Privacy-by-Design Review: {feature_name}", ""]
    statuses: list[str] = []

    if args.get("fields"):
        inv = _audit_data_inventory({"fields": args["fields"]})
        statuses.append(inv["status"])
        sections.extend([
            "## 1. Data Inventory & Minimization",
            f"- Status: **{inv['status']}** (minimization `{inv['minimization_score_pct']}%`, personal fields `{inv['personal_fields']}/{inv['total_fields']}`)",
        ])
        for b in inv["blockers"]:
            sections.append(f"- Blocker: {b}")
        for w in inv["warnings"]:
            sections.append(f"- Warning: {w}")
        sections.append("")

    if args.get("consent_records"):
        con = _audit_consent_records({"records": args["consent_records"]})
        statuses.append(con["status"])
        sections.extend([
            "## 2. Consent Records",
            f"- Status: **{con['status']}** (`{con['valid_records']}/{con['total_records']}` valid, `{con['compliance_pct']}%`)",
            "",
        ])

    if args.get("stores"):
        enc = _audit_encryption_defaults({"stores": args["stores"]})
        statuses.append(enc["status"])
        sections.extend([
            "## 3. Encryption Defaults",
            f"- Status: **{enc['status']}** (`{enc['compliant_stores']}/{enc['total_stores']}` compliant)",
        ])
        for b in enc["blockers"]:
            sections.append(f"- Blocker: {b}")
        sections.append("")

    if args.get("deletion_stages"):
        del_res = _verify_deletion_pipeline({
            "stages": args["deletion_stages"],
            "sla_days": args.get("sla_days", 30),
        })
        statuses.append(del_res["status"])
        sections.extend([
            "## 4. Automated Deletion Verification",
            f"- Status: **{del_res['status']}** (coverage `{del_res['coverage_pct']}%`, max `{del_res['max_completion_days']}d` vs SLA `{del_res['sla_days']}d`)",
        ])
        for b in del_res["blockers"]:
            sections.append(f"- Blocker: {b}")
        sections.append("")

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "PASS")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "feature_name": feature_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_data_inventory": _audit_data_inventory,
    "audit_consent_records": _audit_consent_records,
    "audit_encryption_defaults": _audit_encryption_defaults,
    "verify_deletion_pipeline": _verify_deletion_pipeline,
    "render_privacy_review": _render_privacy_review,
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
    parser = argparse.ArgumentParser(prog="data-privacy-kit")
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
