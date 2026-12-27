"""Pure-stdlib offline schema and sample sensitive-data classification tagger."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-data-class-tagger"

_TIER_RANK = {"public": 0, "internal": 1, "confidential": 2, "pii": 3, "phi": 4, "pci": 4}

_NAME_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("pci", re.compile(r"(?:card_?(?:num|no|pan)|credit_?card|\bpan\b|\bcvv\b|\bcvc\b|iban|routing_?num|bank_?acct)", re.IGNORECASE), "payment_field_name"),
    ("phi", re.compile(r"(?:diagnosis|icd_?10|medical|health|prescription|patient|allergy|blood_?type|clinical|symptom)", re.IGNORECASE), "health_field_name"),
    ("pii", re.compile(r"(?:email|e_mail|phone|mobile|ssn|passport|national_?id|birth_?date|\bdob\b|full_?name|first_?name|last_?name|home_?addr|street_?addr|ip_?addr|user_?name)", re.IGNORECASE), "personal_identifier_name"),
    ("confidential", re.compile(r"(?:token|api_?key|pass_?word|pass_?hash|salary|payroll|revenue|margin|contract|tax_?id|private_?key|signing_?key)", re.IGNORECASE), "confidential_field_name"),
    ("internal", re.compile(r"(?:org_?id|team_?id|dept|internal|config|created_?by|updated_?by|env|region|notes|comment)", re.IGNORECASE), "internal_metadata_name"),
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}|\d{3}[\s.-]01\d{2})\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_ICD10_RE = re.compile(r"\b[A-TV-Z][0-9][0-9AB](?:\.[0-9A-TV-Z]{1,4})?\b")

_CONTROLS: dict[str, dict[str, Any]] = {
    "public": {
        "encryption_at_rest": "optional",
        "encryption_in_transit": "recommended",
        "masking": "none",
        "access_control": "public_read",
        "audit_logging": "standard",
        "max_retention_days": 3650,
    },
    "internal": {
        "encryption_at_rest": "recommended",
        "encryption_in_transit": "tls_required",
        "masking": "none",
        "access_control": "authenticated_staff",
        "audit_logging": "standard",
        "max_retention_days": 1825,
    },
    "confidential": {
        "encryption_at_rest": "aes256_kms",
        "encryption_in_transit": "tls13_required",
        "masking": "redact_in_logs",
        "access_control": "rbac_need_to_know",
        "audit_logging": "full_read_write",
        "max_retention_days": 1095,
    },
    "pii": {
        "encryption_at_rest": "aes256_kms",
        "encryption_in_transit": "tls13_required",
        "masking": "tokenize_or_hash_non_prod",
        "access_control": "rbac_least_privilege",
        "audit_logging": "full_access_trail",
        "max_retention_days": 730,
    },
    "phi": {
        "encryption_at_rest": "aes256_cmk_field_level",
        "encryption_in_transit": "mtls_or_tls13",
        "masking": "deidentify_non_prod",
        "access_control": "abac_strict_purpose",
        "audit_logging": "immutable_access_trail",
        "max_retention_days": 2190,
    },
    "pci": {
        "encryption_at_rest": "aes256_hsm_tokenized",
        "encryption_in_transit": "tls13_required",
        "masking": "truncate_to_last4",
        "access_control": "cde_isolated_rbac",
        "audit_logging": "immutable_siem_stream",
        "max_retention_days": 365,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_schema",
        "description": "Classify schema columns into public/internal/confidential/pii/phi/pci tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "object"}},
                "table_name": {"type": "string"},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "scan_sample_records",
        "description": "Infer column sensitivity tiers from sample JSON records and field names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "table_name": {"type": "string"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "recommend_controls",
        "description": "Return encryption, masking, retention, and logging controls for a sensitivity tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["public", "internal", "confidential", "pii", "phi", "pci"]},
            },
            "required": ["tier"],
        },
    },
    {
        "name": "build_compliance_matrix",
        "description": "Build a multi-table JSON and Markdown sensitive-data compliance matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tables"],
        },
    },
    {
        "name": "diff_classifications",
        "description": "Diff before/after field classification maps and flag sensitivity escalations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _is_luhn_valid(text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        d = int(ch)
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _classify_name(col_name: str) -> tuple[str, str]:
    for tier, rx, reason in _NAME_PATTERNS:
        if rx.search(col_name):
            return tier, reason
    return "public", "default_non_sensitive"


def _classify_value(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip()
    if _CARD_RE.fullmatch(s) and _is_luhn_valid(s):
        return "pci", "luhn_card_value"
    if _SSN_RE.search(s):
        return "pii", "ssn_pattern_value"
    if _EMAIL_RE.search(s):
        return "pii", "email_pattern_value"
    if _PHONE_RE.search(s):
        return "pii", "phone_pattern_value"
    if _ICD10_RE.fullmatch(s):
        return "phi", "icd10_code_value"
    return None


def _higher_tier(a: str, b: str) -> str:
    return a if _TIER_RANK.get(a, 0) >= _TIER_RANK.get(b, 0) else b


def classify_schema(columns: list[dict[str, Any]], table_name: str = "dataset") -> dict[str, Any]:
    """Classify schema columns using name and description heuristics."""
    if not isinstance(columns, list) or not columns:
        raise ValueError("columns must be a non-empty list")
    classified: list[dict[str, Any]] = []
    tier_counts: dict[str, int] = {}
    highest = "public"

    for col in columns:
        if not isinstance(col, dict) or not col.get("name"):
            raise ValueError("Each column must be an object with 'name'")
        cname = str(col["name"]).strip()
        desc = str(col.get("description", ""))
        tier, reason = _classify_name(cname)
        if desc:
            d_tier, d_reason = _classify_name(desc)
            if _TIER_RANK[d_tier] > _TIER_RANK[tier]:
                tier, reason = d_tier, f"description:{d_reason}"
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        highest = _higher_tier(highest, tier)
        classified.append({
            "column": cname,
            "type": str(col.get("type", "string")),
            "tier": tier,
            "reason": reason,
            "controls": _CONTROLS[tier],
        })

    return {
        "table_name": table_name,
        "column_count": len(classified),
        "highest_tier": highest,
        "tier_counts": tier_counts,
        "columns": classified,
    }


def scan_sample_records(records: list[dict[str, Any]], table_name: str = "dataset") -> dict[str, Any]:
    """Infer column sensitivity from sample records using name and value heuristics."""
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list of objects")
    col_tiers: dict[str, tuple[str, list[str]]] = {}
    for rec in records:
        if not isinstance(rec, dict):
            continue
        for k, v in rec.items():
            cname = str(k)
            if cname not in col_tiers:
                t_name, r_name = _classify_name(cname)
                col_tiers[cname] = (t_name, [r_name])
            cur_tier, reasons = col_tiers[cname]
            v_hit = _classify_value(v)
            if v_hit is not None:
                vt, vr = v_hit
                if vr not in reasons:
                    reasons.append(vr)
                if _TIER_RANK[vt] > _TIER_RANK[cur_tier]:
                    cur_tier = vt
                col_tiers[cname] = (cur_tier, reasons)

    classified: list[dict[str, Any]] = []
    tier_counts: dict[str, int] = {}
    highest = "public"
    for cname in sorted(col_tiers.keys()):
        tier, reasons = col_tiers[cname]
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        highest = _higher_tier(highest, tier)
        classified.append({
            "column": cname,
            "tier": tier,
            "reasons": reasons,
            "controls": _CONTROLS[tier],
        })

    return {
        "table_name": table_name,
        "records_scanned": len(records),
        "column_count": len(classified),
        "highest_tier": highest,
        "tier_counts": tier_counts,
        "columns": classified,
    }


def recommend_controls(tier: str) -> dict[str, Any]:
    """Return security and retention controls recommended for a tier."""
    key = tier.strip().lower()
    if key not in _CONTROLS:
        raise ValueError(f"Unsupported tier '{tier}'. Expected one of {sorted(_CONTROLS)}")
    return {"tier": key, "rank": _TIER_RANK[key], "controls": dict(_CONTROLS[key])}


def build_compliance_matrix(tables: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a multi-table JSON and Markdown sensitive-data compliance matrix."""
    if not isinstance(tables, list) or not tables:
        raise ValueError("tables must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for tbl in tables:
        if not isinstance(tbl, dict) or not tbl.get("name"):
            raise ValueError("Each table requires 'name'")
        tname = str(tbl["name"])
        if tbl.get("records"):
            rep = scan_sample_records(tbl["records"], table_name=tname)
        elif tbl.get("columns"):
            rep = classify_schema(tbl["columns"], table_name=tname)
        else:
            raise ValueError(f"Table '{tname}' requires 'columns' or 'records'")
        highest = rep["highest_tier"]
        ctrl = _CONTROLS[highest]
        rows.append({
            "table": tname,
            "column_count": rep["column_count"],
            "highest_tier": highest,
            "tier_counts": rep["tier_counts"],
            "encryption_at_rest": ctrl["encryption_at_rest"],
            "masking": ctrl["masking"],
            "max_retention_days": ctrl["max_retention_days"],
        })

    lines = [
        "# Sensitive Data Compliance Matrix",
        "",
        "| Table | Columns | Highest Tier | Encryption | Masking | Max Retention (d) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(f"| {r['table']} | {r['column_count']} | {r['highest_tier'].upper()} | {r['encryption_at_rest']} | {r['masking']} | {r['max_retention_days']} |")
    return {"table_count": len(rows), "matrix": rows, "markdown": "\n".join(lines) + "\n"}


def diff_classifications(before: dict[str, str], after: dict[str, str]) -> dict[str, Any]:
    """Compare before/after field->tier classification maps for sensitivity drift."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be objects mapping field names to tiers")
    added: list[dict[str, str]] = []
    removed: list[str] = []
    escalated: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    for k in sorted(set(before) | set(after)):
        if k not in before:
            added.append({"field": k, "tier": str(after[k]).lower()})
        elif k not in after:
            removed.append(k)
        else:
            tb = str(before[k]).lower()
            ta = str(after[k]).lower()
            if _TIER_RANK.get(ta, 0) > _TIER_RANK.get(tb, 0):
                escalated.append({"field": k, "from": tb, "to": ta})
            elif _TIER_RANK.get(ta, 0) < _TIER_RANK.get(tb, 0):
                downgraded.append({"field": k, "from": tb, "to": ta})
    return {
        "added": added,
        "removed": removed,
        "escalated": escalated,
        "downgraded": downgraded,
        "has_escalation": bool(escalated) or any(_TIER_RANK.get(a["tier"], 0) >= 3 for a in added),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "classify_schema":
            result = classify_schema(args["columns"], table_name=str(args.get("table_name", "dataset")))
        elif tool_name == "scan_sample_records":
            result = scan_sample_records(args["records"], table_name=str(args.get("table_name", "dataset")))
        elif tool_name == "recommend_controls":
            result = recommend_controls(str(args["tier"]))
        elif tool_name == "build_compliance_matrix":
            result = build_compliance_matrix(args["tables"])
        elif tool_name == "diff_classifications":
            result = diff_classifications(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Sensitive data classification tagger")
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
